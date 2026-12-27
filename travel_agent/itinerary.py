"""Session-local itineraries. Only allowlisted activity IDs cross the model boundary."""
import json
import re
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal, ROUND_DOWN

from pydantic import BaseModel, ConfigDict
from . import turn_rules
from .applicant import ApplicantProfile
from .travel_context import TravelContext
from .schengen_rag import COUNTRIES
from .visa_trace import measured, record

# Suggestions only. No hours, availability, travel times or price claims.
CITIES = {"FR": ("巴黎","里昂"), "NL": ("阿姆斯特丹","鹿特丹"), "NO": ("奥斯陆","卑尔根")}
TAGS = ("人文","艺术","自然","美食","购物","漫步")
PLACES = {
    "巴黎": ("西岱岛历史街区","卢浮宫","卢森堡公园","蒙托格伊街品尝糕点","奥斯曼大道","塞纳河畔","拉丁区","奥赛博物馆","杜乐丽花园","巴士底街区小餐馆","玛黑区小店","蒙马特街区"),
    "里昂": ("里昂老城","里昂美术馆","金头公园","里昂传统小馆","共和国街","索恩河畔","富维耶山","汇流博物馆","罗讷河岸","里昂中央市场","半岛区小店","红十字山街区"),
    "阿姆斯特丹": ("水坝广场","荷兰国立博物馆","冯德尔公园","德派普区小吃","九街","运河带","约旦区","梵高博物馆","植物园","艾伯特市场","莱顿街","阿姆斯特尔河畔"),
    "鹿特丹": ("立体方块屋外观","鹿特丹美术馆","城市公园","拱廊市场","林班街","伊拉斯谟桥畔","老港","荷兰摄影博物馆","克拉林根湖","卡滕德雷赫特餐馆","旧市中心小店","马斯河滨"),
    "奥斯陆": ("阿克斯胡斯城堡外观","蒙克博物馆","维格兰雕塑公园","美食大厅","卡尔约翰大街","歌剧院外滨水区","比格迪半岛","国家博物馆","植物园","格吕纳洛卡街区咖啡馆","老城小店","阿克尔码头"),
    "卑尔根": ("布吕根老码头","科德艺术博物馆","弗洛伊恩山","鱼市周边","市中心步行街","沃根湾","卑尔根胡斯要塞外观","街头艺术散步","市中心湖畔","本地烘焙店","木屋区手工艺店","诺德内斯半岛"),
}
HELP = """示例 /route 从北京出发去法国旅游7天，2027-05-01出发，2人，预算20000元，机票预算6000元；城市=巴黎、里昂；偏好=艺术、美食；节奏=轻松
/route 查看已生成的路线，首次可使用当前行程。/edit 城市=巴黎4天、里昂3天；节奏=标准
/undo 撤销最近一次修改。可用 /edit 天数=8；出发日期=2027-06-01；预算=18000。/route current 从当前行程重新生成。可选偏好：人文、艺术、自然、美食、购物、漫步。城市见下方。
""" + " · ".join(COUNTRIES[c]+" "+"、".join(v) for c,v in CITIES.items())


@dataclass(frozen=True)
class Plan:
    trip: TravelContext
    days: int
    stops: tuple
    interests: tuple = ()
    pace: str = "标准"


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    day: int
    activities: list[int]


