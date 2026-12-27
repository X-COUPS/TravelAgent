"""Official source discovery and bounded HTML retrieval; no LLM or search API.
Source identity is checked, not the correctness/applicability of individual claims.
"""
from datetime import datetime, timezone
from io import BytesIO
import re
from urllib.parse import urlsplit, urljoin
import requests
from bs4 import BeautifulSoup

CHINA_ANNEX_URL = 'https://home-affairs.ec.europa.eu/document/download/99f6ef02-bd70-4c1e-bc35-b780bea8c9da_en'
CHINA_ANNEX_TITLE = 'European Commission — C(2024) 6135 annex for short-stay visas lodged in China'
CHINA_ANNEX_SCOPE = '申根短期签证在中国递交的统一支持材料，非 Visa Wizard 个性化清单'

SOURCES = {
    'eu_schengen': {'title': 'European Commission — Applying for a Schengen visa', 'url': 'https://home-affairs.ec.europa.eu/policies/schengen/schengen-visas/applying-schengen-visa_en', 'scope': '申根通用申请规则，不是各国本地材料清单'},
    'france_china': {'title': 'France-Visas — 中国', 'url': 'https://www.france-visas.gouv.fr/zh/chine', 'scope': '在中国递交法国签证申请的地区指引；不适用于所有居住地'},
    'france_faq': {'title': 'France-Visas — FAQ', 'url': 'https://www.france-visas.gouv.fr/en/faq', 'scope': '法国签证通用问题，个性化材料需使用官方 Visa Wizard'},
}
# Exact host allowlist, not a list of preselected pages. Initial scope only.
ALLOWED_HOSTS = {'home-affairs.ec.europa.eu', 'www.france-visas.gouv.fr', 'france-visas.gouv.fr',
                 'www.diplomatie.gouv.fr', 'cn.ambafrance.org'}
MAX_BYTES = 2_000_000
MAX_CHARS = 16_000
MAX_REDIRECTS = 4
TIMEOUT = (5, 12)  # connect/read, not a hard total deadline


def envelope(status, message, data=None, sources=None):
    return {'capability': 'visa', 'status': status, 'verified': False,
            'data': data, 'sources': sources or [], 'message': message}


def discover(destination: str):
    name = destination.strip().casefold()
    if name in {'法国', 'france'}:
        ids = ['eu_schengen', 'france_china', 'france_faq']
    elif name in {'申根', '申根地区', 'schengen'}:
        ids = ['eu_schengen']
    else:
        return envelope('unsupported', '静态注册表仅覆盖法国及申根通用资料；未查询其他国家。')
    return envelope('ok', '注册表匹配成功；这些只是候选来源，尚未读取网页。',
                    {'method': 'registry', 'candidates': [dict(source_id=i, **SOURCES[i]) for i in ids]})


def url_rejection_reason(url):
    """Return a fixed reason code, without retaining any URL components."""
    if not isinstance(url, str):
        return 'not_string'
    if len(url) > 2048:
        return 'too_long'
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c == chr(92) for c in url):
        return 'unsafe_character'
    try:
        p = urlsplit(url)
        if p.scheme != 'https':
            return 'non_https'
        if '%' in p.netloc:
            return 'encoded_authority'
        if p.username is not None or p.password is not None:
            return 'userinfo'
        if p.hostname not in ALLOWED_HOSTS:
            return 'host_not_allowed'
        if p.port not in (None, 443):
            return 'nonstandard_port'
    except ValueError:
        return 'malformed_url'
    if '?' in url:
        return 'query'
    if '#' in url:
        return 'fragment'
    return None


def allowed(url):
    return url_rejection_reason(url) is None


FRANCE_CHINA_PAGE = 'https://france-visas.gouv.fr/zh/chine'
FRANCE_CHINA_SECTIONS = {FRANCE_CHINA_PAGE + '#' + n: n for n in ('1', '2')}


def normalize_source_url(url):
    """Normalize exact official aliases and return a safe rule name for auditing."""
    if isinstance(url, str):
        if url in FRANCE_CHINA_SECTIONS:
            return FRANCE_CHINA_PAGE, 'france_china_numeric_section'
        overview = SOURCES['eu_schengen']['url']
        if url == overview + '?prefLang=en':
            return overview, 'eu_overview_english_preference'
        if url.startswith(CHINA_ANNEX_URL):
            suffix = url[len(CHINA_ANNEX_URL):]
            if re.fullmatch(r'#page=[1-5]', suffix):
                return CHINA_ANNEX_URL, 'china_annex_page_fragment'
    return url, None


def extract(html):
    soup = BeautifulSoup(html, 'html.parser')
    for tag in soup(['script', 'style', 'nav', 'footer', 'header', 'noscript', 'form', 'aside']):
        tag.decompose()
    main = soup.select_one('main, [role=main], #main-content, article')
    if main is None:
        return None
    text = '\n'.join(line.strip() for line in main.get_text('\n', strip=True).splitlines() if line.strip())
    # Reject sparse, blocked or challenge pages; heuristic, not a guarantee.
    if len(text) < 200 or any(x in text.casefold() for x in ('verify you are human', 'access denied', 'checking your browser', 'captcha challenge', 'just a moment...')):
        return None
    return text


