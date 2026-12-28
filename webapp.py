"""Loopback web adapter for the existing TravelAgent service."""
import asyncio, json, mimetypes, os, re, secrets, sqlite3, time
from contextlib import closing
from typing import Literal
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, StrictInt
from travel_agent.visa_service import VisaService
from travel_agent.visa_report import remember as remember_visa, scope as visa_scope, checked_keys, carry_progress
from travel_agent.travel_context import TravelContext
from travel_agent.applicant import ApplicantProfile, QUESTIONS
from travel_agent.schengen_rag import COUNTRIES, catalog_countries
from travel_agent.profile_review import Suggestions
from travel_agent.flights import load_quotes
from travel_agent import web_context as wc, visa_refresh
from travel_agent.flight_plan import route_request
from travel_agent import flight_search as fs, serp_flights, flight_intake
from travel_agent.fare_market import MarketQuery, market
import httpx
from travel_agent.itinerary import Plan
from travel_agent.visa_trace import turn, stage, observer

ROOT=Path(__file__).resolve().parent
from dotenv import load_dotenv
load_dotenv(ROOT/"webui/.env",interpolate=False)
DB=os.getenv("TRAVEL_WEB_DB",str(ROOT/"travel_web.sqlite3"))
TIMEOUT=int(os.getenv("TRAVEL_WEB_TIMEOUT","90"))
quotes=load_quotes(ROOT/"flight_sample.json")
calendar_quotes=load_quotes(Path(os.environ["TRAVEL_QUOTE_FILE"])) if os.getenv("TRAVEL_QUOTE_FILE") else quotes
active={}
os.environ["HF_HUB_OFFLINE"]="1"
# Windows may register PDF.js module workers as text/plain.
mimetypes.add_type('text/javascript','.mjs')
app=FastAPI(title="TravelAgent Web",version="1.0",docs_url=None,redoc_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1","testserver"])

def sql(query,args=(),write=False):
    with closing(sqlite3.connect(DB,timeout=5)) as db, db:
        cur=db.execute(query,args)
        return cur.rowcount if write else cur.fetchall()

sql("CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY,owner TEXT,title TEXT,stamp REAL,version INTEGER,body TEXT)",write=True)

@app.middleware("http")
async def local(req:Request,call_next):
    origin=req.headers.get("origin")
    if origin and origin!=str(req.base_url).rstrip("/"):
        return JSONResponse({"error":"禁止跨站访问"},403)
    if req.method not in ("GET","HEAD") and req.headers.get("x-travel")!="1":
        return JSONResponse({"error":"无效请求"},403)
    sid=req.cookies.get("ta","")
    fresh=not re.fullmatch("[a-f0-9]{64}",sid)
    req.state.owner=secrets.token_hex(32) if fresh else sid
    res=await call_next(req)
    if fresh:
        res.set_cookie("ta",req.state.owner,httponly=True,samesite="strict",max_age=2592000)
    res.headers["Cache-Control"]="no-store"
    res.headers["X-Content-Type-Options"]="nosniff"
    res.headers["Content-Security-Policy"]="default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"
    if req.url.path=="/ocr/worker.min.js":
        res.headers["Content-Security-Policy"]="default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'"
    return res

@app.exception_handler(RequestValidationError)
async def invalid(req,exc):
    return JSONResponse({"error":"请检查输入格式"},422)

@app.exception_handler(HTTPException)
async def error(req,exc):
    return JSONResponse({"error":exc.detail},exc.status_code)

@app.exception_handler(sqlite3.Error)
async def storage_error(req,exc):
    return JSONResponse({"error":"存储服务暂不可用"},503)

def owner(req:Request):
    return req.state.owner

def read(uid,cid):
    rows=sql("SELECT version,body FROM chats WHERE id=? AND owner=?",(cid,uid))
    if not rows:
        raise HTTPException(404,"会话不存在")
    v,b=rows[0]
    return v,json.loads(b)

def save(uid,cid,v,b):
    title=b["messages"][0]["q"][:30] if b["messages"] else "新旅行"
    if not sql("UPDATE chats SET body=?,version=version+1,title=?,stamp=? WHERE owner=? AND id=? AND version=?",
               (json.dumps(b,ensure_ascii=False),title,time.time(),uid,cid,v),True):
        raise HTTPException(409,"会话已变化，请刷新")

def restore(s):
    a=VisaService(quotes=quotes)
    a.trip=TravelContext.model_validate(s.get("trip",{}))
    a.intake.profile=ApplicantProfile.model_validate(s.get("profile",{}))
    if s.get("scenario"):
        from travel_agent.dialogue_state import Scenario
        a.scenario=Scenario.model_validate(s["scenario"])
    if s.get("pending"):
        a.intake.pending=Suggestions.model_validate(s["pending"])
    for k in ("pending_date","pending_update","fresh","asked","recent","rollback"):
        if k in s: setattr(a,k,s[k])
    for k in ("current","previous"):
        if s.get(k):
            p,answer,(choices,mode)=s[k]
            setattr(a.routes,k,(TypeAdapter(Plan).validate_python(p),answer,({int(i):j for i,j in choices.items()},mode)))
    return a

def snapshot(a,nationality):
    s=dict(asked=a.asked,scenario=a.scenario,recent=a.recent,rollback=a.rollback,trip=a.trip,profile=a.intake.profile,nationality=nationality,pending=a.intake.pending,
           pending_date=a.pending_date,pending_update=a.pending_update,fresh=a.fresh,
           current=a.routes.current,previous=a.routes.previous)
    from fastapi.encoders import jsonable_encoder
    return jsonable_encoder(s)

def public(cid,v,b):
    s=b["state"]
    p=ApplicantProfile.model_validate(s["profile"])
    route_args=None
    if s.get("current"):
        from datetime import date,timedelta
        plan=s["current"][0]
        trip=plan["trip"]
        end=trip.get("return_date")
        if trip.get("departure") and not end:
            end=(date.fromisoformat(trip["departure"])+timedelta(days=plan["days"]-1)).isoformat()
        route_args=[trip.get("origin"),plan["stops"][0][0],plan["stops"][-1][0],trip.get("departure"),end,
                    trip.get("travelers"),trip.get("flight_budget_cny")]
    return dict(visaCatalogued=not p.destination or p.destination in catalog_countries(),personal=b.get("personal"),visaOnline=os.getenv("TRAVEL_WEB_VISA_ONLINE")=="1",flightRoute=route_request(b),budget=wc.budget_view(b),weights=b.get("weights",[45,25,15,15]),
                canResume=bool(wc.prior_flight(b["messages"])),assist=os.getenv("TRAVEL_WEB_EXTRACT")=="1",
                savedFlights=b.get("savedFlights",[]),routeArgs=route_args,id=cid,version=v,trip=s["trip"],profile=s["profile"],nationality=s["nationality"],
                missing=[QUESTIONS[k] for k in p.missing()],clarify=p.clarify(),messages=b["messages"],
                visaPage=b.get("visaPage",{}),invalidated=b.get("invalidated",0),retry=bool(b.get("before")) and not b["messages"][-1].get("officialCheck"),route=wc.timeline(b),checks=b["checks"])

@app.get("/api/chats")
def chats(uid=Depends(owner)):
    return dict(countries=COUNTRIES,chats=[dict(id=i,title=t,stamp=d,plan=plan) for i,t,d,plan in
        sql("SELECT id,title,stamp,json_extract(body,'$.state.current[0].stops[0][0]') FROM chats WHERE owner=? ORDER BY stamp DESC",(uid,))])

@app.post("/api/chats")
def create(uid=Depends(owner)):
    cid=uuid4().hex
    b=dict(state=snapshot(VisaService(),""),messages=[],checks=[])
    sql("INSERT INTO chats VALUES(?,?,?,?,?,?)",(cid,uid,"新旅行",time.time(),0,json.dumps(b)),True)
    return public(cid,0,b)

@app.get("/api/chats/{cid}")
def detail(cid:str,uid=Depends(owner)):
    return public(cid,*read(uid,cid))

@app.delete("/api/chats/{cid}")
def delete(cid:str,uid=Depends(owner)):
    read(uid,cid)
    sql("DELETE FROM chats WHERE owner=? AND id=?",(uid,cid),True)
    return {"ok":True}

class FareAction(BaseModel):
    model_config=ConfigDict(extra="forbid")
    action:Literal["save","remove","select","unselect"]
    ref:str=Field(pattern="^[0-9a-f]{32}$")


class PersonalChecklist(BaseModel):
    # Closed vocabulary. No PDF, filename, free text, or model context.
    model_config=ConfigDict(extra="forbid",strict=True)
    country:str=Field(pattern="^[A-Z]{2}$")
    items:dict[Literal["护照","照片","签证申请表","旅行医疗保险","资金证明","住宿安排","往返交通",
                       "行程","在读证明","雇主信","养老金","资助证明","亲属关系","户口簿","营业执照",
                       "监护人同意书","费用收据"],list[StrictInt]]=Field(min_length=1,max_length=17)
    done:list[StrictInt]=Field(default_factory=list,max_length=17)


class Edit(BaseModel):
    model_config=ConfigDict(extra="forbid")
    version:int
    personal:PersonalChecklist|Literal["remove"]|None=None
    fare:FareAction|None=None
    weights:list[StrictInt]|None=Field(None,min_length=4,max_length=4)
    fields:dict[str,str|None]=Field(default_factory=dict,max_length=24)
    checks:list[StrictInt]|None=Field(None,max_length=100)

@app.patch("/api/chats/{cid}")
def patch(cid:str,data:Edit,uid=Depends(owner)):
    v,b=read(uid,cid)
    if v!=data.version: raise HTTPException(409,"会话已变化，请刷新")
    if data.personal is not None:
        if data.model_fields_set-{"personal","version"}:
            raise HTTPException(422,"请单独操作个人清单")
        item=data.personal
        if item=="remove":
            b.pop("personal",None)
        else:
            if item.country!=b["state"]["profile"]["destination"]:
                raise HTTPException(409,"目的地不匹配，请重新核对")
            if (any(not pages or len(pages)>20 or sorted(set(pages))!=pages or pages[0]<1 or pages[-1]>20
                    for pages in item.items.values()) or len(item.done)!=len(set(item.done))
                    or any(i<0 or i>=len(item.items) for i in item.done)):
                raise HTTPException(422,"请检查清单页码和勾选项")
            b["personal"]=item.model_dump()
    if data.weights is not None:
        if sum(data.weights)!=100 or min(data.weights)<0:
            raise HTTPException(422,"四项比例须为非负整数，合计 100%")
        b["weights"]=data.weights
    if data.fare:
        if data.fields or data.checks is not None:
            raise HTTPException(422,"请单独操作航班备选")
        saved=b.setdefault("savedFlights",[])
        ref=data.fare.ref
        if data.fare.action=="select":
            if not any(item["id"]==ref for item in saved):
                raise HTTPException(422,"请从本会话的备选中选择")
            b["selectedFare"]=ref
        elif data.fare.action=="unselect":
            b.pop("selectedFare",None)
        elif data.fare.action=="remove":
            if b.get("selectedFare")==ref:
                b.pop("selectedFare",None)
            b["savedFlights"]=[item for item in saved if item["id"]!=ref]
        elif not any(item["id"]==ref for item in saved):
            if len(saved)>=8:
                raise HTTPException(409,"最多保留 8 条备选，请先移除旧报价")
            try:
                saved.append(serp_flights.snapshot_for(uid,cid,ref))
            except fs.ProviderError as exc:
                raise HTTPException(409,str(exc)) from None
    if data.checks is not None:
        index=b.get("visaPage",{}).get("list")
        items=b["messages"][index]["visaReport"]["materials"] if index is not None else []
        if len(set(data.checks))!=len(data.checks) or any(not 0<=i<len(items) for i in data.checks):
            raise HTTPException(422,"请使用本次申请清单中的材料编号")
        b["checks"]=data.checks
    if data.fields:
        old_state={"profile":dict(b["state"]["profile"])}
        old_nationality=b["state"]["nationality"]
        s=b["state"]
        t,p=s["trip"],s["profile"]
        for k,x in data.fields.items():
            if x and (len(x)>60 or "\n" in x): raise HTTPException(422,"字段过长")
            if k=="nationality": s[k]=x or ""
            elif k=="destination":
                if x and x not in COUNTRIES: raise HTTPException(422,"无效目的地")
                if x!=p[k]: t["visa_status"]=None
                p[k]=x
                t["destinations"]=[x] if x else []
            elif k in ("purpose","stay_days"):
                t[k]=x
                p["days" if k=="stay_days" else k]=x
            elif k in ("origin","departure","return_date","travelers","budget_cny","flight_budget_cny"): t[k]=x
            elif k in ("passport","age","occupation","residence","application","funding","alone"): p[k]=x
            else: raise HTTPException(422,"未知字段")
        try:
            a=VisaService(quotes=quotes)
            a.trip=TravelContext.model_validate(t)
            a.intake.profile=ApplicantProfile.model_validate(p)
            if a.trip.departure and a.trip.return_date and a.trip.departure>a.trip.return_date: raise ValueError
            if any(x is not None and not 0<x<=100000000 for x in (a.trip.budget_cny,a.trip.flight_budget_cny)): raise ValueError
            if a.trip.stay_days is not None and not 1<=a.trip.stay_days<=365: raise ValueError
        except ValueError:
            raise HTTPException(422,"请检查日期、人数、预算及申请条件")
        if a.trip.travelers and a.trip.travelers>999: raise HTTPException(422,"人数超限")
        if not a.intake.profile.needs_marital(): a.intake.profile.marital=None
        # RouteSession is an independent scenario. Editing the consultation must
        # not delete an existing plan or its undo history.
        previous=restore(s)
        a.routes=previous.routes
        if not set(data.fields)-{"budget_cny","flight_budget_cny","origin","travelers","departure","return_date"}:
            a.asked=previous.asked
            a.fresh=previous.fresh
            a.intake.pending=previous.intake.pending
            if not {"departure","return_date"}.intersection(data.fields):
                a.pending_date=previous.pending_date
        b.update(state=snapshot(a,s["nationality"]),before=None)
        if old_nationality!=s["nationality"] or visa_scope(old_state)!=visa_scope(b["state"]):
            b.pop("personal",None)
        if set(data.fields)-{"budget_cny","flight_budget_cny","origin","travelers","departure","return_date"}:
            b["visaPage"]=carry_progress(b,old_state,b["state"]) if "nationality" not in data.fields else {}
            b["checks"]=[]
            b["invalidated"]=len(b["messages"])
    save(uid,cid,v,b)
    return public(cid,v+1,b)

class Message(BaseModel):
    text:str=Field(min_length=1,max_length=1500)
    version:int
    retry:bool=False
    assist:bool=Field(False,strict=True)
    online:bool=Field(False,strict=True)

def extract_only(prompt,payload):
    from travel_agent.schengen_agent import configured_ask
    try:
        return configured_ask(timeout=15)(prompt,payload)
    except (SystemExit,Exception):
        return "{}"


def execute(s,q,emit,saved=(),resumed=None,assist=False,body=None,online=False):
    a=restore(s)
    if assist:
        a.interpreter=extract_only
    token=observer.set(emit)
    try:
        with turn() as row:
            if online:
                answer,report=visa_refresh.check(a.intake.profile)
                return s,dict(q=q,answer=answer,kind="consultation",visaReport=report,
                              officialCheck=True,trace=row)
            command=q
            decision=a.understand(q) if not resumed else False
            if q=="/bundle":
                from travel_agent.dialogue import Decision
                decision=Decision(intent="visa",tasks=["visa","flight","route","budget"])
            if decision and decision.intent=="route":
                command="/route "+q
            elif decision is False and not q.startswith("/") and re.search("规划|安排行程|设计路线",q) and not re.search("签证|材料|护照|递交",q):
                command="/route "+q
            name={"/flights":"flight_compare","/route":"itinerary","/edit":"itinerary","/undo":"undo","/plan":"plan"}.get(command.split()[0],"consultation")
            lookup = None
            if decision and decision.intent=="view" and decision.views and body:
                resumed=wc.render_views(body,decision.views)
            bundle=None
            if decision and decision.tasks:
                from travel_agent.orchestration import run as run_bundle
                name="bundle"
                bundle=run_bundle(a,q,decision,body or {"state":s})
                answer=bundle.answer
            elif resumed:
                name=resumed[0]
                with stage(name):
                    _,answer,lookup=resumed
            elif command == q and decision is False and flight_intake.asks_saved(q):
                name = "flight_saved"
                with stage(name):
                    answer = flight_intake.summarize(saved)
            elif command == q and ((decision and decision.intent=="flight") or (decision is False and flight_intake.wants_search(q))):
                name = "flight_draft"
                with stage(name):
                    lookup, answer = flight_intake.draft(q, s["trip"])
                    lookup["flow"] = uuid4().hex
                    if "只看直飞" in q or "只要直飞" in q:
                        lookup["stops"]=0
            else:
                with stage(name):
                    answer=a.reply(command,decision=decision)
        new=snapshot(a,s["nationality"] if q!="/reset" else "")
        trace={k:row[k] for k in ("events","model_calls","total_tokens","outcome","hits","sources","review_outcomes","metrics","refresh_failures","published_clauses","matched","excluded","planning_mode","visa_route","extraction","worker") if k in row}
        trace["changed"]=[k for k in s if s[k]!=new[k]]
        answer=answer.replace("可用 --online 开启官网查询。","请在签证咨询页查看官方来源。")
        msg = dict(q=q,answer=answer,kind=name,trace=trace)
        if a.report is not None:
            msg["visaReport"]=a.report
        if bundle:
            if bundle.lookup:
                msg["lookup"]=bundle.lookup
            if bundle.visa:
                msg["visaAnswer"]=bundle.visa
                msg["kind"]="consultation"
        if resumed or lookup is not None or name=="flight_saved":
            if lookup is not None:
                msg["lookup"] = lookup
            trace["changed"] = []
            return s,msg
        return new,msg
    finally:
        observer.reset(token)

@app.post("/api/chats/{cid}/turn",response_class=StreamingResponse,responses={200:{"content":{"text/event-stream":{"schema":{"type":"string"}}},"description":"SSE 阶段、结果或错误"}})
async def run(cid:str,data:Message,request:Request,uid=Depends(owner)):
    v,b=read(uid,cid)
    q=data.text.strip()
    if data.assist and os.getenv("TRAVEL_WEB_EXTRACT")!="1":
        raise HTTPException(403,"未启用模型辅助")
    if re.search(r"(?i)(?:sk-[a-z0-9_-]{16,}|(?:api[_-]?key|authorization)\s*[:=])",q):
        raise HTTPException(422,"请勿提交密钥或授权信息")
    if not q or v!=data.version: raise HTTPException(409,"消息为空或会话已更新，请刷新")
    if data.online:
        if os.getenv("TRAVEL_WEB_VISA_ONLINE")!="1":
            raise HTTPException(403,"未启用官网查询")
        p=b["state"]["profile"]
        if (data.assist or data.retry or q!=visa_refresh.QUERY or not p.get("destination")
                or p.get("purpose")!="旅游" or (p.get("days") or 0)>90):
            raise HTTPException(422,"请在短期旅游签证页单独发起官网核对")
    submitted_state=b["state"]
    retry_progress=None
    if data.retry:
        if not b.get("before") or b["messages"][-1].get("officialCheck") or q!=b["messages"][-1]["q"]: raise HTTPException(409,"当前状态不支持重试")
        retry_progress=visa_scope(b["state"]),checked_keys(b)
        b["state"]=b["before"]
        b["messages"].pop()
        b.update(b.get("beforeVisa",dict(checks=[],visaPage={})))
    key=(uid,cid)
    if key in active: raise HTTPException(409,"会话正在运行")
    stop=active[key]=asyncio.Event()
    async def stream():
        queue=asyncio.Queue()
        loop=asyncio.get_running_loop()
        def emit(name): loop.call_soon_threadsafe(queue.put_nowait,name)
        last=b["messages"][-1] if b["messages"] else None
        # Older sessions did not persist the actual clarification fields.
        if last and "asked" not in b["state"]:
            b["state"]["asked"]=[k for k,prompt in QUESTIONS.items() if prompt in last["answer"].splitlines()]
        resumed=wc.resume(q,b["messages"],b)
        task=asyncio.create_task(asyncio.to_thread(execute,b["state"],q,emit,b.get("savedFlights",[]),resumed,data.assist,b,data.online))
        start=loop.time()
        def event(**d): return "data: "+json.dumps(d,ensure_ascii=False)+"\n\n"
        try:
            while not task.done() or not queue.empty():
                if stop.is_set():
                    yield event(error="已停止生成")
                    return
                if await request.is_disconnected() or stop.is_set(): return
                if loop.time()-start>TIMEOUT:
                    yield event(error="执行超时，请重试")
                    return
                try: yield event(stage=await asyncio.wait_for(queue.get(),.1))
                except asyncio.TimeoutError: pass
            if loop.time()-start>TIMEOUT:
                yield event(error="执行超时，请重试")
                return
            state,msg=task.result()
            if await request.is_disconnected() or stop.is_set(): return
            b["before"]=b["state"] if q!="/reset" else None
            if q=="/reset" or visa_scope(state)!=visa_scope(submitted_state) or state["nationality"]!=submitted_state["nationality"]:
                b.pop("personal",None)
            b["state"]=state
            b["beforeVisa"]=dict(checks=b["checks"],visaPage=dict(b.get("visaPage",{})),
                                 invalidated=b.get("invalidated",0)) if q!="/reset" else {}
            remember_visa(b,b["before"],state,msg,retry_progress)
            if q=="/reset":
                b["invalidated"]=len(b["messages"])+1
                b["checks"]=[]
                b["savedFlights"]=[]
                b.pop("selectedFare",None)
                b.pop("weights",None)
            if msg["kind"]=="itinerary" and state.get("current") and msg["answer"]==state["current"][1]:
                msg["answer"]=wc.timeline(b)
                msg["renderedRoute"]=True
            b["messages"].append(msg)
            save(uid,cid,v,b)
            yield event(done=public(cid,v+1,b))
        except HTTPException as e:
            yield event(error=e.detail)
        except Exception:
            yield event(error="本轮执行失败，状态未提交，请重试")
        finally:
            active.pop(key,None)
            task.cancel()
    return StreamingResponse(stream(),media_type="text/event-stream")

@app.post("/api/chats/{cid}/cancel")
async def cancel(cid:str,uid=Depends(owner)):
    event=active.get((uid,cid))
    if event: event.set()
    return {"stopped":bool(event)}

@app.get("/api/flights/config")
def flight_config():
    return dict(mode=fs.mode(),serp=serp_flights.enabled(),cities=fs.CITIES,local=calendar_quotes.kind,market="snapshot" if os.getenv("TRAVEL_MARKET_DIR") else "sample")


@app.post("/api/flights/serp")
def serp_lookup(data:serp_flights.Lookup, req:Request):
    if data.chat_id:
        read(owner(req),data.chat_id)
    try:
        return serp_flights.search(data, owner(req))
    except fs.ProviderError as exc:
        raise HTTPException(503,str(exc)) from None


@app.post("/api/flights/market")
def market_search(data:MarketQuery):
    try:
        return market(data,os.getenv("TRAVEL_MARKET_DIR",""))
    except fs.ProviderError as exc:
        raise HTTPException(503,str(exc)) from None


@app.post("/api/flights/search")
def flight_search(data:fs.Query):
    try:
        if data.source=="local":
            return fs.search(data,calendar_quotes)
        with httpx.Client(timeout=httpx.Timeout(14,connect=4),trust_env=False,follow_redirects=False) as client:
            return fs.search(data,calendar_quotes,client)
    except fs.ProviderError as exc:
        raise HTTPException(503,str(exc)) from None


class Reserved(BaseModel):
    feature:Literal["hotels","map","report","alerts","flight-search","flight-calendar"]
    status:Literal["not_available","available","local_only"]="not_available"
    data:None=None

@app.get("/api/capabilities/{feature}",response_model=Reserved)
def capability(feature:str):
    if feature not in ("hotels","map","report","alerts","flight-search","flight-calendar"):
        raise HTTPException(404,"未知服务")
    if feature in ("flight-search","flight-calendar"):
        return dict(feature=feature,status="available" if fs.mode()!="off" else "local_only",data=None)
    return dict(feature=feature,status="not_available",data=None)

@app.get("/docs",include_in_schema=False)
def docs():
    from fastapi.responses import FileResponse
    return FileResponse(ROOT/"webui/dist/api-docs.html")

app.mount("/",StaticFiles(directory=ROOT/"webui/dist",html=True,check_dir=False),name="ui")
