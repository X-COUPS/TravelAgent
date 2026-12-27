"""A common response contract for tools that are not implemented yet."""

def unavailable(capability: str) -> dict:
    return {
        "capability": capability,
        "status": "not_implemented",
        "verified": False,
        "data": None,
        "sources": [],
        "message": "当前版本仅提供接口，尚未接入真实数据源。",
    }
