"""Day 2 航班模块接口练习：未接入真实航班服务。"""
from datetime import date


def search_flights(request, provider):
    """检查出发日期区间，再委托 provider 查询。"""
    required = ("departure_start", "departure_end")
    missing = [key for key in required if not request.get(key)]
    if missing:
        return {"status": "needs_information", "data": None,
                "missing_fields": missing, "sources": [], "warnings": []}
    try:
        start = date.fromisoformat(request["departure_start"])
        end = date.fromisoformat(request["departure_end"])
        if start > end:
            raise ValueError("日期区间顺序错误")
    except (ValueError, TypeError):
        return {"status": "invalid_input", "data": None, "missing_fields": [],
                "sources": [], "warnings": ["请提供有效且顺序正确的 ISO 日期区间"]}
    try:
        provider(request)
    except Exception:
        return {"status": "unavailable", "data": None, "missing_fields": [],
                "sources": [], "warnings": ["航班数据源不可用，请稍后再试"]}
    # 本练习没有定义报价校验和成功返回协议，不能将任意数据当作真实航班。
    return {"status": "not_implemented", "data": None, "missing_fields": [],
            "sources": [], "warnings": ["航班报价处理尚未实现"]}
