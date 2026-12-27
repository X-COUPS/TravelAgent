"""将当轮需求映射到固定主题。原话、个人信息和模型提供的网址不进入搜索词。"""
import re

FOCUS = {
    "student": ("在读|研究生|学生|学籍|student|enrolment", "学生 在读证明 student"),
    "sponsor": ("父母|资助|出资|担保|sponsor", "资助 sponsor"),
    "funds": ("流水|资金|存款|财力|余额|bank statement|funds", "银行流水 financial means"),
    "employment": ("在职|工作证明|雇主|employment", "在职证明 employment"),
    "stay": ("住宿|酒店|accommodation|hotel", "住宿证明 accommodation"),
    "transport": ("机票|往返|航班|flight|return ticket", "往返机票 return ticket"),
    "insurance": ("保险|insurance", "医疗保险 insurance"),
    "photo": ("照片|相片|photo", "照片 photo"),
    "passport": ("护照有效|护照到期|passport validity", "护照有效期 passport"),
}


def focused_question(messages, topic, default):
    text = next((m.content for m in reversed(messages) if getattr(m, "type", None) == "human"), "")
    if topic not in ("materials", "general") or not isinstance(text, str):
        return default
    terms = [value for pattern, value in FOCUS.values() if re.search(pattern, text, re.I)]
    return "签证申请材料 " + " ".join(terms) if terms else default


def focus_ids(question):
    return tuple(k for k, (_, term) in FOCUS.items() if term in question)
