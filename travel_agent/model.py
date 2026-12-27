"""Two modes: scripted offline graph fixture or real tool-calling model."""
import os
from uuid import uuid4
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from .prompts import SYSTEM_PROMPT
from .tools import LIVE_TOOLS

RULES = (
    ("visa_lookup", ("签证", "申根", "美签", "英签", "澳签")),
    ("flight_search", ("机票", "航班", "飞机")),
    ("transit_search", ("公交", "公共交通", "交通", "大巴", "小巴", "地铁")),
    ("hotel_search", ("酒店", "住宿", "青旅")),
)

def demo_model(messages):
    """Scripted test fixture; NOT an LLM and NOT actual travel advice."""
    last_user = max(i for i, msg in enumerate(messages) if isinstance(msg, HumanMessage))
    turn = messages[last_user:]
    if any(isinstance(msg, ToolMessage) for msg in turn):
        return AIMessage(content="[演示] 已收到工具占位结果：尚未接入真实数据，不能给出核实后的旅游信息。")
    text = str(turn[0].content)
    if any(x in text for x in ("监控", "邮件", "邮箱", "降价提醒")):
        return AIMessage(content="[演示] 价格监控及邮件通知尚未实现。")
    names = [name for name, keys in RULES if any(key in text for key in keys)]
    if not names:
        return AIMessage(content="[演示] 请指定想测试的能力：签证、机票、公共交通或酒店。")
    return AIMessage(content="", tool_calls=[
        {"name": name, "args": {"query": text}, "id": uuid4().hex, "type": "tool_call"}
        for name in names
    ])

def live_model():
    from langchain_openai import ChatOpenAI
    name = os.getenv("TRAVEL_MODEL")
    if not name or not os.getenv("OPENAI_API_KEY"):
        raise ValueError("live 模式需要在 .env 配置 TRAVEL_MODEL 和 OPENAI_API_KEY")
    kwargs = {"model": name, "api_key": os.environ["OPENAI_API_KEY"],
              "timeout": 30, "max_retries": 1, "use_responses_api": False}
    if os.getenv("OPENAI_BASE_URL"):
        kwargs["base_url"] = os.environ["OPENAI_BASE_URL"]
    if os.getenv("OPENAI_BASE_URL", "").rstrip("/") in (
        "https://api.deepseek.com", "https://api.deepseek.com/v1"
    ):
        kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
    model = ChatOpenAI(**kwargs).bind_tools(LIVE_TOOLS)
    def call(messages):
        return model.invoke([SystemMessage(content=SYSTEM_PROMPT), *messages])
    return call