class Schedule(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    days: list[Entry]


def parse_trip(text):
    if re.search(turn_rules.MAYBE,text) or turn_rules.comparison(text):
        raise ValueError("请一次只描述一个确定的行程。")
    if re.search(turn_rules.PARTIAL,text):
        raise ValueError("请补全年份，或只提供旅行天数。")
    try:
        trip = TravelContext().update(text)
        profile = ApplicantProfile()
        profile.update_turn(text)
    except ValueError:
        raise ValueError("请核对日期、人数和预算。") from None
    if "预算" in text and not turn_rules.budgets(text):
        raise ValueError("预算未能识别，请按全团人民币金额填写。")
    return trip.model_copy(update=dict(stay_days=profile.days,purpose=profile.purpose))


def configure(trip, options, old=None):
    if len(trip.destinations)!=1 or trip.destinations[0] not in CITIES:
        raise ValueError("请指定一个目的地国家。当前支持法国、荷兰和挪威。")
    available = CITIES[trip.destinations[0]]
    timing = {}
    rest = []
    for opt in options:
        key,_,value = opt.partition("=")
        key,value = key.strip(),value.strip()
        if key not in ("天数","出发日期","返程日期"):
            rest.append(opt)
            continue
        if key in timing:
            raise ValueError("请勿重复指定日期或天数。")
        if key=="天数":
            if not re.fullmatch("[0-9]{1,2}",value):
                raise ValueError("天数请填写整数。")
            timing[key] = int(value)
        else:
            try:
                timing[key] = date.fromisoformat(value)
            except ValueError:
                raise ValueError("日期请按年-月-日填写。") from None
    if timing:
        trip = trip.model_copy(update={
            "stay_days":timing.get("天数",trip.stay_days),
            "departure":timing.get("出发日期",trip.departure),
            "return_date":timing.get("返程日期",trip.return_date)})
    options = rest
    n = trip.stay_days
    if trip.departure and trip.return_date:
        span = (trip.return_date-trip.departure).days+1
        if n is not None and n!=span:
            raise ValueError("往返日期与天数不一致，请按含往返的自然日填写。")
        n = span
    if trip.return_date and not trip.departure:
        raise ValueError("已有返程日期，请提供完整出发日期。")
    if not n or not 3<=n<=14:
        raise ValueError("每日路线支持 3 至 14 天，其他时长请使用 /plan。")
    if trip.departure and (trip.departure.max-trip.departure).days<n-1:
        raise ValueError("日期超出范围。")
    plan = replace(old,trip=trip,days=n) if old else Plan(trip,n,((available[0],n),))
    if old and old.days!=n and not any(o.partition("=")[0].strip()=="城市" for o in options):
        options.append("城市="+"、".join(c for c,_ in old.stops))
    seen = set()
    for opt in options:
        key,sep,value = opt.partition("=")
        key,value = key.strip(),value.strip()
        if not sep or not value or key in seen:
            raise ValueError("选项请使用不重复的 名称=内容 格式。")
        seen.add(key)
        parts = tuple(re.split(r"\s*[、,，]\s*",value))
        if key=="节奏" and value in ("轻松","标准"):
            plan = replace(plan,pace=value)
        elif key=="偏好" and set(parts)<=set(TAGS):
            plan = replace(plan,interests=tuple(dict.fromkeys(parts)))
        elif key=="城市":
            matches = [re.fullmatch(r"([^0-9]+?)(?:([0-9]{1,2})天)?",part) for part in parts]
            if not all(m and m[1] in available for m in matches):
                raise ValueError("该国可选城市："+"、".join(available))
            if len({m[1] for m in matches})!=len(parts):
                raise ValueError("城市请勿重复。")
            if any(m[2] for m in matches) and not all(m[2] for m in matches):
                raise ValueError("请为所有城市指定天数，或全部自动分配。")
            base,extra = divmod(n,len(parts))
            stops = tuple((m[1],int(m[2]) if m[2] else base+(i>=len(parts)-extra)) for i,m in enumerate(matches))
            if sum(d for _,d in stops)!=n or any(d<2 for _,d in stops) or stops[-1][1]<3:
                raise ValueError("城市天数之和须与总天数一致，每城至少 2 天，末城至少 3 天。")
            plan = replace(plan,stops=stops)
        elif key in ("预算","机票预算","人数") and re.fullmatch(r"[1-9][0-9]{0,8}",value):
            field = {"预算":"budget_cny","机票预算":"flight_budget_cny","人数":"travelers"}[key]
            amount = int(value) if key=="人数" else Decimal(value)
            plan = replace(plan,trip=plan.trip.model_copy(update={field:amount}))
        else:
            raise ValueError("不支持该选项，请输入 /route help 查看格式。")
    t = plan.trip
    if t.flight_budget_cny and t.budget_cny and t.flight_budget_cny>=t.budget_cny:
        raise ValueError("机票预留后没有剩余预算，请核对全团金额。")
    return plan


def slots(plan):
    rows = []
    for city,count in plan.stops:
        for i in range(count):
            day = len(rows)+1
            kind = "出发与抵达，按实际航班安排入住" if day==1 else (
                "退房并返程，预留交通时间" if day==plan.days else
                "跨城至"+city+"，全天预留交通和入住" if i==0 else "")
            rows.append((day,city,kind))
    return rows


def choose(plan,rows,ask):
    selected, tasks, catalog = {}, [], {}
    for city,_ in plan.stops:
        ids = list(range(len(PLACES[city])))
        ids.sort(key=lambda k:TAGS[k%len(TAGS)] not in plan.interests)
        days = [day for day,c,kind in rows if c==city and not kind]
        capacity = len(days)*(1 if plan.pace=="轻松" else 2)
        ids = ids[:capacity]
        catalog[city] = {k:[PLACES[city][k],TAGS[k%len(TAGS)]] for k in ids}
        for i,day in enumerate(days):
            count = 1 if plan.pace=="轻松" or len(ids)==len(days)-i else 2
            selected[day],ids = ids[:count],ids[count:]
            tasks.append(dict(day=day,city=city,count=count))
    if not ask:
        return selected,"本地方案"
    payload = dict(preferences=plan.interests,tasks=tasks,catalog=catalog)
    prompt = """为每个任务安排同城活动。每城 catalog 给出的编号都必须使用一次，按相近地点和游览顺序合理分配。每个城市内编号不可重复。
严格返回 {"days":[{"day":2,"activities":[0,1]}]}。day 必须使用任务原编号，activities 为整数编号数组，长度严格等于 count。只返回 JSON。"""
    try:
        raw = measured("model.itinerary",ask,prompt,json.dumps(payload,ensure_ascii=False))
        answer = Schedule.model_validate_json(raw)
        result = {item.day:item.activities for item in answer.days}
        if len(answer.days)!=len(tasks) or result.keys()!=selected.keys():
            raise ValueError
        used = set()
        for task in tasks:
            city,day = task["city"],task["day"]
            if len(result[day])!=task["count"]:
                raise ValueError
            for k in result[day]:
                if k not in catalog[city] or (city,k) in used:
                    raise ValueError
                used.add((city,k))
        for city,_ in plan.stops:
            score = lambda choices: sum(TAGS[k%len(TAGS)] in plan.interests
                                        for d,c,kind in rows if c==city and not kind for k in choices[d])
            if score(result)<score(selected):
                raise ValueError
        return result,"模型编排，已校验"
    except Exception:
        return selected,"模型未完成或校验未通过，采用本地方案"


def render(plan,ask,reuse=None):
    t = plan.trip
    rows = slots(plan)
    choices,mode = reuse or choose(plan,rows,ask)
    record(outcome="itinerary",planning_mode=mode,days=plan.days)
    lines = [f"{COUNTRIES[t.destinations[0]]} · {plan.days} 天（含往返） · {mode}",
             " → ".join(f"{city} {count}天" for city,count in plan.stops),
             f"{plan.pace}节奏 · "+("、".join(plan.interests) or "综合体验")]
    if len(plan.stops)==1:
        lines.append("如需更换城市，请用 /edit 城市=城市名。")
    if t.departure and not t.return_date:
        lines.append("按出发日为第 1 天推算日期，返程日待确认。")
    if t.origin:
        lines.append("出发地："+t.origin)
    for day,city,kind in rows:
        when = " "+str(t.departure+timedelta(days=day-1)) if t.departure else ""
        if not kind:
            places = [PLACES[city][k] for k in choices[day]]
            kind = "上午 "+places[0]+"，下午 "+(places[1] if len(places)>1 else "自由活动")
        lines.append(f"第{day}天{when} · {city}｜{kind}")
    if t.budget_cny is not None:
        amount = t.budget_cny-(t.flight_budget_cny or 0)
        lines.append(f"全团总预算 {t.budget_cny} 元。"+(
            f"预留机票 {t.flight_budget_cny} 元后余 {amount} 元。" if t.flight_budget_cny else "未扣机票。"))
        if t.travelers:
            daily = (amount/(plan.days*t.travelers)).quantize(Decimal("0.01"),rounding=ROUND_DOWN)
            lines.append(f"按 {t.travelers} 人平摊，每人每天约 {daily} 元，需覆盖住宿等开支。")
    else:
        lines.append("未提供总预算，暂不估算日均额度。")
    lines.append("路线仅为建议。请核实进出城市、航班跨日、交通、开放时间与预约。预算为额度试算，未核实实际价格。")
    return "\n".join(lines),(choices,mode)


class RouteSession:
    def __init__(self):
        self.current = None
        self.previous = None

    def reply(self,text,trip,ask):
        command,_,arg = text.partition(" ")
        arg = arg.strip()
        if arg=="help":
            return HELP
        if command=="/undo" and arg:
            return "请单独输入 /undo。"
        if command=="/undo":
            if not self.previous:
                return "没有可撤销的路线修改。"
            self.current,self.previous = self.previous,None
            return self.current[1]
        if command=="/route" and not arg and self.current:
            return self.current[1]
        if command=="/route" and arg=="current":
            arg = ""
        parts = [part.strip() for part in re.split("[;；]",arg) if part.strip()]
        old = None
        if command=="/edit":
            if not self.current or not parts:
                return "请先用 /route 创建路线，再输入 /edit 偏好=艺术、美食 等修改。"
            old = self.current[0]
            trip = old.trip
        try:
            if not old and parts and "=" not in parts[0]:
                description = parts.pop(0)
                trip = parse_trip(description)
                named = [c for cities in CITIES.values() for c in cities if c in description]
                if named and not any(p.startswith("城市") for p in parts):
                    parts.append("城市="+"、".join(sorted(named,key=description.index)))
            plan = configure(trip,parts,old)
        except ValueError as exc:
            return f"{exc} 未修改路线。输入 /route help 查看示例。"
        if self.current and plan==self.current[0]:
            return self.current[1]
        reuse = self.current[2] if old and replace(plan,trip=old.trip)==old else None
        answer,selection = render(plan,ask,reuse)
        self.previous,self.current = self.current,(plan,answer,selection)
        return answer
