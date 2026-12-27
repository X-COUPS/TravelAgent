import unittest
from datetime import date, timedelta
import test_web_mvp
from travel_agent.visa_service import VisaService
from travel_agent.flight_intake import followup

class Dialog(unittest.TestCase):
    def test_places(self):
        a=VisaService()
        a.reply("法国旅游签证需要哪些材料？")
        a.reply("十天，中国大陆普通护照，上海")
        self.assertEqual(a.intake.profile.residence,"中国大陆")
        self.assertIsNone(a.intake.profile.application)
        a.reply("上海，上海，成年人")
        a.reply("上海，上海，在读研究生")
        self.assertEqual(a.intake.profile.missing(),["funding","alone"])

    def test_two_places(self):
        a=VisaService()
        a.reply("法国旅游签证材料清单，10天，中国普通护照")
        a.reply("杭州、北京、成年人")
        p=a.intake.profile
        self.assertEqual((p.residence,p.application,p.age),("中国大陆","中国大陆","成年"))

    def test_ambiguous(self):
        for answer in ("上海，成年人","杭州，可能上海，成年人","上海，香港，成年"):
            a=VisaService()
            a.reply("法国旅游签证材料清单，10天，中国普通护照")
            a.reply(answer)
            self.assertIsNone(a.intake.profile.application)

    def test_followup(self):
        self.assertIsNone(followup("只看直飞",None))
        self.assertIsNone(followup("如果换成明天",{"start":"2032-01-01"}))
        result,_=followup("换成明天",{"end":str(date.today())})
        self.assertEqual(result["start"],str(date.today()+timedelta(days=1)))
        self.assertEqual(result["end"],"")

    def test_chat(self):
        case=test_web_mvp.WebTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.send("查北京到巴黎的往返机票，2032年4月10日出发，2032年4月17日返回，1人")
        initial=case.chat
        for text in ["只看直飞","改成两个人","机票预算改为4000元","最快优先"]:
            case.send(text)
        result=case.chat["messages"][-1]["lookup"]
        self.assertEqual(result["flow"],initial["messages"][-1]["lookup"]["flow"])
        self.assertEqual((result["stops"],result["adults"],result["budget"],result["fast"]),(0,"2","4000",True))
        self.assertEqual(case.chat["trip"],initial["trip"])
        self.assertEqual(case.chat["profile"],initial["profile"])
