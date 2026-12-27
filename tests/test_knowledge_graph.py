import importlib.util
import unittest
from unittest.mock import patch

@unittest.skipUnless(importlib.util.find_spec('langgraph') and importlib.util.find_spec('langchain_core'), 'LangGraph dependencies unavailable')
class KnowledgeGraphTest(unittest.TestCase):
    def test_tool_round_and_budget(self):
        from langchain_core.messages import AIMessage, ToolMessage
        from langgraph.checkpoint.memory import InMemorySaver
        from travel_agent.graph import build_graph
        from travel_agent.tools import LIVE_TOOLS
        from travel_agent.visa_sources import envelope
        def model(messages):
            if any(isinstance(m,ToolMessage) for m in messages):
                return AIMessage(content='done')
            return AIMessage(content='',tool_calls=[{'name':'retrieve_visa_knowledge','args':{'destination':'Schengen','request_type':'general_schengen','topic':'materials'},'id':i,'type':'tool_call'} for i in ('a','b')])
        with patch('travel_agent.tools.retrieve_knowledge',return_value=envelope('reference_only','fixture')) as retrieve:
            graph=build_graph(model,InMemorySaver(),tools=LIVE_TOOLS)
            r=graph.invoke({'messages':[{'role':'user','content':'申根材料'}]},{'configurable':{'thread_id':'v032-test'},'recursion_limit':16})
            retrieve.assert_called_once()
            self.assertEqual(retrieve.call_args.args[0], '签证申请所需材料、申请表、照片、保险及证明文件')
            messages=[m for m in r['messages'] if isinstance(m,ToolMessage)]
            self.assertEqual(len(messages),2)
            self.assertTrue(any('budget_exhausted' in m.content for m in messages))
            self.assertEqual(r['messages'][-1].content,'done')
