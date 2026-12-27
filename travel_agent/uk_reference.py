"""独立英国历史资料检索。只能用于查找待核实主题及来源链接。"""
import argparse
import json
from pathlib import Path
import re

DATA = Path(__file__).resolve().parents[1] / "rag_lab/uk_reference.json"
ROUTES = ("standard_visitor", "student", "skilled_worker", "graduate")
TERMS = {
    "资金|财力|流水|余额|存款|费用": "funds financial",
    "父母|出资|资助|担保": "sponsor sponsorship",
    "护照": "passport", "翻译": "translation", "回国|约束力": "ties leave",
    "旅行目的|访问目的": "purpose", "肺结核": "tuberculosis",
    "英语|语言": "english", "工资|薪资": "salary", "技能": "skill",
    "课程|录取": "course cas", "毕业|学历": "qualification completed",
    "居留": "permission",
}


def retrieve_uk_reference(question, *, country, route, limit=4):
    if country != "GB" or route not in ROUTES or type(limit) is not int or limit < 1:
        return []
    tokens = set(re.findall(r"[a-z]{3,}", question.lower())) - {"the", "for", "and", "visa"}
    for pattern, aliases in TERMS.items():
        if re.search(pattern, question):
            tokens.update(aliases.split())
    hits = []
    for row in json.loads(DATA.read_text(encoding="utf8")):
        if row["country"] != country or row["route"] != route:
            continue
        def words(value):
            return set(re.findall("[a-z]+", value.lower()))
        score = 3 * len(tokens & words(row["key"])) + len(tokens & words(row["title"] + " " + row["text"]))
        if score:
            hits.append(dict(row, score=score, kind="historical_summary", policy_verified=False))
    return sorted(hits, key=lambda hit: -hit["score"])[:limit]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("route", choices=ROUTES)
    parser.add_argument("question")
    args = parser.parse_args()
    hits = retrieve_uk_reference(args.question, country="GB", route=args.route)
    print("英国历史摘要，仅供定位资料，非官网逐字引文或当前申请要求。")
    if not hits:
        print("该签证类型下未找到匹配主题。")
    for hit in hits:
        print(f"- {hit['title']}（{hit['retrieved_on'] or '日期未知'}）\n  {hit['text']}\n  {hit['url']}")
