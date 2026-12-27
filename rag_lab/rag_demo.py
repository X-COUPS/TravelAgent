"""Standalone retrieval lab; no LLM or paid API calls. Not live visa advice."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL = 'intfloat/multilingual-e5-small'
CHUNK_SIZE, OVERLAP = 400, 70  # characters, not tokens
SCHEMA = 'v1'
os.environ.setdefault('ANONYMIZED_TELEMETRY', 'False')


def clean_text(text):
    text = text.replace('\r\n', '\n').strip()
    if re.match(r'(?i)^\s*cookie\s*管理面板', text):
        boundary = re.search(r'(?m)^\s*更改递交地点\s*$', text[:4000])
        if not boundary:
            raise ValueError('Unknown cookie-panel boundary; refusing to index')
        text = text[boundary.start():].strip()
    return text


def split_text(text, size=CHUNK_SIZE, overlap=OVERLAP):
    if not 0 <= overlap < size:
        raise ValueError('Require 0 <= overlap < size')
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = min(len(text), start + size)
        chunks.append((start, end, text[start:end]))
        if end == len(text):
            break
        start = end - overlap
    return chunks


def records(seed=ROOT/'seed'):
    manifest = json.loads((seed/'manifest.json').read_text(encoding='utf-8'))
    result = []
    for doc in manifest:
        text = clean_text((seed/doc['file']).read_text(encoding='utf-8'))
        digest = hashlib.sha256(text.encode()).hexdigest()
        for i,(start,end,part) in enumerate(split_text(text)):
            metadata = {k:v for k,v in doc.items() if k not in ('file', 'id')}
            metadata.update(doc_id=doc['id'], chunk_index=i, char_start=start, char_end=end, document_sha256=digest)
            result.append({'id':f"{doc['id']}-{digest[:12]}-{i}", 'text':part,'metadata':metadata})
    return result


def collection_name(rows):
    fingerprint=hashlib.sha256(json.dumps(rows,ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:16]
    return f'visa-e5-{SCHEMA}-{fingerprint}'


def filter_for(scope):
    if scope == 'general':
        return {'scope': 'general'}
    if scope == 'china':
        return {'$and':[{'destination':'France'},{'scope':'mainland_china'}]}
    if scope == 'france':
        return {'$or':[{'scope':'general'},{'$and':[{'destination':'France'},{'scope':'mainland_china'}]}]}
    raise ValueError('Unknown scope')


class Encoder:
    def __init__(self):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(MODEL, device='cpu', trust_remote_code=False)
        self.model.max_seq_length = 512

    def encode(self, texts, query=False):
        prefix = 'query: ' if query else 'passage: '
        items = [prefix+x for x in texts]
        # Fail visibly instead of silently discarding over-length evidence.
        for item in items:
            if len(self.model.tokenizer.encode(item, add_special_tokens=True)) > 512:
                raise ValueError('Input exceeds 512 model tokens; shorten input or chunk size')
        return self.model.encode(items, normalize_embeddings=True, batch_size=16, show_progress_bar=not query).tolist()


def get_collection(rows, create=False, db=ROOT/'data'/'chroma'):
    import chromadb
    from chromadb.config import Settings
    client = chromadb.PersistentClient(path=str(db), settings=Settings(anonymized_telemetry=False))
    name = collection_name(rows)
    if create:
        return client.get_or_create_collection(name=name, embedding_function=None,
            configuration={'hnsw':{'space':'cosine'}}, metadata={'embedding_model':MODEL,'schema':SCHEMA})
    return client.get_collection(name=name, embedding_function=None)


def index_rows(rows, encoder, collection):
    if not rows:
        raise ValueError('Empty corpus')
    vecs = encoder.encode([r['text'] for r in rows])
    collection.upsert(ids=[r['id'] for r in rows], documents=[r['text'] for r in rows],
                      metadatas=[r['metadata'] for r in rows], embeddings=vecs)
    return {'chunks':len(rows), 'stored_count':collection.count(), 'dimension':len(vecs[0]), 'first_vector_8':vecs[0][:8]}


def retrieve(question, scope, top_k, encoder, collection):
    if not question.strip() or not 1 <= top_k <= 20:
        raise ValueError('Question required; top-k must be 1–20')
    where=filter_for(scope)
    eligible=collection.get(where=where, include=[])['ids']
    if not eligible:
        return []
    vec=encoder.encode([question], query=True)
    result=collection.query(query_embeddings=vec, n_results=min(top_k,len(eligible)), where=where,
                            include=['documents','metadatas','distances'])
    return [dict(id=i, text=t, metadata=m, cosine_distance=d, cosine_similarity=1-d)
            for i,t,m,d in zip(result['ids'][0],result['documents'][0],result['metadatas'][0],result['distances'][0])]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('inspect'); sub.add_parser('index')
    q=sub.add_parser('query'); q.add_argument('question'); q.add_argument('--scope', choices=['general','china','france'],default='france'); q.add_argument('--top-k',type=int,default=3)
    args=parser.parse_args(); rows=records()
    if args.cmd=='inspect':
        for doc_id in dict.fromkeys(r['metadata']['doc_id'] for r in rows):
            group=[r for r in rows if r['metadata']['doc_id']==doc_id]
            print(f"{doc_id}: {len(group)} chunks; {group[0]['metadata']['source_url']}")
        print(f'Total: {len(rows)} chunks; chunk size={CHUNK_SIZE}, overlap={OVERLAP} (characters)')
        for row in rows[:2]:
            print(f"\n{row['id']} [{row['metadata']['char_start']}:{row['metadata']['char_end']}]\n{row['text']}")
        return
    if args.cmd=='index':
        coll=get_collection(rows,create=True)
        print('Loading local embedding model (first run may download weights)...',flush=True)
        out=index_rows(rows,Encoder(),coll); out['collection']=collection_name(rows)
    else:
        coll=get_collection(rows)
        out={'question':args.question,'scope':args.scope,'results':retrieve(args.question,args.scope,args.top_k,Encoder(),coll),
             'policy_applicability_checked':False,'freshness_checked':False,'note':'Snapshot retrieval only; not current policy verification or an answer.'}
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
