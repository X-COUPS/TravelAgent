"""Local round-trip quote comparison. No booking, web access or model-generated prices."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, model_validator

from .visa_trace import record


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


City = Annotated[str, Field(pattern=r"^[一-龥A-Za-z]{1,30}$")]
Code = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class Segment(Strict):
    flight: Annotated[str, Field(pattern=r"^[A-Z0-9]{2}[0-9]{1,4}$")]
    origin: Code
    destination: Code
    depart: AwareDatetime
    arrive: AwareDatetime

    @model_validator(mode="after")
    def check(self):
        if any(t.second or t.microsecond for t in (self.depart,self.arrive)):
            raise ValueError("use minute precision")
        if self.origin==self.destination or not timedelta(0)<self.arrive-self.depart<=timedelta(hours=24):
            raise ValueError("invalid segment")
        return self


Leg = Annotated[list[Segment], Field(min_length=1,max_length=4)]


def minutes(leg):
    return int((leg[-1].arrive-leg[0].depart).total_seconds()//60)


class Offer(Strict):
    id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")]
    origin: City
    arrival_city: City
    return_city: City
    outbound: Leg
    inbound: Leg
    seats: Annotated[int, Field(ge=1,le=999)]
    checked_bag: bool
    fare_cny: Annotated[int, Field(gt=0,le=10000000)]

    @model_validator(mode="after")
    def check(self):
        for leg in (self.outbound,self.inbound):
            if leg[0].origin==leg[-1].destination:
                raise ValueError("loop")
            for first,second in zip(leg,leg[1:]):
                if first.destination!=second.origin or first.arrive>=second.depart:
                    raise ValueError("broken connection")
        if self.outbound[-1].arrive>=self.inbound[0].depart:
            raise ValueError("overlap")
        return self

    @property
    def duration(self):
        return minutes(self.outbound)+minutes(self.inbound)


class Quotes(Strict):
    source: Annotated[str, Field(pattern=r"^[一-龥A-Za-z0-9_.-]{1,48}$")]
    kind: Literal["sample","snapshot"]
    captured: AwareDatetime
    basis: Literal["CNY_tax_included_round_trip_per_person_economy"]
    offers: Annotated[list[Offer], Field(max_length=300)]

    @model_validator(mode="after")
    def unique(self):
        if len({o.id for o in self.offers})!=len(self.offers):
            raise ValueError("duplicate id")
        cities={}
        for o in self.offers:
            for airport,city in ((o.outbound[0].origin,o.origin),(o.outbound[-1].destination,o.arrival_city),
                                 (o.inbound[0].origin,o.return_city),(o.inbound[-1].destination,o.origin)):
                if cities.setdefault(airport,city)!=city:
                    raise ValueError("inconsistent airport mapping")
        return self


def load_quotes(path: Path):
    try:
        with path.open("rb") as f:
            raw=f.read(2_000_001)
        if len(raw)>2_000_000:
            raise ValueError
        quotes=Quotes.model_validate_json(raw)
        if quotes.kind=="snapshot" and quotes.captured>datetime.now(timezone.utc):
            raise ValueError
        return quotes
    except (OSError,ValueError,OverflowError,ValidationError):
        raise ValueError("报价文件不可读、过大、时间异常或格式不符，未加载。") from None


HELP = """输入 /flights 使用最近一次 /route 的出发地、首末城市、日期、人数及机票预算。
也可独立输入 /flights 北京 巴黎 里昂 2027-05-01 2027-05-07 2 6000
顺序为出发城市、到达城市、返程出发城市、去程日期、返程日期、人数、全团机票上限（不限可填 -）。
可追加：直飞、最多1次、托运、最快。默认按全团往返总价排序。
仅比较 --flight-quotes 指定的本地文件，不联网、不售票。"""


def leg_line(leg):
    parts=[]
    for i,s in enumerate(leg):
        if i:
            wait=int((s.depart-leg[i-1].arrive).total_seconds()//60)
            parts.append(f"在 {s.origin} 转机 {wait} 分钟")
        parts.append(f"{s.flight} {s.origin} {s.depart:%m-%d %H:%M} → {s.destination} {s.arrive:%m-%d %H:%M}")
    return "，".join(parts)


def compare(quotes,plan,args):
    if args=="help":
        return HELP
    if quotes is None:
        return "未加载航班报价。启动时用 --flight-quotes 指定本地 JSON。\n"+HELP
    words=args.split()
    flags={"最快","托运","直飞","最多1次"}
    filters=set(words)&flags
    fields=[w for w in words if w not in flags]
    if {"直飞","最多1次"}<=filters:
        return "请只选一种转机限制。"
    derived=False
    if fields:
        if len(fields)!=7:
            return HELP
        origin,arrival,back,start,end,people,cap=fields
        try:
            start,end=date.fromisoformat(start),date.fromisoformat(end)
            people=int(people)
            cap=None if cap=="-" else int(cap)
        except ValueError:
            return HELP
    else:
        if not plan:
            return HELP
        trip=plan.trip
        origin,arrival,back=trip.origin,plan.stops[0][0],plan.stops[-1][0]
        start,end,people,cap=trip.departure,trip.return_date,trip.travelers,trip.flight_budget_cny
        if not origin or not start or not people:
            return "路线还缺出发地、出发日期或人数。请补全或单独指定查询条件。\n"+HELP
        if not end:
            end=start+timedelta(days=plan.days-1)
            derived=True
    if end<=start or not 1<=people<=999 or (cap is not None and not 0<cap<=1_000_000_000):
        return "请核对往返日期、人数及全团机票预算。"
    sample=quotes.kind=="sample"
    label="模拟样例，非真实航班" if sample else "本地报价快照，非实时库存"
    lines=[f"{label}｜{quotes.source}｜采集标记 {quotes.captured.isoformat()}",
           f"{origin} → {arrival} {start}，{back} → {origin} {end}"+("（返程日期按路线推算）" if derived else ""),
           f"{people} 人经济舱含税往返，全团机票上限 "+(f"{cap} 元" if cap else "未设置")]
    if not sample and (datetime.now(timezone.utc)-quotes.captured>timedelta(hours=24) or start<date.today()):
        lines.append("快照超过 24 小时或行程日期已过，仅供历史比较。")
    matches=[]
    reasons={}
    limit=0 if "直飞" in filters else 1 if "最多1次" in filters else 3
    for o in quotes.offers:
        if (o.origin,o.arrival_city,o.return_city,o.outbound[0].depart.date(),o.inbound[0].depart.date())!=(origin,arrival,back,start,end):
            continue
        reason=None
        if o.seats<people:
            reason="座位不足"
        elif max(len(o.outbound),len(o.inbound))-1>limit:
            reason="转机超限"
        elif "托运" in filters and not o.checked_bag:
            reason="不含托运"
        elif cap is not None and o.fare_cny*people>cap:
            reason="超过预算"
        if reason:
            reasons[reason]=reasons.get(reason,0)+1
        else:
            matches.append(o)
    record(outcome="flight_comparison",matched=len(matches),excluded=reasons,sample=sample)
    if reasons:
        lines.append("已排除："+"、".join(f"{k} {n} 项" for k,n in sorted(reasons.items())))
    if not matches:
        return "\n".join(lines+["文件中没有符合条件的报价，无法判断市场是否有票。"])
    fast="最快" in filters
    matches.sort(key=lambda o:(o.duration,o.fare_cny,o.id) if fast else (o.fare_cny,o.duration,o.id))
    lines.append(f"匹配 {len(matches)} 项，按"+("往返交通总时长" if fast else "总价")+"排序，最多显示 5 项。")
    cheapest=min(matches,key=lambda o:(o.fare_cny,o.duration,o.id))
    quickest=min(matches,key=lambda o:(o.duration,o.fare_cny,o.id))
    if cheapest.id!=quickest.id:
        delta=(quickest.fare_cny-cheapest.fare_cny)*people
        lines.append(f"用时最短的 [{quickest.id}] 比最低价 [{cheapest.id}]，全团多 {delta} 元，往返节省 {cheapest.duration-quickest.duration} 分钟。")
    elif len(matches)>1:
        lines.append(f"[{cheapest.id}] 同时达到最低价和最短用时。")
    for o in matches[:5]:
        total=o.fare_cny*people
        lines.extend([f"[{o.id}] 全团 {total} 元（每人 {o.fare_cny} 元）｜往返含转机 {o.duration//60}小时{o.duration%60}分｜"+("含托运" if o.checked_bag else "不含托运"),
                      "去程 "+leg_line(o.outbound),"回程 "+leg_line(o.inbound)])
        if o.outbound[-1].arrive.date()>start:
            lines.append("去程跨日抵达，请重新核对首日活动和入住安排。")
        if o.inbound[-1].arrive.date()>end:
            lines.append(f"返程跨日，预计当地 {o.inbound[-1].arrive.date()} 抵达{origin}。")
        if plan and not fields and plan.trip.budget_cny:
            left=plan.trip.budget_cny-total
            lines.append(f"按此报价，全团其他开支可用 {left} 元。" if left>=0 else "此报价已超过全团旅行总预算。")
        if len(o.outbound)+len(o.inbound)>2:
            lines.append("请另核对中转手续、行李直挂和最短衔接时间。")
    return "\n".join(lines+["时间按文件中的当地时间展示。请在购票前复核价格、余票及退改规则。"])
