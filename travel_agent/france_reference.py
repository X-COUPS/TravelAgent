"""Pinned historical navigation for France. Never treated as a personal checklist."""
from datetime import date
from hashlib import sha256
import re

from .schengen_rag import ROOT
from .visa_sources import CHINA_ANNEX_URL

ANNEX = "13f0fdd5f4757ea4346f685f650e2e0dbed4654179f610dced9a04404da17deb"
REGION = "18a93f99b2c3a0159e5be8e45d06255bbd1374caa05180e633ceea82efbf1908"
WIZARD = "https://france-visas.gouv.fr/en/visa-wizard"
SOURCES = {
    "fr_china": (ROOT.parent/"seed/fr_china.txt", REGION, "2026-12-01",
                 "https://france-visas.gouv.fr/zh/chine", "mainland_china","FR"),
    "eu_cn_6135": (ROOT/"snapshots"/(ANNEX+".txt"), ANNEX, "2026-12-19",
                   CHINA_ANNEX_URL, "china_harmonized","EU"),
}


def attach(question, docs, mapping):
    if re.search("香港|澳门|台湾|境外|海外|留学|探亲|商务|长期|工作签",question):
        return {}
    focus = question.split("不补全未知条件：")[-1]
    if not re.search("流程|材料|清单|流水|财力|资金|对账单|住宿|酒店|机票|航班|交通|在职证明|户口|行程证明",focus):
        return {}
    if re.search("费用|签证费|多少钱|预约|时长|出签|多久|免签|有效期|最新|现在|目前|当前|实时",focus):
        return {}
    rejected = {}
    for key,(path,digest,day,url,scope,country) in SOURCES.items():
        if focus=="办理流程" and scope!="mainland_china":
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            rejected[key] = "unavailable"
            continue
        if sha256(raw).hexdigest()!=digest:
            rejected[key] = "digest_mismatch"
            continue
        if date.fromisoformat(day)>date.today():
            rejected[key] = "future_snapshot"
            continue
        sid = "L"+str(len(docs)+1)
        mapping[sid] = key
        docs[sid] = dict(url=url,scope=scope,country=country,date=day,text=raw.decode(),
                         verified_snapshot=True,excerpt_only=scope=="china_harmonized")
    return rejected


def guide(docs, question, profile, matches=(), report=None):
    details = {m.rule.key:m.rule.claim() for m in matches}
    scopes = {d["scope"]:sid for sid,d in docs.items() if sid.startswith("L") and d.get("verified_snapshot")}
    annex = scopes.get("china_harmonized")
    region = scopes.get("mainland_china")
    if not (annex or region):
        return []
    lines = ["尚未完成个人材料核对。以下历史资料不能确认法国当前的个人要求。"]
    if report is not None:
        report.wizard=WIZARD
        if not region:
            report.warnings.append("缺少法国在华地区资料，统一附件不能替代法国个人清单。")
        if not annex and "办理流程" not in question:
            report.warnings.append("未取得中国递交统一附件，地区指引不等于材料清单。")
    if annex:
        def material(name,detail=""):
            if report is not None:
                report.add(name+detail,[annex],locator=True)
            lines.append(f"- {name} [{annex}]"+detail)
        lines.append(f"中国递交统一材料 · 欧委会 C(2024) 6135（2024-09-11）摘录 [{annex}]")
        focus = question.split("不补全未知条件：")[-1]
        broad = re.search("材料|清单",focus)
        for pattern,label,key in (
            ("户口","户口簿（Hukou）",""),
            ("流水|财力|资金|对账单","银行对账单（bank statements）","cn.bank"),
            ("机票|航班|交通","往返机票预订（Flight reservation）","cn.flight"),
            ("住宿|酒店","住宿证明（Proof of accommodation）","cn.stay"),
            ("行程证明","旅行计划（Travel program）",""),
        ):
            if broad or re.search(pattern,focus):
                material(label," "+details[key] if key in details else "")
        profile = profile or {}
        if broad or re.search("流水|财力|资金|对账单|在职证明",focus):
            identity = {"在职":"单位营业执照和雇主信（For employees）",
                        "退休":"养老金或其他固定收入证明（For retired persons）"}.get(profile.get("occupation"))
            if "cn.employee" in details:
                material(f"{details['cn.employee']}")
            elif "cn.retired" in details:
                material(f"{details['cn.retired']}")
            elif identity:
                material(f"按你的身份可查找：{identity}")
            elif "在职证明" in focus:
                material(f"在职人员条目：雇主信（For employees）")
            if profile.get("age")=="未成年":
                material(f"未成年人条目：学校证明与监护关系（Minors）")
        lines.append("以上仅列出通用和个人旅游章节的查找线索，未列出所有条件或例外。")
    if (profile or {}).get("funding")=="父母出资" and re.search("材料|清单|资金|财力|流水|出资|资助",question.split("不补全未知条件：")[-1]):
        advice="父母出资时，本轮资料不能确认父母流水能否替代本人流水。请在个人清单中核对由谁提供账户证明、是否需要资助声明及亲属关系证明。"
        lines.append(advice)
        if report is not None:
            report.guidance.append(advice)
    if region:
        wizard = details.get("fr.wizard","签证助手会根据个人情况和签证类型生成证明文件清单。")
        if report is not None:
            report.add(wizard,[region],procedure=True,locator=True)
        lines.append(f"法国在华递交指引 [{region}] {wizard}")
        for key in ("fr.account","fr.appointment","fr.notice","fr.submission"):
            if key in details:
                if report is not None:
                    report.add(details[key],[region],procedure=True,locator=True)
                lines.append(f"- {details[key]} [{region}]")
    lines.append("下一步：用实际申请条件生成个人清单，逐项核对。France-Visas 签证助手（入口，本轮未读取） "+WIZARD)
    return lines
