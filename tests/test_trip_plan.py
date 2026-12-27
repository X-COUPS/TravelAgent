import unittest
from unittest.mock import Mock
from travel_agent.visa_service import VisaService


class TripPlanTests(unittest.TestCase):
    def setUp(self):
        self.api=Mock()
        self.service=VisaService(search=self.api,ask=self.api)

    def tearDown(self):
        self.api.assert_not_called()

    def test_preview(self):
        before=self.service.trip
        answer=self.service.reply("/plan 从北京出发去法国旅游10天，2人，2027-05-01出发，预算20000元，机票预算6000元")
        for part in ("700.00","14000","2027-05-10","8 天游览"):
            self.assertIn(part,answer)
        self.assertIs(before,self.service.trip)
        self.assertIsNone(self.service.intake.profile.destination)

    def test_conflicts(self):
        answer=self.service.reply("/plan 去法国旅游10天，2027-05-01出发，2027-05-05返程，2人，预算10000元")
        self.assertIn("核对是否包含在途",answer)
        self.assertNotIn("每人每天",answer)

    def test_invalid(self):
        self.assertIn("无法试算",self.service.reply("/plan 去法国，2027-02-30出发"))
        self.assertIn("年份",self.service.reply("/plan 去法国，3月15日出发"))

    def test_budget_limit(self):
        answer=self.service.reply("/plan 去法国旅游5天，2人，预算3000元，机票预算4000元")
        self.assertIn("高于总预算",answer)
        self.assertNotIn("每人每天",answer)

    def test_short(self):
        answer=self.service.reply("/plan 去法国旅游1天，2028-02-29出发")
        self.assertIn("当天往返",answer)
        self.assertNotIn("退房",answer)
