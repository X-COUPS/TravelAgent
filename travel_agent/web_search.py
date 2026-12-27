"""Independent live search provider. Search results are candidates, not evidence."""
import os
from datetime import datetime, timezone
import requests
from .visa_sources import ALLOWED_HOSTS, FRANCE_CHINA_SECTIONS, FRANCE_CHINA_PAGE, envelope, normalize_source_url, url_rejection_reason

SEARCH_URL = 'https://api.tavily.com/search'
MAX_RESULTS = 5


def admit_candidate(item, field, seen, filter_counts, normalization_counts):
    """Validate and deduplicate a search result, counting only safe reason codes."""
    if isinstance(item, dict):
        url, rule = normalize_source_url(item.get(field))
        reason = url_rejection_reason(url)
        if reason is None:
            if rule:
                normalization_counts[rule] = normalization_counts.get(rule, 0) + 1
            if url in seen:
                reason = 'duplicate'
            elif len(seen) >= MAX_RESULTS:
                reason = 'result_limit'
    else:
        reason = 'invalid_result'
    if reason is not None:
        filter_counts[reason] = filter_counts.get(reason, 0) + 1
        return None
    seen.add(url)
    return url


def search_tavily(query: str):
    if not isinstance(query, str) or not query.strip() or len(query) > 400:
        return envelope('invalid_query', '请输入 1–400 字符的非敏感搜索关键词。')
    key = os.getenv('TAVILY_API_KEY', '').strip()
    if not key:
        return envelope('missing_config', '动态搜索需要 TAVILY_API_KEY；可继续使用静态注册表。')
    payload = {'query': query.strip(), 'search_depth': 'basic', 'max_results': MAX_RESULTS,
               'include_domains': sorted(ALLOWED_HOSTS), 'include_answer': False,
               'include_raw_content': False, 'auto_parameters': False}
    try:
        # No redirects: never forward the search provider's key to a different URL.
        with requests.post(SEARCH_URL, json=payload, headers={'Authorization': 'Bearer '+key},
                           timeout=(5, 20), allow_redirects=False) as response:
            if response.status_code != 200:
                return envelope('search_http_error', f'搜索 API HTTP {response.status_code}；未取得候选网页。')
            if len(response.content) > 2_000_000:
                return envelope('too_large', '搜索返回体过大。')
            body = response.json()
    except requests.exceptions.Timeout:
        return envelope('timeout', '搜索 API 超时。')
    except (ValueError, requests.exceptions.RequestException):
        return envelope('search_error', '搜索 API 请求失败或返回格式错误。')
    if not isinstance(body, dict) or not isinstance(body.get('results'), list):
        return envelope('search_error', '搜索 API 缺少有效 results 列表。')
    candidates, seen = [], set()
    filter_counts, normalization_counts = {}, {}
    for item in body['results']:
        url = admit_candidate(item, 'url', seen, filter_counts, normalization_counts)
        if url is None:
            continue
        candidates.append({'url': url, 'title': str(item.get('title') or '')[:200],
                           'snippet': str(item.get('content') or '')[:350]})
    data = {'raw_count': len(body['results']), 'accepted_count': len(candidates),
            'filter_counts': filter_counts, 'normalization_counts': normalization_counts,
            'method': 'tavily', 'query': query.strip(), 'searched_at': datetime.now(timezone.utc).isoformat(),
            'candidates': candidates, 'snippet_is_policy_evidence': False}
    if not candidates:
        return envelope('no_results', '没有通过本地域名及 URL 校验的搜索结果；尚未读取正文。', data)
    return envelope('ok', '动态搜索成功；候选网页尚未读取，摘要不是政策证据。', data)



