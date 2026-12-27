import unittest
from unittest.mock import Mock
from travel_agent.visa_service import VisaService
from travel_agent.visa_trace import turn
from travel_agent.travel_context import TravelContext

FULL="从深圳出发去法国旅游10天，2人，预算2万，中国普通护照，常住深圳，上海递交，成年在职，自费，结伴，申请材料"


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.search=Mock(return_value=[])
        self.service=VisaService(search=self.search)

    def test_private_fields(self):
        with turn() as row:
            answer=self.service.reply(FULL)
        self.assertIn("bank statements",answer)
        self.assertEqual(row["visa_route"],"offline")
        self.assertEqual(row["model_calls"],0)
        self.assertNotIn("预算",str(self.search.call_args))
        self.assertNotIn("深圳",str(self.search.call_args))
        self.assertNotIn("在职",self.service.reply("/trip"))
        self.assertIn("20000",self.service.reply("/trip"))
        self.assertNotIn("预算",self.service.reply("/profile"))

    def test_no_inferred_region(self):
        self.service.reply("从深圳出发去法国旅游10天，2人")
        self.assertIsNone(self.service.intake.profile.application)
        self.assertIsNone(self.service.intake.profile.residence)
        self.assertEqual(self.service.trip.origin,"深圳")
        self.assertEqual(self.service.trip.travelers,2)
        self.search.assert_not_called()

    def test_dates_and_reset(self):
        self.service.reply("2027-05-01出发，2027-05-10返程")
        before=self.service.trip
        self.assertIn("未更新",self.service.reply("2027-04-01返程，预算1000"))
        self.assertEqual(before,self.service.trip)
        self.assertIn("2027-05-10",self.service.reply("/trip"))
        self.service.reply("/reset")
        self.assertEqual(TravelContext(),self.service.trip)
        self.assertIn("尚未",self.service.reply("/profile"))

    def test_switch(self):
        self.service.reply(FULL+"，已获签")
        self.assertTrue(self.service.trip.visa_status)
        self.service.reply("改去荷兰")
        self.assertIsNone(self.service.trip.visa_status)
        self.assertIsNone(self.service.trip.stay_days)
        self.assertEqual(self.service.trip.destinations,("NL",))

    def test_current_persists(self):
        self.service.reply("法国最新材料")
        with turn() as row:
            answer=self.service.reply("去旅游10天，中国普通护照，常住深圳，上海递交，成年在职，自费，结伴")
        self.assertTrue(row["requires_current"])
        self.assertIn("未联网",answer)
        self.assertNotIn("bank statements",answer)

    def test_online(self):
        fetch=Mock(return_value="visa appointment information")
        s=VisaService(search=self.search,fetch=fetch)
        s.reply("荷兰怎么预约")
        fetch.assert_not_called()
        with turn() as row:
            s.reply("上海")
        self.assertEqual(row["visa_route"],"refresh")
        self.assertTrue(fetch.called)
        self.assertEqual(row["model_calls"],0)

    def test_paid_no_network_for_current(self):
        ask=Mock()
        s=VisaService(search=self.search,ask=ask)
        with turn() as row:
            answer=s.reply("法国旅游签证费多少钱，成年，上海递交")
        self.assertIn("未联网",answer)
        ask.assert_not_called()

    def test_paid_clauses(self):
        ask=Mock(side_effect=TimeoutError)
        s=VisaService(search=self.search,ask=ask)
        with turn() as row:
            answer=s.reply(FULL)
        self.assertEqual(row["visa_route"],"clauses")
        self.assertTrue(ask.called)
        self.assertNotIn("20000",str(ask.call_args))
        self.assertNotIn("3 个月",answer)
        self.assertIn("已省略",answer)

    def test_update_budget_only(self):
        self.service.reply(FULL)
        self.search.reset_mock()
        self.service.reply("预算改为1.5万")
        self.assertEqual(self.service.trip.budget_cny,15000)
        self.search.assert_not_called()

    def test_paid_snapshot(self):
        ask=Mock(side_effect=TimeoutError)
        service=VisaService(search=self.search,ask=ask)
        with turn() as row:
            service.reply("荷兰旅游签证照片，上海递交")
        self.assertEqual(row["visa_route"],"snapshot")
        self.assertEqual(row["model_calls"],1)

    def test_combined(self):
        fetch=Mock(return_value="official appointment information")
        ask=Mock(side_effect=TimeoutError)
        service=VisaService(search=self.search,fetch=fetch,ask=ask)
        with turn() as row:
            answer=service.reply("荷兰旅游预约，上海递交")
        self.assertEqual(row["visa_route"],"live")
        self.assertTrue(fetch.called)
        self.assertTrue(ask.called)
        self.assertIn("失败",answer)


class ReadinessTests(unittest.TestCase):
    def test_read_only(self):
        service=VisaService(search=lambda *_: self.fail("unexpected retrieval"))
        service.trip=service.trip.update("从北京出发，去法国，预算3000元，机票预算4000元")
        before=service.trip
        answer=service.reply("/plan")
        self.assertIn("人数",answer)
        self.assertIn("高于总预算",answer)
        self.assertIn("签证进度未记录",answer)
        self.assertIs(before,service.trip)

    def test_optional_marital(self):
        service=VisaService(search=lambda *_: [])
        q="30岁无业，独自去挪威旅游10天，在中国大陆递交，自费，资金证明怎么准备？"
        self.assertIn("跳过",service.reply(q))
        self.assertIn("其他收入证明",service.reply("未婚"))
        self.assertNotIn("配偶的在职证明",service.reply("重新查询"))
        self.assertIn("配偶的在职证明",service.reply("已婚"))
        self.assertNotIn("配偶的在职证明",service.reply("跳过"))
        service.reply("/reset")
        self.assertIsNone(service.intake.profile.marital)
        self.assertNotIn("婚姻状况",service.reply(q.replace("挪威","荷兰")))
