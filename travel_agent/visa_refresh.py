"""Explicit, read-only Web check. No user input is sent to an external site."""
from datetime import datetime, timezone
import re
from . import visa_sources
from .visa_report import VisaReport
from .visa_trace import measured, record

QUERY="联网核对签证费用和办理时间"


def eu_reference(text,age):
    # Match complete clauses plus exceptions. Never reuse amounts from an earlier page.
    flat=" ".join(text.split())
    cost=re.search(r"How much does a visa cost\? EUR ([1-9]\d{0,2}) for adults EUR ",flat)
    period=re.search(r"The normal processing time for a visa application is (\d{1,3}) days ?\. "
                     r"This period may be extended to up to (\d{1,3}) days if a more detailed "
                     r"examination of the application and/or additional documents are required\.",flat)
    lines=[]
    if age!="成年":
        lines.append("年龄类别未确认为成人，请另行核对对应收费标准。")
    elif (cost and "The visa fee can be waived for specific categories of applicants." in flat
            and "An additional fee may apply if you go through visa service centres" in flat):
        lines.append(f"成人一般签证费 {cost[1]} 欧元。部分申请人可能适用其他标准或减免，签证中心可能另收服务费。")
    else:
        lines.append("未能核实成人一般签证费。")
    if period and 0<int(period[1])<=int(period[2]):
        lines.append(f"一般审理时间为 {period[1]} 天，详细审查或补交资料时可延长至 {period[2]} 天。不能据此承诺出签日期。")
    else:
        lines.append("未能核实一般审理时间。")
    return lines


def check(profile):
    report=VisaReport(country=profile.destination)
    lines=["**申根短期旅游 · 官网核对**（不代表个人应缴总额或当地出签承诺）"]
    sources=[("eu_schengen","EU","general","申根通用")]
    if profile.destination=="FR" and profile.application=="中国大陆":
        sources.append(("france_china","FR","mainland_china","法国在华递交"))
    else:
        lines.append("本次只查询欧盟通用页面，未核对当地收费和预约情况。")
    failed=[]
    stamp=datetime.now(timezone.utc).date().isoformat()
    for key,code,scope,label in sources:
        url=visa_sources.SOURCES[key]["url"]
        try:
            result=measured("refresh."+key,visa_sources.fetch,key)
            data=result.get("data") or {}
            text=data.get("text","")
            ok=(result["status"]=="ok" and data.get("source_identity_checked") is True
                and data.get("truncated") is False and isinstance(text,str) and bool(text.strip()))
        except Exception:
            ok,data=False,{}
        date=stamp if ok else None
        sid=("W" if ok else "N")+str(len(report.sources)+1)
        report.source(sid,dict(country=code,scope=scope,url=url,date=date,navigation_only=not ok))
        if not ok:
            failed.append(key)
            status=data.get("http_status")
            reason=f"（HTTP {status}）" if status in (401,403,429) else ""
            lines.insert(1,f"**{label}页面未能完整读取{reason}**（{stamp} UTC），请手动核对。")
        else:
            lines.append(f"{label} · 读取日期 {date}（UTC）")
            if code=="EU":
                lines.extend(eu_reference(text,profile.age))
            else:
                lines.append("已读取地区指引，未核实当地服务费、预约或个人办理周期。")
        lines.append(f"[打开{label}官方页面]({url})")
    record(worker="official_refresh",sources=[k for k,*_ in sources],refresh_failures=failed,
           outcome="unavailable" if len(failed)==len(sources) else "partial" if failed else "retrieved")
    return "\n\n".join(lines),report.model_dump(mode="json")
