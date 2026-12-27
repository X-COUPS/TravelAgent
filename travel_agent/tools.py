"""Travel tool interfaces. No fabricated visa, flight, transit or hotel data."""
from langchain_core.tools import tool
from .contracts import unavailable
from .visa_focus import focused_question

@tool
def visa_lookup(query: str) -> dict:
    """查询签证政策、办理步骤、所需材料、过境要求。query 包含目的地和申请人条件。当前仅占位。"""
    return unavailable("visa")

@tool
def flight_search(query: str) -> dict:
    """按出发地、目的地、日期区间、人数、行李等查询机票报价。当前仅占位。"""
    return unavailable("flights")

@tool
def transit_search(query: str) -> dict:
    """查询两地之间公共交通、班次、运营商及换乘信息。当前仅占位。"""
    return unavailable("transit")

@tool
def hotel_search(query: str) -> dict:
    """按日期、位置、人数、预算、景观偏好查询酒店和房型。当前仅占位。"""
    return unavailable("hotels")

TOOLS = [visa_lookup, flight_search, transit_search, hotel_search]

# Real-mode visa tools; demo retains original deterministic fixtures.
from .visa_sources import discover, fetch

@tool
def search_visa_sources(destination: str) -> dict:
    """匹配预先登记的官方签证资料入口。destination 仅支持 法国/France 或 申根/Schengen；返回候选 source_id，不代表已读取网页。"""
    return discover(destination)

@tool
def fetch_official_page(source_id: str) -> dict:
    """读取 search_visa_sources 返回的官方 source_id 的 HTML 正文片段及来源时间；不接受网址，不代表个性化签证要求已核实。"""
    return fetch(source_id)

from .web_search import search_web
from .visa_sources import fetch_url

@tool
def web_search(query: str) -> dict:
    """实时搜索法国及申根官方签证网页。query 为不含姓名、证件号码、邮箱等隐私的搜索关键词。返回候选 URL 和搜索摘要，不代表已读取或核实政策。"""
    return search_web(query)

@tool
def fetch_discovered_page(url: str) -> dict:
    """读取 web_search 返回且符合官方域名白名单的 HTTPS URL 正文。只支持 HTML，不能读取任意网站或保证政策适用性。"""
    return fetch_url(url)

LEGACY_LIVE_TOOLS = [search_visa_sources, fetch_official_page, web_search, fetch_discovered_page,
              flight_search, transit_search, hotel_search]

# V0.2.3 exposes one bounded visa retrieval entrypoint in live mode.
from langgraph.prebuilt import ToolRuntime
from .hybrid_retrieval import retrieve_for_profile, turn_slot
from .visa_sources import envelope

@tool
def retrieve_visa_evidence(destination: str, runtime: ToolRuntime, nationality: str | None = None,
                           passport_type: str | None = None, residence_country: str | None = None,
                           application_country: str | None = None, purpose: str | None = None,
                           stay_days: int | None = None, itinerary_scope: str | None = None,
                           request_type: str = 'personal') -> dict:
    """按结构化条件检索官方签证候选正文。personal 仅支持法国、China、ordinary、mainland China 居住及递交、tourism、1–90天、france_only；必须来自用户明确提供的信息，缺失先追问，不猜测。明确询问申根通用规则时可用 destination=Schengen, request_type=general_schengen，不用于个人结论。每轮最多一次，不传姓名、号码、邮箱等敏感信息。"""
    if not turn_slot(runtime.state.get('messages', []), runtime.tool_call_id):
        return envelope('budget_exhausted', '本轮只允许一次混合检索；请根据已有证据回答，不足时说明限制。')
    return retrieve_for_profile(destination, nationality, passport_type, residence_country,
                                application_country, purpose, stay_days, itinerary_scope, request_type)

# Keep V0.2.4 entrypoint for regression tests / independent use; only expose new tool in live mode.
from .visa_knowledge import retrieve_knowledge
from .visa_checklist import TravelContext

VISA_TOPIC_QUERIES = {
    'materials': '签证申请所需材料、申请表、照片、保险及证明文件',
    'appointment': '签证预约、材料递交、指纹采集及办理流程',
    'fees': '签证申请费、服务费及缴费方式',
    'general': '签证申请要求、材料、预约、费用及办理时间',
}


@tool
def retrieve_visa_knowledge(destination: str, runtime: ToolRuntime[TravelContext | None, dict],
                            topic: str = 'general', mode: str = 'current', nationality: str | None = None,
                            passport_type: str | None = None, residence_country: str | None = None,
                            application_country: str | None = None, purpose: str | None = None,
                            stay_days: int | None = None, itinerary_scope: str | None = None,
                            request_type: str = 'personal') -> dict:
    """检索本地RAG及实时官方资料。查询由程序根据主题生成；topic: materials/appointment/fees/general（多主题或其他用 general）；mode: current 默认，明确只问背景参考且非个人办理时可用 reference。personal 范围仅法国、China、ordinary、mainland China 居住及递交、tourism、1–90天、france_only；缺失先追问。明确问申根一般规则才用 destination=Schengen, request_type=general_schengen。每轮最多一次。返回历史快照 L、联网候选 W，以及匹配时用户提供的清单 U；都需要标明证据和适用范围。"""
    if not turn_slot(runtime.state.get('messages', []), runtime.tool_call_id):
        return envelope('budget_exhausted', '本轮只允许一次签证检索，请根据已有资料说明限制。')
    profile_args=dict(destination=destination,nationality=nationality,passport_type=passport_type,
        residence_country=residence_country,application_country=application_country,purpose=purpose,
        stay_days=stay_days,itinerary_scope=itinerary_scope,request_type=request_type)
    question = focused_question(runtime.state.get('messages', []), topic, VISA_TOPIC_QUERIES.get(topic, ''))
    checklist = (runtime.context or {}).get('visa_checklist')
    if checklist is None:
        return retrieve_knowledge(question, topic, mode, profile_args)
    return retrieve_knowledge(question, topic, mode, profile_args, checklist=checklist)

LIVE_TOOLS = [retrieve_visa_knowledge, flight_search, transit_search, hotel_search]
