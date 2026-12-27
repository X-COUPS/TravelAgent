import os, json, unittest
from decimal import Decimal
from unittest.mock import patch
import test_web_mvp
from travel_agent.web_context import budget_view
from travel_agent.visa_service import VisaService

class ContextTests(unittest.TestCase):
    def setUp(self):
        self.c=c=test_web_mvp.WebTests()
        c.setUp()
        self.addCleanup(c.doCleanups)

    def test_resume_reset(self):
        c=self.c
        c.send("法国旅游签证需要哪些材料？")
        c.send("查北京到巴黎的往返机票，1人")
        initial=c.chat["messages"][-1]["lookup"]
        c.send("继续签证")
        c.send("十天，中国普通护照，上海")
        self.assertEqual(c.chat["profile"]["residence"],"中国大陆")
        c.send("继续查机票")
        self.assertEqual(c.chat["messages"][-1]["lookup"],initial)
        c.send("还剩多少预算")
        self.assertIn("报价",c.chat["messages"][-1]["answer"])
        c.send("/reset")
        self.assertFalse(c.chat["canResume"])
        c.send("继续查机票")
        self.assertNotIn("lookup",c.chat["messages"][-1])

    def test_route(self):
        c=self.c
        c.send("/route 去法国旅游7天；城市=巴黎、里昂")
        c.send("查PEK到CDG机票")
        c.send("继续行程")
        self.assertIn("巴黎",c.chat["messages"][-1]["answer"])

    def test_split(self):
        fare=dict(id="1",price=4300,adults=1,start="2032-04-10",end="2032-04-17",origin="PEK",destination="CDG")
        trip=dict(budget_cny="15000")
        body=dict(savedFlights=[fare],selectedFare="1",state=dict(trip=trip))
        self.assertEqual(budget_view(body)["remaining"],"10700")
        for total in ("15000.01","4300.02","4300.03"):
            trip["budget_cny"]=total
            v=budget_view(body)
            self.assertEqual(sum(map(Decimal,v["allocations"].values())),Decimal(v["remaining"]))
        trip["budget_cny"]="100"
        self.assertIn("超支",budget_view(body)["note"])
        trip["travelers"]=2
        self.assertNotIn("remaining",budget_view(body))
        trip.update(travelers=1,departure="2032-04-11")
        self.assertNotIn("remaining",budget_view(body))

    def test_bad_weights(self):
        c=self.c
        for weights in ([25,25,25,26],[-1,1,50,50],[True,99,0,0]):
            self.assertEqual(c.a.patch(c.path,json=dict(version=0,weights=weights)).status_code,422)

    def test_implicit_consent_denied(self):
        c=self.c
        with patch.dict(os.environ,TRAVEL_WEB_EXTRACT="0"):
            self.assertEqual(c.a.post(c.path+"/turn",json=dict(version=0,text="在读",assist=True)).status_code,403)

    def test_extraction(self):
        c=self.c
        text="旅费全由爸妈负责"
        mock=json.dumps(dict(field="funding",quote=text,value="父母出资"))
        with patch.dict(os.environ,TRAVEL_WEB_EXTRACT="1"),patch("webapp.extract_only",return_value=mock) as ask:
            c.send("法国旅游签证需要哪些材料？",assist=True)
            c.send(text)
            ask.assert_not_called()
            c.send(text,assist=True)
            ask.assert_called_once()
            self.assertIsNone(c.chat["profile"]["funding"])
            c.send("查北京到巴黎往返机票")
            c.send("确认")
            self.assertEqual(c.chat["profile"]["funding"],"父母出资")

    def test_fail_closed(self):
        c=self.c
        with patch.dict(os.environ,TRAVEL_WEB_EXTRACT="1"),patch("webapp.extract_only",side_effect=[TimeoutError(),"{}",'{"field":"funding","value":"自费","quote":"本人自费"}']):
            for i in range(3):
                c.send("旅费全由爸妈负责",assist=True)
                self.assertIsNone(c.chat["profile"]["funding"])

    def test_paired(self):
        a=VisaService()
        a.invoke=lambda state:dict(messages=[type("Reply",(),dict(content="ok"))()])
        for t in ["法国旅游签证需要哪些材料？","十天，中国大陆普通护照，上海","上海，成年人，在读研究生","父母，是"]:
            a.reply(t)
        self.assertIs(a.intake.profile.alone,True)
        self.assertEqual(a.intake.profile.funding,"父母出资")
