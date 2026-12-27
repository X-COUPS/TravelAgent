import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path
from travel_agent.visa_trace import turn, measured, usage
from travel_agent.visa_eval import evaluate, invoke, score
from unittest.mock import patch


class TraceTests(unittest.TestCase):
    def test_parallel(self):
        def run(country):
            with turn() as row:
                invoke(country+"旅游", search=lambda *_:[])
            return row
        with ThreadPoolExecutor(2) as executor:
            a,b=executor.map(run,["法国","挪威"])
        self.assertEqual((a["country"],b["country"]),("FR","NO"))
        self.assertNotEqual(a["trace_id"],b["trace_id"])
        self.assertIn("NO-tourism",b["sources"].values())
        self.assertFalse(a["sources"])

    def test_usage(self):
        with turn() as row:
            measured("model.draft",usage,dict(total_tokens=18))
        self.assertEqual(row["total_tokens"],18)
        with turn() as row:
            measured("model.draft",usage,None)
        self.assertIsNone(row["total_tokens"])

    def test_private(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/"log"
            with turn(path):
                invoke("法国旅游secret123",search=lambda *_:[],fetch=lambda *_:"secret_doc")
            with self.assertRaises(ValueError),turn(path):
                raise ValueError("secret_error")
            data=path.read_text(encoding="utf8")
            self.assertNotIn("secret",data)
            self.assertEqual([json.loads(line)["outcome"] for line in data.splitlines()],["navigation","error"])

    def test_negative(self):
        checks=score(dict(hits=["IT"],sources={"L1":"FR"},outcome="navigation"),"[L1]","FR","FR")
        self.assertFalse(checks["isolated"])
        self.assertFalse(checks["hit"])

    def test_mock_workflow(self):
        with patch("travel_agent.visa_eval.CASES",[]):
            for result in evaluate():
                self.assertTrue(all(result["checks"].values()),result)
                if result["case"].startswith("mock_"):
                    row=result["trace"]
                    self.assertIn("repair",[e["stage"] for e in row["events"]])
                    expected = ["first","retry"] if result["case"]=="mock_bad_quote" else ["first"]
                    self.assertEqual(row["phases"],expected)
                    self.assertEqual(row["model_calls"],1+len(expected))
                    self.assertEqual(row["sources"]["W1"],"NO-tourism")

