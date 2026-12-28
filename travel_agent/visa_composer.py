"""Presentation for Schengen consultations. No model calls or new policy claims."""
import re

from .snapshot_topics import topics
from .validation.repair import CATEGORIES


def group(name):
    for heading, pattern in (
        ("身份与资金", "在职|在读|学生|雇主|资助|出资|财力|流水|银行|资金|退休|未成年"),
        ("行程与保障", "行程|酒店|住宿|机票|交通|保险"),
        ("基础材料", "护照|照片|申请表|签证表"),
    ):
        if re.search(pattern, name):
            return heading
    return "其他事项"


def sections(rows):
    groups = {}
    for heading, line in rows:
        groups.setdefault(heading, {})[line] = None
    return [heading+"\n"+"\n".join(groups[heading])
            for heading in ("基础材料","身份与资金","行程与保障","其他事项","办理流程")
            if heading in groups]


def approved(items, historical=False):
    rows = []
    for item in items:
        name = item["name"]
        heading = "办理流程" if item["id"].startswith("procedures.") else group(name)
        refs = " ".join(f"[{sid}]" for sid in item.get("source_ids") or [item["source_id"]])
        rows.append((heading, f"- {name} {refs}"))
    if not rows:
        return []
    if len(rows)==1 and not historical:
        return [rows[0][1][2:]]
    title = ("历史清单中复核通过的材料类别（不代表必交）" if historical
             else "本轮资料支持的内容")
    return [title, *sections(rows)]


def clause_guidance(profile, kept):
    profile = profile or {}
    lines = []
    if any(m.rule.source=="CN-annex" for m in kept):
        lines.append("中国统一附件只提供共通参考，本轮未核实法国针对你的个人材料清单。")
    topics = set(profile.get("topics") or ())
    if topics & {"资金","财力证明","银行流水"}:
        if profile.get("funding") in ("父母出资","他人资助") and not any(m.rule.solo_minor for m in kept):
            lines.append("本轮未核实资助人的流水能否替代申请人本人的流水，请先向受理机构确认。")
        if profile.get("occupation")=="无业" and profile.get("destination")=="NO" and profile.get("marital") not in ("已婚","未婚"):
            lines.append("请按实际婚姻状况核对无业申请人的资金证明，系统尚未确认你适用哪一类。")
    lines.append(next_step(profile))
    return lines


def next_step(profile):
    profile = profile or {}
    checks = []
    if set(profile.get("topics") or ()) & {"资金","财力证明","银行流水"}:
        questions = {
            "父母出资":"需要父亲、母亲还是双方的流水？是否需要出资声明，由谁签署？",
            "他人资助":"需要谁的流水？是否需要资助关系证明和出资声明？",
            "自费":"接受哪些账户类型？",
        }
        detail = questions.get(profile.get("funding"),"需要谁的资金证明？")
        if profile.get("age")=="未成年" and profile.get("alone") is True:
            detail += "请另行核对独自出行的监护和出行同意手续。"
        return "下一步：对照最新个人清单确认流水覆盖的月份。"+detail
    if profile.get("age")=="未成年":
        checks.append("未成年人的同行和监护条件")
    occupation = profile.get("occupation")
    if occupation:
        checks.append(f"适用于{occupation}申请人的证明要求")
    if profile.get("funding") in ("父母出资","他人资助"):
        checks.append("由谁提供资金证明")
    if checks:
        return "下一步：请在最新个人清单中核对"+"、".join(checks)+"。"
    return "下一步：请按递交地和个人身份核对最新官方清单，再决定要准备哪些材料。"


def guide(historical, question, profile, *, has_details=False, report=None, covered=()):
    """Show only literal lookup topics with their own source and locator."""
    focus = "、".join((profile or {}).get("topics",())) or question
    selected = [name for name,pattern in (("医疗保险","保险"),("住宿证明","住宿|酒店"),
                ("签证照片","照片"),("交通预订","机票|交通|航班"),("护照","护照要求|护照规格"),
                ("财力证明","资金|流水|财力|对账单")) if re.search(pattern,focus)]
    rows = []
    for sid, doc in historical.items():
        for name in topics(doc):
            if selected and name not in selected and not re.search("材料|清单",focus):
                continue
            match = re.search(CATEGORIES[name],doc["text"],re.I)
            topic={"医疗保险":"保险","住宿证明":"住宿","交通预订":"交通","签证照片":"照片",
                   "财力证明":"资金"}.get(name,name)
            if report is not None and (sid,topic) not in covered:
                report.add(name,[sid],locator=True)
            rows.append((group(name),f"- {name} [{sid}] · 搜索“{match.group()}”"))
    if not rows:
        if has_details:
            return ["尚未完成个人材料核对。", next_step(profile)]
        return ["这份历史清单中没有定位到对应主题，尚未完成个人材料核对。"]
    return ["以下是原文检索线索（不代表必交），尚未完成个人材料核对。",
            *sections(rows),next_step(profile)]


def navigation(question, docs, code):
    if not docs:
        return "本轮没有找到可用资料，请直接向递交地领事机构核对。"
    if "办理流程" in question:
        return "目前没有可核实的完整办理流程。请在官方来源中核对申请入口、预约、递交与领取方式。"
    if re.search("预约",question):
        return "尚未确认当前预约入口或余位，请在对应领事机构官网核对预约渠道。"
    if re.search("费用|多少钱|签证费",question):
        return "本轮未核实最新费用，请核对递交机构公布的收费项目和金额。"
    if re.search("多久|出签|时长",question):
        return "本轮未核实办理时间，请核对递交机构最新公布的办理周期。"
    if not any(d["country"]==code and d["scope"]=="china_tourism" for d in docs.values()):
        return "本轮缺少该国在中国递交的旅游专属清单，不能据此列出完整材料。"
    return "请打开下方官方清单，核对适用于你的材料。"
