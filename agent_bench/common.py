import json
from math import ceil
import os
from pathlib import Path
import subprocess
import sys
from statistics import mean

ROOT=Path(__file__).resolve().parents[1]


def rag_rows():
    python=ROOT/".venv-rag"/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    if not python.exists():
        raise SystemExit("需要单独的 .venv-rag 环境和本地索引。")
    res=subprocess.run([str(python),"-m","agent_bench.retrieve"],capture_output=True,
        cwd=ROOT,env=dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",PYTHONUTF8="1"),
        timeout=180)
    if res.returncode:
        raise SystemExit("本地检索失败，请检查索引、模型缓存和语料版本。")
    return json.loads(res.stdout)


def rate(n,d):
    return round(n/d,4) if d else None


def cost(rows):
    values=sorted(r["ms"] for r in rows)
    return dict(n=len(rows),calls=sum(r["calls"] for r in rows),
                tokens=None if any(r["tokens"] is None for r in rows) else sum(r["tokens"] for r in rows),
                p50_ms=round(values[ceil(.5*len(values))-1],2),
                p95_ms=round(values[ceil(.95*len(values))-1],2))


def answers(rows):
    out={}
    for arm in ("plain","dense","hybrid","validated"):
        group=[r for r in rows if r["arm"]==arm]
        answered=sum(r["answered"] for r in group)
        correct=sum(r["correct"] for r in group)
        out[arm]=dict(**cost(group),answered=answered,correct=correct,
            wrong=answered-correct,accuracy=rate(correct,len(group)),
            coverage=rate(answered,len(group)),wrong_answer_rate=rate(answered-correct,answered),
            grounded_precision=None if arm=="plain" else rate(sum(r["grounded"] for r in group),answered),
            errors=sum(bool(r["error"]) for r in group))
    return out


def retrieval(rows):
    return {mode:{k:round(mean(float(r[k]) for r in rows if r["mode"]==mode),4)
                  for k in ("recall5","rr5","hit2","ms")} for mode in ("dense","hybrid")}


def retrieval_suite(ask=None):
    data=rag_rows()
    rows=data.pop("rows")
    data.pop("fixtures")
    summary=dict(retrieval=retrieval(rows))
    if ask:
        from .ablation import run
        data["answers"]=run(rows,ask)
        summary["answers"]=answers(data["answers"])
    data["retrieval"]=[{**r,"chunks":[[c["doc"],c["start"]] for c in r["chunks"]]} for r in rows]
    return dict(summary=summary,details=data)
