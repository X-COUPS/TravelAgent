from unittest import TestCase
from decimal import Decimal
from copy import deepcopy
from travel_agent.flight_plan import timeline, paris
from travel_agent.web_context import assisted_view


class Linked(TestCase):
    def setUp(self):
        self.fare=dict(id="f",origin="PEK",destination="CDG",start="2032-04-10",end="2032-04-13",adults=1,
            legs=[["XX111  PEK 2032-04-10 23:00 → CDG 2032-04-11 19:20"],
                  ["XX222  CDG 2032-04-13 07:30 → PEK 2032-04-14 08:15"]])
        self.plan=dict(trip={"origin":"北京"},days=4,stops=[["巴黎",4]])
        self.original="\n".join(f"第{i}天 · 巴黎｜上午 游览博物馆" for i in range(1,5))
        self.body=dict(state=dict(current=[self.plan,self.original],trip={}),selectedFare="f",savedFlights=[self.fare],messages=[])

    def test_overnight(self):
        before=deepcopy(self.body)
        answer=timeline(self.body)
        self.assertIn("晚到仅安排休息",answer)
        self.assertIn("2032-04-14 08:15",answer)
        self.assertEqual(answer.count("游览博物馆"),1)
        self.assertIn("次日早班机",answer)
        self.assertEqual(self.body,before)
        self.body.pop("selectedFare")
        self.assertEqual(timeline(self.body),self.original)

    def test_block(self):
        for k,v in [("origin","上海"),("travelers",2),("departure","2032-04-11")]:
            self.plan["trip"]={k:v}
            self.assertIn("未联动",timeline(self.body))
        self.plan["trip"]={}
        self.plan["stops"]=[["巴黎",2],["里昂",2]]
        self.assertIn("未联动",timeline(self.body))

    def test_bad_segment(self):
        self.fare["legs"][1]=["invalid"]
        self.assertIsNone(paris(self.body,Decimal(5000)))
        self.assertIn("未联动",timeline(self.body))

    def test_cost(self):
        x=paris(self.body,Decimal(500))
        self.assertEqual((x["nights"],x["days"]),(2,3))
        self.assertEqual(Decimal(x["cost"]),round(Decimal("545.30")*Decimal("7.8786"),2))
        self.assertIn("还差",x["note"])
        self.fare["adults"]=2
        self.assertIsNone(paris(self.body,Decimal(15000)))

    def test_read_only(self):
        before=deepcopy(self.body)
        for raw in ['{"views":["delete"]}','{"views":["route"],"price":1}',"invalid"]:
            result=assisted_view("想看看行程",self.body,lambda *_:raw)
            self.assertIn("未能可靠",result[1])
        self.assertEqual(self.body,before)
        self.assertIsNone(assisted_view("我叫李明，想看行程",self.body,lambda *_:self.fail()))

    def test_public_matches_chat(self):
        from test_shortlist import SavedTests
        t=SavedTests()
        t.setUp()
        self.addCleanup(t.doCleanups)
        c=t.case
        t.api.patch(t.path,json=t.body)
        c.chat=t.api.patch(t.path,json=dict(version=1,fare=dict(action="select",ref=t.ref))).json()
        c.send(c.chat["flightRoute"])
        self.assertIn("航班联动预览",c.chat["route"])
        self.assertEqual(c.chat["route"],c.chat["messages"][-1]["answer"])
        self.assertEqual(c.chat["route"],t.api.get(t.path).json()["route"])
