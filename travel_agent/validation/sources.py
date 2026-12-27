"""Day 4 的资料选择。检索时间只衡量缓存新旧，不证明政策有效。"""
from datetime import datetime, timedelta, timezone
from ..visa_profile import build_profile


def select_sources(docs, profile, *, now=None, max_age_days=30):
    now = now or datetime.now(timezone.utc)
    try:
        parsed, _ = build_profile(**profile)
    except (TypeError, ValueError):
        parsed = None
    accepted, rejected = {}, {}
    for sid, doc in docs.items():
        scope = doc.get("scope")
        if not parsed:
            rejected[sid] = "invalid_profile"
        elif scope not in {"general", "mainland_china", "china_harmonized"}:
            rejected[sid] = "unknown_scope"
        elif scope != "general" and parsed.get("request_type") != "personal":
            rejected[sid] = "scope_mismatch"
        else:
            try:
                retrieved = datetime.fromisoformat(doc["retrieved_at"].replace("Z", "+00:00"))
                age = now - retrieved
            except (KeyError, TypeError, AttributeError, ValueError):
                rejected[sid] = "invalid_timestamp"
                continue
            if not timedelta(0) <= age <= timedelta(days=max_age_days):
                rejected[sid] = "outside_retrieval_window"
            else:
                accepted[sid] = doc
    return accepted, rejected
