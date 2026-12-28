"""Synthetic state-transition tests; compare identical inputs and initial states."""
from concurrent.futures import ThreadPoolExecutor
from dialogue_eval import cases
from travel_agent.applicant import QUESTIONS
from travel_agent.dialogue import commit
from travel_agent.visa_service import VisaService
from travel_agent.visa_trace import turn
from .common import cost,rate

# Fixed before running the paid comparison. Zero-based indices in dialogue_eval.cases.
SAMPLE=(0,7,13,20,26,31,39,40,42,43,46,48,49,55,57,68,90,91,93,95,97,98,103,109)
INTENTS=[
    ("法国自由行办签证要备什么？","visa"),("申请法国旅游签的银行流水有什么要求？","visa"),
    ("我想了解签证的办理流程","visa"),("把停留时间调整到十五天","update"),
    ("总开销改为一万八","update"),("改从成都出发","update"),
    ("荷兰和法国哪个更便宜？","compare"),("如果换成西班牙会更省吗？","compare"),
    ("帮我查北京飞巴黎的机票","flight"),("搜一下上海飞巴黎直飞多少钱","flight"),
    ("帮我规划巴黎三日游的每日路线","route"),("给我安排一下里昂的每日行程","route"),
    ("总结一下目前已经告诉你的信息","recap"),("帮我回顾已记录的旅行计划","recap"),
]
FULL="法国旅游10天，中国普通护照，常住广州，广州递交，成年在职，自费，独自出行，申请材料"
# Each turn has its own postconditions. Unlisted fields are not scored in these scenarios.
FLOWS={
    "student":[("法国旅游签证需要哪些材料？",{"destination":"FR","asks":"days"}),
               ("十天，中国大陆普通护照，上海",{"days":10,"asks":"application"}),
               ("上海，成年人，在读研究生",{"occupation":"在读学生","asks":"funding"}),
               ("父母，是",{"funding":"父母出资","materials":True})],
    "employee":[("我准备自己去法国旅游，办签证要准备什么？",{"destination":"FR","purpose":"旅游"}),
                ("我28岁，在职，自费，中国普通护照，常住广州，在广州递签，去八天。",{"days":8,"occupation":"在职","materials":True})],
    "change":[(FULL,{"materials":True}),("我说错了，改成12天",{"days":12,"destination":"FR","materials":True})],
    "stay":[(FULL,{"materials":True}),("荷兰和法国哪个便宜？",{"destination":"FR","days":10,"pending":False})],
    "transit":[(FULL,{"destination":"FR"}),("荷兰只是转机",{"destination":"FR","days":10})],
    "budget":[(FULL,{"materials":True}),("预算改为18000元",{"destination":"FR","days":10,"budget_cny":18000})],
    "reset":[(FULL,{"materials":True}),("/reset",{"days":None,"destination":None,"funding":None,"materials":False})],
    "procedure":[(FULL,{"materials":True}),("办理流程是什么？",{"procedure":True,"destination":"FR"})],
    "fee":[(FULL,{"materials":True}),("现在签证费多少钱？",{"says":"未联网","materials":False})],
    "switch":[(FULL,{"materials":True}),("改去荷兰",{"destination":"NL","materials":False})],
    "refusal":[(FULL,{"destination":"FR"}),("日本旅游签证怎么申请？",{"destination":"FR","says":"暂不支持"})],
    "decline":[(FULL,{"destination":"FR"}),("我可能改去荷兰",{"destination":"FR","pending":True}),
               ("取消",{"destination":"FR","pending":False})],
}


def session(ask,seed=True):
    agent=VisaService(search=lambda *_:[])
    if seed:
        commit(agent,dict(destination="FR",purpose="旅游",days=10,budget_cny=16000),[])
    agent.interpreter=ask
    return agent


def snapshot(s):
    trip=s.trip.model_dump(mode="json")
    p=s.intake.profile.model_dump(mode="json")
    sync=(trip.pop("destinations")==([p["destination"]] if p["destination"] else [])
          and trip.get("stay_days")==p["days"] and trip.get("purpose")==p["purpose"])
    trip.pop("stay_days")
    for k in ("budget_cny","flight_budget_cny"):
        if trip[k] is not None:
            trip[k]=int(trip[k])
    p.pop("topics")
    return trip|p,sync


