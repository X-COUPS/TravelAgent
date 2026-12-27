import unittest
from unittest.mock import Mock, patch
from travel_agent.visa_service import VisaService

F="从上海出发，去法国旅游10天，预算15000元，研究生，父母出资，已获签"

class Phase(unittest.TestCase):
    def setUp(self):
        block=patch("socket.socket.connect",side_effect=AssertionError("network"))
        self.net=block.start()
        self.addCleanup(block.stop)
        self.search=Mock(return_value=[])
        self.s=VisaService(search=self.search)
        self.say=self.s.reply

    def tearDown(self):
        self.net.assert_not_called()

    def check(self,c="FR",days=10,budget=15000):
        p,t=self.s.intake.profile,self.s.trip
        self.assertEqual((p.destination,t.destinations,p.days,t.stay_days,t.budget_cny),(c,(c,),days,days,budget))

    def test01(self):
        self.say("二十四岁，去法国旅游十天")
        self.check(budget=None)
        self.assertEqual(self.s.intake.profile.age,"成年")
    def test02(self):
        self.say("两周")
        self.assertEqual(self.s.trip.stay_days,14)
        self.assertIn("准确",self.say("半个月左右"))
        self.assertNotEqual(self.s.trip.stay_days,15)
    def test03(self):
        self.say("法国天气如何")
        self.assertIsNone(self.s.trip.stay_days)
    def test04(self):
        self.say(F)
        self.say("意大利旅游是不是更便宜？")
        self.check()
        self.assertTrue(self.s.trip.visa_status)
        self.search.assert_not_called()
    def test05(self):
        self.say(F)
        self.say("我不去意大利，还是去法国")
        self.check()
    def test06(self):
        self.say(F)
        self.say("改去意大利玩七天")
        self.check("IT",7)
        self.assertIsNone(self.s.trip.visa_status)
    def test07(self):
        self.say(F)
        self.assertIn("主要目的地",self.say("法国之外再加意大利"))
        self.assertEqual(self.s.trip.destinations,("FR","IT"))
        self.assertIsNone(self.s.intake.profile.destination)
    def test08(self):
        self.say(F)
        self.assertIn("确认",self.say("可能改去意大利"))
        self.check()
        self.search.assert_not_called()
        self.say("确认改去意大利")
        self.check("IT",None)
        self.assertIsNone(self.s.pending_update)
    def test09(self):
        for q in (F,"可能改去意大利","不改了","是"): self.say(q)
        self.check()
    def test10(self):
        for q in (F,"可能改去意大利","改去荷兰","是"): self.say(q)
        self.check("NL",None)
    def test11(self):
        other=VisaService(search=self.search)
        other.reply(F)
        for q in (F,"可能改去意大利","/reset","是"): self.say(q)
        self.assertFalse(self.s.trip.destinations)
        self.assertIsNone(self.s.pending_update)
        self.assertEqual(other.trip.destinations,("FR",))
    def test12(self):
        self.say(F)
        self.say("预算改为18000元，改为自己出资")
        self.check(budget=18000)
        self.assertEqual(self.s.intake.profile.funding,"自费")
    def test13(self):
        a=self.say("24岁去法国旅游10天，是否免签及签证费用")
        self.assertEqual(a.count("持哪种护照"),1)
        self.assertEqual(a.count("在哪里递交"),1)
        self.search.assert_not_called()
    def test14(self):
        a=self.say("去法国旅游，照片规格？")
        self.assertEqual(a.count("？"),1)
        self.search.assert_not_called()
        self.say("在中国大陆申请")
        self.search.assert_called_once()
    def test15(self):
        self.say(F)
        self.say("改去意大利，预算改为0元")
        self.check()
    def test16(self):
        self.say(F)
        self.say("改去意大利")
        self.check("IT",None)
        self.assertEqual(self.s.intake.profile.occupation,"在读学生")
        self.assertIsNone(self.s.trip.visa_status)
    def extra(self,q):
        a=self.say(q)
        self.check()
        self.assertEqual(self.s.intake.profile.age,"成年")
        self.assertIsNone(self.s.trip.departure)
        self.assertEqual(self.s.trip.flight_budget_cny,4000)
        self.assertIn("年份",a)
        self.search.assert_not_called()
    def test17(self):
        self.extra("我今年24岁，准备3月15日从北京出发，在土耳其转机，去法国旅游10天，预算15000元，机票最好控制在4000元以内。")
    def test18(self):
        self.extra("我今年24，准备3.15出发，去法国旅游10天，预算一万五，机票最好控制在4000以内。")
    def test19(self):
        self.say("从北京出发，在荷兰转机，去法国旅游10天。")
        self.check(budget=None)
        self.assertEqual(self.s.trip.origin,"北京")
    def test20(self):
        self.say(F)
        self.say("我可能改去荷兰，预算增加到18000元。")
        self.check(budget=18000)
        self.say("不改了")
        self.check(budget=18000)
    def test21(self):
        self.say(F)
        self.say("如果改去荷兰，我就把预算增加到18000元。")
        self.check()
        self.say("确认")
        self.check("NL",None,18000)

    def test22(self):
        self.say("准备3.15出发，去法国旅游10天")
        self.say("2027年")
        self.assertEqual(str(self.s.trip.departure),"2027-03-15")
    def test23(self):
        self.say(F)
        self.say("可能改去意大利，预算增加到18000元，预算改为0元")
        self.check()
        self.assertIsNone(self.s.pending_update)
    def test24(self):
        self.say(F)
        self.say("可能改去荷兰，预算增加到18000元")
        self.say("是")
        self.check("NL",None,18000)
        self.say("是")
        self.check("NL",None,18000)
        self.assertIsNone(self.s.pending_update)
    def test25(self):
        self.say(F)
        self.say("改去意大利，停留十天左右")
        self.check()
        self.search.assert_not_called()
