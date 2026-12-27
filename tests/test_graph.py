import importlib.util
import unittest

@unittest.skipUnless(importlib.util.find_spec("langgraph") and importlib.util.find_spec("langchain_core"), "LangGraph dependencies unavailable")
class GraphTests(unittest.TestCase):
    def setUp(self):
        from langgraph.checkpoint.memory import InMemorySaver
        from travel_agent.graph import build_graph
        from travel_agent.model import demo_model
        self.graph = build_graph(demo_model, InMemorySaver())
        self.config = {"configurable": {"thread_id": "test"}, "recursion_limit": 16}

    def test_only_visa_tool(self):
        from langchain_core.messages import ToolMessage
        result = self.graph.invoke({"messages": [{"role": "user", "content": "法国签证"}]}, self.config)
        tools = [m for m in result["messages"] if isinstance(m, ToolMessage)]
        self.assertEqual([m.name for m in tools], ["visa_lookup"])
        self.assertIn("not_implemented", str(tools[0].content))
        self.assertFalse(self.graph.get_state(self.config).next)

    def test_multi_turn_and_isolation(self):
        from langchain_core.messages import ToolMessage
        self.graph.invoke({"messages": [{"role": "user", "content": "法国签证"}]}, self.config)
        result = self.graph.invoke({"messages": [{"role": "user", "content": "巴黎酒店"}]}, self.config)
        self.assertEqual([m.name for m in result["messages"] if isinstance(m, ToolMessage)], ["visa_lookup", "hotel_search"])
        other = {"configurable": {"thread_id": "other"}}
        self.assertFalse(self.graph.get_state(other).values)

    def test_monitoring_not_implemented(self):
        from langchain_core.messages import ToolMessage
        result = self.graph.invoke({"messages": [{"role": "user", "content": "机票降价邮件提醒"}]}, self.config)
        self.assertFalse(any(isinstance(m, ToolMessage) for m in result["messages"]))
        self.assertIn("尚未实现", str(result["messages"][-1].content))
