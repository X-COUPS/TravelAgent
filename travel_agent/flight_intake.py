"""Read-only flight search drafts for the web chat."""
import re
from datetime import date

from . import turn_rules
from .travel_context import TravelContext

AIRPORTS = {
    "北京": ["PEK", "PKX"], "上海": ["PVG", "SHA"], "广州": ["CAN"],
    "深圳": ["SZX"], "香港": ["HKG"], "巴黎": ["CDG", "ORY"],
    "里昂": ["LYS"], "阿姆斯特丹": ["AMS"], "法兰克福": ["FRA"],
    "伦敦": ["LHR"], "罗马": ["FCO"],
}
CODES = {city: [code] for city, code in [
    ("北京首都", "PEK"), ("北京大兴", "PKX"), ("上海浦东", "PVG"),
    ("上海虹桥", "SHA"), ("巴黎戴高乐", "CDG"), ("巴黎奥利", "ORY")]}
PLACES = {**AIRPORTS, **CODES}
PLACE = "|".join(sorted(PLACES, key=len, reverse=True)) + r"|(?<![a-zA-Z])[A-Z]{3}(?![a-zA-Z])"
DATE = r"(?<!\d)(\d{4})[-年/](\d{1,2})[-月/](\d{1,2})日?(?!\d)"


def wants_search(text):
    if text.startswith("/") or re.search("签证|护照|材料|拒签|预订单|行程单|退票|改签|取消|不需要查|别查|暂不查|不想查|不要查|不用查|不用买|不查|模拟|单程|儿童|小孩|婴儿", text):
        return False
    if re.search("修改|设置|调整|更改|更新",text) and not re.search("查|比价|搜索",text):
        return False
    return bool(re.search("机票|航班|票价", text) and
                re.search("查|搜索|帮我找|比价|多少钱|价格|便宜|推荐|往返|票价|哪班", text))


def draft(text, trip):
    values = TravelContext.model_validate(trip)
    fields = dict(start="", end="", origin=[], destination=[], adults="", budget="")
    caution = []
    places = re.findall(PLACE, text.upper())
    ambiguous = re.search(turn_rules.MAYBE + "|或者|还是|不去|不从|不飞|改去|不要去", text)
    if not ambiguous:
        if len(places) == 2 and not re.search("途经|经停|(?:在|经由).{1,10}(?:转机|中转)", text):
            match = re.search(rf"({PLACE})\s*(?:出发)?\s*(?:飞往|飞|到|去|至|→|[-—>]+)\s*({PLACE})", text.upper())
            if match and match[1] != match[2]:
                for key, place in zip(("origin","destination"), match.groups()):
                    fields[key] = PLACES.get(place, [place])
        elif len(places) == 1 and re.search(rf"(?:去|到|飞往|飞)\s*(?:{PLACE})", text.upper()) and "从" not in text:
            fields["destination"] = PLACES.get(places[0], [places[0]])
            fields["origin"] = PLACES.get(values.origin, [])
        if not places and not re.search("从|到|去|飞往", text):
            fields["origin"] = PLACES.get(values.origin, [])
        dates = re.findall(DATE, text)
        try:
            if len(dates)==2 and not re.search("返程.*出发|回程.*出发",text):
                start,end = [date(*map(int,d)) for d in dates]
                if start < end:
                    fields.update(start=start.isoformat(), end=end.isoformat())
            elif not dates and not re.search(r"月|日|明天|后天|周|假期|明年|\d[./-]\d|五一|国庆|春节",text):
                fields.update(start=str(values.departure or ""),end=str(values.return_date or ""))
            elif len(dates)==1:
                v=TravelContext().update(text)
                fields.update(start=str(v.departure or ""),end=str(v.return_date or ""))
        except ValueError:
            caution.append("日期需要重新核对")
        people = re.findall(rf"(?<!\d)(\d+|{turn_rules.CN})\s*(?:个|位)?(?:成人|大人|人)",text)
        try:
            n = turn_rules.number(people[0]) if len(people)==1 else values.travelers if not people else None
            if n and 1<=n<=9:
                fields["adults"]=str(n)
        except ValueError:
            pass
        try:
            amount = turn_rules.budgets(text).get("flight_budget_cny")
            if amount is None and not re.search("预算|元|万|以内|上限|不限",text):
                amount=values.flight_budget_cny
            if amount and amount<=100000000:
                fields["budget"]=str(amount)
        except ValueError:
            caution.append("机票预算需要确认")
    else:
        caution.append("有条件或备选方案，请先确定本次查询条件")
    if re.search("转机|中转|经停|直飞|托运|商务舱|头等舱",text):
        caution.append("请自行核对中转、舱位和行李要求")
    need = [title for key,title in (("origin","出发机场"),("destination","到达机场"),
            ("start","去程日期"),("end","返程日期"),("adults","成人人数"))
            if not fields[key] or (isinstance(fields[key],list) and len(fields[key])>1)]
    parts = ["已整理往返机票查询条件，尚未联网或修改行程。"]
    if need:
        parts.append("请在下方确认" + "、".join(need) + "。")
    parts.extend(x+"。" for x in caution)
    return fields, "\n\n".join(parts)

