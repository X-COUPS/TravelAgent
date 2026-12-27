import unittest
from unittest.mock import patch
from travel_agent.flight_intake import draft, wants_search
import test_web_mvp

class FlightIntakeTests(unittest.TestCase):
    def test_airports(self):
        q="查北京到巴黎的往返机票，2032年4月10日出发，2032年4月17日返回，两个人，预算15000元，机票预算4500元"
        self.assertTrue(wants_search(q))
        self.assertEqual(draft(q,{})[0],dict(origin=["PEK","PKX"],destination=["CDG","ORY"],
                         start="2032-04-10",end="2032-04-17",adults="2",budget="4500"))

    def test_guard(self):
        for q in ("法国签证要查机票吗","签证需要往返机票吗","/flights help","帮我查机票预订单",
                  "不要查机票","设置往返机票预算","查单程机票","查询儿童机票"):
            self.assertFalse(wants_search(q),q)

    def test_uncertain(self):
        for q in ("如果去巴黎查往返机票","查北京经上海转机到巴黎机票","查北京到巴黎或者伦敦的机票"):
            self.assertFalse(draft(q,{})[0]["destination"])
        self.assertFalse(draft("查机票，明年3月出发",dict(departure="2032-04-10"))[0]["start"])

    def test_codes(self):
        d=draft("查pek到cdg往返航班，预算五千元",{})[0]
        self.assertEqual((d["origin"],d["destination"],d["budget"]),(["PEK"],["CDG"],""))

    def test_chat(self):
        case=test_web_mvp.WebTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.send("从北京出发去法国旅游7天，2人，预算20000元")
        before=case.chat
        q="查上海到阿姆斯特丹的往返机票，机票预算5000元"
        with patch("travel_agent.serp_flights.request") as request:
            case.send(q)
            case.send(q,retry=True)
            request.assert_not_called()
        msg=case.chat["messages"][-1]
        self.assertEqual(msg["kind"],"flight_draft")
        self.assertEqual(msg["lookup"]["destination"],["AMS"])
        self.assertEqual(msg["trace"]["changed"],[])
        for k in ("trip","profile","checks","route"):
            self.assertEqual(before[k],case.chat[k])
        self.assertEqual(len(before["messages"])+1,len(case.chat["messages"]))
        self.assertEqual(case.a.get(case.path).json()["messages"][-1]["lookup"],msg["lookup"])
