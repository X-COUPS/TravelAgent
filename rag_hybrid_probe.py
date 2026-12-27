"""V0.3.1 independent hybrid evidence router. Run with existing .venv.
No chat LLM. Current visa questions always attempt online retrieval.
"""
import argparse
import json
import subprocess
import time
from datetime import datetime, timezone, date
from pathlib import Path
from dotenv import load_dotenv
from travel_agent.visa_profile import build_profile
from travel_agent.visa_focus import focus_ids
from travel_agent.hybrid_retrieval import retrieve_for_profile
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / "rag_lab"))
from retrieval_probe import TERMS, match

ROOT=Path(__file__).resolve().parent
# Teaching threshold for background use only, NOT policy validity.
REFERENCE_MAX_AGE_DAYS=30
REQUIRED={'materials':('passport','application_form','photo','insurance','financial_means','accommodation','return_intention'),
          'appointment':('appointment','centre'), 'fees':('fee','currency')}


def coverage(passages, topic, profile):
    required=REQUIRED.get(topic,())
    text='\n'.join(p['text'] for p in passages)
    hits=[group for group in required if any(match(text,t) for t in TERMS[topic][group])]
    by_scope = {}
    for scope in ('china_harmonized', 'mainland_china', 'general'):
        scoped = [p['text'] for p in passages if p['metadata']['scope'] == scope]
        scoped_text = '\n'.join(scoped)
        matched = [g for g in required if any(match(scoped_text, t) for t in TERMS[topic][g])]
        by_scope[scope] = {'passage_count': len(scoped), 'matched_groups': matched,
                           'missing_groups': [g for g in required if g not in matched]}
    local_scope = bool(by_scope['mainland_china']['passage_count'])
    scope_ok=not (profile['request_type']=='personal') or local_scope
    return {'by_scope':by_scope, 'required_groups':list(required),'matched_groups':hits,'missing_groups':[g for g in required if g not in hits],
            'scope_signal_ok':scope_ok,'heuristic_pass':bool(required) and len(hits)==len(required) and scope_ok,
            'semantic_sufficiency_checked':False}


def freshness(passages,today):
    ages=[]
    for p in passages:
        try: ages.append((today-date.fromisoformat(p['metadata']['snapshot_date'])).days)
        except (KeyError,ValueError,TypeError): ages.append(None)
    ok=bool(ages) and all(a is not None and 0<=a<=REFERENCE_MAX_AGE_DAYS for a in ages)
    return {'snapshot_ages_days':ages,'reference_max_age_days':REFERENCE_MAX_AGE_DAYS,'reference_age_pass':ok,
            'policy_current_verified':False}


def route(mode, local, cov, fresh):
    reasons=[]
    if mode=='current': reasons.append('current_policy_requires_live_attempt')
    if local.get('status')!='ok': reasons.append('local_retrieval_unavailable')
    if not cov['heuristic_pass']: reasons.append('local_coverage_or_scope_insufficient')
    if not fresh['reference_age_pass']: reasons.append('snapshot_age_unknown_or_over_reference_limit')
    return ('live_required' if reasons else 'local_reference',reasons)


def run_local(question,topic,profile):
    exe=ROOT/'.venv-rag'/'Scripts'/'python.exe'
    if not exe.is_file(): exe=ROOT/'.venv-rag'/'bin'/'python'
    if not exe.is_file(): return {'status':'local_error','error_type':'RagEnvironmentMissing'}
    try:
        result=subprocess.run([str(exe),str(ROOT/'rag_lab'/'hybrid_local.py')],
            input=json.dumps({'question':question,'topic':topic,'profile':profile},ensure_ascii=True),
            capture_output=True,encoding='utf-8',errors='replace',timeout=180,cwd=ROOT)
        if result.returncode: return {'status':'local_error','error_type':'WorkerExitError'}
        data=json.loads(result.stdout)
        if not isinstance(data,dict) or data.get('status') not in ('ok','local_error'):
            return {'status':'local_error','error_type':'InvalidWorkerResponse'}
        return data
    except (OSError,subprocess.TimeoutExpired,ValueError) as exc:
        return {'status':'local_error','error_type':type(exc).__name__}


