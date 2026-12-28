"""Bounded multi-task graph shared by visa CLI and Web. No booking or fare search."""
from copy import copy
from dataclasses import asdict, dataclass
from typing import TypedDict
from uuid import uuid4

from langgraph.graph import StateGraph, START, END

from . import dialogue, flight_intake, web_context
from .applicant import QUESTIONS
from .flight_plan import CITY, timeline
from .itinerary import CITIES
from .visa_trace import stage

TITLES = {"visa":"签证咨询","flight":"往返航班","route":"每日行程",
          "budget":"预算试算","hotel":"住宿"}


@dataclass
class Result:
    answer: str
    visa: str | None = None
    lookup: dict | None = None


class Workflow(TypedDict, total=False):
    service: object
    text: str
    decision: dialogue.Decision
    body: dict | None
    blocked: str
    warning: str
    visa: str
    flight: str
    lookup: dict
    route: str
    budget: str
    hotel: str
    result: Result


def prepare(s):
    a,d=s["service"],s["decision"]
    with stage("task_plan"):
        if a.scenario or a.pending_update or a.pending_date or a.intake.pending:
            return {"blocked":"请先处理待确认的修改或备选行程，再生成综合方案。"}
        if d.changes:
            try:
                reason=dialogue.apply(a,d,s["text"])
            except (ValueError,TypeError):
                return {"blocked":"未能核实旅行条件，请核对原文、日期和金额。正式资料未修改。"}
            if reason:
                return {"blocked":reason}
        elif "visa" in d.tasks:
            if d.topics:
                a.intake.profile.topics=tuple(d.topics)
            a.fresh=d.current
        trip=a.trip
        if trip.departure and trip.return_date and trip.stay_days and (
                trip.return_date-trip.departure).days+1!=trip.stay_days:
            return {"warning":"往返日期与天数不一致，请按含往返的自然日核对。"}
        if trip.travelers and trip.travelers>1 and a.intake.profile.alone:
            return {"warning":"人数与独自出行信息不一致，请确认人数。"}
        return {"warning":""}


def visa(s):
    return {"visa":s["service"].intake.answer()}


def flight(s):
    trip=s["service"].trip
    draft,note=flight_intake.draft(s["text"],trip.model_dump())
    if not draft["origin"] and trip.origin in flight_intake.PLACES:
        draft["origin"]=flight_intake.PLACES[trip.origin]
    if not draft["budget"] and trip.flight_budget_cny:
        draft["budget"]=str(trip.flight_budget_cny)
    if not draft["destination"] and len(s["decision"].cities)==1:
        city=s["decision"].cities[0]
        draft["destination"]=flight_intake.PLACES.get(city,[])
    if trip.destinations and draft["destination"]:
        cities={city for country in trip.destinations for city in CITIES.get(country,())}
        if cities and any(CITY.get(code) not in cities for code in draft["destination"]):
            return {"flight":"到达机场与行程目的地不同，请单独核对航线。"}
    if draft["origin"] and set(draft["origin"]) & set(draft["destination"]):
        return {"flight":"出发与到达机场重叠，请核对航线。"}
    for k,v in (("start",trip.departure),("end",trip.return_date),("adults",trip.travelers)):
        if draft[k] and v and draft[k]!=str(v):
            return {"flight":"航班条件与旅行日期或人数不一致，请单独核对。"}
    if s["body"] is None:
        return {"flight":"尚未查询票价。请在 Web 航班页核对往返机场、日期及人数后搜索。"}
    if trip.origin and draft["origin"] and not set(draft["origin"]) <= set(
            flight_intake.PLACES.get(trip.origin,[trip.origin])):
        return {"flight":"出发机场与行程出发地不同，请单独核对。"}
    draft["flow"]=uuid4().hex
    return {"lookup":draft,"flight":"已整理往返查询草稿，请在下方核对机场、日期和人数后搜索。尚未联网查价。"+
            "".join(note.split("\n\n")[2:])}


def route(s):
    a=s["service"]
    cities=s["decision"].cities
    countries=a.trip.destinations
    if cities and (len(countries)!=1 or not set(cities)<=set(CITIES.get(countries[0],()))):
        return {"route":"城市与目的地不匹配或暂不支持，请核对旅行城市。"}
    command="/route 城市="+"、".join(cities) if cities else "/route current"
    routes=copy(a.routes)
    answer=routes.reply(command,a.trip,None)
    if routes.current and routes.current[1]==answer:
        if s["body"] is not None:
            plan=asdict(routes.current[0])
            plan["trip"]=routes.current[0].trip.model_dump(mode="json")
            answer=timeline({**s["body"],"state":{"current":[plan,answer]}})
        a.routes=routes
    return {"route":answer}


def budget(s):
    trip=s["service"].trip
    body={**(s["body"] or {}),"state":{"trip":trip.model_dump(mode="json")}}
    head=f"总预算 ¥{trip.budget_cny}。" if trip.budget_cny else "尚未填写总预算。"
    if trip.flight_budget_cny:
        head+=f"机票上限 ¥{trip.flight_budget_cny}，尚未作为支出扣除。"
        if trip.budget_cny and trip.flight_budget_cny>trip.budget_cny:
            head+="机票上限高于总预算，请核对。"
    return {"budget":head+web_context.budget_answer(web_context.budget_view(body))}


def branch(name,fn):
    def execute(s):
        if name not in s["decision"].tasks:
            return {}
        if s["warning"] and name in ("flight","route","budget"):
            return {name:"等待核对行程条件。"}
        try:
            with stage("task_"+name):
                return fn(s)
        except Exception:
            return {name:"该任务暂时失败，未发布未经核实的结果，请稍后重试。"}
    return execute


def compose(s):
    with stage("task_check"):
        trip=s["service"].trip
        parts=[trip.summary()]
        if s.get("warning"):
            parts.append(s["warning"])
        for name,title in TITLES.items():
            if name in s:
                parts.append(f"### {title}\n{s[name]}")
        answer=s.get("blocked") or "\n\n".join(parts)
        return {"result":Result(answer,s.get("visa"),s.get("lookup"))}


def build():
    graph=StateGraph(Workflow)
    graph.add_node("prepare",prepare)
    graph.add_node("compose",compose)
    graph.add_edge(START,"prepare")
    tasks=dict(visa=visa,flight=flight,route=route,budget=budget,
               hotel=lambda _:{"hotel":"暂未接入酒店搜索，未生成报价或预订。"})
    for key,fn in tasks.items():
        graph.add_node("run_"+key,branch(key,fn))
    names=["run_"+key for key in tasks]
    graph.add_conditional_edges("prepare",lambda s:"compose" if s.get("blocked") else names)
    graph.add_edge(names,"compose")
    graph.add_edge("compose",END)
    return graph.compile()


GRAPH=build()


def run(service,text,decision,body=None):
    trial=copy(service)
    trial.report=None
    trial.intake=copy(service.intake)
    trial.intake.profile=service.intake.profile.model_copy(deep=True)
    trial.intake.graph=trial
    state=GRAPH.invoke(dict(service=trial,text=text,decision=decision,body=body))
    result=state["result"]
    if state.get("blocked") and (not trial.pending_update or service.pending_update):
        return result
    service._remember(trial)
    service.trip,service.fresh=trial.trip,trial.fresh
    service.routes=trial.routes
    service.report=trial.report if result.visa else None
    service.intake.profile=trial.intake.profile
    service.pending_update=trial.pending_update
    if result.visa:
        service.asked=[k for k,q in QUESTIONS.items() if q in result.visa.splitlines()]
    return result
