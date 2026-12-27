"""Local candidate retrieval, RRF, adjacent chunk expansion. No chat model."""
import json
import sys
from collections import defaultdict
from rag_demo import Encoder, records, get_collection
from retrieval_probe import keyword_rank, fuse, TERMS, match


def scope_filter(profile):
    if profile['request_type'] == 'general_schengen':
        return {'$and':[{'scope':'general'},{'destination':'Schengen'}]}
    return {'$or':[{'$and':[{'scope':'general'},{'destination':'Schengen'}]},
                   {'$and':[{'destination':'France'},{'scope':{'$in':['general','mainland_china']}}]}]}


def expand(anchors, rows):
    """Use only eligible same-document/snapshot neighbours; merge exact overlap by offsets."""
    by_key = {(r['metadata']['doc_id'],r['metadata']['document_sha256'],r['metadata']['chunk_index']):r for r in rows}
    groups = defaultdict(dict)
    for anchor in anchors:
        m=anchor['metadata']; key=(m['doc_id'],m['document_sha256'])
        for i in range(m['chunk_index']-1,m['chunk_index']+2):
            r=by_key.get((*key,i))
            if r: groups[key][i]=r
    passages=[]
    for group in groups.values():
        current=None
        for i,r in sorted(group.items()):
            m=r['metadata']; start=m['char_start']; end=m['char_end']
            if current and start<=current['char_end'] and start>=current['char_start']:
                overlap=current['char_end']-start
                if current['text'][-overlap:] != r['text'][:overlap] and overlap:
                    raise ValueError('inconsistent chunk overlap')
                current['text']+=r['text'][max(0,overlap):]
                current['char_end']=end; current['chunk_ids'].append(r['id'])
                current['chunk_indices'].append(i)
            else:
                current={'text':r['text'],'metadata':{k:v for k,v in m.items() if k not in ('chunk_index','char_start','char_end')},
                         'char_start':start,'char_end':end,'chunk_ids':[r['id']],'chunk_indices':[i]}
                passages.append(current)
    return passages


def retrieval_groups(profile):
    """Separate local process instructions from EU-wide rules (no extra agent)."""
    general = {'$and':[{'scope':'general'},{'destination':'Schengen'}]}
    if profile['request_type'] == 'general_schengen':
        return [('schengen_general', general, 3)]
    return [('mainland_china', {'$and':[{'scope':'mainland_china'},{'destination':'France'}]}, 2),
            ('schengen_general', general, 3)]


def local_retrieve(question, topic, profile, *, encoder=None, collection=None):
    rows=records(); coll=collection if collection is not None else get_collection(rows)
    canonical={r['id']:r for r in rows}
    eligible=[]; anchors=[]; dense_ids=[]; keyword_ids=[]; groups=[]
    vector=None
    for label,where,k in retrieval_groups(profile):
        raw=coll.get(where=where,include=['documents','metadatas'])
        selected=[]
        for i,t,m in zip(raw['ids'],raw['documents'],raw['metadatas']):
            if i not in canonical or canonical[i]['text']!=t or canonical[i]['metadata']!=m:
                raise ValueError('index differs from seed snapshot')
            # Check group labels too, independent of the storage filter.
            expected=('France','mainland_china') if label=='mainland_china' else ('Schengen','general')
            if (m['destination'],m['scope'])!=expected:
                raise ValueError('index scope mismatch')
            selected.append(canonical[i])
        eligible.extend(selected)
        if not selected:
            groups.append({'group':label,'quota':k,'candidate_count':0,'anchor_ids':[]})
            continue
        if vector is None:
            enc=encoder if encoder is not None else Encoder()
            vector=enc.encode([question],query=True)
        result=coll.query(query_embeddings=vector,n_results=min(10,len(selected)),where=where,include=['distances'])
        eligible_map={r['id']:r for r in selected}
        dense=[{**eligible_map[i],'cosine_similarity':1-d} for i,d in zip(result['ids'][0],result['distances'][0])]
        lexical_topic = "materials" if topic == "general" and question.startswith("签证申请材料 ") else topic
        lexical = keyword_rank(selected, lexical_topic, question)[:10] if lexical_topic in TERMS else []
        picked=fuse(dense,lexical,k)
        anchors.extend(picked); dense_ids.extend(r['id'] for r in dense); keyword_ids.extend(r['id'] for r in lexical)
        groups.append({'group':label,'quota':k,'candidate_count':len(selected),'anchor_ids':[r['id'] for r in picked]})
    passages=expand(anchors,eligible)
    return {'candidate_count':len(eligible),'anchors':anchors,'passages':passages,
            'dense_ids':dense_ids,'keyword_ids':keyword_ids,'retrieval_groups':groups}


def main():
    # stdout reserved for one JSON message; HF logs normally use stderr.
    import contextlib
    try:
        payload=json.load(sys.stdin)
        with contextlib.redirect_stdout(sys.stderr):
            result=local_retrieve(payload['question'],payload['topic'],payload['profile'])
        print(json.dumps({'status':'ok',**result},ensure_ascii=True))
    except Exception as exc:
        print(json.dumps({'status':'local_error','error_type':type(exc).__name__}))

if __name__=='__main__': main()
