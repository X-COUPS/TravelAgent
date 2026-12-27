"""V0.2.4: explicit visa inputs and conservative evidence scope heuristics."""
import re
from urllib.parse import urlsplit, unquote
from .visa_sources import CHINA_ANNEX_URL, allowed, envelope

ALIASES = {
    'destination': {'france':'France','法国':'France','schengen':'Schengen','申根':'Schengen','申根地区':'Schengen'},
    'nationality': {'china':'China','chinese':'China','中国':'China','中国大陆':'China','mainland china':'China','中国国籍':'China'},
    'passport_type': {'ordinary':'ordinary','普通':'ordinary','普通护照':'ordinary','中国大陆普通护照':'ordinary'},
    'residence_country': {'china':'mainland China','mainland china':'mainland China','中国大陆':'mainland China','中国':'mainland China'},
    'application_country': {'china':'mainland China','mainland china':'mainland China','中国大陆':'mainland China','中国':'mainland China'},
    'purpose': {'tourism':'tourism','tourist':'tourism','旅游':'tourism'},
    'itinerary_scope': {'france_only':'france_only','法国唯一目的地':'france_only','仅法国':'france_only'},
}
MISSING = {'','unknown','unspecified','未提供','未知','不确定'}
LABELS = {'destination':'目的地','nationality':'国籍','passport_type':'护照类型','residence_country':'居住地',
          'application_country':'签证递交地','purpose':'旅行目的','stay_days':'总停留天数','itinerary_scope':'是否仅前往法国'}


def build_profile(destination, nationality=None, passport_type=None, residence_country=None,
                  application_country=None, purpose=None, stay_days=None, itinerary_scope=None,
                  request_type='personal'):
    if request_type == 'general_schengen':
        if ALIASES['destination'].get(str(destination).strip().casefold()) != 'Schengen':
            return None, envelope('unsupported','通用申根模式仅支持明确询问申根一般规则。')
        return {'destination':'Schengen','request_type':request_type}, None
    if request_type != 'personal':
        return None, envelope('invalid_profile','未知签证查询类型。')
    raw = dict(destination=destination,nationality=nationality,passport_type=passport_type,
               residence_country=residence_country,application_country=application_country,
               purpose=purpose,stay_days=stay_days,itinerary_scope=itinerary_scope)
    missing = [k for k,v in raw.items() if v is None or isinstance(v,str) and v.strip().casefold() in MISSING]
    if missing:
        return None, envelope('missing_profile','请仅追问用户尚未提供的必要条件。',
                              {'missing_fields':missing,'missing_labels':[LABELS[k] for k in missing]})
    p = {k: ALIASES[k].get(str(v).strip().casefold()) for k,v in raw.items() if k!='stay_days'}
    unsupported = [k for k,v in p.items() if v is None or k=='destination' and v!='France']
    if type(stay_days) is not int or not 1 <= stay_days <= 90:
        unsupported.append('stay_days')
    if unsupported:
        return None, envelope('unsupported_profile','当前个性化检索只覆盖中国大陆普通护照、在中国大陆居住并递交、仅赴法国短期旅游（1–90天）；其他情况暂不推断。',{'unsupported_fields':unsupported})
    return dict(p,stay_days=stay_days,request_type=request_type),None


def build_query(profile, topic=None, focus=()):
    from .visa_focus import FOCUS
    if topic in {"materials", "appointment", "fees", "general"}:
        base = ("Schengen visa", "site:home-affairs.ec.europa.eu") if profile["request_type"] == "general_schengen" else (
            "France tourist visa mainland China", "site:france-visas.gouv.fr")
        subject = {"materials": "supporting documents", "appointment": "appointment visa centre",
                   "fees": "visa fees service fee", "general": "application"}[topic]
        words = [base[0], subject]
        for key, (_, phrase) in FOCUS.items():
            if key in focus:
                term = {"funds": "financial means", "transport": "return ticket"}.get(key, phrase.split()[-1])
                if len(" ".join([*words, term, base[1]])) <= 128:
                    words.append(term)
        return " ".join([*words, base[1]])
    if profile['request_type']=='general_schengen':
        return 'Schengen visa application documents fees processing time site:home-affairs.ec.europa.eu'
    # No free-form user or model text is forwarded to the provider.
    return 'France tourist visa application in mainland China site:france-visas.gouv.fr'

# The current evidence scope is deliberately conservative. New URL families need review.
GENERAL_SLUGS = {'visa-de-court-sejour','short-stay-visa','faq','tourisme','tourism','tourist-or-private-visit',
                 'demande-de-visa','visa-application','les-etapes-de-la-demande-de-visa','visa-application-process',
                 'visa-fees','tarifs','frais-de-visa','visa-wizard'}
CHINA_SLUGS = {'chine','china','中国','中国大陆'}


def classify_url(url):
    """Returns (scope, dedup group); URL rules are NOT policy applicability proof."""
    if not allowed(url): return 'rejected', None
    if url == CHINA_ANNEX_URL:
        return 'china_harmonized', 'eu:china-short-stay-annex'
    p=urlsplit(url); parts=[unquote(x).casefold() for x in p.path.split('/') if x]
    slug=parts[-1] if parts else ''
    if p.hostname=='home-affairs.ec.europa.eu' and 'schengen-visas' in parts:
        return 'general', 'eu:'+slug
    if p.hostname in {'france-visas.gouv.fr','www.france-visas.gouv.fr'}:
        # Recognize only known single-page route forms; other locales/paths are not guessed.
        prefix=parts[:-1]
        if prefix and prefix[0] in {'en','fr','zh','es','ja','de','ar','pt','ru','it','zh-cn'}:
            prefix=prefix[1:]
        if prefix==['web','france-visas']: prefix=[]
        if not prefix:
            if slug in CHINA_SLUGS: return 'mainland_china','fr:china'
            if slug in GENERAL_SLUGS: return 'general','fr:'+slug
    return 'unclassified',None


def eligible(url, profile):
    scope, group=classify_url(url)
    if profile['request_type']=='general_schengen':
        return scope=='general' and urlsplit(url).hostname=='home-affairs.ec.europa.eu',scope,group
    return scope in {'mainland_china','general','china_harmonized'},scope,group

# Remove a recognized leading consent panel only when a known content boundary exists.
COOKIE_START = re.compile(r'(?i)^\s*(?:[#*\s]*)(?:cookie\s*管理面板|cookie\s*(?:management|settings|consent)\s*(?:panel|centre|center)?|gestion des cookies|panneau de gestion des cookies)')
BOUNDARY = re.compile(r'(?im)^\s*(?:#{1,6}\s*)?(?:更改递交地点|change submission location|changer de lieu de dépôt|中国|china|chine|short-stay visa|visa de court séjour|tourisme|tourism)\s*$')


def clean_text(text):
    if not isinstance(text,str): return '',0,'not_text'
    text=text.strip()
    if not COOKIE_START.match(text): return text,0,'unchanged'
    m=BOUNDARY.search(text,0,min(len(text),4000))
    if m and m.start()>0:
        return text[m.start():].strip(),m.start(),'leading_cookie_removed'
    # Do not treat an unrecognized consent block as reliable evidence or guess its boundary.
    return '',len(text),'cookie_boundary_unknown'
