"""Agent-facing adapter. Preserve source/date and separate snapshots from live candidates."""
from .visa_sources import envelope, allowed
from rag_hybrid_probe import run_hybrid, REQUIRED


def retrieve_knowledge(question, topic, mode, profile_args, *, runner=run_hybrid, checklist=None):
    if not isinstance(question,str) or not question.strip() or len(question)>500 or topic not in (*REQUIRED,'general') or mode not in ('current','reference'):
        return envelope('invalid_query','请提供简短查询主题与正确模式，不包含个人敏感信息。')
    # Personal advice always requires a live attempt; reference mode is for general background only.
    effective_mode='current' if profile_args.get('request_type','personal')=='personal' else mode
    result=runner(question,topic,effective_mode,profile_args)
    if 'route' not in result:
        return result
    local=result.get('local') or {}; live=result.get('live') or {}; live_data=live.get('data') or {}
    documents=[]; sources=[]
    for p in local.get('passages',[]):
        m=p['metadata']; url=m.get('source_url')
        if not allowed(url): continue
        sid=f'L{1+sum(d["kind"]=="snapshot" for d in documents)}'
        source={'id':sid,'kind':'snapshot','url':url,'scope':m.get('scope'),'snapshot_date':m.get('snapshot_date'),
                'doc_id':m.get('doc_id'),'chunks':p['chunk_indices'],'final_url_checked':False}
        sources.append(source); documents.append({**source,'text':p['text']})
    by_url={s['url']:s for s in live.get('sources',[]) if s.get('url')}
    for d in live_data.get('documents',[]):
        url=d.get('url')
        if not allowed(url) or not isinstance(d.get('text'),str): continue
        m=by_url.get(url,{})
        sid=f'W{1+sum(x["kind"]=="live_candidate" for x in documents)}'
        source={'id':sid,'kind':'live_candidate','url':url,'scope':d.get('scope_class','unknown'),
                'retrieved_at':m.get('retrieved_at'),'method':d.get('method'),'final_url_checked':m.get('final_url_checked',False),
                'truncated':d.get('truncated',False)}
        if m.get('source_sections'):
            source['source_sections'] = m['source_sections']
        if d.get('scope_class') == 'china_harmonized':
            source.update(excerpt_only=True, sections=['general requirements', 'individual tourism'], document_date=m.get('document_date'), document_id=m.get('document_id'),
                          scope_note=m.get('scope'))
        sources.append(source); documents.append({**source,'text':d['text']})
    data={'profile':result['profile'],'topic':topic,'requested_mode':mode,'mode':effective_mode,
          'route':result['route'],'route_reasons':result['route_reasons'],
          'focus':result.get('focus', []),'local_coverage':result['coverage'],'live_coverage':result.get('live_coverage'),
          'combined_coverage':result.get('combined_coverage'),'freshness':result['freshness'],
          'retrieval_groups':local.get('retrieval_groups',[]),'local_status':local.get('status'),
          'local_error_type':local.get('error_type'),'live_status':live.get('status'),
          'live_attempt_counts':live_data.get('attempt_counts'),'timings':result['timings'],
          'documents':documents,'policy_applicability_checked':False,'current_policy_verified':False,
          'semantic_sufficiency_checked':False}
    message = ('L 为历史快照，W 为本次联网候选正文。'
               '关键词覆盖不能证明现行政策。请按来源和申请范围判断适用性，未核实项单列。')
    if result['profile'].get('request_type') == 'personal':
        count = sum(d['kind'] == 'live_candidate' and d['scope'] == 'mainland_china'
                    for d in documents)
        data['live_mainland_china_document_count'] = count
        data['live_search_filter'] = live_data.get('search_filter', {})
        data['live_china_harmonized_document_count'] = sum(
            d['scope'] == 'china_harmonized' for d in documents if d['kind'] == 'live_candidate')
        if data['live_china_harmonized_document_count']:
            message += ' 本轮读取了在中国递交申根短期签证的欧委会统一材料附件。'
        if not count:
            message += ' 本轮未取得中国大陆申请范围的法国签证正文。'
    status = result['status'] if documents else 'no_evidence'
    if checklist is not None:
        if topic not in {'materials', 'general'}:
            data['user_checklist_status'] = 'topic_mismatch'
        elif checklist['profile'] != result['profile']:
            data['user_checklist_status'] = 'profile_mismatch'
        else:
            source = {'id': 'U1', 'kind': 'user_checklist', 'url': checklist['source_url'],
                      'scope': 'user_supplied_profile', 'generated_on': checklist['generated_on'],
                      'profile': checklist['profile'], 'final_url_checked': False}
            sources.append(source)
            documents.append({**source, 'text': checklist['text']})
            data['user_checklist_status'] = 'included'
            message += ' U1 是用户提供的 Visa Wizard 清单副本，生成日期由用户填写，未在线核验。'
            if status in {'no_evidence', 'live_unavailable_snapshot_only'}:
                status = 'user_checklist_available'
    return envelope(status, message, data, sources)
