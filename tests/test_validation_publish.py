"""离线验证分级展示和补审，全部使用模拟响应。"""
import json
import unittest
from unittest.mock import Mock

from travel_agent.validation.workflow import validate


def sample(name="护照", text="A valid passport.", source="W1"):
    return dict(draft=dict(materials=[dict(name=name, source_ids=[source])],
                           procedures=[], unverified_items=[]), evidence={"W1": text})


def answer(payload, quote, verdict="supported"):
    item, = json.loads(payload)
    return json.dumps([dict(id=item["id"], claim=item["claim"], source_id="W1",
                            quote=quote, verdict=verdict, reason="模拟结果")])


def context(payload, support="yes", **changes):
    row = json.loads(payload)
    del row["evidence"]
    row.update(reason="完整上下文复查", verdict="supported", full_context_supports=support)
    row.update(changes)
    return json.dumps(row)


class PublishTests(unittest.TestCase):
    def test_reference_without_call(self):
        ask = Mock()
        result = validate(sample(), ask)
        ask.assert_not_called()
        self.assertIn("护照 [W1]", result["public"])
        self.assertIn("仅供参考", result["public"])
        self.assertFalse(result["internal"]["result"]["kept"])

    def test_missing_source_blocked(self):
        ask = Mock()
        result = validate(sample(source="W8"), ask)
        ask.assert_not_called()
        self.assertTrue(result["internal"]["result"]["blocked"])
        self.assertNotIn("护照", result["public"])

    def test_unrelated_or_negative_document(self):
        for text in ("A photo.", "No passport is required.", "无需提交护照。", "无须提交护照。"):
            with self.subTest(text=text):
                r = validate(sample(text=text), Mock(), budget=0)
                self.assertFalse(r["internal"]["result"]["reference"])

    def test_new_signals_and_safe_fallback(self):
        for name, text, topic in [
            ("符合ICAO标准的照片", "A photo in compliance with ICAO standards.", "照片规格"),
            ("涵盖遣返的医疗保险", "Medical insurance covering repatriation.", "保险保障范围"),
            ("护照至少还有3个月有效期", "A valid passport.", "护照有效期"),
        ]:
            with self.subTest(name=name):
                r = validate(sample(name, text), Mock(side_effect=TimeoutError))
                self.assertIn(topic, r["public"])
                self.assertIn("[W1]", r["public"])
                self.assertNotIn(name, r["public"])
                self.assertNotIn("材料第", r["public"])
                self.assertEqual(r["internal"]["batch"]["rows"]["materials.0"]["route"], "review")

    def test_quote_retry_and_independent_context(self):
        text = "Documents. A valid\npassport is required. See conditions."
        def ask(prompt, payload):
            if payload.startswith("{"):
                self.assertEqual(json.loads(payload)["quote"], "A valid\npassport is required.")
                return context(payload)
            return answer(payload, "A valid passport is required." if "上次" in prompt else "中文翻译")
        result = validate(sample("必须提交护照", text), ask)
        batch = result["internal"]["batch"]
        self.assertEqual([c["phase"] for c in batch["calls"]], ["first", "retry", "context"])
        self.assertEqual(batch["rows"]["materials.0"]["history"], ["quote_not_found", "received"])
        self.assertIn("必须提交护照", result["public"])
        metrics = result["internal"]["metrics"]
        self.assertEqual(metrics["validation_call_count"], 3)
        self.assertEqual(metrics["review_requested_count"], 1)
        self.assertEqual(metrics["context_call_count"], 1)

    def test_conflict_blocked(self):
        r = validate(sample("必须提交护照"), lambda _, p: answer(p, "A valid passport.", "contradicted"))
        self.assertTrue(r["internal"]["result"]["blocked"])
        self.assertNotIn("护照", r["public"])

    def test_context_fail_closed(self):
        for response in (lambda p: context(p, "no"), lambda p: context(p, id="materials.8"),
                         lambda p: "bad", lambda p: context(p, verdict="contradicted")):
            def ask(_, payload):
                return response(payload) if payload.startswith("{") else answer(payload, "请提交护照。")
            r = validate(sample("必须提交护照", "仅特殊情况适用。请提交护照。"), ask)
            self.assertNotIn("必须提交护照", r["public"])
            self.assertFalse(r["internal"]["result"]["kept"])

    def test_negation_cannot_be_removed(self):
        ask = Mock(side_effect=lambda _, p: answer(p, "一寸照片。"))
        r = validate(sample("一寸照片", "不接受一寸照片。"), ask)
        self.assertNotIn("一寸照片", r["public"])
        self.assertFalse(r["internal"]["result"]["reference"])
        self.assertEqual(ask.call_count, 1)

    def test_context_budget(self):
        ask = Mock(side_effect=lambda _, p: answer(p, "提交护照。"))
        r = validate(sample("必须提交护照", "申请要求。提交护照。"), ask, budget=1)
        self.assertEqual(ask.call_count, 1)
        self.assertFalse(r["internal"]["result"]["kept"])

    def test_topic_only(self):
        raw = sample()
        raw["draft"]["unverified_items"] = ["父母必须出资999元", "学生证明待查"]
        public = validate(raw, Mock())["public"]
        self.assertIn("出资及财力证明", public)
        self.assertIn("学生身份证明", public)
        self.assertNotIn("999", public)
        self.assertNotIn("第1项", public)

    def test_untriggered_complex_claim_gets_review(self):
        ask = Mock(side_effect=lambda _, p: answer(p, "填写完整的申请表。"))
        r = validate(sample("填写完整的申请表", "填写完整的申请表。"), ask)
        self.assertEqual(ask.call_count, 1)
        self.assertTrue(r["internal"]["result"]["kept"])