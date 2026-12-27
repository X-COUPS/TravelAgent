import unittest
from unittest.mock import patch
from travel_agent import france_reference as ref
from travel_agent.visa_eval import invoke
from travel_agent.visa_trace import turn


class FranceReferenceTests(unittest.TestCase):
    def query(self, question="法国旅游签证材料", **kwargs):
        with turn() as row:
            answer=invoke(question, search=lambda *_:[], **kwargs)
        return answer,row

    def test_scopes(self):
        answer,row=self.query()
        self.assertEqual(row["hits"],[])
        self.assertEqual(row["supplement_scopes"],["mainland_china","china_harmonized"])
        self.assertIn("法国在华递交指引 [L1]",answer)
        self.assertIn("（bank statements） [L2]",answer)
        self.assertIn("摘录",answer)
        self.assertNotIn("For employees",answer)
        self.assertNotIn("context",row)

    def test_no_region(self):
        with patch.dict(ref.SOURCES,clear=True,eu_cn_6135=ref.SOURCES["eu_cn_6135"]):
            answer,row=self.query()
        self.assertNotIn("法国在华递交指引",answer)
        self.assertIn("（bank statements） [L1]",answer)

    def test_bad_annex(self):
        path,digest,*rest=ref.SOURCES["eu_cn_6135"]
        with patch.dict(ref.SOURCES,eu_cn_6135=(path,"0"*64,*rest)):
            answer,row=self.query()
        self.assertEqual(row["supplement_rejections"]["eu_cn_6135"],"digest_mismatch")
        self.assertNotIn("bank statements",answer)
        self.assertIn("法国在华递交指引",answer)

    def test_both_missing(self):
        with patch.dict(ref.SOURCES,clear=True):
            answer,row=self.query()
        self.assertIn("没有找到可用资料",answer)

    def test_exclusions(self):
        for q in ("法国最新材料","法国签证材料和费用","意大利旅游材料","法国商务材料","法国在香港申请材料"):
            answer,row=self.query(q)
            self.assertNotIn("C(2024)",answer)
            self.assertNotIn("fr_china",row.get("sources",{}).values())

    def test_live_isolation(self):
        answer,row=self.query(fetch=lambda *_:"visa information")
        self.assertNotIn("eu_cn_6135",row["sources"].values())
        self.assertNotIn("fr_china",row["sources"].values())

    def test_profile(self):
        docs={}
        ref.attach("法国旅游材料",docs,{})
        text="".join(ref.guide(docs,"法国旅游材料",{"occupation":"退休"}))
        self.assertIn("For retired persons",text)
        self.assertNotIn("For employees",text)

    def test_narrow(self):
        answer,row=self.query("法国银行流水")
        self.assertIn("bank statements",answer)
        self.assertNotIn("Flight reservation",answer)