def extract_china_annex(body):
    from pypdf import PdfReader

    if not body.startswith(b'%PDF-'):
        return None
    reader = PdfReader(BytesIO(body))
    if reader.is_encrypted or len(reader.pages) != 5:
        return None
    cover = ' '.join((reader.pages[0].extract_text() or '').split())
    if 'C(2024) 6135' not in cover:
        return None
    text = ' '.join(' '.join(page.extract_text() or '' for page in reader.pages[1:3]).split())
    match = re.search(
        r'List of supporting documents to be submitted by applicants in China for short-stay visas'
        r'.*?General requirements irrespective of the purpose of travel.*?Individual tourism\b.*?'
        r'(?=\bb\.\s+Business visit or short professional training)',
        text, re.IGNORECASE,
    )
    return match[0] if match and 200 <= len(match[0]) <= MAX_CHARS else None


def fetch(source_id: str):
    if source_id not in SOURCES:
        return envelope('invalid_source', '仅允许注册表中的 source_id，不接受任意网址。')
    entry = SOURCES[source_id]
    return fetch_url(entry['url'], source_id, entry['title'], entry['scope'])


def fetch_url(url: str, source_id=None, title='动态发现的官方域名网页', scope='需核实目的地、申请地及政策适用范围'):
    # Only the initial source reference can use a documented alias.
    url, normalization = normalize_source_url(url)
    reason = url_rejection_reason(url)
    if reason:
        return envelope('invalid_url', '网址不符合官方来源规则。',
                        {'url_rejection_reason': reason})
    china_annex = url == CHINA_ANNEX_URL
    if china_annex:
        title, scope = CHINA_ANNEX_TITLE, CHINA_ANNEX_SCOPE
    try:
        with requests.Session() as session:
            for hop in range(MAX_REDIRECTS + 1):
                if not allowed(url):
                    return envelope('blocked_redirect', '网址或重定向不符合官方来源白名单。',
                                    {'url_rejection_reason': url_rejection_reason(url)})
                with session.get(url, timeout=TIMEOUT, allow_redirects=False, stream=True,
                                 headers={'User-Agent': 'TravelAgent/0.2.2 (educational; single-page retrieval)', 'Accept': ('application/pdf' if china_annex else 'text/html,application/xhtml+xml')}) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        if china_annex:
                            return envelope('blocked_redirect', '中国材料附件须从指定的欧委会地址直接读取。')
                        target = response.headers.get('Location')
                        if not target or hop == MAX_REDIRECTS:
                            return envelope('fetch_error', '重定向缺失或超过限制。')
                        # urljoin may discard an empty query or fragment delimiter.
                        if '?' in target or '#' in target:
                            return envelope('blocked_redirect', '重定向包含查询参数或片段。',
                                            {'url_rejection_reason': 'query' if '?' in target else 'fragment'})
                        try:
                            url = urljoin(url, target)
                        except ValueError:
                            return envelope('blocked_redirect', '重定向网址格式无效。')
                        continue
                    if response.status_code != 200:
                        return envelope('http_error', f'官方网页返回 HTTP {response.status_code}；未取得正文。',
                                        {'http_status': response.status_code})
                    content_type = response.headers.get('Content-Type', '').split(';')[0].strip().lower()
                    supported = ('application/pdf',) if china_annex else ('text/html', 'application/xhtml+xml')
                    if content_type not in supported:
                        return envelope('unsupported_content', '来源返回了不支持的文件类型。')
                    body = bytearray()
                    for chunk in response.iter_content(chunk_size=16384):
                        body.extend(chunk)
                        if len(body) > MAX_BYTES:
                            return envelope('too_large', '网页超过读取大小限制。')
                    if china_annex:
                        try:
                            text = extract_china_annex(bytes(body))
                        except ImportError:
                            return envelope('missing_dependency', '读取中国材料附件需要 pypdf。')
                        except Exception as exc:
                            return envelope('pdf_error', '未能读取欧委会附件正文。',
                                            {'error_type': type(exc).__name__})
                    else:
                        ct = response.headers.get('Content-Type', '')
                        html = (bytes(body).decode(response.encoding, errors='replace')
                                if 'charset=' in ct.lower() and response.encoding else bytes(body))
                        text = extract(html)
                    if text is None:
                        return envelope('no_content', '没有提取到足够的正文；可能是动态页面、布局变化或访问限制。')
                    evidence = {'source_id': source_id, 'title': title, 'url': url,
                                'retrieved_at': datetime.now(timezone.utc).isoformat(), 'scope': scope}
                    if normalization:
                        evidence['url_normalization'] = normalization
                    if china_annex:
                        evidence.update(document_date='2024-09-11', document_id='C(2024) 6135')
                    return envelope('ok', '已读取允许的官方来源正文片段，尚未核实具体政策是否适用于用户。',
                                    {'text': text[:MAX_CHARS], 'truncated': len(text) > MAX_CHARS,
                                     'source_identity_checked': True, 'policy_applicability_checked': False}, [evidence])
    except requests.exceptions.Timeout:
        return envelope('timeout', '官方网页访问超时。')
    except requests.exceptions.RequestException:
        return envelope('fetch_error', '官方网页网络请求失败。')
    return envelope('fetch_error', '未取得网页正文。')
