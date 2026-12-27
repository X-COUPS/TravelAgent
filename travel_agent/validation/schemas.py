"""签证校验的数据边界。仅检查结构，不判断证据是否支持草稿。"""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class _StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Claim(_StrictModel):
    name: Text
    source_ids: list[Text] = Field(min_length=1)


class VisaDraft(_StrictModel):
    materials: list[Claim]
    procedures: list[Claim]
    unverified_items: list[Text]


class ValidationInput(_StrictModel):
    """调用方只传本轮证据正文，来源、日期和适用范围由上游保留。"""

    draft: VisaDraft
    evidence: dict[Text, Text]


class ReviewResult(_StrictModel):
    verdict: Literal["supported", "contradicted", "insufficient_evidence"]
    source_id: Text
    quote: Text
    reason: Text
    supported_text: Text | None = None


class ReviewedClaim(ReviewResult):
    claim: Text

    def as_repair_payload(self) -> dict[str, str | None]:
        """只传旧 Review 接受的字段。缺少建议时保留显式空值。"""
        return self.model_dump(include={"verdict", "source_id", "quote", "reason", "supported_text"})


class ReviewFailure(_StrictModel):
    claim: Text
    verdict: Literal["review_failed"]
    error: Text


ReviewRecord = Annotated[ReviewedClaim | ReviewFailure, Field(discriminator="verdict")]
