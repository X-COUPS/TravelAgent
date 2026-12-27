"""仅输出已批准的声明与受控主题，内部原因和用户草稿留在审计中。"""
import re

TOPICS = (
    ("在职证明", "在职|雇主"),
    ("财力证明", "资金证明"),
    ("是否需要办理签证", "是否.*签证|免签"),
    ("护照有效期", "有效期|到期"),
    ("护照要求", "护照"),
    ("申请表填写要求", "申请表"),
    ("照片规格", "照片|ICAO"),
    ("保险保障范围", "保险|承保|遣返"),
    ("递交时间及预约安排", "预约|提前|不早于|出行前"),
    ("递交地点及领事管辖", "领事馆|使领馆|递交地"),
    ("出资及财力证明", "资助|父母|出资|财力|流水"),
    ("学生身份证明", "学生|研究生|在读"),
    ("住宿及行程证明", "住宿|机票|行程"),
    ("签证费用", "费用|签证费"),
    ("指纹采集安排", "指纹"),
)


def render(data, result, *, question="", format_kept=None, closing=None):
    """只从处置结果选取事实；问题只决定待确认事项的顺序。"""
    lines = []
    if format_kept:
        lines.extend(format_kept(result["kept"]))
    else:
        groups = {"materials": [], "procedures": []}
        for item in result["kept"]:
            refs = " ".join(f"[{sid}]" for sid in item.get("source_ids", [item["source_id"]]))
            groups[item["id"].split(".")[0]].append(f"- {item['name']} {refs}")
        for key, heading in (("materials", "本轮资料支持的材料要求"), ("procedures", "办理流程")):
            if groups[key]:
                lines.append(heading + "\n" + "\n".join(dict.fromkeys(groups[key])))

    refs = {}
    for item in result["reference"]:
        refs.setdefault(item["name"], {})[item["source_id"]] = None
    if refs:
        names = "、".join(name + " " + " ".join(f"[{k}]" for k in ids)
                         for name, ids in refs.items())
        lines.append(f"可以先对照这些材料类别整理手头的资料：{names}。\n"
                     "这些类别仅供参考，是否必交还要看个人申请清单。")

    topics = set()
    for key, _ in result["pending"]:
        section, pos = key.split(".")
        item = getattr(data.draft, section)[int(pos)]
        name = item if section == "unverified_items" else item.name
        title = next((title for title, pattern in TOPICS if re.search(pattern, name)), None)
        if title:
            topics.add(title)

    priority = []
    for title, pattern, guidance in (
        ("学生身份证明", "在读|研究生|学生", "学生身份证明：请核对是否接受学校开具的在读证明，以及对语言和出具日期有无要求。"),
        ("出资及财力证明", "父母|资助|出资", "出资及财力证明：请核对由谁提供财力证明，是否还需资助说明或亲属关系证明。"),
        ("在职证明", "在职|雇主", "在职证明：请核对证明应包含哪些信息、是否需要单位签章。"),
    ):
        if title in topics and re.search(pattern, question):
            priority.append("- " + guidance)
            topics.remove(title)
    if priority:
        lines.insert(0, "针对你提到的情况，建议先核对以下问题\n" + "\n".join(priority))
    elif "出资及财力证明" in topics and not re.search("自费|自行承担|自己出资|父母|资助", question):
        lines.append("这次旅行由你本人出资，还是由他人承担费用？这会影响需要核对谁的财力证明。")

    remaining = []
    for label, names in (
        ("申请资格", ["是否需要办理签证"]),
        ("材料细节", ["护照有效期", "护照要求", "申请表填写要求", "照片规格", "保险保障范围"]),
        ("个人材料", ["出资及财力证明", "学生身份证明", "在职证明", "财力证明", "住宿及行程证明"]),
        ("递交安排", ["递交时间及预约安排", "递交地点及领事管辖", "签证费用", "指纹采集安排"]),
    ):
        hits = [name for name in names if name in topics]
        if hits:
            remaining.append(f"- {label}：{'、'.join(hits)}")
    if remaining:
        lines.append("还需对照官方清单确认\n" + "\n".join(remaining))
    if not refs and not result["kept"]:
        lines.insert(0, "本轮资料不足以列出可靠清单，请向办理机构核对。")
    if any(reason == "复核未完成" for _, reason in result["pending"]):
        lines.append("部分要求复核未完成，暂未列为必交要求。")
    if result["blocked"]:
        lines.append("来源异常、证据冲突或不适用的内容已排除。")
    if refs:
        lines.append("方括号内的编号对应资料来源。仅提到某类材料，不能证明具体的数量、期限或格式。")
    lines.append(closing or "递交前，请按申请地和个人情况核对最新官方清单。")
    return "\n\n".join(lines)