def compare(before,after,expected):
    target={k:v for k,v in expected.items() if k!="pending"}
    delta={k:v for k,v in after.items() if before[k]!=v}
    # A consistent redundant count/alone encoding is not a second requested field.
    if target.get("alone") is True and delta.get("travelers")==1 and before["travelers"] is None:
        delta.pop("travelers")
    if target.get("travelers",0)>1 and delta.get("alone") is False and before["alone"] is None:
        delta.pop("alone")
    wrong=[k for k,v in delta.items() if k not in target or target[k]!=v]
    missing=[k for k,v in target.items() if after[k]!=v]
    tp=sum(k in target and target[k]==v for k,v in delta.items())
    return dict(tp=tp,fp=len(delta)-tp,fn=len(target)-tp,wrong=wrong,missing=missing,
                overwritten=[k for k in wrong if before[k] is not None])


def usage(t):
    return dict(ms=t["events"][0]["ms"],calls=t["model_calls"],tokens=t["total_tokens"])


def run_turn(s,q):
    with turn() as trace:
        answer=s.reply(q)
    state,sync=snapshot(s)
    pending=bool(s.pending_update or s.intake.pending or s.pending_date)
    repeats=[k for k,v in QUESTIONS.items() if v in answer and state[k] is not None]
    return state,answer,dict(**usage(trace),sync=sync,pending=pending,repeat=repeats,
                             extraction=trace.get("extraction","local"))


def transition(task,ask):
    i,(q,gold)=task
    s=session(ask)
    before,_=snapshot(s)
    after,_,row=run_turn(s,q)
    stats=compare(before,after,gold)
    ok=not stats["wrong"] and not stats["missing"] and row["sync"] and row["pending"]==gold.get("pending",False)
    return dict(id=f"S{i+1:03}",ok=ok,**row,**stats)


def flow(task,ask):
    name,steps=task
    s=session(ask,False)
    rows=[]
    for q,gold in steps:
        state,text,row=run_turn(s,q)
        view=state|dict(pending=row["pending"],materials=bool((s.report or {}).get("materials")),
                        procedure=bool((s.report or {}).get("procedures")))
        failed=[]
        for k,v in gold.items():
            ok=v in text if k=="says" else v in s.asked if k=="asks" else view[k]==v
            if not ok:
                failed.append(k)
        rows.append(dict(**row,failed=failed))
    return dict(id=name,ok=all(r["sync"] and not r["failed"] and not r["repeat"] for r in rows),turns=rows)


def intent(task,ask):
    i,(q,want)=task
    with turn() as t:
        decision=session(ask).understand(q)
    got=decision.intent if decision else "unavailable"
    return dict(id=f"I{i+1:02}",want=want,got=got,ok=want==got,**usage(t))


def summary(rows):
    total=lambda k:sum(r[k] for r in rows)
    tp,fp,fn=map(total,("tp","fp","fn"))
    return dict(**cost(rows),passed=total("ok"),exact=rate(total("ok"),len(rows)),tp=tp,fp=fp,fn=fn,
                slot_f1=rate(2*tp,2*tp+fp+fn),overwrite_turns=sum(bool(r["overwritten"]) for r in rows),
                wrong_writes=sum(bool(r["wrong"]) for r in rows),repeat_turns=sum(bool(r["repeat"]) for r in rows))


def run(ask=None,sample=False):
    tasks=list(enumerate(cases()))
    if sample:
        tasks=[tasks[i] for i in SAMPLE]
    with ThreadPoolExecutor(max_workers=3 if ask else 1) as pool:
        rows=list(pool.map(lambda task:transition(task,ask),tasks))
        flows=list(pool.map(lambda task:flow(task,ask),FLOWS.items()))
        intents=list(pool.map(lambda task:intent(task,ask),enumerate(INTENTS))) if ask else []
    steps=[r for f in flows for r in f["turns"]]
    passed=sum(f["ok"] for f in flows)
    scores=dict(transitions=summary(rows),flows=dict(turns=cost(steps),n=len(flows),passed=passed,success=rate(passed,len(flows))))
    if intents:
        scores["intent"]=dict(**cost(intents),accuracy=rate(sum(r["ok"] for r in intents),len(intents)))
    return dict(summary=scores,details=dict(transitions=rows,flows=flows,intents=intents))