def asks_saved(text):
    return (not text.startswith("/") and not re.search("签证|材料|护照|酒店|删除|移除|清空",text)
            and bool(re.search(r"(?:已存|保存|收藏|备选).{0,10}(?:航班|机票)|(?:机票|航班).{0,10}(?:备选|收藏|已保存)",text)))


def summarize(saved):
    from collections import defaultdict
    from datetime import datetime, timedelta
    if not saved:
        return "本会话还没有航班备选。查看卖家报价后，点击“加入备选”即可保存。"
    groups=defaultdict(list)
    for item in saved:
        groups[(item["adults"],tuple(map(tuple,item["legs"])))].append(item)
    output=["**已保存的航班备选** · 历史参考价，未重新联网核价。"]
    for i,((adults,legs),items) in enumerate(groups.items(),1):
        output.append(f"**方案 {i} · {adults} 位成人**")
        for tag,leg in zip(("去程","返程"),legs):
            output.append(tag+" "+" / ".join(leg))
        times=[]
        prices=[]
        for item in items:
            when=datetime.fromisoformat(item["received"])
            times.append(when)
            prices.append(item["price"])
            seller=re.sub(r"[^\w .一-龥-]"," ",item["seller"])
            output.append(f"- {seller} · ¥{item['price']} · {when:%Y-%m-%d %H:%M} UTC")
        if adults>1:
            output.append("多人报价口径待核实，暂不计算价差。")
        elif max(times)-min(times)>timedelta(minutes=15):
            output.append("采集时间相差超过 15 分钟，请重新查询后再比较。")
        elif len(set(x["seller"].casefold() for x in items))>1:
            output.append(f"同航段已存报价范围 ¥{min(prices)} 至 ¥{max(prices)}，相差 ¥{max(prices)-min(prices)}。")
    output.append("不同航段分开展示。行李、退改与附加费尚未核实，不能据此认定同票最低价。")
    return "\n".join(output)

def followup(text, previous):
    """Only continue the immediately preceding flight draft, never update the trip."""
    from datetime import timedelta
    if not previous:
        return None
    value = re.sub(r"\s+", "", text).strip("。！")
    updates = {}
    if re.fullmatch("只看直飞|只要直飞|不要转机|只看单航段", value):
        updates = dict(stops=0)
        note = "只显示单航段选项。是否有经停还需核实。"
    elif value in ("允许转机","不限转机","取消直飞限制"):
        updates = dict(stops=3)
        note = "恢复显示每程最多转机 3 次的选项。"
    elif value in ("再便宜一点","再便宜点","便宜优先","最低价优先","按价格排序","最快优先","按时长排序"):
        fast = value in ("最快优先","按时长排序")
        updates = dict(fast=fast)
        note = "按本程用时排序。" if fast else "按参考价从低到高排序，已有结果不变。"
    elif re.fullmatch(r"(?:机票预算|票价上限)(?:改为|改成|控制在|调到)?[1-9]\d{0,7}元?(?:以内)?",value):
        updates = dict(budget=re.search(r"\d+",value)[0])
        note = "已调整单人票价筛选，多人价格口径待核实。"
    elif value in ("换成明天","改成明天","明天出发","改到明天","改成明天出发"):
        start = date.today()+timedelta(days=1)
        updates = dict(start=str(start))
        if previous.get("end") and previous["end"]<=str(start):
            updates["end"]=""
        note = "去程改到 "+str(start)+"，请核对返程日期后重新搜索。"
    elif re.fullmatch(r"(?:换成|改成|改为)[1-9一二两三四五六七八九](?:位成人|个成人|个人|人)",value):
        updates = dict(adults=str(turn_rules.number(value[2])))
        note = "请确认成人人数并重新搜索。"
    else:
        return None
    return dict(previous, **updates, edits=list(updates)), note+" 本轮未联网，也未修改正式行程。"
