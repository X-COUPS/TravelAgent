"""虚构的离线签证样例，不代表实际政策。"""
import unittest

from travel_agent.validation.checks import CheckIssue, check_draft, check_review
from travel_agent.validation.schemas import Claim, ReviewedClaim, ReviewFailure, ValidationInput, VisaDraft


def sample(*refs, evidence=None):
    item = Claim(name="一寸照片", source_ids=list(refs))
    return ValidationInput(
        draft=VisaDraft(materials=[item], procedures=[], unverified_items=[]),
        evidence={"W1": "请提供近期照片。"} if evidence is None else evidence,
    )


def review(**changes):
    fields = dict(claim="一寸照片", verdict="insufficient_evidence", source_id="W1",
                  quote="请提供近期照片。", reason="缺少尺寸依据")
    return ReviewedClaim(**(fields | changes))


class DraftChecks(unittest.TestCase):
    def test_unknown_then_corrected(self):
        self.assertEqual(check_draft(sample("W8")), [
            CheckIssue("unknown_source", "materials.0.source_ids.0", "W8")
        ])
        self.assertEqual(check_draft(sample("W1")), [])

    def test_all_missing_positions_and_no_mutation(self):
        data = sample("W1", "W8")
        data.draft.materials.append(Claim(name="护照", source_ids=["L2"]))
        data.draft.procedures.append(Claim(name="预约", source_ids=["U2", "W1"]))
        before = data.model_dump()
        self.assertEqual(check_draft(data), [
            CheckIssue("unknown_source", "materials.0.source_ids.1", "W8"),
            CheckIssue("unknown_source", "materials.1.source_ids.0", "L2"),
            CheckIssue("unknown_source", "procedures.0.source_ids.0", "U2"),
        ])
        self.assertEqual(data.model_dump(), before)

    def test_unverified_only(self):
        draft = VisaDraft(materials=[], procedures=[], unverified_items=["尺寸待核实"])
        self.assertEqual(check_draft(ValidationInput(draft=draft, evidence={})), [])


class ReviewChecks(unittest.TestCase):
    def test_same_name_same_text_different_refs(self):
        data = sample("W1", evidence={"W1": "请提供近期照片。", "W2": "请提供近期照片。"})
        data.draft.materials.append(Claim(name="一寸照片", source_ids=["W2"]))
        record = review(source_id="W2")
        self.assertEqual(check_review(data, "materials", 0, record), [
            CheckIssue("source_not_cited", "materials.0.source_id", "W2")
        ])
        self.assertEqual(check_review(data, "materials", 1, record), [])

    def test_unknown_review_source(self):
        self.assertEqual(check_review(sample("W1"), "materials", 0, review(source_id="W8")), [
            CheckIssue("unknown_source", "materials.0.source_id", "W8")
        ])

    def test_procedure_short_quote(self):
        data = sample("W1", evidence={"W1": "第一步。请预约。保存凭证。"})
        data.draft.procedures.append(Claim(name="预约", source_ids=["W1"]))
        record = review(claim="预约", quote="请预约。", verdict="supported", reason="原文要求预约")
        self.assertEqual(check_review(data, "procedures", 0, record), [])

    def test_fabricated_or_spliced_quote(self):
        data = sample("W1", "W2", evidence={"W1": "请提供近期照片。", "W2": "请预约。"})
        for quote in ("一寸照片", "请提供照片。", "请提供近期照片。请预约。", "请预约。"):
            with self.subTest(quote=quote):
                self.assertEqual(check_review(data, "materials", 0, review(quote=quote)), [
                    CheckIssue("quote_not_found", "materials.0.quote", "W1")
                ])

    def test_empty_quote_after_mutation(self):
        record = review()
        record.quote = ""
        self.assertEqual(check_review(sample("W1"), "materials", 0, record)[0].code,
                         "quote_not_found")

    def test_invalid_target(self):
        for section, index in (("materials", -1), ("materials", 1), ("procedures", 0),
                               ("unverified_items", 0), ("materials", "0"), ("materials", False),
                               ("materials", 0.0), (None, 0)):
            with self.subTest(section=section, index=index):
                issues = check_review(sample("W1"), section, index, review())
                self.assertEqual([issue.code for issue in issues], ["invalid_target"])

    def test_claim_mismatch(self):
        self.assertEqual(check_review(sample("W1"), "materials", 0, review(claim="护照")), [
            CheckIssue("claim_mismatch", "materials.0.claim")
        ])

    def test_failed_review(self):
        record = ReviewFailure(claim="一寸照片", verdict="review_failed", error="TimeoutError")
        self.assertEqual(check_review(sample("W1"), "materials", 0, record), [
            CheckIssue("review_failed", "materials.0")
        ])

    def test_negation_locatable_without_approval_or_rewrite(self):
        data = sample("W1", evidence={"W1": "不接受一寸照片。"})
        record = review(quote="一寸照片", verdict="supported", supported_text="其他照片")
        before = data.model_dump(), record.model_dump()
        self.assertEqual(check_review(data, "materials", 0, record), [])
        self.assertEqual((data.model_dump(), record.model_dump()), before)
