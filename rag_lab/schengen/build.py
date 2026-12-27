"""Rebuild from reviewed snapshots only. No network or writes to the French Chroma collection."""
import hashlib, json, sys, os
from pathlib import Path
ROOT=Path(__file__).resolve().parent

sys.path.insert(0,str(ROOT.parent))
from rag_demo import Encoder, MODEL

def build():
    import numpy as np
    import torch
    torch.set_num_threads(min(4,torch.get_num_threads()))
    encoder=Encoder()
    chunks=[]
    catalog=json.loads((ROOT/"approved.json").read_text(encoding="utf8"))
    for code,doc in catalog.items():
        digest=doc["sha256"]
        raw=(ROOT/"snapshots"/(digest+".txt")).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=digest or doc["size"]<1000:
            raise ValueError(code)
        text=raw.decode()
        start=0
        while start<len(text):
            end=min(start+950,len(text))
            if end<len(text):
                stop=max(text.rfind(x,start+500,end) for x in (". ","。","\n","? "))
                if stop!=-1:
                    end=stop+1
            while len(encoder.model.tokenizer.encode("passage: "+text[start:end]))>510:
                end-=100
            chunks.append(dict(country=doc["country"],doc_id=code,start=start,end=end,text=text[start:end]))
            if end==len(text):
                break
            start=end-140
    vectors=encoder.encode([c["text"] for c in chunks])
    tmp=ROOT/"index.tmp.npz"
    np.savez_compressed(tmp, vectors=np.asarray(vectors,dtype="float32"),
                        metadata=json.dumps(dict(model=MODEL,documents=catalog,chunks=chunks),ensure_ascii=False))
    tmp.replace(ROOT/"index.npz")
    print(len(catalog),len(chunks))


if __name__=="__main__":
    os.environ["HF_HUB_OFFLINE"]="1"
    build()

