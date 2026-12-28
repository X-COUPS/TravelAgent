import json
import unittest
from unittest.mock import patch

from travel_agent.visa_service import VisaService
from travel_agent.visa_trace import turn
from travel_agent.web_context import budget_view
from travel_agent.dialogue import Decision
from travel_agent.orchestration import run


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.s=VisaService(search=lambda *_:[])
        self.s.reply("从上海出发去法国旅游七天，预算一万五")

    def test_offline(self):
        with turn() as trace:
            answer=self.s.reply("/bundle")
        self.assertEqual(trace["model_calls"],0)
        self.assertIn("护照",answer)
        self.assertIn("第7天",answer)
        self.assertEqual(self.s.routes.current[0].days,7)
        self.assertIn("15000",answer)
        self.assertIn("passport",self.s.asked)
        self.assertIn("task_check",[e["stage"] for e in trace["events"]])

    def test_web_keeps_state(self):
        import webapp
        state=webapp.snapshot(VisaService(),"")
        q="从北京去法国巴黎旅游7天，帮我查签证、机票、路线和酒店"
        raw=json.dumps(dict(intent="visa",tasks=["flight","visa","route","hotel"],cities=["巴黎"],
                   changes=[dict(field=k,value=v,quote=t) for k,v,t in [
                     ("destination","法国","法国"),("origin","北京","从北京"),
                     ("purpose","旅游","旅游"),("days",7,"7天")]]))
        with patch("webapp.extract_only",return_value=raw):
            updated,msg=webapp.execute(state,q,lambda *_:None,assist=True)
        self.assertEqual(updated["trip"]["destinations"],["FR"])
        self.assertEqual(updated["current"][0]["days"],7)
        self.assertIn("CDG",msg["lookup"]["destination"])
        self.assertIn("PEK",msg["lookup"]["origin"])
        self.assertIn("passport",updated["asked"])
        self.assertNotIn("每日行程",msg["visaAnswer"])
        self.assertIn("暂未接入酒店",msg["answer"])
        self.assertIsNone(state["profile"]["days"])
        self.assertEqual(msg["trace"]["model_calls"],1)

    def test_isolated_error(self):
        with patch("travel_agent.orchestration.flight_intake.draft",side_effect=RuntimeError("hidden")):
            answer=self.s.reply("/bundle")
        self.assertNotIn("hidden",answer)
        self.assertIn("暂时失败",answer)
        self.assertIn("第7天",answer)

    def test_validation_atomic(self):
        d=Decision(intent="visa",tasks=["visa","route"],changes=[
            dict(field="days",value=8,quote="8天"),dict(field="budget_cny",value=4000,quote="预算5000")])
        before=self.s.trip
        self.assertIn("未修改",self.s.reply("8天，预算5000",decision=d))
        self.assertEqual(before,self.s.trip)
        self.assertIsNone(self.s.routes.current)

    def test_blocked(self):
        self.s.reply("可能改去德国")
        self.assertIn("待确认",self.s.reply("/bundle"))
        self.assertIsNone(self.s.routes.current)
        self.assertIsNotNone(self.s.pending_update)

    def test_conflicting_dates(self):
        self.s.reply("2029年4月2日出发，2029年4月5日返程")
        answer=self.s.reply("/bundle")
        self.assertIn("不一致",answer)
        self.assertNotIn("第7天",answer)
        self.assertIsNone(self.s.routes.current)

    def test_fare_scope(self):
        fare=dict(id="x",price=3000,adults=1,origin="PVG",destination="CDG",start="2031-01-01",end="2031-01-07")
        body=dict(state=dict(trip=self.s.trip.model_dump(mode="json")),savedFlights=[fare],selectedFare="x")
        self.assertEqual(budget_view(body)["remaining"],"12000")
        for field,value in [("origin","PEK"),("destination","AMS"),("end","2031-01-09")]:
            body["savedFlights"]=[fare|{field:value}]
            self.assertNotIn("remaining",budget_view(body))

    def test_itinerary_undo(self):
        self.s.reply("/bundle")
        self.s.reply("/edit 天数=6")
        self.assertIn("第7天",self.s.reply("/undo"))

    def test_no_hidden_tasks(self):
        d=Decision(intent="update",tasks=["route","budget"])
        result=run(self.s,"",d)
        self.assertIsNone(result.visa)
        self.assertIsNone(result.lookup)
        self.assertNotIn("签证咨询",result.answer)

    def test_unsupported_task(self):
        self.s.interpreter=lambda *_:json.dumps({"intent":"update","tasks":["route","purchase"]})
        self.assertIn("未修改",self.s.reply("帮我规划和下单"))
        self.assertIsNone(self.s.routes.current)
