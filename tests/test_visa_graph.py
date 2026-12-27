import importlib.util
import unittest
from unittest.mock import patch

@unittest.skipUnless(importlib.util.find_spec('langgraph') and importlib.util.find_spec('langchain_core'), 'LangGraph dependencies unavailable')
class VisaGraphTests(unittest.TestCase):
    def test_two_tool_rounds(self):
        from langchain_core.messages import AIMessage, ToolMessage
        from langgraph.checkpoint.memory import InMemorySaver
        from travel_agent.graph import build_graph
        from travel_agent.tools import LEGACY_LIVE_TOOLS as LIVE_TOOLS
        from travel_agent.visa_sources import envelope
        def model(messages):
            observed = [m for m in messages if isinstance(m, ToolMessage)]
            if len(observed) == 0:
                name, args = 'search_visa_sources', {'destination': '法国'}
            elif len(observed) == 1:
                self.assertIn('france_china', observed[0].content)
                name, args = 'fetch_official_page', {'source_id': 'france_china'}
            else:
                self.assertIn('fixture evidence', observed[-1].content)
                return AIMessage(content='fixture completed')
            return AIMessage(content='', tool_calls=[{'name': name, 'args': args, 'id': 'test-'+str(len(observed)), 'type': 'tool_call'}])
        with patch('travel_agent.tools.fetch', return_value=envelope('ok', 'fixture', {'text': 'fixture evidence'})):
            graph = build_graph(model, InMemorySaver(), tools=LIVE_TOOLS)
            config = {'configurable': {'thread_id': 'visa-test'}, 'recursion_limit': 16}
            result = graph.invoke({'messages': [{'role': 'user', 'content': '法国签证'}]}, config)
            self.assertEqual([m.name for m in result['messages'] if isinstance(m, ToolMessage)], ['search_visa_sources', 'fetch_official_page'])
            self.assertEqual(result['messages'][-1].content, 'fixture completed')

    def test_dynamic_two_rounds(self):
        from langchain_core.messages import AIMessage, ToolMessage
        from langgraph.checkpoint.memory import InMemorySaver
        from travel_agent.graph import build_graph
        from travel_agent.tools import LEGACY_LIVE_TOOLS as LIVE_TOOLS
        from travel_agent.visa_sources import envelope
        url = 'https://home-affairs.ec.europa.eu/fixture-new-page'
        def model(messages):
            observed = [m for m in messages if isinstance(m, ToolMessage)]
            if not observed:
                name, args = 'web_search', {'query': 'France visa China'}
            elif len(observed) == 1:
                self.assertIn(url, observed[-1].content)
                name, args = 'fetch_discovered_page', {'url': url}
            else:
                self.assertIn('fixture evidence', observed[-1].content)
                return AIMessage(content='fixture completed')
            return AIMessage(content='', tool_calls=[{'name': name, 'args': args, 'id': 'dynamic-'+str(len(observed)), 'type': 'tool_call'}])
        with patch('travel_agent.tools.search_web', return_value=envelope('ok', 'fixture', {'candidates': [{'url': url}]})), patch('travel_agent.tools.fetch_url', return_value=envelope('ok', 'fixture', {'text': 'fixture evidence'})):
            graph = build_graph(model, InMemorySaver(), tools=LIVE_TOOLS)
            result = graph.invoke({'messages': [{'role': 'user', 'content': '动态搜索法国签证'}]}, {'configurable': {'thread_id': 'dynamic-test'}, 'recursion_limit': 16})
            self.assertEqual([m.name for m in result['messages'] if isinstance(m, ToolMessage)], ['web_search', 'fetch_discovered_page'])
            self.assertEqual(result['messages'][-1].content, 'fixture completed')

    def test_hybrid_tool_budget(self):
        from langchain_core.messages import AIMessage, ToolMessage
        from langgraph.checkpoint.memory import InMemorySaver
        from travel_agent.graph import build_graph
        from travel_agent.tools import retrieve_visa_evidence
        LIVE_TOOLS = [retrieve_visa_evidence]
        from travel_agent.visa_sources import envelope
        def model(messages):
            observed=[m for m in messages if isinstance(m,ToolMessage)]
            if observed: return AIMessage(content='done')
            return AIMessage(content='',tool_calls=[{'name':'retrieve_visa_evidence','args':{'destination':'France','nationality':'China','passport_type':'ordinary','residence_country':'mainland China','application_country':'mainland China','purpose':'tourism','stay_days':10,'itinerary_scope':'france_only'},'id':i,'type':'tool_call'} for i in ('a','b')])
        with patch('travel_agent.tools.retrieve_for_profile',return_value=envelope('ok','fixture')) as retrieve:
            graph=build_graph(model,InMemorySaver(),tools=LIVE_TOOLS)
            r=graph.invoke({'messages':[{'role':'user','content':'法国签证'}]}, {'configurable':{'thread_id':'hybrid-test'},'recursion_limit':16})
            retrieve.assert_called_once()
            self.assertTrue(any('budget_exhausted' in m.content for m in r['messages'] if isinstance(m,ToolMessage)))
