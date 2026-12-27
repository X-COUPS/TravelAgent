"""Derived timeline and historical Paris comparison. Never edit the base plan."""
from datetime import datetime, timedelta
from decimal import Decimal
import re

from .flight_intake import AIRPORTS

CITY = {code: city for city, codes in AIRPORTS.items() for code in codes}
CITY.update(OSL="奥斯陆", BGO="卑尔根", RTM="鹿特丹")
STAMP = r"(\d{4}-\d\d-\d\d \d\d:\d\d)"
SEGMENT = re.compile(r"[A-Z0-9]{2}\d{1,4}\s+([A-Z]{3}) "+STAMP+" → ([A-Z]{3}) "+STAMP)


def selected(body):
    return next((x for x in body.get("savedFlights",[]) if x["id"]==body.get("selectedFare")),None)


def times(fare):
    """Read only the server's saved segment format, in airport local time."""
    try:
        out,back=fare["legs"]
        stamps=[]
        for leg,a,b in ((out,fare["origin"],fare["destination"]),(back,fare["destination"],fare["origin"])):
            for line in leg:
                match=SEGMENT.fullmatch(line)
                if not match or match[1]!=a:
                    return None
                a=match[3]
            if not leg or a!=b:
                return None
            stamps.extend([datetime.fromisoformat(SEGMENT.fullmatch(leg[0])[2]),
                           datetime.fromisoformat(SEGMENT.fullmatch(leg[-1])[4])])
        if str(stamps[0].date())!=fare["start"] or str(stamps[2].date())!=fare["end"]:
            return None
        if stamps[1]>=stamps[2] or stamps[1].date()<stamps[0].date():
            return None
        return stamps
    except (ValueError,KeyError,TypeError,IndexError):
        return None


def timeline(body):
    current=body["state"].get("current")
    if not current:
        return ""
    plan,original=current[:2]
    fare=selected(body)
    if not fare:
        return original
    def blocked(reason):
        return "未联动航班 · "+reason+"，保留原路线。\n"+original
    clock=times(fare)
    if not clock:
        return blocked("无法核对航段时间")
    depart,arrive,leave,home=clock
    trip=plan["trip"]
    city=CITY.get(fare["destination"])
    if any(stop[0]!=city for stop in plan["stops"]):
        return blocked("仅支持目的地匹配的单城往返")
    if trip.get("origin") and trip["origin"] not in (fare["origin"],CITY.get(fare["origin"])):
        return blocked("出发地不一致")
    if trip.get("travelers") and trip["travelers"]!=fare["adults"]:
        return blocked("人数不一致")
    if (trip.get("departure") and trip["departure"]!=fare["start"] or
        trip.get("return_date") and trip["return_date"]!=fare["end"] or
        (leave.date()-depart.date()).days+1!=plan["days"]):
        return blocked("日期或天数不一致")
    result=["航班联动预览 · 按机场当地时间 · 取消试算可恢复原路线",
            f"{fare['origin']} → {fare['destination']} · 返程抵达 {home:%Y-%m-%d %H:%M}"]
    for line in original.splitlines():
        m=re.match(r"第(\d+)天.*?｜(.*)",line)
        if not m:
            if not line.startswith(("按出发日","全团总预算","按 ","未提供总预算")):
                result.append(line)
            continue
        n=int(m[1])
        day=depart.date()+timedelta(days=n-1)
        text=m[2]
        if day<arrive.date():
            text=f"{depart:%H:%M} 起飞，途中或转机，不排景点" if n==1 else "途中或转机，不排景点"
        elif day==leave.date()==arrive.date():
            text=f"{arrive:%H:%M} 到达，{leave:%H:%M} 返程，核对衔接，不排景点"
        elif day==arrive.date():
            text=f"{arrive:%H:%M} 到达，预留入境、交通和入住时间"
            text+="，晚到仅安排休息" if arrive.hour>=17 else "，视时间在住处附近散步"
        elif day==leave.date():
            text=f"{leave:%H:%M} 返程，退房并前往机场"
            text+="，不排景点" if leave.hour<17 else "，上午可在住处附近活动"
        elif day==leave.date()-timedelta(days=1) and leave.hour<10:
            text+="。次日早班机，提前安排到机场的交通并早休息"
        result.append(f"第{n}天 {day} · {city}｜{text}")
    return "\n".join(result)


def paris(body,remaining):
    fare=selected(body)
    if not fare or fare["destination"] not in ("CDG","ORY") or fare["adults"]!=1:
        return None
    clock=times(fare)
    if not clock:
        return None
    nights=(clock[2].date()-clock[1].date()).days
    if not 1<=nights<=90:
        return None
    days=nights+1
    hotel=Decimal(197)*nights
    food=Decimal(18)*2*days
    transit=Decimal(28)+Decimal("2.55")*2*days
    rate=Decimal("7.8786")
    cost=round((hotel+food+transit)*rate,2)
    delta=remaining-cost
    room=max(Decimal(0),(remaining/rate-food-transit)/nights)
    return dict(nights=nights,days=days,hotel=str(hotel),food=str(food),transit=str(transit),
                cost=str(cost),rate=str(rate),room=str(room.quantize(Decimal(".01"),rounding="ROUND_DOWN")),
                note=f"全程住巴黎的历史样本合计 ¥{cost}，"+(f"还差 ¥{-delta}" if delta<0 else f"余 ¥{delta}")+
                     "。未计早餐、景点、税费、签证及保险，不能据此确定总预算够用。")

def route_request(body):
    from .itinerary import CITIES
    from .schengen_rag import COUNTRIES
    fare=selected(body)
    clock=times(fare) if fare else None
    if not clock or not 3<=(clock[2].date()-clock[0].date()).days+1<=14:
        return None
    city=CITY.get(fare["destination"])
    country=next((COUNTRIES[k] for k,v in CITIES.items() if city in v),None)
    if not country:
        return None
    return (f"/route 去{country}旅游，{fare['adults']}人，{fare['start']}出发，"
            f"{fare['end']}返程；城市={city}")
