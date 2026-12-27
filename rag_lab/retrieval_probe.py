"""Compare dense top-k with transparent keyword retrieval on existing snapshots.
Diagnostic only: curated topic vocabulary, not BM25 or a trained reranker.
"""
import argparse
import json
import re
from rag_demo import Encoder, records, get_collection, retrieve, filter_for

TERMS = {
    'materials': {
        'student': ('student certificate','proof of enrolment','proof of enrollment','school certificate','在读证明','学生证明'),
        'sponsor': ('sponsor','sponsorship','sponsored','资助','担保'),
        'employment': ('employment','employer','在职证明'),
        'transport': ('return ticket','flight reservation','往返机票'),
        'passport': ('passport','护照'),
        'application_form': ('application form','申请表'),
        'photo': ('photo','照片'),
        'insurance': ('medical insurance','travel insurance','医疗保险','旅行保险'),
        'financial_means': ('financial means','proof of funds','bank statements','bank statement','银行流水','资金证明','经济能力'),
        'accommodation': ('accommodation','住宿证明'),
        'return_intention': ('intention to return','回国意愿','返回意愿'),
        'supporting_documents': ('supporting documents','what documents are needed','证明文件','所需材料'),
    },
    'appointment': {
        'appointment': ('appointment','预约'), 'booking': ('book an appointment','在线预约','预约日期'),
        'registration': ('register','registration','注册'), 'confirmation': ('confirmation','确认邮件','预约确认'),
        'centre': ('visa centre','visa center','签证中心'),
    },
    'fees': {
        'fee': ('visa fee','visa cost','签证费','申请费'), 'service_fee': ('service fee','服务费','代理费'),
        'currency': ('eur','euro','欧元','人民币','元'), 'payment': ('payment','pay','支付','缴费'),
    },
}

def match(text, term):
    if term.isascii():
        return bool(re.search(r'(?<![a-z])'+re.escape(term)+r'(?![a-z])',text.lower()))
    return term in text


def keyword_rank(rows, topic, question=""):
    preferred = {group for group, terms in TERMS[topic].items()
                 if any(match(question, t) for t in terms)}
    ranked=[]
    for row in rows:
        hits=[group for group,terms in TERMS[topic].items() if any(match(row['text'],t) for t in terms)]
        if hits:
            ranked.append({**row,'keyword_groups':hits,'keyword_score':len(hits), 'focus_hits':len(preferred.intersection(hits))})
    return sorted(ranked,key=lambda x:(-x['focus_hits'],-x['keyword_score'],x['id']))


def fuse(dense, lexical, k=3):
    # Equal-weight reciprocal rank fusion; ranks, not incomparable raw scores.
    merged={}
    for method,results in [('dense',dense),('keyword',lexical)]:
        for rank,row in enumerate(results,1):
            item=merged.setdefault(row['id'],{'id':row['id'],'text':row['text'],'metadata':row['metadata'],'dense_rank':None,'keyword_rank':None,'rrf_score':0.0})
            item[method+'_rank']=rank
            item['rrf_score']+=1/(60+rank)
            if method=='dense': item['cosine_similarity']=row['cosine_similarity']
            else: item['keyword_groups']=row['keyword_groups']
    return sorted(merged.values(),key=lambda x:(-x['rrf_score'],x['id']))[:k]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('question'); p.add_argument('--topic',choices=TERMS,required=True)
    p.add_argument('--scope',choices=['general','china','france'],default='general')
    p.add_argument('--top-k',type=int,default=3); p.add_argument('--candidate-k',type=int,default=10)
    a=p.parse_args()
    if not 1<=a.top_k<=a.candidate_k<=20: p.error('Require 1 <= top-k <= candidate-k <= 20')
    coll=get_collection(records()); dense=retrieve(a.question,a.scope,a.candidate_k,Encoder(),coll)
    raw=coll.get(where=filter_for(a.scope),include=['documents','metadatas'])
    rows=[dict(id=i,text=t,metadata=m) for i,t,m in zip(raw['ids'],raw['documents'],raw['metadatas'])]
    lexical=keyword_rank(rows,a.topic)[:a.candidate_k]
    print(json.dumps({'question':a.question,'topic':a.topic,'scope':a.scope,'dense_top_k':dense[:a.top_k], 'keyword_top_k':lexical[:a.top_k], 'hybrid_top_k':fuse(dense,lexical,a.top_k),'note':'Diagnostic snapshot retrieval; manually supplied topic and curated keywords; no policy verification.'},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