def search_duckduckgo(query: str):
    """DDGS provider; legacy function name retained for compatibility."""
    try:
        from ddgs import DDGS
    except ImportError:
        return envelope('missing_dependency', '请先安装 ddgs。')
    backend = os.getenv('DDGS_BACKEND', 'auto').strip().lower() or 'auto'
    # Restrict search queries first, then independently validate all returned URLs.
    queries = [f'{query.strip()} site:france-visas.gouv.fr',
               f'{query.strip()} site:home-affairs.ec.europa.eu',
               query.strip()]
    candidates, seen, attempts = [], set(), []
    filter_counts, normalization_counts = {}, {}
    successful = False
    for search_query in queries:
        try:
            results = DDGS(timeout=20).text(search_query, max_results=10, backend=backend)
            if not isinstance(results, list):
                raise ValueError('Invalid search result')
        except Exception as exc:
            attempts.append({'query': search_query, 'status': 'error', 'error_type': type(exc).__name__})
            continue
        successful = True
        before = len(candidates)
        for item in results:
            url = admit_candidate(item, 'href', seen, filter_counts, normalization_counts)
            if url is None:
                continue
            candidates.append({'url': url, 'title': str(item.get('title') or '')[:200],
                               'snippet': str(item.get('body') or '')[:350]})
        attempts.append({'query': search_query, 'status': 'ok', 'raw_count': len(results),
                         'accepted_count': len(candidates) - before})
        # Try both targeted searches; skip the broad query if any candidate survived.
        if len(candidates) >= MAX_RESULTS or (search_query == queries[1] and candidates):
            break
    data = {'raw_count': sum(a.get('raw_count', 0) for a in attempts),
            'accepted_count': len(candidates), 'filter_counts': filter_counts,
            'normalization_counts': normalization_counts,
            'method': 'ddgs', 'backend': backend, 'query': query.strip(),
            'searched_at': datetime.now(timezone.utc).isoformat(), 'attempts': attempts,
            'candidates': candidates, 'snippet_is_policy_evidence': False}
    if candidates:
        return envelope('ok', '动态搜索返回官方域名候选网页；尚未读取或核实政策。', data)
    if successful:
        return envelope('no_results', '未获得通过官方域名校验的候选网页；可使用静态来源。', data)
    return envelope('search_error', 'DDGS 各次搜索均失败；可使用静态来源。', data)


DEEPSEEK_SEARCH_URL = 'https://api.deepseek.com/v1/tools/search'


