import json
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock
from travel_agent.validation.sources import select_sources
from travel_agent.validation.workflow import validate


def raw(name, refs, evidence):
    return dict(draft=dict(materials=[dict(name=name, source_ids=refs)], procedures=[],
                           unverified_items=[]), evidence=evidence)


class SourceTests(unittest.TestCase):
    def test_scope_and_age(self):
        docs = {key: dict(scope=scope, retrieved_at=date) for key, scope, date in [
            ("W1", "general", "2026-01-01T00:00:00Z"),
            ("W2", "china_harmonized", "2026-01-01T00:00:00Z"),
            ("W3", "general", "2025-01-01T00:00:00Z"),
            ("W4", "general", "2027-01-01T00:00:00Z"),
            ("W5", "general", "invalid"), ("W6", "unknown", None)]}
        now = datetime(2026, 1, 2, tzinfo=timezone.utc)
        accepted, rejected = select_sources(docs, dict(request_type="general_schengen",
                                                        destination="Schengen"), now=now)
        self.assertEqual(list(accepted), ["W1"])
        self.assertEqual(rejected["W2"], "scope_mismatch")
        self.assertEqual(rejected["W3"], "outside_retrieval_window")
        self.assertEqual(rejected["W4"], "outside_retrieval_window")
        self.assertEqual(rejected["W5"], "invalid_timestamp")
        self.assertEqual(rejected["W6"], "unknown_scope")
        self.assertFalse(select_sources(docs, None, now=now)[0])

    def test_categories(self):
        for name, text in [("住宿证明", "Proof of accommodation."), ("交通预订", "Return ticket."),
                           ("财力证明", "Proof of funds."), ("在职证明", "Employment certificate."),
                           ("在读证明", "Proof of enrollment.")]:
            ask = Mock(side_effect=TimeoutError)
            result = validate(raw(name, ["W1"], {"W1": text}), ask)
            if name in {"在职证明", "在读证明"}:
                ask.assert_called_once()
            else:
                ask.assert_not_called()
            self.assertIn(name + " [W1]", result["public"])

    def run_two(self, mode, budget=None):
        data = raw("必须提交护照", ["W1", "W2"], {"W1": "提交护照。", "W2": "请提供护照。"})
        first = Mock(return_value=json.dumps([dict(id="materials.0", claim="必须提交护照",
            source_id="W1", quote="提交护照。", verdict="supported", reason="模拟")]))
        def context(_, payload):
            item = json.loads(payload)
            item.update(quote=item.pop("evidence"), verdict="supported", reason="模拟",
                        full_context_supports="yes")
            if item["source_id"] == "W2":
                if mode == "fake":
                    item["quote"] = "提交护照。"
                if mode == "conflict":
                    item["verdict"] = "contradicted"
                if mode == "timeout":
                    raise TimeoutError
            return json.dumps(item)
        result = validate(data, first, context_ask=context, budget=budget)
        first.assert_called_once()
        return result

    def test_all_support(self):
        result = self.run_two("ok")
        self.assertIn("[W1] [W2]", result["public"])
        self.assertEqual(result["internal"]["metrics"]["context_call_count"], 2)

    def test_disagreement_blocks(self):
        result = self.run_two("conflict")
        self.assertTrue(result["internal"]["result"]["blocked"])
        self.assertNotIn("必须提交护照", result["public"])

    def test_incomplete_never_promoted(self):
        for mode, budget in [("timeout", None), ("fake", None), ("ok", 2)]:
            result = self.run_two(mode, budget)
            self.assertTrue(result["internal"]["result"]["pending"])
            self.assertFalse(result["internal"]["result"]["kept"])