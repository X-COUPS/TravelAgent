"""Read-only offer requests. Never send conversation text, passenger names or visa data."""
import os
import re
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from threading import BoundedSemaphore, Lock
from typing import Literal
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .flights import Segment, minutes, Quotes

CITIES = {"北京":"BJS","上海":"SHA","广州":"CAN","深圳":"SZX","香港":"HKG",
          "成都":"CTU","巴黎":"PAR","里昂":"LYS","阿姆斯特丹":"AMS","鹿特丹":"RTM",
          "奥斯陆":"OSL","卑尔根":"BGO","伦敦":"LON","罗马":"ROM","法兰克福":"FRA",
          "马德里":"MAD","米兰":"MIL","巴塞罗那":"BCN","苏黎世":"ZRH","慕尼黑":"MUC"}
URL="https://api.duffel.com/air/offer_requests"
UTC=timezone.utc


class Query(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    origin:str=Field(min_length=1,max_length=30)
    arrival:str=Field(min_length=1,max_length=30)
    back:str=Field(min_length=1,max_length=30)
    start:date
    end:date
    adults:int=Field(strict=True,ge=1,le=9)
    budget:int|None=Field(default=None,strict=True,gt=0,le=100000000)
    radius:int=Field(default=0,strict=True,ge=0,le=3)
    max_stops:int=Field(default=3,strict=True,ge=0,le=3)
    bag:bool=Field(default=False,strict=True)
    fastest:bool=Field(default=False,strict=True)
    source:Literal["local","test","live"]="local"
    consent:bool=Field(default=False,strict=True)

    @model_validator(mode="after")
    def check(self):
        if not self.start<self.end or self.start.toordinal()<=self.radius or (date.max-self.end).days<self.radius:
            raise ValueError("dates")
        if self.source!="local" and (not self.consent or self.start-timedelta(days=self.radius)<date.today()):
            raise ValueError("online consent or date")
        if self.source!="local" and self.radius>1:
            raise ValueError("online limit")
        for name in (self.origin,self.arrival,self.back):
            if not re.fullmatch(r"[一-龥A-Za-z]{1,30}",name):
                raise ValueError("city")
            if self.source!="local" and name not in CITIES and not re.fullmatch("[A-Z]{3}",name):
                raise ValueError("airport code")
        if code(self.origin) in (code(self.arrival),code(self.back)):
            raise ValueError("same airport")
        return self


def code(s):
    return CITIES.get(s,s)


def mode():
    value=os.getenv("TRAVEL_FLIGHTS","off")
    if value not in ("test","live"):
        return "off"
    prefix=f"duffel_{value}_"
    token=os.getenv("DUFFEL_ACCESS_TOKEN","")
    return value if token.startswith(prefix) and len(token)>len(prefix) else "off"


class ProviderError(Exception):
    pass


def local_time(raw,airport):
    dt=datetime.fromisoformat(raw)
    zone=ZoneInfo(airport["time_zone"])
    if dt.tzinfo:
        return dt.astimezone(zone)
    aware=dt.replace(tzinfo=zone)
    if aware.utcoffset()!=aware.replace(fold=1).utcoffset():
        raise ValueError("ambiguous local time")
    return aware


def segment(x):
    a,b=x["origin"],x["destination"]
    # Fixed offsets avoid wall-clock subtraction across DST transitions.
    dep=local_time(x["departing_at"],a)
    arr=local_time(x["arriving_at"],b)
    return Segment(origin=a["iata_code"],destination=b["iata_code"],
                   depart=datetime.fromisoformat(dep.isoformat()),arrive=datetime.fromisoformat(arr.isoformat()),
                   flight=x["marketing_carrier"]["iata_code"]+x["marketing_carrier_flight_number"])


def matches_airport(airport,expected):
    return expected in (airport["iata_code"],airport.get("iata_city_code"),(airport.get("city") or {}).get("iata_code"))


def convert(offer,q,start,end):
    if offer["live_mode"] is not (q.source=="live") or offer.get("partial",False):
        raise ValueError("mode")
    price=Decimal(offer["total_amount"])
    currency=offer["total_currency"]
    if not re.fullmatch("[A-Z]{3}",currency) or not price.is_finite() or not 0<price<100000000 or price.as_tuple().exponent < -3:
        raise ValueError("price")
    expires=datetime.fromisoformat(offer["expires_at"].replace("Z","+00:00"))
    if expires<=datetime.now(UTC):
        raise ValueError("expired")
    people={p["id"] for p in offer["passengers"]}
    if len(people)!=q.adults or len(offer["slices"])!=2:
        raise ValueError("party")
    legs=[]
    bags=[]
    for sl,a,b,day in zip(offer["slices"],(q.origin,q.back),(q.arrival,q.origin),(start,end)):
        parts=sl["segments"]
        if not 1<=len(parts)<=4 or not matches_airport(parts[0]["origin"],code(a)) or not matches_airport(parts[-1]["destination"],code(b)):
            raise ValueError("route")
        leg=[segment(x) for x in parts]
        if leg[0].depart.date()!=day or any(x.destination!=y.origin or x.arrive>=y.depart for x,y in zip(leg,leg[1:])):
            raise ValueError("connection")
        for part in parts:
            if part.get("stops") or {p["passenger_id"] for p in part["passengers"]}!=people:
                raise ValueError("stop or passenger")
            for p in part["passengers"]:
                if p["cabin_class"]!="economy": raise ValueError("cabin")
                checked=[b["quantity"] for b in p.get("baggages",[]) if b["type"]=="checked"]
                bags.append(any(n>0 for n in checked) if checked else None)
        legs.append(leg)
    if legs[0][-1].arrive>=legs[1][0].depart: raise ValueError("overlap")
    bag=False if False in bags else None if None in bags else True
    return legs,price,currency,bag,expires


_cache={}
_lock=Lock()
_slots=BoundedSemaphore(2)
_last=0.0


def fetch(q,start,end,client):
    global _last
    if q.source=="local" or q.source!=mode():
        raise ProviderError("供应商未启用或环境不匹配")
    data={"slices":[{"origin":code(a),"destination":code(b),"departure_date":d.isoformat()}
        for a,b,d in ((q.origin,q.arrival,start),(q.back,q.origin,end))],
        "passengers":[{"type":"adult"} for _ in range(q.adults)],"cabin_class":"economy"}
    key=(q.source,q.origin,q.arrival,q.back,start,end,q.adults)
    now=time.monotonic()
    with _lock:
        hit=_cache.get(key)
        if hit and hit[0]>now and all(item[4]>datetime.now(UTC) for item in hit[1]):
            return hit[1],hit[2],hit[3],True
        if now-_last<.35:
            raise ProviderError("请求过于频繁，请稍后重试")
        _last=now
    try:
        r=client.post(URL,params={"return_offers":"true","supplier_timeout":8000},
             headers={"Authorization":"Bearer "+os.environ["DUFFEL_ACCESS_TOKEN"],
                      "Duffel-Version":"v2","Accept":"application/json"},
             json={"data":data})
        if r.status_code==429: raise ProviderError("供应商限流，请稍后重试")
        if r.status_code in (401,403): raise ProviderError("供应商授权失败")
        r.raise_for_status()
        payload=r.json()["data"]
        if payload["live_mode"] is not (q.source=="live") or not isinstance(payload["offers"],list):
            raise ValueError
        offers=payload["offers"]
    except httpx.TimeoutException:
        raise ProviderError("供应商请求超时") from None
    except (httpx.HTTPError,KeyError,ValueError,TypeError):
        raise ProviderError("供应商未返回有效报价") from None
    entries=[]
    for o in offers[:300]:
        try:
            entries.append(convert(o,q,start,end))
        except (KeyError,ValueError,ArithmeticError,AttributeError,TypeError,OverflowError,IndexError):
            continue
    captured=datetime.now(UTC)
    rejected=len(offers)-len(entries)
    if entries:
        with _lock:
            if len(_cache)>=64: _cache.pop(next(iter(_cache)))
            _cache[key]=(time.monotonic()+90,entries,rejected,captured)
    return entries,rejected,captured,False


def day_result(q,start,end,quotes,client):
    rejected=0
    cached=False
    if q.source=="local":
        entries=[([o.outbound,o.inbound],Decimal(o.fare_cny*q.adults),"CNY",o.checked_bag,None)
                 for o in quotes.offers if o.seats>=q.adults and
                 (o.origin,o.arrival_city,o.return_city,o.outbound[0].depart.date(),o.inbound[0].depart.date())
                 ==(q.origin,q.arrival,q.back,start,end)]
        captured=quotes.captured
    else:
        entries,rejected,captured,cached=fetch(q,start,end,client)
    reasons=Counter()
    results=[]
    seen=set()
    for legs,price,currency,bag,expires in entries:
        if q.budget is not None and currency!="CNY":
            reasons["非人民币，无法核对预算"]+=1
            continue
        if q.budget is not None and price>q.budget:
            reasons["超预算"]+=1
            continue
        if q.bag and bag is not True:
            reasons["未确认含托运"]+=1
            continue
        if max(map(len,legs))-1>q.max_stops:
            reasons["转机超限"]+=1
            continue
        identity=(tuple(tuple(leg) for leg in legs),price,currency,bag)
        if identity in seen: continue
        seen.add(identity)
        results.append(dict(legs=legs,total=str(price),currency=currency,bag=bag,expires=expires,
            average=str((price/q.adults).quantize(Decimal(".01"),rounding=ROUND_HALF_UP)),
            duration=sum(minutes(leg) for leg in legs)))
    if len({r["currency"] for r in results})>1:
        raise ProviderError("存在多种币种，无法直接比较")
    def rank(row):
        values=(Decimal(row["total"]), row["duration"])
        return (values[::-1] if q.fastest else values,tuple((s.depart,s.flight) for leg in row["legs"] for s in leg))
    results.sort(key=rank)
    return dict(start=start,end=end,count=len(results),offers=results[:8],rejected=rejected,
                excluded=dict(reasons),captured=captured,cached=cached)


def search(q:Query,quotes:Quotes,client=None):
    if not _slots.acquire(blocking=False):
        raise ProviderError("查询繁忙，请稍后重试")
    try:
        days=[]
        for delta in range(-q.radius,q.radius+1):
            shift=timedelta(days=delta)
            if delta>-q.radius and q.source!="local":
                time.sleep(.4)
            days.append(day_result(q,q.start+shift,q.end+shift,quotes,client))
        return dict(source=quotes.kind if q.source=="local" else q.source,
                    provider=quotes.source if q.source=="local" else "Duffel",days=days)
    finally:
        _slots.release()
