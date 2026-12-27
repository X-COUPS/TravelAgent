"""Bounded public visa retrieval. No model calls inside this module."""
import hashlib
import os
import time
from datetime import datetime, timezone
import requests
from .visa_sources import CHINA_ANNEX_URL, allowed, discover, envelope, fetch_url
from .web_search import search_deepseek
from .visa_profile import build_profile, build_query, eligible, clean_text

FETCH_URL = 'https://api.deepseek.com/v1/tools/fetch'
MAX_DIRECT = 3
MAX_FETCH = 2
MAX_DOCS = 2
MAX_DOC_CHARS = 6000
MIN_CHARS = 200


def usable(text):
    return (isinstance(text, str) and len(text.strip()) >= MIN_CHARS and not any(
        marker in text.casefold() for marker in ('verify you are human', 'access denied',
          'checking your browser', 'captcha challenge', 'just a moment...')))


def fetch_deepseek(url):
    if not allowed(url):
        return envelope('invalid_url', '网址不符合官方域名规则。')
    key = os.getenv('DEEPSEEK_API_KEY', '').strip()
    if not key and os.getenv('OPENAI_BASE_URL', '').strip().rstrip('/') in (
            'https://api.deepseek.com', 'https://api.deepseek.com/v1'):
        key = os.getenv('OPENAI_API_KEY', '').strip()
    if not key:
        return envelope('missing_config', '未配置 DeepSeek 密钥。')
    data = {}
    try:
        with requests.post(FETCH_URL, json={'url': url}, headers={'Authorization': 'Bearer '+key},
                           timeout=(10, 20), allow_redirects=False) as r:
            data['http_status'] = r.status_code
            if r.status_code != 200:
                return envelope('http_error', f'Fetch HTTP {r.status_code}', data)
            if len(r.content) > 2_000_000:
                return envelope('too_large', '响应过大。', data)
            body = r.json()
    except (requests.exceptions.RequestException, ValueError) as exc:
        data['error_type'] = type(exc).__name__
        return envelope('timeout' if isinstance(exc, requests.exceptions.Timeout) else 'fetch_error', 'Fetch 请求失败。', data)
    if not isinstance(body, dict) or not usable(body.get('content')):
        return envelope('no_content', '没有通过正文初筛。', data)
    text = body['content']
    data.update(text=text[:16000], truncated=len(text)>16000)
    # Fetch API reports title/content, not final redirected URL. Do not claim verified final origin.
    return envelope('ok', '获取到第三方服务返回的正文；最终跳转地址未独立核验。', data,
                    [{'url':url,'title':str(body.get('title') or '')[:200],
                      'retrieved_at':datetime.now(timezone.utc).isoformat()}])


def turn_slot(messages, call_id):
    """Only the first hybrid tool call ID in the latest user turn may do I/O.
    Counts calls, not completed results, so parallel calls share the same limit.
    Not a durable exactly-once guarantee on checkpoint replay.
    """
    calls = []
    for m in messages:
        if getattr(m, 'type', None) == 'human':
            calls = []
        elif getattr(m, 'type', None) == 'ai':
            calls.extend(c.get('id') for c in m.tool_calls if c.get('name') in ('retrieve_visa_evidence','retrieve_visa_knowledge'))
    return bool(call_id and calls and calls[0] == call_id and calls.count(call_id)==1)


