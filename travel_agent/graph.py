"""A single ReAct-style tool loop. The model chooses whether to use tools."""
from langgraph.graph import StateGraph, MessagesState, START, END
from langgraph.prebuilt import ToolNode, tools_condition
from .tools import TOOLS
from .visa_checklist import TravelContext


def build_graph(model_call, checkpointer, tools=None):
    def call_model(state: MessagesState):
        return {"messages": [model_call(state["messages"])]}

    builder = StateGraph(MessagesState, context_schema=TravelContext)
    builder.add_node("model", call_model)
    builder.add_node("tools", ToolNode(TOOLS if tools is None else tools))
    builder.add_edge(START, "model")
    builder.add_conditional_edges("model", tools_condition, {"tools": "tools", END: END})
    builder.add_edge("tools", "model")
    return builder.compile(checkpointer=checkpointer)
