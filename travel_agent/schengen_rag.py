"""Offline country-filtered reference retrieval. Never promotes snapshots to live evidence."""
import hashlib
import json
from functools import lru_cache
from time import perf_counter
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1] / "rag_lab" / "schengen"
COUNTRIES = dict(zip(
    "AT BE BG HR CZ DK EE FI FR DE GR HU IS IT LV LI LT LU MT NL NO PL PT RO SK SI ES SE CH".split(),
    "奥地利 比利时 保加利亚 克罗地亚 捷克 丹麦 爱沙尼亚 芬兰 法国 德国 希腊 匈牙利 冰岛 意大利 拉脱维亚 列支敦士登 立陶宛 卢森堡 马耳他 荷兰 挪威 波兰 葡萄牙 罗马尼亚 斯洛伐克 斯洛文尼亚 西班牙 瑞典 瑞士".split(), strict=True))

@lru_cache(maxsize=1)
def catalog_countries():
    return frozenset(json.loads((ROOT/"approved.json").read_text(encoding="utf8"))).intersection(COUNTRIES)


TERMS = {"材料|证明":"supporting documents", "资金|流水|财力":"financial means bank statements",
         "在读|学生":"student certificate", "出资|资助":"sponsor", "护照":"passport",
         "照片":"photo", "住宿":"accommodation", "保险":"medical insurance",
         "预约":"appointment", "费用|签证费":"visa fee", "递交":"submit application"}


def load_index():
    import numpy as np
    with np.load(ROOT/"index.npz",allow_pickle=False) as archive:
        meta=json.loads(str(archive["metadata"]))
        vectors=archive["vectors"]
    if len(meta["chunks"]) != len(vectors):
        raise ValueError("index size mismatch")
    return meta,vectors


# Keep embeddings and rankings stable. Only widen the original, verified source span.
_STOP = re.compile(r"(?<!\b[A-Za-z])(?<!\bi\.e)(?<!\be\.g)[.!?](?=\s|$)|[。！？]")


def passage_window(chunk, original):
    start,end=chunk["start"],chunk["end"]
    if not (0<=start<end<=len(original)) or original[start:end]!=chunk["text"]:
        raise ValueError("Invalid evidence offsets")
    left=max(0,start-200)
    previous=[m for m in _STOP.finditer(original,left,start+1) if m.end()<=start]
    if previous:
        start=previous[-1].end()
    elif left==0:
        start=0
    while start<chunk["start"] and original[start].isspace():
        start+=1
    # Match against the actual document so a window edge cannot turn a decimal into a stop.
    stop=_STOP.search(original,end-1)
    if stop and stop.end()-end<=420:
        end=stop.end()
    elif len(original)-end<=420:
        end=len(original)
    return dict(chunk,start=start,end=end,text=original[start:end])


def evidence_window(chunk, documents):
    doc=documents[chunk["doc_id"]]
    digest=doc["sha256"]
    if doc["country"]!=chunk["country"] or not re.fullmatch("[a-f0-9]{64}",digest):
        raise ValueError("Invalid evidence source")
    raw=(ROOT/"snapshots"/(digest+".txt")).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError("Snapshot digest mismatch")
    return passage_window(chunk,raw.decode())


def rank(meta, vectors, vector, code, words, k):
    # Never allow an unrelated country to fill a missing national slot.
    hits=[]
    for group,quota in ((code,k),("EU",1)):
        ids=[i for i,c in enumerate(meta["chunks"]) if c["country"]==group]
        if not ids:
            continue
        scores=vectors[ids] @ vector
        dense=sorted(range(len(ids)),key=lambda j:-scores[j])
        lexical=[len(words & set(re.findall("[a-z]+",meta["chunks"][i]["text"].lower()))) for i in ids]
        rankings={j:1/(61+r) for r,j in enumerate(dense)}
        for r,j in enumerate(sorted(dense,key=lambda j:-lexical[j])):
            if lexical[j]:
                rankings[j]+=1/(61+r)
        for j in sorted(dense,key=lambda j:-rankings[j])[:quota]:
            chunk=meta["chunks"][ids[j]]
            hits.append(dict(**chunk, source=meta["documents"][chunk["doc_id"]],
                             similarity=float(scores[j]), matched_terms=lexical[j]))
    return hits


@lru_cache(maxsize=1)
def resources():
    os.environ["HF_HUB_OFFLINE"]="1"
    from rag_lab.rag_demo import Encoder, MODEL
    import torch
    torch.set_num_threads(min(4,torch.get_num_threads()))
    meta,vectors=load_index()
    if meta["model"]!=MODEL:
        raise ValueError("embedding model mismatch")
    return meta,vectors,Encoder()


def serve():
    import sys
    from contextlib import redirect_stdout
    for line in sys.stdin:
        try:
            with redirect_stdout(sys.stderr):
                code, question = json.loads(line)
                result = retrieve(code, question)
        except Exception as exc:
            result = {"error": type(exc).__name__}
        print(json.dumps(result), flush=True)


def retrieve(country, question, k=2):
    code=next((c for c,n in COUNTRIES.items() if country in (c,n)),None)
    if not code or not question.strip() or len(question)>400 or type(k)!=int or not 1<=k<=5:
        raise ValueError("请指定申根成员国中文名或两位大写代码、1–400字问题和1–5条结果")
    start = perf_counter()
    meta,vectors,encoder = resources()
    ready = perf_counter()
    terms=" ".join(v for pattern,v in TERMS.items() if re.search(pattern,question))
    vec=encoder.encode([question+" "+terms],query=True)[0]
    encoded = perf_counter()
    words=set(re.findall("[a-z]+",(question+" "+terms).lower()))
    hits = [evidence_window(c,meta['documents']) for c in rank(meta,vectors,vec,code,words,k)]
    timing = dict(load=round((ready-start)*1000,2), encode=round((encoded-ready)*1000,2),
                  rank=round((perf_counter()-encoded)*1000,2))
    return dict(country=code, national_scope=meta["documents"].get(code,{}).get("scope"),
                current_policy_verified=False, hits=hits, timing=timing)


if __name__=="__main__":
    import argparse, sys
    if sys.argv[1:] == ["--worker"]:
        serve()
        raise SystemExit
    parser=argparse.ArgumentParser()
    parser.add_argument("country")
    parser.add_argument("question")
    parser.add_argument("--json", action="store_true")
    args=parser.parse_args()
    result=retrieve(args.country,args.question)
    if args.json:
        print(json.dumps(result))
        raise SystemExit
    print("离线候选片段，未核实时效、完整性或个人适用性。")
    if not result["national_scope"]:
        print("缺少该国正文，仅返回欧委会通用资料。")
    for hit in result["hits"]:
        doc=hit["source"]
        print(f"\n[{hit['country']}] {doc['scope']}  {doc['url']}\n{hit['text']}")