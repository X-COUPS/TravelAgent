"""Single-user CLI. Run in the project root. No background jobs."""
import argparse
import json
from pathlib import Path
from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from travel_agent.graph import build_graph
from travel_agent.model import demo_model, live_model
from travel_agent.tools import LIVE_TOOLS
from travel_agent.visa_checklist import load_visa_checklist


def show_updates(graph, graph_input, config, *, checklist=None):
    context = {"visa_checklist": checklist} if checklist is not None else None
    for event in graph.stream(graph_input, config, context=context, stream_mode="updates"):
        for node, update in event.items():
            if not isinstance(update, dict):
                continue
            for msg in update.get("messages", []):
                if isinstance(msg, AIMessage):
                    for call in msg.tool_calls:
                        print(f"[model → tool] {call['name']} {json.dumps(call.get('args', {}), ensure_ascii=False)}")
                    if msg.content:
                        print(f"[assistant] {msg.content}")
                elif isinstance(msg, ToolMessage):
                    # Only shorten the display; the graph receives the original full ToolMessage.
                    try:
                        result = json.loads(msg.content)
                        data = result.get("data")
                        if isinstance(data, dict) and isinstance(data.get("text"), str):
                            text = data["text"]
                            data["text"] = text[:400] + (" … [仅日志截短]" if len(text)>400 else "")
                            data["text_chars"] = len(text)
                        if isinstance(data, dict) and isinstance(data.get("documents"), list):
                            for doc in data["documents"]:
                                if isinstance(doc.get("text"), str):
                                    text = doc["text"]
                                    doc["text"] = text[:200] + (" … [仅日志截短]" if len(text)>200 else "")
                                    doc["text_chars"] = len(text)
                        display = json.dumps(result, ensure_ascii=False)
                    except (ValueError, TypeError, AttributeError):
                        display = str(msg.content)[:1000]
                    print(f"[tool → state] {msg.name or msg.tool_call_id}: {display}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["demo", "live", "visa"], default="demo")
    parser.add_argument("--thread", default="local-trip-1")
    parser.add_argument("--visa-checklist", type=Path,
                        help="本地 Visa Wizard 清单 JSON。匹配时正文会发送给模型并写入会话记录，请先移除个人敏感信息。")
    parser.add_argument("--online", action="store_true",help="visa 模式允许按需读取官网")
    parser.add_argument("--paid", action="store_true",help="visa 模式允许发送申请条件和资料给付费模型")
    parser.add_argument("--trace",type=Path,help="visa 模式追加本地追踪日志")
    parser.add_argument("--flight-quotes",type=Path,help="visa 模式加载本地往返航班报价 JSON")
    args = parser.parse_args()
    if args.flight_quotes and args.mode!="visa":
        parser.error("--flight-quotes 仅适用于 --mode visa")
    if args.mode=="visa":
        if args.visa_checklist is not None:
            parser.error("--visa-checklist 需要 --mode live")
        from travel_agent.visa_service import run
        return run(args)
    if args.online or args.paid or args.trace:
        parser.error("--online、--paid 和 --trace 仅用于 --mode visa")
    checklist = None
    if args.visa_checklist is not None:
        if args.mode != "live":
            parser.error("--visa-checklist 需要 --mode live")
        try:
            checklist = load_visa_checklist(args.visa_checklist)
        except OSError:
            parser.error("无法读取签证清单文件。")
        except ValueError as exc:
            parser.error(str(exc))
    load_dotenv()
    root = Path("data")
    root.mkdir(exist_ok=True)
    model_call = demo_model if args.mode == "demo" else live_model()
    # Separate mock and live checkpoints so mock history cannot pollute live mode.
    config = {"configurable": {"thread_id": args.thread}, "recursion_limit": 16}
    print(f"TravelAgent V0.3.2 | {args.mode} | thread={args.thread}")
    print("demo 使用占位工具；live 支持法国短期旅游及申根通用 Hybrid RAG 检索，其余工具仍为占位。不要输入敏感个人信息。/exit 退出；/resume 尝试恢复未完成图任务。")
    with SqliteSaver.from_conn_string(str(root / f"{args.mode}.sqlite")) as saver:
        graph = build_graph(model_call, saver, tools=LIVE_TOOLS if args.mode == "live" else None)
        while True:
            try:
                text = input("\n你：").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if text == "/exit":
                break
            if not text:
                continue
            try:
                pending = bool(graph.get_state(config).next)
                if text == "/resume":
                    if not pending:
                        print("没有待恢复的节点。")
                        continue
                    payload = None
                elif pending:
                    print("存在未完成节点；先 /resume 或退出后使用新的 --thread。当前尚不支持中途修改任务。")
                    continue
                else:
                    payload = {"messages": [HumanMessage(content=text)]}
                show_updates(graph, payload, config, checklist=checklist)
            except Exception as exc:
                # Don't print credentials, request payloads or unredacted stack traces.
                print(f"[error] {type(exc).__name__}。可检查配置后尝试 /resume；恢复尚待故障测试验证。")

if __name__ == "__main__":
    main()
