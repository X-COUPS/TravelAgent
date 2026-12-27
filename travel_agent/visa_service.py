"""Single-session visa intake and capability-aware routing."""
import re
from copy import copy
from . import turn_rules as rules
from .schengen_agent import Consultation, build_agent, local, refresh
from .travel_context import TravelContext
from .applicant import MAINLAND, QUESTIONS, bind_place_answers, bind_short_answers
from .schengen_rag import COUNTRIES
from .visa_trace import record, turn

CURRENT = re.compile("最新|现在|当前|目前|实时|今天")
TOPIC = re.compile("材料|清单|流水|财力|资金|保险|住宿|照片|签证费|费用|多少钱|预约|免签|护照有效期|机票|出签|办理时间")


class VisaService:
    def __init__(self, *, search=local, fetch=None, ask=None, quotes=None):
        self.quotes=quotes
        self.search,self.fetch,self.ask=search,fetch,ask
        from .itinerary import RouteSession
        self.routes=RouteSession()
        self.graphs={}
        self.intake=Consultation(self,extractor=ask)
        self.trip=TravelContext()
        self.fresh=False

        self.asked=[]
        self.pending_update=None
        self.pending_date=None

    def reply(self,text):
        if text.strip().partition(" ")[0]=="/flights":
            from .flights import compare
            plan=self.routes.current[0] if self.routes.current else None
            return compare(self.quotes,plan,text.strip().partition(" ")[2].strip())
        if text.strip().partition(" ")[0] in ("/route","/edit","/undo"):
            return self.routes.reply(text.strip(),self.trip,self.ask)
        if text.strip().startswith("/plan "):
            from .trip_plan import preview
            return preview(text.strip()[6:].strip())
        if text.strip()=="/plan":
            from .trip_plan import draft
            return draft(self.trip,pending=bool(self.pending_date or self.pending_update or self.intake.pending))
        # Stage both models; never publish only half of a turn.
        trial=copy(self)
        trial.intake=copy(self.intake)
        trial.intake.graph=trial
        trial.intake.original_turn=text.strip()
        trial.intake.profile=self.intake.profile.model_copy(deep=True)
        try:
            reply_text = text.strip()
            if not (trial.pending_date or trial.pending_update or trial.intake.pending or reply_text.startswith("/")):
                reply_text = bind_place_answers(trial.intake.profile, trial.asked, reply_text)
                reply_text = bind_short_answers(trial.intake.profile, trial.asked, reply_text)
            response=trial._plan(reply_text)
        except ValueError:
            self.intake.pending=None
            return "行程未更新。请核对日期先后、年龄、天数、人数和预算。"
        if text.strip()=="/reset":
            from .itinerary import RouteSession
            self.routes=RouteSession()
        self.asked=[key for key,question in QUESTIONS.items() if question in response.splitlines()]
        self.trip,self.fresh=trial.trip,trial.fresh
        self.intake.profile=trial.intake.profile
        self.intake.pending=trial.intake.pending
        self.pending_update=trial.pending_update
        self.pending_date=trial.pending_date
        return response

    def _plan(self,text):
        if text in ("/trip","/profile"):
            return self._apply(text)
        if text=="/reset":
            self.pending_update=self.pending_date=None
            return self._apply(text)
        if self.intake.pending:
            if text in ("确认","是","对"):
                return self._apply(text)
            self.intake.pending=None
            if text in ("否","拒绝","取消","不改了","不确认","不是"):
                return "已取消候选修改，原信息不变。"
        if text in ("不改了","取消","取消修改","否","拒绝","不确认"):
            if self.pending_update or text not in ("否",):
                self.pending_update=self.pending_date=None
                return "已取消候选修改，保留原行程。"
        if text in ("确认","是","对"):
            if self.pending_update:
                text=self.pending_update
                self.intake.original_turn=text
            else:
                return "暂无待确认的行程修改。"
        if self.pending_date:
            month,day,tag=self.pending_date
            year=re.fullmatch(r"(\d{4})年?",text)
            if year:
                text=f"{year[1]}-{month:02}-{day:02}{tag}"
            elif not re.search(r"\d{4}[-年/]\d{1,2}[-月/]\d{1,2}",text) and not re.search(rules.CHANGE,text):
                return "日期尚待确认，请回复四位年份，或输入取消。"
            self.pending_date=None
        if self.trip.destinations and not re.search(rules.CHANGE+"|"+rules.ADD,text) and re.search(r"吗|呢|如何|怎样|怎么样|[?？]",text) and any(
                n in rules.clean(text) and c not in self.trip.destinations for c,n in COUNTRIES.items()):
            return "本轮仅作询问，原行程不变。"
        if rules.comparison(text) and (re.search("比较|对比|便宜|更贵|天气|哪个",text) or
                any(n in text and c not in self.trip.destinations for c,n in COUNTRIES.items()) and self.trip.destinations):
            return "本轮仅作询问，未修改行程。签证入口暂不能比较旅行价格或查询天气。"
        if re.search(rules.APPROX,text):
            self.pending_update=None
            return "已保留原行程，请提供准确停留天数，近似时长尚未写入。"
        cleaned=rules.clean(text)
        if len(set(re.findall(r"(\d+)天",cleaned)))>1 or any(not 1<=int(n)<=90 for n in re.findall(r"(\d+)(?:天|日游)",cleaned)):
            raise ValueError
        if any(not 1<=int(n)<=99 for n in re.findall(r"(\d+)岁",cleaned)):
            raise ValueError
        rules.budgets(cleaned)
        proposed=rules.destinations(cleaned,self.trip.destinations)
        uncertain=re.search(rules.MAYBE,cleaned)
        if uncertain and self.ask and not re.search(rules.COUNTRY,cleaned) and not rules.budgets(cleaned) and not re.search(r"出发|返程|日期|\d+人",cleaned):
            return self._apply(cleaned)
        if uncertain or (self.trip.destinations and proposed!=self.trip.destinations
                and not re.search(rules.CHANGE+"|"+rules.ADD,cleaned)):
            action=re.sub(rules.MAYBE,"",cleaned)
            if uncertain and not re.search(rules.CONDITION,cleaned):
                parts=re.split("[，,；;。]",cleaned)
                independent=[v for v in parts if not re.search(rules.MAYBE,v) and rules.budgets(v)]
                for v in independent:
                    self.trip=self.trip.model_copy(update=rules.budgets(v))
                    action=action.replace(v,"")
            candidate=self.trip.update(action)
            if candidate.destinations!=self.trip.destinations:
                action="改去"+action if not re.search(rules.CHANGE+"|"+rules.ADD,action) else action
            durations=re.findall(r"(\d+)(?:天|日游)",action)
            if durations:
                candidate=candidate.model_copy(update={"stay_days":int(durations[-1])})
            self.pending_update=action
            return f"当前：{self.trip.summary()}。候选：{candidate.summary()}。请回复确认或不改了。"
        self.pending_update=None
        partial=re.search(rules.PARTIAL,text)
        if partial:
            from datetime import date
            month,day=map(int,partial.groups())
            date(2000,month,day)
            tag="返程" if re.match(r"\s*(返程|回国|返回)",text[partial.end():]) else "出发"
            self.pending_date=(month,day,tag)
            cleaned=cleaned.replace(partial[0],"")
        if not (partial or len(proposed)>1):
            return self._apply(cleaned)
        updated=self.trip.update(cleaned)
        if len(updated.destinations)>1:
            self.trip=updated
            p=self.intake.profile
            p.destination,p.days,p.topics=None,None,()
            return "已记录多国行程，请明确主要目的地，暂不检索。"
        if partial:
            self.trip=updated
            self.intake.profile.update_turn(cleaned)
            self.trip=self.trip.model_copy(update=dict(stay_days=self.intake.profile.days,purpose=self.intake.profile.purpose))
            return f"请确认 {partial[1]}月{partial[2]}日的年份，提供完整{tag}日期。"

    def _apply(self,text):
        text=text.strip()
        if text=="/trip":
            return self.trip.summary()
        if text=="/profile":
            return self.intake.reply(text)
        if text=="/reset":
            self.trip=TravelContext()
            self.fresh=False
            return self.intake.reply(text)+"行程也已清空。"
        updated=self.trip.update(text)
        before=self.trip
        previous=self.intake.profile.destination
        if TOPIC.search(text) and not re.fullmatch("费用由.*承担",text):
            self.fresh=bool(CURRENT.search(text))
        elif CURRENT.search(text):
            self.fresh=True
        if previous and previous not in updated.destinations and not CURRENT.search(text):
            self.fresh=False
        self.trip=updated
        if re.search("多久出签|多少天出签|出签时间|办理时间|办理周期",text):
            text+=" 办理时间"
        if re.search("银行对账单|银行流水",text):
            text+=" 银行流水"
        if re.search("材料|清单",text) and "申请材料" not in text:
            text+=" 申请材料"
        text=re.sub(r"常住(?=(?:"+MAINLAND+r"))","常住在",text)
        text=re.sub("("+ "|".join(COUNTRIES.values()) +")申请材料",r"\1的申请材料",text)
        if updated!=before and not TOPIC.search(text) and not re.search("旅游|旅行|天|护照|递交|常住|成年|在职|自费|出资|同行|独自",text) and updated.destinations==before.destinations:
            return "已记录行程。"+self.trip.summary()
        answer=self.intake.reply(text)
        p=self.intake.profile
        destinations=(p.destination,) if p.destination else self.trip.destinations
        if not p.destination and len(destinations)==1:
            destinations=()
        changed=destinations!=self.trip.destinations
        self.trip=self.trip.model_copy(update=dict(destinations=destinations,purpose=p.purpose,
                          stay_days=p.days,visa_status=None if changed else self.trip.visa_status))
        if answer.startswith("没有识别到") and updated!=before:
            answer="已记录行程。输入 /trip 查看，输入“重新查询”使用当前申请条件。"
        return answer

    def invoke(self,state):
        # Consultation calls this only after the relevant profile fields are ready.
        message=state["messages"][0]
        topics=set(self.intake.profile.topics)
        current=self.fresh or bool(topics & {"费用","签证费","预约","是否免签","办理时间","护照有效期"})
        if self.fetch and self.ask:
            mode="live"
        elif current:
            mode="live" if self.fetch and self.ask else "refresh" if self.fetch else "offline"
        elif self.ask and self.intake.profile.destination in ("NL","NO") and topics and topics <= {"保险","照片"}:
            mode="snapshot"
        elif self.ask and self.intake.profile.destination in ("FR","NO","NL"):
            mode="clauses"
        elif self.fetch and self.intake.profile.destination not in ("FR","NO","NL"):
            mode="live" if self.ask else "refresh"
        else:
            mode="offline"
        record(visa_route=mode,requires_current=current)
        if self.fresh:
            message.content+="（最新）"
        if mode not in self.graphs:
            self.graphs[mode]=build_agent(search=self.search,
                fetch=self.fetch if mode in ("refresh","live") else None,
                ask=self.ask if mode in ("live","clauses","snapshot") else None,clauses=mode=="clauses",snapshot=mode=="snapshot")
        result=self.graphs[mode].invoke(state)
        if current and not self.fetch:
            result["messages"][-1].content="本轮未联网，无法核实最新信息。可用 --online 开启官网查询。\n"+result["messages"][-1].content
        return result


def run(args):
    from .schengen_agent import configured_ask
    try:
        ask=configured_ask() if args.paid else None
    except (KeyError,ValueError):
        raise SystemExit("付费模型配置不完整，请检查本地配置或移除 --paid。") from None
    from .flights import load_quotes
    try:
        quotes=load_quotes(args.flight_quotes) if getattr(args,"flight_quotes",None) else None
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    service=VisaService(fetch=refresh if args.online else None,ask=ask,quotes=quotes)
    print("旅行助手 · /flights help 机票比价 · /route help 每日路线 · /trip 行程 · /plan 查看草案 · /plan 加行程描述可独立试算 · /profile 申请信息 · /reset 清空 · /exit 退出")
    if args.paid:
        print("已启用付费模型。需要辅助提取时可能发送本轮原话，复核时会发送申请条件与资料。")
    print("请勿输入证件号码或账户信息。未标币种的预算按人民币记录。")
    while True:
        try:
            text=input("你 > ").strip()
        except (KeyboardInterrupt,EOFError):
            break
        if text=="/exit":
            break
        if text:
            try:
                with turn(args.trace):
                    print("助手 >",service.reply(text))
            except Exception as exc:
                print("本轮未完成，请检查配置或重试。",type(exc).__name__)