def run_hybrid(question,topic,mode,profile_args,*,local_fn=run_local,live_fn=retrieve_for_profile,today=None):
    started=time.monotonic()
    profile,error=build_profile(**profile_args)
    if error: return error
    if not question.strip() or len(question)>500 or topic not in (*REQUIRED,'general') or mode not in ('current','reference'):
        raise ValueError('Invalid question, topic or mode')
    t=time.monotonic(); local=local_fn(question,topic,profile); local_seconds=round(time.monotonic()-t,3)
    passages=local.get('passages',[]) if local.get('status')=='ok' else []
    cov=coverage(passages,topic,profile); fresh=freshness(passages,today or datetime.now(timezone.utc).date())
    focus = focus_ids(question)
    def annotate(summary, rows):
        groups = {"funds": "financial_means", "stay": "accommodation"}
        summary["missing_focus"] = [
            key for key in focus if not any(
                match(row["text"], term) for row in rows
                for term in TERMS["materials"][groups.get(key, key)]
            )
        ]
        if summary["missing_focus"]:
            summary["heuristic_pass"] = False

    annotate(cov, passages)
    decision,reasons=route(mode,local,cov,fresh)
    live=None; live_seconds=0
    if decision=='live_required':
        t=time.monotonic()
        try: live=live_fn(**profile_args, topic=topic, **({"focus": focus} if focus else {}))
        except Exception as exc: live={'status':'live_error','error_type':type(exc).__name__,'data':None,'sources':[],'verified':False}
        live_seconds=round(time.monotonic()-t,3)
    docs=(live.get('data') or {}).get('documents',[]) if live and live.get('status')=='ok' else []
    # Check live evidence separately. A historical hit cannot verify current policy.
    live_passages=[{'text':d['text'],'metadata':{'scope':d.get('scope_class','unknown')}}
                   for d in docs if isinstance(d.get('text'),str)]
    live_cov=coverage(live_passages,topic,profile) if live is not None else None
    combined_cov=coverage(passages+live_passages,topic,profile)
    if live_cov is not None:
        annotate(live_cov, live_passages)
    annotate(combined_cov, passages + live_passages)
    if decision=='local_reference': status='reference_only'
    elif docs: status='live_candidates_available'
    elif passages: status='live_unavailable_snapshot_only'
    else: status='no_evidence'
    return {'capability':'visa','status':status,'verified':False,'mode':mode,'topic':topic,'profile':profile,
            'route':decision,'route_reasons':reasons,'focus':list(focus),'coverage':cov,'freshness':fresh,
            'live_coverage':live_cov,'combined_coverage':combined_cov,
            'local':local,'live':live,'timings':{'local_seconds':local_seconds,'live_seconds':live_seconds,'total_seconds':round(time.monotonic()-started,3)},
            'policy_applicability_checked':False,'current_policy_verified':False,
            'note':'本地快照仅供参考；实时结果也是待判断的候选证据。两类证据分开保留，未调用聊天模型，未自动更新索引。'}


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('question')
    p.add_argument('--topic',choices=[*REQUIRED,'general'],required=True)
    p.add_argument('--mode',choices=['current','reference'],default='current')
    p.add_argument('--request-type',choices=['personal','general_schengen'],default='personal')
    for arg in ('destination','nationality','passport-type','residence-country','application-country','purpose','itinerary-scope'): p.add_argument('--'+arg)
    p.add_argument('--stay-days',type=int); p.add_argument('--output',type=Path)
    a=vars(p.parse_args()); question=a.pop('question'); topic=a.pop('topic'); mode=a.pop('mode'); output=a.pop('output')
    load_dotenv(ROOT/'.env')
    result=run_hybrid(question,topic,mode,a)
    if output:
        output.parent.mkdir(parents=True,exist_ok=True); output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    # Compact console view; full evidence in optional JSON file.
    summary={k:v for k,v in result.items() if k not in ('local','live')}
    if 'local' in result:
        local=result['local']; summary['local']={'status':local.get('status'),'error_type':local.get('error_type'),
            'anchors':[r['id'] for r in local.get('anchors',[])],
            'retrieval_groups':local.get('retrieval_groups',[]),
            'passages':[{'doc_id':r['metadata']['doc_id'],'chunks':r['chunk_indices'],'preview':r['text'][:160]} for r in local.get('passages',[])]}
        live=result['live']; summary['live']=None if live is None else {'status':live.get('status'),'attempt_counts':(live.get('data') or {}).get('attempt_counts'), 'sources':live.get('sources',[]),'error_type':live.get('error_type')}
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
