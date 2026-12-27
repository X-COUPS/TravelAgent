"""Read-only, opt-in Google Flights via SerpApi. Keep upstream tokens server-side."""
import json
import re
import secrets
import threading
import time
from datetime import date, datetime, timezone
from http.client import HTTPSConnection
from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator
from .flight_search import ProviderError

_lock = threading.Lock()
_cache = {}
_choices = {}
_remaining = 6
session_key = ""


def enabled():
    return bool(session_key)


class Lookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origin: str = Field(pattern="^[A-Z]{3}$")
    destination: str = Field(pattern="^[A-Z]{3}$")
    start: date
    end: date
    adults: int = Field(default=1, strict=True, ge=1, le=9)
    chat_id: str | None = Field(default=None, pattern="^[0-9a-f]{32}$")
    consent: StrictBool
    choice: str | None = Field(default=None, pattern="^[a-f0-9]{32}$")

    @model_validator(mode="after")
    def check(self):
        if not self.consent or self.origin == self.destination or not date.today() <= self.start < self.end:
            raise ValueError("invalid search")
        return self


def request(params):
    conn = HTTPSConnection("serpapi.com", timeout=15)
    try:
        conn.request("GET", "/search.json?" + urlencode(dict(params, api_key=session_key)))
        response = conn.getresponse()
        if response.status in (401, 403):
            raise ProviderError("授权失败，请在本机检查 SerpApi 配置。")
        if response.status == 429:
            raise ProviderError("SerpApi 额度不足或被限流。")
        if response.status != 200:
            raise ProviderError("供应商请求失败，请核对日期与机场代码。")
        return json.loads(response.read(4_000_001))
    finally:
        conn.close()


def leg(item, a, b, day):
    parts = item["flights"]
    if not 1 <= len(parts) <= 4 or item.get("separate_tickets"):
        raise ValueError
    lines = []
    previous = a
    for part in parts:
        dep, arr = part["departure_airport"], part["arrival_airport"]
        number = part["flight_number"].replace(" ", "")
        if (dep["id"] != previous or not re.fullmatch("[A-Z]{3}", arr["id"])
                or not re.fullmatch("[A-Z0-9]{2}[0-9]{1,4}", number)
                or part.get("travel_class") != "Economy"):
            raise ValueError
        stamps = [datetime.strptime(x["time"], "%Y-%m-%d %H:%M") for x in (dep, arr)]
        if not lines and stamps[0].date() != day:
            raise ValueError
        if lines and stamps[0] <= last:
            raise ValueError
        last = stamps[1]
        lines.append(f"{number}  {previous} {stamps[0]:%Y-%m-%d %H:%M} → {arr['id']} {last:%Y-%m-%d %H:%M}")
        previous = arr["id"]
    if previous != b:
        raise ValueError
    return tuple(lines)


def price(value):
    return type(value) is int and 0 < value < 100000000


