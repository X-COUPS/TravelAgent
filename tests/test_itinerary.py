import json
import unittest
from unittest.mock import Mock

from travel_agent.itinerary import CITIES, configure, slots, choose, parse_trip
from travel_agent.travel_context import TravelContext
from travel_agent.visa_service import VisaService


class RouteTests(unittest.TestCase):
    def test_all_lengths(self):
        for country,cities in CITIES.items():
            for n in range(3,15):
                for opt in ("轻松","标准"):
                    for count in (1,2):
                        if count==2 and n<5:
                            continue
                        trip=TravelContext(destinations=(country,),stay_days=n)
                        plan=configure(trip,["城市="+"、".join(cities[:count]),"节奏="+opt])
                        rows=slots(plan)
                        self.assertEqual(len(rows),n)
                        selected,_=choose(plan,rows,None)
                        self.assertEqual(len(selected),n-count-1)
                        used=set()
                        for day,city,kind in rows:
                            if kind:
                                self.assertNotIn(day,selected)
                                continue
                            self.assertTrue(1<=len(selected[day])<=(1 if opt=="轻松" else 2))
                            for k in selected[day]:
                                self.assertNotIn((city,k),used)
                                used.add((city,k))

    def test_no_network_and_undo(self):
        search=Mock()
        v=VisaService(search=search)
        original=v.reply("/route 去法国旅游7天，2人，预算20000元，机票预算6000元；城市=巴黎、里昂；偏好=艺术")
        self.assertIn("卢浮宫",original)
        self.assertIn("1000.00",original)
        self.assertIn("跨城至里昂",original)
        self.assertIn("未修改",v.reply("/edit 城市=巴黎3天、里昂3天"))
        self.assertEqual(v.reply("/route"),original)
        self.assertIn("1285.71",v.reply("/edit 预算=24000"))
        self.assertEqual(v.reply("/undo"),original)
        self.assertIsNone(v.intake.profile.destination)
        self.assertFalse(v.trip.destinations)
        v.reply("/reset")
        self.assertIsNone(v.routes.current)
        self.assertIsNone(v.routes.previous)
        search.assert_not_called()

    def test_invalid_before_call(self):
        ask=Mock()
        v=VisaService(ask=ask)
        for arg in ("去法国旅游2天","去挪威旅游15天","去法国旅游7天；城市=鹿特丹",
                    "去荷兰旅游6天；城市=鹿特丹、鹿特丹","去法国旅游5天，预算2000元，机票预算3000元",
                    "去法国旅游5天，2027-01-01出发，2027-01-02返程","去法国旅游7天；节奏=冲刺",
                    "去法国旅游7天，3月15日出发","去法国旅游7天；城市=巴黎4天、里昂"):
            with self.subTest(arg=arg):
                self.assertIn("未修改",v.reply("/route "+arg))
        ask.assert_not_called()

    def test_model_fallback(self):
        for response in ("bad", '{"days":[]}', '{"days":[{"day":2,"activities":[1,1]}]}',
                         '{"days":[{"day":2,"activities":[1,999]}]}',
                         '{"days":[{"day":1,"activities":[0,1]}]}',
                         '{"days":[{"day":2,"activities":[0,1],"price":1}]}'):
            v=VisaService(ask=Mock(return_value=response))
            self.assertIn("本地方案",v.reply("/route 去法国旅游3天"))
        v=VisaService(ask=Mock(side_effect=TimeoutError))
        self.assertIn("本地方案",v.reply("/route 去法国旅游3天"))

    def test_cached_and_minimal_payload(self):
        ask=Mock(return_value=json.dumps({"days":[{"day":2,"activities":[1,0]}]}))
        v=VisaService(ask=ask)
        v.intake.profile.occupation="退休"
        v.trip=parse_trip("从北京出发去法国旅游3天，2人，预算9000元")
        answer=v.reply("/route")
        self.assertIn("模型编排",answer)
        self.assertEqual(v.reply("/route"),answer)
        self.assertIn("2000.00",v.reply("/edit 预算=12000"))
        ask.assert_called_once()
        self.assertEqual(set(json.loads(ask.call_args.args[1])),{"preferences","catalog","tasks"})

    def test_leap_year(self):
        answer=VisaService().reply("/route 去法国旅游3天，2028-02-28出发")
        self.assertIn("2028-02-29",answer)
        self.assertIn("2028-03-01",answer)

    def test_edit_dates_and_duration(self):
        v=VisaService()
        original=v.reply("/route 去法国旅游7天；城市=巴黎、里昂")
        changed=v.reply("/edit 天数=8；出发日期=2028-02-25")
        self.assertIn("巴黎 4天 → 里昂 4天",changed)
        self.assertIn("2028-03-03",changed)
        self.assertIn("未修改",v.reply("/edit 返程日期=2028-03-02"))
        self.assertEqual(v.reply("/route"),changed)
        self.assertEqual(v.reply("/undo"),original)
