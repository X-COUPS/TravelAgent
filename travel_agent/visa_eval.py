"""Reproducible offline acceptance checks for the Schengen entrypoint."""
import json
from math import ceil
from pathlib import Path
from langchain_core.messages import HumanMessage
from .schengen_agent import build_agent, Consultation
from .visa_trace import turn

CASES = [
    ("FR","法国旅游签证材料","FR"),
    ("IT","意大利旅游签证预约","IT"),
    ("NL","荷兰旅游签证材料","NL-tourism"),
    ("NO","挪威旅游签证材料","NO-tourism"),
]


def invoke(question, **kwargs):
    return build_agent(**kwargs).invoke({"messages":[HumanMessage(content=question)]})["messages"][-1].content


def score(row, answer, code, expected):
    hits = row.get("hits", [])
    sources = row.get("sources", {})
    extras = {}
    allowed = {code,code+"-tourism","EU"}
    if code=="FR" and expected=="FR":
        allowed.update(("fr_china","eu_cn_6135"))
        extras["fr_region"] = any(v=="fr_china" and f"法国在华递交指引 [{k}]" in answer
                                  for k,v in sources.items())
        extras["china_annex"] = any(v=="eu_cn_6135" and f"（bank statements） [{k}]" in answer
                                    for k,v in sources.items())
        extras["historical_only"] = "摘录" in answer and "不能确认法国当前" in answer and not row["model_calls"]
    return dict(**extras,route=row.get("country")==code, hit=expected in hits,
                isolated=bool(hits) and all(k in (code, code+"-tourism","EU") for k in hits)
                         and all(k in allowed for k in sources.values()),
                displayed=any(k==expected and "["+sid+"]" in answer for sid,k in sources.items()),
                navigation=row["outcome"]=="navigation" and "尚未完成个人材料核对" in answer)


def evaluate():
    results = []
    for code, question, expected in CASES:
        with turn() as row:
            answer = invoke(question)
        results.append(dict(case=code, checks=score(row,answer,code,expected), trace=row))
    for name,question,expected,phrase in (
        ("NL-finance","荷兰银行流水","nl.bank","deposit account"),
        ("FR-finance","法国银行流水","cn.bank","no deposits account"),
        ("NO-flight","挪威旅游机票","no.flight","签证颁发后再出票付款"),
        ("FR-stay","法国住宿证明","cn.stay","整个计划停留期"),
    ) if CASES else ():
        with turn() as row:
            answer = invoke(question)
        checks = dict(clause=row.get("published_clauses")==[expected],
                      qualified=phrase in answer and "历史" in answer and "没有定位" not in answer,
                      offline=row["model_calls"]==0)
        results.append(dict(case=name,checks=checks,trace=row))
    for name, question, phrase in [
        ("missing","德国旅游","尚未收录"), ("multi","法国和荷兰","主要目的地"),
        ("scope","法国香港递交","仅覆盖中国大陆"), ("purpose","法国留学签","请明确")]:
        with turn() as row:
            answer = invoke(question,search=lambda *_:[])
        results.append(dict(case=name, checks=dict(boundary=phrase in answer and "hits" not in row), trace=row))
    session = Consultation(build_agent(search=lambda *_:[]))
    for name, question, phrase in [("ask","荷兰怎么预约","递交"),("inherit","上海","荷兰 ·"),("reset","/reset","已清空")]:
        with turn() as row:
            answer = session.reply(question)
        results.append(dict(case=name,checks=dict(dialog=phrase in answer),trace=row))

    def timeout(*args):
        raise TimeoutError
    with turn() as row:
        answer = invoke("挪威旅游",search=lambda *_:[],fetch=timeout)
    results.append(dict(case="timeout",checks=dict(fallback=bool(row.get("refresh_failures"))
                        and "历史快照" in answer and "当次网页" not in answer),trace=row))
    for valid in (True, False):
        def fake(prompt, payload):
            if payload.startswith("["):
                return json.dumps([dict(id="materials.0",claim="必须提交护照",source_id="W1",
                    verdict="supported",quote="请提交护照。" if valid else "不存在",reason="测试")])
            return json.dumps(dict(materials=[dict(name="必须提交护照",source_ids=["W1"])],
                                   procedures=[],unverified_items=[]))
        with turn() as row:
            answer = invoke("挪威旅游材料",search=lambda *_:[],fetch=lambda *_:"请提交护照。",ask=fake)
        checks = dict(validation=row["outcome"]=="validated" and row.get("draft_refs")==["W1"],
                      kept=("W1" in row.get("kept_refs",[]))==valid,
                      public=("必须提交护照" in answer)==valid)
        results.append(dict(case="mock_supported" if valid else "mock_bad_quote",checks=checks,trace=row))
    return results


def summary(results):
    times = sorted(r["trace"]["events"][0]["ms"] for r in results if "worker" in r["trace"])
    failed = {r["case"]:[k for k,v in r["checks"].items() if not v] for r in results if not all(r["checks"].values())}
    return dict(cases=len(results), failed=failed, real_local_queries=sum("worker" in r["trace"] for r in results),
                document_cases=sum("hit" in r["checks"] for r in results),
                document_hits=sum(r["checks"].get("hit",False) for r in results),
                local_ms={f"p{p}":times[ceil(len(times)*p/100)-1] for p in (50,95)} if times else {})


if __name__ == "__main__":
    results = evaluate()
    stats = summary(results)
    Path("visa_eval_report.json").write_text(json.dumps(dict(summary=stats,results=results),
                                            ensure_ascii=False,indent=2),encoding="utf8")
    print(stats)
    raise SystemExit(int(bool(stats["failed"])))