def search_deepseek(query: str, need_content: bool = False):
    """Discover URLs via DeepSeek Search, not the chat model or page fetch."""
    query = query.strip()
    if not query or len(query) > 128:
        return envelope('invalid_query', 'DeepSeek Search 需要 1–128 字符的非敏感关键词，请缩短搜索词。')
    key = os.getenv('DEEPSEEK_API_KEY', '').strip()
    # Reuse the model key only when explicitly configured for the official provider.
    base = os.getenv('OPENAI_BASE_URL', '').strip().rstrip('/')
    if not key and base in ('https://api.deepseek.com', 'https://api.deepseek.com/v1'):
        key = os.getenv('OPENAI_API_KEY', '').strip()
    if not key:
        return envelope('missing_config', '请配置 DEEPSEEK_API_KEY 或官方 DeepSeek 模型地址及 OPENAI_API_KEY。')
    scope = ' site:france-visas.gouv.fr OR site:home-affairs.ec.europa.eu'
    scoped_query = query + scope if 'site:' not in query.lower() and len(query + scope) <= 128 else query
    data = {'method': 'deepseek', 'query': query, 'effective_query': scoped_query,
            'searched_at': datetime.now(timezone.utc).isoformat(), 'candidates': [],
            'snippet_is_policy_evidence': False}
    data['stage'] = 'request'
    try:
        # Match the successful standalone request, retaining redirect protection.
        with requests.post(DEEPSEEK_SEARCH_URL,
                           json={'query': scoped_query, 'count': MAX_RESULTS, 'need_content': need_content},
                           headers={'Authorization': 'Bearer '+key},
                           timeout=(10, 60), allow_redirects=False) as response:
            data['http_status'] = response.status_code
            data['stage'] = 'http_status'
            if response.status_code != 200:
                return envelope('search_http_error', f'DeepSeek Search HTTP {response.status_code}；可使用静态来源。', data)
            data['stage'] = 'response_size'
            if len(response.content) > 2_000_000:
                return envelope('too_large', '搜索返回体过大。', data)
            data['stage'] = 'json_decode'
            body = response.json()
    except (ValueError, requests.exceptions.RequestException) as exc:
        # Only log exception class names, never request headers, keys or raw exception text.
        data['error_type'] = type(exc).__name__
        chain, visited = [], set()
        current = exc
        while current is not None and id(current) not in visited and len(chain) < 6:
            visited.add(id(current))
            chain.append(type(current).__name__)
            current = current.__cause__ or current.__context__
        data['error_chain'] = chain
        if isinstance(exc, requests.exceptions.Timeout):
            return envelope('timeout', 'DeepSeek Search 超时；可使用静态来源。', data)
        return envelope('search_error', 'DeepSeek Search 请求失败或返回格式错误；请查看 stage 和 error_type。', data)
    data['stage'] = 'response_schema'
    if not isinstance(body, dict) or not isinstance(body.get('results'), list):
        return envelope('search_error', 'DeepSeek Search 缺少有效 results 列表。', data)
    data['stage'] = 'filter'
    seen = set()
    data['raw_count'] = len(body['results'])
    data['filter_counts'], data['normalization_counts'] = {}, {}
    # One canonical page can have different provider excerpts for each section.
    sections = {}
    for item in body['results']:
        if need_content and isinstance(item, dict) and isinstance(item.get('url'), str):
            section = FRANCE_CHINA_SECTIONS.get(item['url'])
            content = item.get('content')
            if section and isinstance(content, str) and content.strip():
                sections.setdefault(section, content)
        url = admit_candidate(item, 'url', seen, data['filter_counts'], data['normalization_counts'])
        if url is None:
            continue
        data['candidates'].append({'url': url, 'title': str(item.get('title') or '')[:200],
                                   'snippet': str(item.get('snippet') or '')[:350],
                                   'authority': item.get('authority'), 'rerank_score': item.get('rerank_score'),
                                   'date': item.get('date')})
        if need_content:
            content = item.get('content')
            if isinstance(content, str):
                data['candidates'][-1]['content'] = content[:16000]
                data['candidates'][-1]['content_truncated'] = len(content) > 16000
    for candidate in data['candidates']:
        if candidate['url'] == FRANCE_CHINA_PAGE and sections:
            # Keep an excerpt from each section inside the downstream document budget.
            parts = list(dict.fromkeys(sections.values()))
            limit = (6000 - 2 * (len(parts) - 1)) // len(parts)
            excerpts = []
            for part in parts:
                anchor = part.find('签证助手')
                start = max(0, anchor - limit // 3) if anchor >= 0 else 0
                excerpts.append(part[start:start + limit])
            candidate['source_sections'] = sorted(sections)
            candidate['content'] = '\n\n'.join(excerpts)
            candidate['content_truncated'] = True
            break
    data['accepted_count'] = len(data['candidates'])
    if not data['candidates']:
        return envelope('no_results', '未获得通过官方域名校验的候选网页；可使用静态来源。', data)
    data['stage'] = 'done'
    return envelope('ok', 'DeepSeek 动态搜索成功；正文可能存在，摘要不是政策证据。' if need_content else 'DeepSeek 动态搜索成功；候选网页尚未读取，摘要不是政策证据。', data)


def search_web(query: str):
    if not isinstance(query, str) or not query.strip() or len(query) > 400:
        return envelope('invalid_query', '请输入 1–400 字符的非敏感搜索关键词。')
    provider = os.getenv('SEARCH_PROVIDER', 'tavily').strip().lower()
    if provider in ('duckduckgo', 'ddgs'):
        return search_duckduckgo(query)
    if provider == 'deepseek':
        return search_deepseek(query)
    if provider == 'tavily':
        return search_tavily(query)
    return envelope('invalid_config', 'SEARCH_PROVIDER 仅支持 deepseek、ddgs、duckduckgo（旧配置别名）或 tavily。')
