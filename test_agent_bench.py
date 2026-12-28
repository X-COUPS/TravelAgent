import json
import unittest
from unittest.mock import patch

from agent_bench import dialogue, common, ablation
from agent_bench.__main__ import main, render
from agent_bench.retrieve import relevant


class BenchmarkTests(unittest.TestCase):
    def test_dataset(self):
        cases=list(dialogue.cases())
        self.assertEqual(len(set(q for q,_ in cases)),110)
        self.assertEqual(len(set(dialogue.SAMPLE)),24)
        self.assertEqual(len(ablation.CASES),len(ablation.ORDER))
        self.assertEqual(len(dialogue.FLOWS),12)

    def test_wrong_value_both_fp_fn(self):
        r=dialogue.compare(dict(days=10),dict(days=8),dict(days=9))
        self.assertEqual((r["tp"],r["fp"],r["fn"]),(0,1,1))
        self.assertEqual(r["overwritten"],["days"])
        self.assertFalse(dialogue.compare(dict(days=10),dict(days=10),{})["wrong"])

    def test_tail_and_missing_usage(self):
        rows=[dict(tokens=0,calls=0,ms=x) for x in range(1,21)]
        rows[2]["tokens"]=None
        self.assertEqual(common.cost(rows),dict(n=20,p50_ms=10,p95_ms=19,calls=0,tokens=None))

    def test_ranking(self):
        self.assertTrue(relevant("Student   CARD",["student card"]))
        self.assertFalse(relevant("unrelated",["passport"]))

    def test_abstention_and_citation(self):
        stats=dict(calls=1,tokens=12,ms=1)
        for choice,source,answered,correct,grounded in [
            ("X","",False,False,False),("A","D2",True,True,False),
            ("B","D1",True,False,False),("A","D1",True,True,True)]:
            r=ablation.result("R01","dense",choice,source,[1],None,stats)
            self.assertEqual((r["answered"],r["correct"],r["grounded"]),(answered,correct,grounded))

    def test_shared_draft(self):
        calls=[]
        def ask(prompt,payload):
            calls.append(payload)
            return '{"choice":"X","source":""}'
        r=ablation.experiment(dict(id="R01",mode="hybrid",chunks=[],ranks=[]),ask)
        self.assertEqual(len(calls),1)
        self.assertEqual(len(r),2)
        self.assertEqual(r[1]["extra_calls"],0)

    def test_offline_no_network(self):
        with patch("socket.socket.connect",side_effect=AssertionError):
            data=dialogue.run(sample=True)
        self.assertEqual(data["summary"]["transitions"]["calls"],0)
        self.assertNotIn("法国",json.dumps(data,ensure_ascii=False))
        self.assertIn("slot_f1",render(dict(mode="offline",utc="",runs={"dialogue":data})))

    def test_bad_provider_json(self):
        row=ablation.experiment(dict(id="R01",mode="plain",chunks=[],ranks=[]),lambda *_:"bad")[0]
        self.assertEqual(row["error"],"invalid_output")
        self.assertFalse(row["answered"])
