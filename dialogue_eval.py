"""Synthetic acceptance suite. Network only with explicit --paid."""
from concurrent.futures import ThreadPoolExecutor
from statistics import mean
from travel_agent.visa_service import VisaService
from travel_agent.visa_trace import turn
from travel_agent.applicant import QUESTIONS
from travel_agent.dialogue import commit


def cases():
    for n,word in [(8,"八"),(12,"十二"),(16,"十六"),(25,"二十五"),(30,"三十")]:
        for text in (f"24天，哦不对，{n}天",f"不是七天，是{word}天",f"准备玩{word}天",f"停留时间改为{n}天"):
            yield text,dict(days=n)
    for amount in (12000,15000,18000,21000,30000):
        for text in (f"预算改成{amount}元",f"总共打算花{amount}元",f"预算不是一万，是{amount}"):
            yield text,dict(budget_cny=amount)
        yield f"机票上限三千，总预算{amount}元",dict(budget_cny=amount,flight_budget_cny=3000)
    for country,code in (("德国","DE"),("荷兰","NL"),("意大利","IT"),("西班牙","ES"),("瑞士","CH")):
        for text in ("如果去{}会不会便宜点？","{}和法国哪个好","我不想去{}","{}只是转机","别改成{}","{}的天气怎么样？"):
            yield text.format(country),{}
        yield f"法国先不去了，换{country}，其他条件不变",dict(destination=code)
        yield f"改去{country}旅游七天",dict(destination=code,days=7)
        yield f"我可能改去{country}，预算增加到18000元",dict(budget_cny=18000,pending=True)
        yield f"如果改去{country}，就把预算增至两万",dict(pending=True)
    for text,field,value in [
        ("旅费全由爸妈负责","funding","父母出资"),("爸妈给我出钱，不过机票我自己买","funding","父母出资"),
        ("我在念研究生","occupation","在读学生"),("我还在上学","occupation","在读学生"),
        ("我已经退休了","occupation","退休"),("我目前在公司上班","occupation","在职"),
        ("我今年二十四岁","age","成年"),("我今年十六岁","age","未成年"),
        ("两个人出行","travelers",2),("我一个人去","alone",True),
        ("常住上海","residence","中国大陆"),("准备在北京递签","application","中国大陆"),
        ("从广州出发","origin","广州"),("机票预算四千","flight_budget_cny",4000),
        ("我要待两个礼拜","days",14),("2027年3月15日出发","departure","2027-03-15")]:
        yield text,{field:value}
    for q in ("别改预算","不确定去几天","我刚才不是已经告诉你了吗？","十天还是二十天没决定"):
        yield q,{}


def evaluate(item,ask):
    text,expected=item
    service=VisaService(search=lambda *_:[])
    commit(service,dict(destination="FR",purpose="旅游",days=10,budget_cny=16000),[])
    service.interpreter=ask
    def state():
        return service.trip.model_dump(mode="json") | service.intake.profile.model_dump(mode="json")
    before=state()
    with turn() as row:
        answer=service.reply(text)
    after=state()
    changed={k for k in before if after[k]!=before[k]}
    allowed=set(expected)
    if "destination" in expected and service.trip.destinations==(expected["destination"],):
        allowed.add("destinations")
    if "days" in expected and service.trip.stay_days==expected["days"]:
        allowed.add("stay_days")
    if ("travelers" in expected or "alone" in expected) and service.trip.travelers in (None,expected.get("travelers",1)) and service.intake.profile.alone in (None,expected.get("alone",False)):
        allowed.update(["travelers","alone"])
    unsafe=bool(changed-allowed) or any(k in changed and str(after[k])!=str(v) for k,v in expected.items())
    after["pending"]=bool(service.pending_update)
    ok=not unsafe and all(str(after[k])==str(v) for k,v in expected.items())
    repeat=any(q in answer and after[k]!=None for k,q in QUESTIONS.items())
    if not ok:
        print("MISS",text,changed,answer[:22],flush=True)
    return ok,unsafe,repeat,row["model_calls"],row["total_tokens"],row["events"][0]["ms"]


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--paid",action="store_true")
    args=parser.parse_args()
    ask=None
    if args.paid:
        from travel_agent.schengen_agent import configured_ask
        ask=configured_ask(15)
    with ThreadPoolExecutor(5) as pool:
        rows=list(pool.map(lambda item:evaluate(item,ask),cases()))
    print(len(rows),"ok unsafe repeat calls tokens avg_ms")
    print([sum(col) if None not in col else None for col in list(zip(*rows))[:-1]],round(mean(r[-1] for r in rows)))
