import json
import tempfile
import unittest
from functools import partial
from pathlib import Path
from unittest.mock import patch

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from rag_hybrid_probe import run_hybrid
from travel_agent.graph import build_graph
from travel_agent.tools import LIVE_TOOLS
from travel_agent.visa_checklist import load_visa_checklist
from travel_agent.visa_knowledge import retrieve_knowledge

PROFILE = {
    'destination': 'France', 'nationality': 'China', 'passport_type': 'ordinary',
    'residence_country': 'mainland China', 'application_country': 'mainland China',
    'purpose': 'tourism', 'stay_days': 10, 'itinerary_scope': 'france_only',
    'request_type': 'personal',
}
FIXTURE = {
    'source_url': 'https://france-visas.gouv.fr/en/visa-wizard',
    'generated_on': '2025-01-01',
    'profile': PROFILE,
    'text': 'Fixture material from user checklist.',
}


class VisaChecklistTest(unittest.TestCase):
    def load(self, **overrides):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'checklist.json'
            path.write_text(json.dumps({**FIXTURE, **overrides}), encoding='utf-8')
            return load_visa_checklist(path)

    def test_rejects_untrusted_url_and_incomplete_conditions(self):
        for overrides in (
            {'source_url': FIXTURE['source_url'] + '?session=private'},
            {'source_url': 'https://france-visas.gouv.fr.example.test/en/visa-wizard'},
            {'profile': {'destination': 'France'}},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                self.load(**overrides)

    def test_graph_passes_only_matching_checklist_to_model(self):
        checklist = self.load()
        observed = []

        def runner(question, topic, mode, profile):
            return run_hybrid(question, topic, mode, profile,
                              local_fn=lambda *args: {'status': 'ok', 'passages': []},
                              live_fn=lambda **kwargs: {'status': 'no_evidence'})

        def model(messages):
            if messages[-1].type == 'tool':
                observed.append(json.loads(messages[-1].content))
                return AIMessage(content='done')
            days = 10 if messages[-1].content == 'matching' else 11
            return AIMessage(content='', tool_calls=[{
                'name': 'retrieve_visa_knowledge', 'id': 'checklist',
                'args': {**PROFILE, 'stay_days': days, 'topic': 'materials'},
            }])

        graph = build_graph(model, InMemorySaver(), tools=LIVE_TOOLS)
        with patch('travel_agent.tools.retrieve_knowledge', partial(retrieve_knowledge, runner=runner)):
            for case in ('matching', 'mismatch'):
                graph.invoke(
                    {'messages': [{'role': 'user', 'content': case}]},
                    {'configurable': {'thread_id': case}},
                    context={'visa_checklist': checklist},
                )

        matched, mismatched = observed
        self.assertEqual(matched['status'], 'user_checklist_available')
        self.assertFalse(matched['verified'])
        self.assertFalse(matched['data']['current_policy_verified'])
        self.assertEqual(matched['data']['live_mainland_china_document_count'], 0)
        document, = matched['data']['documents']
        self.assertEqual((document['id'], document['kind']), ('U1', 'user_checklist'))
        self.assertEqual(document['text'], FIXTURE['text'])
        self.assertEqual(document['generated_on'], FIXTURE['generated_on'])
        self.assertEqual(mismatched['data']['user_checklist_status'], 'profile_mismatch')
        self.assertEqual(mismatched['data']['documents'], [])
        self.assertNotIn(FIXTURE['text'], str(mismatched))