def parse(data, q, key, selected, now):
    if data.get("error") or data["search_parameters"]["currency"] != "CNY":
        raise ProviderError("未取得可核对的人民币报价。")
    params = data["search_parameters"]
    if str(params.get("adults", 1)) != str(q.adults):
        raise ProviderError("供应商未确认查询人数，请重新核对。")
    for field, expected in [("departure_id", q.origin), ("arrival_id", q.destination),
                            ("outbound_date", q.start), ("return_date", q.end), ("type", 1)]:
        if field in params and str(params[field]) != str(expected):
            raise ProviderError("报价与本次查询不符。")
    routes = [(q.origin, q.destination, q.start), (q.destination, q.origin, q.end)]
    rows = []
    stage = len(selected)
    if stage == 2:
        pinned = data.get("selected_flights", [])
        if len(pinned) != 2 or any(leg(p, *r) != s for p, r, s in zip(pinned, routes, selected)):
            raise ProviderError("无法核实选定的往返航段，已停止展示卖家报价。")
        for item in data.get("booking_options", [])[:100]:
            if not isinstance(item, dict) or not isinstance(item.get("together"), dict):
                continue
            option = item.get("together") or {}
            name = option.get("book_with")
            if (not item.get("separate_tickets") and price(option.get("price"))
                    and isinstance(name, str) and 0 < len(name) <= 80
                    and session_key not in name):
                rows.append(dict(seller=name, price=option["price"]))
    else:
        field = ("departure_token", "booking_token")[stage]
        seen = set()
        for item in (data.get("best_flights", []) + data.get("other_flights", []))[:100]:
            try:
                lines = leg(item, *routes[stage])
                token = item[field]
                if not isinstance(token, str) or not 0 < len(token) <= 10000 or not price(item["price"]):
                    continue
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
            if token in seen:
                continue
            seen.add(token)
            duration = item.get("total_duration")
            if type(duration) is not int or not 0 < duration <= 10080:
                duration = None
            choice = secrets.token_hex(16)
            _choices[choice] = (now + 300, key, selected + (lines,), {field: token})
            rows.append(dict(lines=lines, price=item["price"], choice=choice, duration=duration))
        rows.sort(key=lambda row: row["price"])
    insight = None
    raw = data.get("price_insights")
    if stage == 0 and q.adults == 1 and isinstance(raw, dict):
        bounds = raw.get("typical_price_range")
        if (isinstance(bounds, list) and len(bounds) == 2 and all(map(price, bounds))
                and bounds[0] <= bounds[1] and price(raw.get("lowest_price"))):
            insight = dict(low= bounds[0], high=bounds[1], lowest=raw["lowest_price"])
    return dict(stage=stage, selected=selected, rows=rows, adults=q.adults, insight=insight,
                received=datetime.now(timezone.utc).isoformat())


def search(q, owner):
    global _remaining
    if not enabled():
        raise ProviderError("请先在服务器启用 SerpApi。")
    if not _lock.acquire(False):
        raise ProviderError("正在查询，请稍后再试。")
    try:
        now = time.monotonic()
        for table in (_choices, _cache):
            for k in list(table):
                if table[k][0] <= now:
                    del table[k]
        key = (owner, q.chat_id, q.origin, q.destination, q.start, q.end, q.adults)
        selected, extra = (), {}
        if q.choice:
            entry = _choices.get(q.choice)
            if not entry or entry[1] != key:
                raise ProviderError("选择已过期或路线发生变化，请重新搜索。")
            selected, extra = entry[2:]
        cache_key = (key, q.choice)
        if cache_key in _cache:
            return dict(_cache[cache_key][1], cached=True, remaining=_remaining)
        if _remaining <= 0:
            raise ProviderError("本次服务启动的 6 次请求上限已用完。")
        _remaining -= 1
        data = request(dict(engine="google_flights", departure_id=q.origin, arrival_id=q.destination,
                            outbound_date=q.start, return_date=q.end, type=1, adults=q.adults,
                            currency="CNY", hl="en", travel_class=1, **extra))
        result = parse(data, q, key, selected, now)
        if result["stage"] == 2 and q.chat_id:
            for row in result["rows"]:
                row["ref"] = secrets.token_hex(16)
        _cache[cache_key] = (time.monotonic() + 180, result)
        return dict(result, cached=False, remaining=_remaining)
    except ProviderError:
        raise
    except Exception:
        raise ProviderError("请求超时或数据格式异常，未展示未核实结果。") from None
    finally:
        _lock.release()

def snapshot_for(owner, chat_id, ref):
    # Accept only a server-generated reference, never browser-supplied fares.
    if not _lock.acquire(False):
        raise ProviderError("航班查询中，请稍后再保存。")
    try:
        for (key, _), (expiry, result) in _cache.items():
            if key[:2] != (owner, chat_id) or result["stage"] != 2 or expiry <= time.monotonic():
                continue
            for row in result["rows"]:
                if row.get("ref") == ref:
                    return dict(id=ref, origin=key[2], destination=key[3],
                                start=str(key[4]), end=str(key[5]), adults=key[6],
                                legs=[list(leg) for leg in result["selected"]],
                                seller=row["seller"], price=row["price"],
                                received=result["received"])
        raise ProviderError("报价已过期或不属于本会话，请重新查询。")
    finally:
        _lock.release()
