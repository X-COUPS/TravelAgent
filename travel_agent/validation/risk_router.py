"""签证草稿逐条分流。仅决定是否送审，不发布答案，不调用模型。"""
from dataclasses import dataclass
from typing import Literal
import re

from .checks import check_draft
from .schemas import ValidationInput

RULES = {
    "数字或数量": r"\d|[一二三四五六七八九十百千万两半]+\s*(?:寸|份|张|天|日|周|个月|月|年|元|万|毫米)",
    "强制或豁免": r"必须|仅限|无需|不得|豁免|免交|至少|禁止|不必|不接受|只接受|所有|一律|\b(?:must|exempt|required)\b",
    "照片规格": r"寸|毫米|\bmm\b|[白蓝红灰黑]底|底色|背景色|[白蓝红灰黑]色背景|像素|尺寸|规格",
    "身份条件": r"学生|研究生|在读|退休|在职|未成年|自由职业|无业",
    "个性化入口": r"visa\s*wizard|签证助手",
    "费用": r"费用|签证费|服务费|手续费|免费",
    "标准及承保范围": r"(?i:\bICAO\b)|标准|承保|涵盖|遣返|保障范围",
    "管辖和申请条件": r"领事馆|使领馆|管辖|仅访问|预约|免签|若|除非|不需要",
    "流程": r"指纹|采集生物|现场递交",
}


@dataclass(frozen=True)
class Decision:
    section: str
    index: int
    route: Literal["hold", "review", "no_trigger"]
    reasons: tuple[str, ...]


def route_claims(data: ValidationInput) -> list[Decision]:
    """按位置关联原始条目。空结果表示没有候选条目，待核实事项保留在原草稿。"""
    blocked = {issue.path.rsplit(".", 2)[0] for issue in check_draft(data)}
    decisions = []
    for section in ("materials", "procedures"):
        for i, claim in enumerate(getattr(data.draft, section)):
            errors = []
            if f"{section}.{i}" in blocked:
                errors.append("unknown_source")
            if section == "materials" and claim.name in {"采集指纹", "指纹采集", "现场递交"}:
                errors.append("procedure_in_materials")
            if errors:
                decisions.append(Decision(section, i, "hold", tuple(errors)))
                continue
            hits = tuple(label for label, pattern in RULES.items()
                         if re.search(pattern, claim.name, re.I))
            decisions.append(Decision(section, i, "review" if hits else "no_trigger", hits))
    return decisions
