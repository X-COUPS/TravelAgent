"""Run in the project RAG environment. Only local, already indexed data."""
from hashlib import sha256
import json
import re
from time import perf_counter
from .evidence import CASES
from travel_agent.schengen_rag import ROOT, TERMS, rank, resources, evidence_window


def relevant(text, anchors):
    normalized=" ".join(text.split()).casefold()
    return any(a.casefold() in normalized for a in anchors)


def compare():
    meta, vectors, encoder = resources()
    approved=json.loads((ROOT/"approved.json").read_text("utf8"))
    chunks=meta["chunks"]
    for doc in ("NO-tourism","NL-tourism","NO","NL"):
        if approved[doc]["sha256"]!=meta["documents"][doc]["sha256"]:
            raise ValueError("Source version differs from approved catalog")
        body=(ROOT/"snapshots"/(approved[doc]["sha256"]+".txt")).read_bytes()
        if sha256(body).hexdigest()!=approved[doc]["sha256"]:
            raise ValueError("Snapshot digest mismatch")
        original=body.decode()
        if any(c["text"] not in original for c in chunks if c["doc_id"]==doc):
            raise ValueError("Unrecognized index content")
    rows=[]
    fixtures=[]
    for i,(code,q,anchors,*_) in enumerate(CASES,1):
        query=q+" "+" ".join(v for pattern,v in TERMS.items() if re.search(pattern,q))
        start=perf_counter()
        vector=encoder.encode([query],query=True)[0]
        encode_ms=(perf_counter()-start)*1000
        words=set(re.findall("[a-z]+",query.lower()))
        def gold(c):
            return c["doc_id"]==code+"-tourism" and relevant(c["text"],anchors)
        count=sum(gold(c) for c in chunks)
        if not count:
            raise ValueError(f"Question R{i} has no matching passage")
        def window(c):
            return evidence_window(c,approved)
        fixtures.append(window(next(c for c in chunks if gold(c)))["text"])
        for mode,terms in (("dense",set()),("hybrid",words)):
            start=perf_counter()
            hits=rank(meta,vectors,vector,code,terms,5)
            rank_ms=(perf_counter()-start)*1000
            local=[h for h in hits if h["country"]==code]
            if any(c["doc_id"] not in (code,code+"-tourism") for c in local):
                raise ValueError("Out-of-scope source")
            ranks=[j for j,c in enumerate(local,1) if gold(c)]
            rows.append(dict(id=f"R{i:02}",mode=mode,recall5=len(ranks)/count,
                             rr5=1/ranks[0] if ranks else 0,hit2=bool(ranks and ranks[0]<=2),
                             ranks=ranks,relevant=count,ms=round(encode_ms+rank_ms,2),
                             chunks=[dict(doc=c["doc_id"],start=c["start"],text=c["text"]) for c in map(window,local)]))
    return dict(index=sha256((ROOT/"index.npz").read_bytes()).hexdigest(),model=meta["model"],rows=rows,fixtures=fixtures)


if __name__=="__main__":
    print(json.dumps(compare(),ensure_ascii=True))
