from ..visa_trace import measured
from pydantic import ValidationError
from .schemas import ValidationInput
from .batch_review import batch_review
from .repair import BASIC, category, repair
from .renderer import render
from .risk_router import route_claims

def validate(raw,ask,*,critical=(),size=4,budget=None,context_ask=None,question="",profile=None,renderer=render,applicability_size=1,context_size=1):
    try:
        data=measured("schema", ValidationInput.model_validate, raw)
    except ValidationError:
        return dict(public='输入格式错误，未发布草稿。',internal=None)
    # 只有确实可以安全展示类别的简单材料才免审，流程和其他细节补审。
    critical = set(critical)
    for d in measured("routing", route_claims, data):
        if d.route != "no_trigger":
            continue
        claim = getattr(data.draft, d.section)[d.index]
        if d.section != "materials" or claim.name not in BASIC or not category(data, claim):
            critical.add(f"{d.section}.{d.index}")
    batch = measured("review", batch_review, data, ask, critical=critical, size=size, budget=budget, thorough=True)
    result = measured("repair", repair, data, batch["rows"], ask=context_ask if context_ask is not None else ask, calls=batch["calls"], budget=budget,context_size=context_size)
    if profile is not None:
        from ..profile_review import check_applicability
        measured("applicability", check_applicability, profile, data, result, context_ask or ask, batch["calls"], budget, applicability_size)
    rows = list(batch["rows"].values())
    metrics = {
        "draft_count": len(rows),
        "review_requested_count": len({key for call in batch["calls"]
                                       if call["phase"] in ("first","retry") for key in call["ids"]}),
        "review_received_count": sum(row["status"] == "received" for row in rows),
        "review_pending_count": sum(row["status"] == "pending" for row in rows),
        "validation_call_count": len(batch["calls"]),
        "applicability_call_count": sum(c["phase"]=="applicability" for c in batch["calls"]),
        "context_call_count": sum(c["phase"] == "context" for c in batch["calls"]),
        **{key + "_count": len(items) for key, items in result.items() if isinstance(items, list)},
    }
    return dict(public=measured("render", renderer, data, result, question=question), internal=dict(batch=batch, result=result, metrics=metrics))
