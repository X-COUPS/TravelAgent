from travel_agent.validation.schemas import ValidationInput
from travel_agent.validation.risk_router import route_claims

if __name__ == "__main__":
    print("虚构案例 | 不调用 API | no_trigger 只表示规则未命中")
    items = [("一寸照片","W1"),("红底照片","W1"),("护照","W2"),
             ("必须提供银行流水","W8"),("指纹采集","W1"),("护照","W1")]
    data = ValidationInput(
        draft=dict(materials=[dict(name=n,source_ids=[s]) for n,s in items],
                   procedures=[],unverified_items=[]),
        evidence={"W1":"请提供近期照片。","W2":"请提供护照。"})
    for d in route_claims(data):
        name,ref = items[d.index]
        print(f"{d.section}.{d.index} {name} [{ref}] -> {d.route} | {', '.join(d.reasons) or '未复核'}")
    print("最后一条是已知漏检：W1 只谈照片，无法支持护照。")
