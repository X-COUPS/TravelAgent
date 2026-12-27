"""Opt-in materials-only workflow inside the existing model -> tools -> model loop."""
import json
import re
from dataclasses import asdict
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from .graph import build_graph
from .tools import retrieve_visa_knowledge
from .validation.workflow import validate
from .validation.sources import select_sources
from .validation.schemas import ValidationInput
from .validation.risk_router import route_claims

def build_materials_graph(planner, draft, ask, *, checkpointer=None, tool=None,
                          audit=None, critical=(), budget=None, context_ask=None, as_of=None):
    name = 'retrieve_visa_knowledge'
    def model(messages):
        stop = AIMessage(content='本轮资料或格式异常，材料待核实。')
        try:
            start = max(i for i,m in enumerate(messages) if isinstance(m,HumanMessage))
            turn = messages[start:]
            if len(turn)==1:
                call = planner(turn[0].content)
                if not call:
                    return AIMessage(content='请补充护照类型、居住地、递交地、目的地、旅行目的和天数。')
                if call['name']!=name or call['args'].get('topic')!='materials':
                    return stop
                return AIMessage(content='',tool_calls=[call])
            if len(turn)!=3 or not isinstance(turn[1],AIMessage) or not isinstance(turn[2],ToolMessage):
                return stop
            calls=turn[1].tool_calls
            msg=turn[2]
            if (len(calls)!=1 or calls[0]['name']!=name or msg.name!=name
                or calls[0]['id']!=msg.tool_call_id or msg.status=='error'):
                return stop
            payload=json.loads(msg.content)
            data=payload['data']
            if data['topic']!='materials' or payload['status']!='live_candidates_available':
                return stop
            docs={}
            for d in data['documents']:
                if d['kind']!='live_candidate':
                    continue
                k=d['id']
                if k in docs or not re.fullmatch(r'W[1-9][0-9]*',k) or not d['text'].strip():
                    return stop
                docs[k]=d
            if not docs:
                return stop
            rejected = {}
            # 旧离线模拟工具只提供正文，正式检索必须检查申请资料和时间。
            if tool is None or "profile" in data or any("scope" in d for d in docs.values()):
                docs, rejected = select_sources(docs, data.get("profile"), now=as_of)
                if not docs:
                    if audit:
                        audit(dict(rejected_sources=rejected))
                    return AIMessage(content="资料范围或检索时间不匹配，材料待核实，请重新检索。")
            evidence={k:d['text'] for k,d in docs.items()}
            raw=dict(draft=draft(turn[0].content,json.loads(json.dumps(docs))),evidence=evidence)
            parsed=ValidationInput.model_validate(raw)
            decisions=[asdict(x) for x in route_claims(parsed)]
            result=validate(raw,ask,critical=critical,budget=budget,context_ask=context_ask,question=str(turn[0].content))
            scopes = {"general": "一般资料", "mainland_china": "中国大陆地区资料",
                      "china_harmonized": "中国地区统一清单"}
            cited = {sid for group in ("kept", "reference")
                     for item in result["internal"]["result"][group]
                     for sid in item.get("source_ids", [item["source_id"]])}
            used = {docs[k].get("scope") for k in cited}
            if "general" in used:
                result["public"] += "\n一般资料仅供了解申根通用要求，不能确认个人递签清单。"
            if "china_harmonized" in used:
                result["public"] += "\n中国地区统一清单仅覆盖已提取的通用及旅游部分。"
            if audit:
                audit(dict(draft=raw['draft'],documents=docs,focus=data.get("focus", []),
                           local_coverage=data.get("local_coverage"),live_coverage=data.get("live_coverage"),
                           rejected_sources=rejected,routes=decisions,**result))
            refs = [f"[{k}] {scopes.get(d.get('scope'), '候选资料')} {d.get('retrieved_at') or ''} {d.get('url') or ''}"
                    for k, d in docs.items() if k in cited]
            return AIMessage(content=result['public'] + ('\n\n引用资料（可能仅为摘录）\n'+'\n'.join(refs) if refs else ''))
        except Exception as error:
            if audit:
                audit(dict(error=type(error).__name__))
            return stop
    return build_graph(model,checkpointer,tools=[tool if tool is not None else retrieve_visa_knowledge])
