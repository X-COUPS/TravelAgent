import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from travel_agent.visa_focus import focused_question, focus_ids
from travel_agent.visa_profile import build_query
from rag_hybrid_probe import run_hybrid
from retrieval_probe import keyword_rank


class FocusTests(unittest.TestCase):
    def test_privacy(self):
        msg = lambda text: SimpleNamespace(type="human", content=text)
        q = focused_question([msg("住宿"), msg("张某 123456 在读研究生 父母出资 银行流水")], "materials", "")
        self.assertEqual(focus_ids(q), ("student", "sponsor", "funds"))
        self.assertNotIn("张某", q)
        self.assertNotIn("123456", q)
        search = build_query({"request_type":"personal"}, "materials", (*focus_ids(q), "evil.org"))
        self.assertIn("sponsor", search)
        self.assertNotIn("evil", search)
        self.assertTrue(search.endswith("site:france-visas.gouv.fr"))
        self.assertLessEqual(len(search), 128)

    def test_rank_and_scope(self):
        rows = [dict(id="1", text="passport photo insurance application form"),
                dict(id="2", text="bank statements"), dict(id="3", text="学生入学竞考")]
        ranked = keyword_rank(rows, "materials", "在读证明 银行流水")
        self.assertEqual([r["id"] for r in ranked], ["2", "1"])

    def test_missing_focus(self):
        live = Mock(return_value={"status":"no_evidence"})
        r = run_hybrid("签证申请材料 学生 在读证明 student 资助 sponsor", "materials", "current",
                       dict(destination="Schengen",request_type="general_schengen"),
                       local_fn=lambda *a: {"status":"local_error"}, live_fn=live)
        self.assertEqual(r["live_coverage"]["missing_focus"], ["student","sponsor"])
        self.assertEqual(live.call_args.kwargs["focus"], ("student","sponsor"))

    def test_topic(self):
        for topic, term in [("fees","fee"), ("appointment","appointment")]:
            self.assertIn(term, build_query({"request_type":"personal"}, topic))
