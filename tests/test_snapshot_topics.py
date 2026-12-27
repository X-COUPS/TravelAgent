import json
import unittest
from unittest.mock import Mock
from travel_agent.visa_eval import invoke
from travel_agent.visa_trace import turn
from travel_agent.snapshot_topics import checklist, ROOT


class SnapshotTests(unittest.TestCase):
    def query(self, question, ask):
        return invoke(question,search=lambda *_:[],ask=ask,snapshot=True)

    def test_exclusions(self):
        ask=Mock()
        for question in ("法国材料","荷兰预约材料","挪威签证费用","挪威最新材料"):
            self.query(question,ask)
        ask.assert_not_called()

    def test_digest(self):
        doc=json.loads((ROOT/"approved.json").read_bytes())["NO-tourism"]
        self.assertIsNone(checklist(dict(doc,document_date="2999-01-01")))
        self.assertIsNone(checklist(dict(doc,sha256="0"*64)))

    def test_offline_topics(self):
        for country in ("荷兰","挪威"):
            answer=invoke(country+"旅游材料",search=lambda *_:[])
            self.assertIn("护照",answer)
            self.assertIn("不代表必交",answer)

    def test_reject_uncontrolled(self):
        for name,sid in [("必须支付999元","L1"),("护照","W1")]:
            ask=Mock(return_value=json.dumps(dict(materials=[dict(name=name,source_ids=[sid])],
                                                 procedures=[],unverified_items=[])))
            with turn() as row:
                answer=self.query("挪威旅游材料",ask)
            self.assertNotIn("999元",answer)
            self.assertEqual(row["outcome"],"navigation")
            self.assertEqual(row["pipeline_error"],"ValueError")

    def test_real_snapshot_mock_model(self):
        def ask(prompt,payload):
            data=json.loads(payload)
            if "documents" in data:
                return json.dumps(dict(materials=[dict(name="护照",source_ids=["L1"])],
                                       procedures=[],unverified_items=[]))
            if isinstance(data,list):
                text=data[0]["evidence"]["L1"]
                return json.dumps([dict(id="materials.0",claim="护照",source_id="L1",
                    verdict="supported",quote=text.strip(),reason="测试")])
            return json.dumps(dict(id=data["id"],claim=data["claim"],source_id="L1",quote=data["quote"],
                                   verdict="supported",reason="测试",full_context_supports="yes"))
        with turn() as row:
            answer=self.query("挪威旅游材料",ask)
        self.assertEqual(row.get("kept_refs"),["L1"],row)
        self.assertIn("护照 [L1]",answer)
        self.assertIn("2024-03-22",answer)
        self.assertIn("不代表必交",answer)
