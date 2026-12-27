"""只检查引用关系和逐字摘录。调用方须先隔离本轮证据，编号本身无法识别轮次。"""
from dataclasses import dataclass
import re

from .schemas import ReviewFailure, ReviewRecord, ValidationInput


@dataclass(frozen=True)
class CheckIssue:
    """只记录问题位置和编号，不复制正文。"""

    code: str
    path: str
    source_id: str | None = None


def check_draft(data: ValidationInput) -> list[CheckIssue]:
    """收集所有缺失引用，路径下标从 0 开始。"""
    issues = []
    for section in ("materials", "procedures"):
        for index, claim in enumerate(getattr(data.draft, section)):
            for offset, source_id in enumerate(claim.source_ids):
                if source_id not in data.evidence:
                    path = f"{section}.{index}.source_ids.{offset}"
                    issues.append(CheckIssue("unknown_source", path, source_id))
    return issues


def locate_quote(text: str, quote: str) -> tuple[int, int] | None:
    """仅允许已有的空白段互换，返回原文位置，不删除标点或拼接片段。"""
    parts = quote.split()
    if not parts:
        return None
    start = text.find(quote)
    if start >= 0:
        return start, start + len(quote)
    match = re.search(r"\s+".join(map(re.escape, parts)), text)
    return match.span() if match else None


def check_review(
    data: ValidationInput, section: str, index: int, record: ReviewRecord
) -> list[CheckIssue]:
    """按原始位置核对复核记录。空列表仅表示本层未发现问题。"""
    # bool 是 int 的子类，不能把 True 当作下标 1。
    if section not in ("materials", "procedures") or type(index) is not int:
        return [CheckIssue("invalid_target", "target")]
    claims = getattr(data.draft, section)
    path = f"{section}.{index}"
    if not 0 <= index < len(claims):
        return [CheckIssue("invalid_target", path)]
    if isinstance(record, ReviewFailure):
        return [CheckIssue("review_failed", path)]

    claim = claims[index]
    issues = []
    if record.claim != claim.name:
        issues.append(CheckIssue("claim_mismatch", f"{path}.claim"))

    source_id = record.source_id
    if source_id not in data.evidence:
        issues.append(CheckIssue("unknown_source", f"{path}.source_id", source_id))
    elif source_id not in claim.source_ids:
        issues.append(CheckIssue("source_not_cited", f"{path}.source_id", source_id))
    elif locate_quote(data.evidence[source_id], record.quote) is None:
        issues.append(CheckIssue("quote_not_found", f"{path}.quote", source_id))
    return issues