def retrieve(destination, query, *, profile=None, include_china_annex=False):
    registry = discover(destination)
    if registry['status'] != 'ok':
        return registry
    if not isinstance(query, str) or not query.strip() or len(query.strip()) > 128:
        return envelope('invalid_query', '请提供 1–128 字符的非敏感签证搜索词。')
    started = time.monotonic()
    counts = {'search':0,'direct':0,'fetch':0}
    attempts, docs, sources, candidates = [], [], [], []
    seen_urls, hashes, accepted_urls = set(), set(), set()
    accepted_groups, rejected, document_rejections = set(), [], []
    # Allow one extra source for the China annex without displacing the general overview.
    doc_limit = MAX_DOCS + int(include_china_annex)

    def scope_ok(url, stage):
        if profile is None: return allowed(url), None, None
        ok, scope, group = eligible(url, profile)
        if not ok:
            rejected.append({'url': url if scope != 'rejected' else None, 'stage': stage,
                             'reason': 'scope_not_recognized_or_outside_profile', 'scope': scope})
        return ok, scope, group

    def log(method, url, result, t):
        d = result.get('data') or {}
        attempts.append({'method':method,'url':url,'status':result['status'],
                         'seconds':round(time.monotonic()-t,3),
                         'http_status':d.get('http_status'), 'error_type':d.get('error_type'),
                         **({'url_rejection_reason': d['url_rejection_reason']}
                            if 'url_rejection_reason' in d else {}),
                         'message':result.get('message','')})

    def add(text, source, method, truncated=False):
        url = source.get('url')
        ok, scope, group = scope_ok(url, 'document')
        if not ok or url in accepted_urls or (group and group in accepted_groups):
            return False
        text, removed, cleaning = clean_text(text) if profile is not None else (text,0,'legacy')
        if not usable(text):
            document_rejections.append({'url': url, 'method': method,
                                        'reason': cleaning if cleaning == 'cookie_boundary_unknown' else 'insufficient_content'})
            return False
        digest=hashlib.sha256(' '.join(text.split()).encode()).hexdigest()
        if digest in hashes:
            accepted_urls.add(url)
            return False
        hashes.add(digest); accepted_urls.add(url)
        if group: accepted_groups.add(group)
        source=dict(source, method=method, final_url_checked=(method=='requests'))
        if profile is not None: source.update(scope_class=scope, scope_check='url_heuristic_only')
        sources.append(source)
        docs.append({'url':url,'text':text[:MAX_DOC_CHARS], 'truncated':bool(truncated or len(text)>MAX_DOC_CHARS), 'method':method, **({'scope_class':scope,'cleaning':cleaning,'removed_prefix_chars':removed} if profile is not None else {})})
        return True

    if include_china_annex:
        counts['direct'] += 1
        t = time.monotonic()
        annex = fetch_url(CHINA_ANNEX_URL)
        log('requests', CHINA_ANNEX_URL, annex, t)
        if annex['status'] == 'ok':
            add(annex['data']['text'], annex['sources'][0], 'requests', annex['data'].get('truncated', False))

    counts['search'] += 1
    t=time.monotonic(); search=search_deepseek(query, need_content=True); log('search',None,search,t)
    sd=search.get('data') or {}
    # Search snippets/summary never substitute for content.
    for c in sd.get('candidates',[]):
        url=c.get('url')
        # The pinned PDF is accepted only after directly reading and validating it.
        if url == CHINA_ANNEX_URL or not scope_ok(url, 'search_candidate')[0] or url in seen_urls:
            continue
        seen_urls.add(url); candidates.append(c)
        if profile is None and len(docs)<MAX_DOCS:
            add(c.get('content'), {'url':url,'title':c.get('title',''),
                'retrieved_at':sd.get('searched_at'),'scope':'需核实申请地及政策适用范围'},
                'search_content',c.get('content_truncated',False))
    for c in registry['data']['candidates']:
        if scope_ok(c['url'], 'registry_candidate')[0] and c['url'] not in seen_urls:
            seen_urls.add(c['url']); candidates.append(c)
    if profile is not None:
        # Prefer already available content within each scope; China before general rules.
        candidates.sort(key=lambda c: (eligible(c['url'],profile)[1]!='mainland_china',
                                      not usable(c.get('content')),))
    # Legacy mode uses search content first; structured mode prioritizes local scope.
    for c in candidates:
        if len(docs)>=doc_limit: break
        url=c['url']
        group=eligible(url,profile)[2] if profile is not None else None
        if url in accepted_urls or (group and group in accepted_groups): continue
        if profile is not None and add(c.get('content'), {'url':url,'title':c.get('title',''),
                'source_sections':c.get('source_sections', []),
                'retrieved_at':sd.get('searched_at'),'scope':'需核实申请地及政策适用范围'},
                'search_content',c.get('content_truncated',False)):
            continue
        if url in accepted_urls: continue
        if counts['direct']>=MAX_DIRECT: continue
        counts['direct']+=1
        t=time.monotonic(); r=fetch_url(url); log('requests',url,r,t)
        d=r.get('data') or {}
        if r['status']=='ok' and usable(d.get('text')):
            src=(r.get('sources') or [{}])[0]
            if add(d['text'],src,'requests',d.get('truncated',False)) or (profile is None and allowed(src.get('url'))):
                accepted_urls.add(url)
                continue
        if r['status']=='ok' and not scope_ok((r.get('sources') or [{}])[0].get('url'), 'redirect_final')[0]: continue
        # Do not try a paid service for unsafe or blocked redirects or invalid targets.
        if r['status'] in {'invalid_url','blocked_redirect','unsupported_content','too_large'}: continue
        if r['status'] == 'http_error' and d.get('http_status') in (401, 403):
            attempts[-1]['fallback_skipped'] = 'origin_access_denied'
            continue
        if counts['fetch']>=MAX_FETCH: continue
        # Don't send additional paid requests after a definitive provider auth/balance/security rejection.
        if sd.get('http_status') in (401,402,403) or any(a['method']=='fetch' and a['http_status'] in (401,402,403) for a in attempts): continue
        counts['fetch']+=1
        t=time.monotonic(); r=fetch_deepseek(url); log('fetch',url,r,t)
        d=r.get('data') or {}
        if r['status']=='ok':
            add(d.get('text'), (r.get('sources') or [{}])[0], 'deepseek_fetch',d.get('truncated',False))
    data={'method':'hybrid','documents':docs,'attempts':attempts,'attempt_counts':counts,
          'limits':{'search':1,'direct':MAX_DIRECT,'fetch':MAX_FETCH,'documents':doc_limit,'chars_per_document':MAX_DOC_CHARS},
          'seconds':round(time.monotonic()-started,3),'policy_applicability_checked':False,
          'semantic_sufficiency_checked':False,'snippet_is_policy_evidence':False,
          'document_rejections': document_rejections,
          'search_filter': {k: sd[k] for k in ('raw_count', 'accepted_count', 'filter_counts', 'normalization_counts') if k in sd}}
    if profile is not None:
        data.update(profile=profile, effective_query=sd.get('effective_query',query), rejected_candidates=rejected,
                    scope_filter='conservative URL heuristics; not policy verification',
                    china_harmonized_document_count=sum(d.get('scope_class')=='china_harmonized' for d in docs),
                    local_scope_document_count=sum(d.get('scope_class')=='mainland_china' for d in docs))
    message = ('已获取候选正文，需判断相关性和适用范围。' if docs
               else '各可用方式未取得合格候选正文，不猜测签证政策。')
    if profile and profile['request_type'] == 'personal' and not data['local_scope_document_count']:
        message += ' 本轮未取得中国大陆申请范围的法国签证正文。'
    return envelope('ok' if docs else 'no_evidence', message, data, sources)


def retrieve_for_profile(destination, nationality=None, passport_type=None, residence_country=None,
                         application_country=None, purpose=None, stay_days=None, itinerary_scope=None,
                         request_type='personal', *, topic=None, focus=()):
    profile,error=build_profile(destination,nationality,passport_type,residence_country,
                                application_country,purpose,stay_days,itinerary_scope,request_type)
    if error: return error
    use_annex = request_type == 'personal' and topic in {'materials', 'general'}
    return retrieve(profile['destination'], build_query(profile, topic, focus), profile=profile,
                    include_china_annex=use_annex)
