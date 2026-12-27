"""Cross-seller comparison of normalized, dated, read-only fare feeds."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Annotated, Literal
from pydantic import AwareDatetime, Field, model_validator
from .flight_search import Query, ProviderError
from .flights import Offer, Quotes, minutes

ROOT = Path(__file__).resolve().parents[1]
POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="fare-reader")
UTC = timezone.utc
Product = Annotated[str, Field(pattern=r"^[A-Z0-9_-]{1,24}$")]


class MarketQuery(Query):
    source: Literal["local"] = "local"


class Fare(Offer):
    # All fees and terms apply to one adult's entire round trip.
    fee_cny: int = Field(ge=0, le=1000000)
    bag_kg: int = Field(ge=0, le=150)
    refund: Literal["免费", "收费", "不可退"]
    change: Literal["免费", "收费", "不可改"]
    fare_basis: list[Product]
    rules_id: Product
    expires: AwareDatetime

    @model_validator(mode="after")
    def terms(self):
        if self.checked_bag != (self.bag_kg > 0):
            raise ValueError("baggage")
        if len(self.fare_basis) != len(self.outbound)+len(self.inbound):
            raise ValueError("missing fare basis")
        return self

    def product(self):
        def key(leg):
            return tuple((s.flight,s.origin,s.destination,s.depart.astimezone(UTC),
                          s.arrive.astimezone(UTC)) for s in leg)
        return (key(self.outbound),key(self.inbound),tuple(self.fare_basis),
                self.rules_id,self.bag_kg,self.refund,self.change)


class Feed(Quotes):
    offers: list[Fare] = Field(max_length=300)

    @model_validator(mode="after")
    def window(self):
        if any(o.expires<=self.captured for o in self.offers):
            raise ValueError("invalid validity")
        return self


def read_feed(path):
    with path.open("rb") as f:
        raw=f.read(2_000_001)
    if len(raw)>2_000_000:
        raise ValueError("size")
    return Feed.model_validate_json(raw)


def sources(folder,kind,now,timeout=3):
    try:
        files=sorted(folder.glob("*.json"))
    except OSError:
        files=[]
    if not 1<=len(files)<=12:
        raise ProviderError("请在报价目录放置 1 至 12 份平台文件")
    jobs=[POOL.submit(read_feed,p) for p in files]
    ready,_=wait(jobs,timeout=timeout)
    status=[]
    feeds=[]
    for i,job in enumerate(jobs,1):
        row={"name":f"来源 {i}","status":"读取失败"}
        status.append(row)
        if job not in ready:
            job.cancel()
            row["status"]="超时"
            continue
        try:
            feed=job.result()
        except Exception:
            continue
        row.update(name=feed.source,captured=feed.captured)
        if feed.kind!=kind:
            row["status"]="环境不符"
        elif kind=="snapshot" and not timedelta(0)<=now-feed.captured<=timedelta(hours=24):
            row["status"]="快照超时或日期异常"
        else:
            feeds.append((row,feed))
    counts=Counter(f.source.casefold() for _,f in feeds)
    valid=[]
    for row,f in feeds:
        if counts[f.source.casefold()]>1:
            row["status"]="平台标识重复"
        else:
            row["status"]="已读取"
            valid.append(f)
    return status,valid


def compare_day(q,start,end,feeds,now):
    groups=defaultdict(dict)
    excluded=Counter()
    for feed in feeds:
        for o in feed.offers:
            if (o.origin,o.arrival_city,o.return_city,o.outbound[0].depart.date(),
                o.inbound[0].depart.date())!=(q.origin,q.arrival,q.back,start,end):
                continue
            total=(o.fare_cny+o.fee_cny)*q.adults
            if feed.kind=="snapshot" and min(o.expires,o.outbound[0].depart)<=now:
                excluded["报价过期或已起飞"]+=1
            elif o.seats<q.adults:
                excluded["座位不足"]+=1
            elif q.bag and not o.checked_bag:
                excluded["不含托运"]+=1
            elif max(len(o.outbound),len(o.inbound))-1>q.max_stops:
                excluded["转机超限"]+=1
            elif q.budget is not None and total>q.budget:
                excluded["超预算"]+=1
            else:
                sellers=groups[o.product()]
                current=sellers.get(feed.source)
                if not current or (total,o.id)<(current[0],current[1].id):
                    sellers[feed.source]=(total,o,feed.captured)
    rows=[]
    for key,sellers in sorted(groups.items()):
        prices=sorted((total,name,o,ts) for name,(total,o,ts) in sellers.items())
        total,_,best,_=prices[0]
        platforms=[dict(name=name,id=o.id,total=amount,fee=o.fee_cny*q.adults,
                        difference=amount-total,captured=ts,expires=o.expires)
                   for amount,name,o,ts in prices]
        rows.append(dict(legs=[best.outbound,best.inbound],currency="CNY",total=str(total),
                         average=str(total//q.adults),duration=best.duration,bag=best.checked_bag,
                         expires=None,platforms=platforms,kg=best.bag_kg,refund=best.refund,
                         change=best.change,basis=best.fare_basis,rules=best.rules_id))
    rows.sort(key=lambda r:(r["duration"],int(r["total"])) if q.fastest else (int(r["total"]),r["duration"]))
    return dict(start=start,end=end,count=len(rows),offers=rows[:8],excluded=excluded,
                rejected=0,cached=False,captured=max(f.captured for f in feeds))


def market(q:MarketQuery,directory="",now=None):
    now=now or datetime.now(UTC)
    kind="snapshot" if directory else "sample"
    folder=Path(directory) if directory else ROOT/"market_samples"
    status,feeds=sources(folder,kind,now)
    if not feeds:
        raise ProviderError("没有可用的平台报价。请检查来源格式、环境及有效期。")
    if max(f.captured for f in feeds)-min(f.captured for f in feeds)>timedelta(minutes=15):
        raise ProviderError("平台采集时间相差超过 15 分钟，请更新快照后再比较")
    days=[]
    for n in range(-q.radius,q.radius+1):
        shift=timedelta(days=n)
        days.append(compare_day(q,q.start+shift,q.end+shift,feeds,now))
    return dict(provider="跨平台比价",source=kind,providers=status,days=days)
