import os, sys, json, time
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"rag_lab"))
from rag_demo import Encoder, MODEL

def nearest(v, bank):
    return max(enumerate(sum(a*b for a,b in zip(v,w,strict=True)) for w in bank),key=lambda p:p[1])

if __name__=='__main__':
    bank,queries=json.load(sys.stdin)
    t=time.perf_counter()
    encoder=Encoder()
    vectors=encoder.encode(bank)
    u=time.perf_counter()
    hits=[nearest(v,vectors) for v in encoder.encode(queries,query=True)]
    print(json.dumps(dict(model=MODEL,hits=hits,load_index_s=u-t,query_batch_s=time.perf_counter()-u)))
