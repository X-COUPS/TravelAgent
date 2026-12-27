"""ADR-004 离线实验。所有结果均未经过语义或政策核实。"""
import re
from visa_output import check, VisaAnswer

COMMON = {
    '数字或数量': r'\d|[一二三四五六七八九十百千万两半]+\s*(?:寸|份|张|天|日|周|个月|月|年|元|万|毫米)',
    '强制或豁免': r'必须|仅限|无需|不得|豁免|免交|至少|禁止|不必|\b(?:must|exempt)\b',
}
VISA = {
    '照片规格': r'寸|毫米|\bmm\b|白底|蓝底|白色背景|像素|尺寸',
    '身份条件': r'学生|研究生|退休|在职|未成年|自由职业|无业',
    '个性化清单入口': r'visa\s*wizard|签证助手',
}

def route(raw_json, evidence):
    # evidence 只放本轮可引用的正文，键是引用编号。
    sources = {k:v for k,v in evidence.items() if isinstance(v,str) and v.strip()}
    issues = check(raw_json, sources)
    if issues:
        return {'route':'repair', 'issues':issues, 'review':[]}
    answer = VisaAnswer.model_validate_json(raw_json)
    review = []
    count = 0
    for section in ('materials', 'procedures'):
        for item in getattr(answer, section):
            count += 1
            reasons = [name for name, pattern in {**COMMON, **VISA}.items()
                       if re.search(pattern, item.name, re.I)]
            if reasons:
                review.append({'claim':item.name, 'reasons':reasons,
                               'evidence':{k:sources[k] for k in item.source_ids}})
    decision = 'review' if review else ('no_trigger' if count else 'insufficient_evidence')
    return {'route':decision, 'review':review, 'unverified_items':answer.unverified_items}
