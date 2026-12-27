"""离线契约测试。所有材料和复核结论均为虚构样例。"""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from pydantic import TypeAdapter, ValidationError

from travel_agent.validation.schemas import (
    Claim, ReviewedClaim, ReviewFailure, ReviewRecord, ReviewResult,
    ValidationInput, VisaDraft,
)

ROOT = Path(__file__).resolve().parents[1]
RECORD = TypeAdapter(ReviewRecord)
DRAFT = {
    "materials": [{"name": "一寸照片", "source_ids": ["W1"]}],
    "procedures": [],
    "unverified_items": [],
}
EVIDENCE = {"W1": "请提供近期照片。"}
RESPONSE = {
    "verdict": "insufficient_evidence",
    "source_id": "W1",
    "quote": EVIDENCE["W1"],
    "reason": "没有说明尺寸",
}


class SchemaTests(unittest.TestCase):
    def test_input(self):
        data = ValidationInput(draft=DRAFT, evidence=EVIDENCE)
        self.assertEqual(data.model_dump(), {"draft": DRAFT, "evidence": EVIDENCE})
        self.assertEqual(Claim(name=" 护照 ", source_ids=[" L1 ", "U1"]).model_dump(),
                         {"name": "护照", "source_ids": ["L1", "U1"]})

    def test_empty_lists_allowed_but_keys_required(self):
        empty = VisaDraft(materials=[], procedures=[], unverified_items=[])
        for key in DRAFT:
            with self.subTest(key=key), self.assertRaises(ValidationError):
                VisaDraft.model_validate(empty.model_dump(exclude={key}))

    def test_invalid_claim(self):
        for change in ({"source_ids": []}, {"source_ids": [" "]}, {"name": " "},
                       {"name": 42}, {"source_ids": ("W1",)}, {"extra": True}):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                Claim.model_validate(DRAFT["materials"][0] | change)

    def test_invalid_evidence(self):
        for evidence in ({" ": "正文"}, {"L1": " "}, {"U1": 42}, {1: "正文"}):
            with self.subTest(evidence=evidence), self.assertRaises(ValidationError):
                ValidationInput(draft=DRAFT, evidence=evidence)

    def test_optional_suggestion(self):
        for change, expected in (({}, None), ({"supported_text": None}, None),
                                 ({"supported_text": " 近期照片 "}, "近期照片")):
            with self.subTest(change=change):
                result = ReviewResult.model_validate(RESPONSE | change)
                self.assertEqual(result.supported_text, expected)

    def test_invalid_review(self):
        for change in ({"verdict": "unknown"}, {"supported_text": " "}, {"quote": " "},
                       {"reason": 1}, {"source_id": ""}, {"extra": True}):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                ReviewResult.model_validate(RESPONSE | change)

    def test_conversion_preserves_record(self):
        for verdict in ("supported", "contradicted", "insufficient_evidence"):
            raw = dict(RESPONSE, verdict=verdict, claim="一寸照片", supported_text=None)
            record = RECORD.validate_python(raw)
            self.assertIsInstance(record, ReviewedClaim)
            payload = record.as_repair_payload()
            self.assertEqual(payload, dict(RESPONSE, verdict=verdict, supported_text=None))
            payload.clear()
            self.assertEqual(record.model_dump(), raw)

    def test_timeout_is_not_a_verdict_on_evidence(self):
        raw = dict(claim="一寸照片", verdict="review_failed", error="TimeoutError")
        failure = RECORD.validate_python(raw)
        self.assertIsInstance(failure, ReviewFailure)
        self.assertEqual(failure.error, "TimeoutError")
        self.assertFalse(hasattr(failure, "as_repair_payload"))
        for change in ({"quote": "近期照片"}, {"error": " "}, {"verdict": "unknown"}):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                RECORD.validate_python(raw | change)

    def test_schema_does_not_check_quote_against_evidence(self):
        data = ValidationInput(draft=DRAFT, evidence={"W1": "近期照片"})
        result = ReviewResult.model_validate(dict(RESPONSE, quote="一寸照片"))
        self.assertNotIn(result.quote, data.evidence[result.source_id])


def run_lab(directory, script, data):
    # 各 lab 使用本地同名模块。独立进程保证不污染测试进程的导入路径。
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script], cwd=ROOT / directory,
        input=json.dumps(data), text=True, capture_output=True, timeout=30,
    )
    if proc.returncode:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


class LegacyCompatibilityTests(unittest.TestCase):
    def test_real_reviewer_to_repair_model(self):
        results = run_lab("review_lab", """
import json, sys
from reviewer import run
draft, evidence, response = json.load(sys.stdin)
def ask(prompt, payload):
    return json.dumps(response)
decision, results = run(json.dumps(draft), evidence, ask)
print(json.dumps(results))
""", [DRAFT, EVIDENCE, RESPONSE])
        self.assertEqual(results, [dict(RESPONSE, claim="一寸照片")])
        record = RECORD.validate_python(results[0])
        payload = record.as_repair_payload()
        self.assertEqual(payload, dict(RESPONSE, supported_text=None))
        self.assertEqual(record.claim, "一寸照片")

        before, full, after = run_lab("repair_lab", """
import json, sys
from pydantic import ValidationError
from repair import Review
def validate(data):
    try:
        return Review.model_validate(data).model_dump()
    except ValidationError as exc:
        return {err["loc"][0]: err["type"] for err in exc.errors()}
print(json.dumps([validate(item) for item in json.load(sys.stdin)]))
""", [RESPONSE, results[0], payload])
        self.assertEqual(before, {"supported_text": "missing"})
        self.assertEqual(full, {"supported_text": "missing", "claim": "extra_forbidden"})
        self.assertEqual(after, payload)
