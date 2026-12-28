import json
import unittest
from unittest.mock import Mock, patch

from travel_agent.visa_service import VisaService
from travel_agent.visa_trace import turn


def decision(*changes, intent="update", **kwargs):
    return json.dumps(dict(intent=intent,changes=[
        dict(field=f,value=v,quote=q,mode=mode[0] if mode else "set")
        for f,v,q,*mode in changes],**kwargs))


class DialogueTests(unittest.TestCase):
    def setUp(self):
        self.s=VisaService(search=lambda *_:[])
        self.s.interpreter=Mock()

    def send(self,text,*changes,**kwargs):
        self.s.interpreter.return_value=decision(*changes,**kwargs)
        return self.s.reply(text)

    def test_correction(self):
        self.send("24天，哦不对，25天",("days",25,"25天","correct"))
        self.assertEqual(self.s.intake.profile.days,25)
        self.assertEqual(self.s.trip.stay_days,25)
        self.assertIsNone(self.s.pending_update)
        self.s.interpreter=None
        self.s.reply("九天，不对，十二天")
        self.assertEqual(self.s.trip.stay_days,12)

    def test_no_last_match(self):
        self.send("十天还是十二天",("days",12,"十二天"))
        self.assertIsNone(self.s.trip.stay_days)

    def test_denial(self):
        for q in ("我不是学生","我并非学生","我不再是学生"):
            self.send(q,("occupation","在读学生","学生"))
            self.assertIsNone(self.s.intake.profile.occupation)

    def test_transit(self):
        self.send("在荷兰转机去法国",("destination","荷兰","荷兰"))
        self.assertFalse(self.s.trip.destinations)
        self.send("在荷兰转机去法国",("destination","法国","法国"))
        self.assertEqual(self.s.trip.destinations,("FR",))

    def test_compare(self):
        self.send("去法国",("destination","法国","法国"))
        self.send("意大利怎么样",("destination","意大利","意大利"),intent="compare")
        self.assertEqual(self.s.trip.destinations,("FR",))
        self.assertIsNone(self.s.pending_update)

    def test_rollback(self):
        for change in [("days",999,"999天"),("travelers",True,"一人"),
                       ("funding","自费","自费"),("occupation","退休","在职"),
                       ("age","成年","未成年"),("budget_cny",4000,"机票预算4000")]:
            self.send("去法国999天，一人，在职，未成年，机票预算4000",("destination","法国","法国"),change)
            self.assertFalse(self.s.trip.destinations)

    def test_date_order(self):
        self.send("2027年4月3日出发，2027年3月1日返回",("departure","2027-04-03","2027年4月3日出发"),
                  ("return_date","2027-03-01","2027年3月1日返回"))
        self.assertIsNone(self.s.trip.departure)

    def test_condition(self):
        self.send("如果去荷兰，预算两万",("destination","荷兰","荷兰"),("budget_cny",20000,"预算两万"))
        self.assertIsNone(self.s.trip.budget_cny)
        self.assertFalse(self.s.trip.destinations)
        self.s.reply("确认")
        self.assertEqual(self.s.trip.budget_cny,20000)
        self.assertEqual(self.s.trip.destinations,("NL",))
        self.s.interpreter.assert_called_once()

    def test_independent(self):
        self.send("可能去荷兰，预算两万",("destination","荷兰","荷兰"),("budget_cny",20000,"预算两万"))
        self.assertEqual(self.s.trip.budget_cny,20000)
        self.assertFalse(self.s.trip.destinations)
        self.s.reply("取消")
        self.assertIsNone(self.s.pending_update)

    def test_timeout(self):
        self.s.interpreter.side_effect=[TimeoutError(),"bad"]
        with turn() as row:
            self.s.reply("改去法国")
        self.assertEqual(row["model_calls"],2)
        self.assertFalse(self.s.trip.destinations)

    def test_retry(self):
        self.s.interpreter.side_effect=["{}",decision(("days",21,"三个礼拜"))]
        self.s.reply("三个礼拜")
        self.assertEqual(self.s.trip.stay_days,21)

    def test_private(self):
        self.s.reply("我的护照号是X00000000")
        self.s.interpreter.assert_not_called()

    def test_quoted_correction(self):
        self.send("预算不是一万，是两万",("budget_cny",20000,"是两万","correct"))
        self.assertEqual(self.s.trip.budget_cny,20000)

    def test_full_correction_quote(self):
        text="预算不是一万，是两万"
        self.send(text,("budget_cny",20000,text,"correct"))
        self.assertEqual(self.s.trip.budget_cny,20000)

    def test_web(self):
        import webapp
        s=webapp.snapshot(VisaService(),"")
        with patch("webapp.extract_only",return_value=decision(("days",25,"25天","correct"))):
            new,msg=webapp.execute(s,"24天，不对，25天",lambda *_:None,assist=True)
        self.assertEqual(new["trip"]["stay_days"],25)
        self.assertEqual(new["profile"]["days"],25)
        self.assertEqual(msg["trace"]["model_calls"],1)
        with patch("webapp.extract_only",return_value=decision(("budget_cny",20000,"预算两万","conditional"))):
            new,_=webapp.execute(new,"可能预算两万",lambda *_:None,assist=True)
        new,_=webapp.execute(new,"确认",lambda *_:None)
        self.assertEqual(int(new["trip"]["budget_cny"]),20000)
        self.assertEqual(new["profile"]["days"],25)

    def test_undo_restored_session(self):
        import webapp
        self.send("法国旅游十天",("destination","法国","法国"),("days",10,"十天"))
        self.send("法国先不去了，换意大利，其他条件不变",("destination","意大利","意大利","correct"))
        self.assertEqual(self.s.trip.destinations,("IT",))
        self.assertEqual(self.s.trip.stay_days,10)
        restored=webapp.restore(webapp.snapshot(self.s,""))
        restored.reply("/revert")
        self.assertEqual(restored.intake.profile.destination,"FR")
        self.assertEqual(restored.trip.destinations,("FR",))
        self.assertIsNone(restored.rollback)

    def test_reset_history(self):
        self.send("二十天",("days",20,"二十天"))
        self.s.reply("/reset")
        self.s.reply("/revert")
        self.assertFalse(self.s.recent)
        self.assertIsNone(self.s.trip.stay_days)

    def test_summary_not_raw_history(self):
        self.send("个人备注，二十天",("days",20,"二十天"))
        self.send("我说过了",intent="recap")
        payload=self.s.interpreter.call_args.args[1]
        self.assertNotIn("个人备注",payload)
        self.assertIn("days",json.loads(payload)["recent"][0])

    def test_retry_bad_evidence(self):
        self.s.interpreter.side_effect=[decision(("days",30,"三十天")),decision(("days",20,"二十天"))]
        self.s.reply("二十天")
        self.assertEqual(self.s.trip.stay_days,20)
        self.assertEqual(self.s.interpreter.call_count,2)

    def test_group_conflict(self):
        self.send("独自出行",("alone",True,"独自出行"))
        answer=self.send("预算是两个人的",("travelers",2,"两个人"))
        self.assertIn("独自出行",answer)
        self.assertIsNone(self.s.trip.travelers)
        self.assertTrue(self.s.intake.profile.alone)
        self.send("两人同行共用预算",("travelers",2,"两人"))
        self.assertEqual(self.s.trip.travelers,2)
        self.assertFalse(self.s.intake.profile.alone)

    def test_scenario_web_roundtrip(self):
        import webapp
        self.send("去法国十天",("destination","法国","法国"),("days",10,"十天"))
        state=webapp.snapshot(self.s,"")
        def send(q,raw=None):
            nonlocal state
            with patch("webapp.extract_only",return_value=raw):
                state,msg=webapp.execute(state,q,lambda *_:None,assist=raw is not None)
            return msg["answer"]
        send("如果改去意大利呢？",decision(("destination","意大利","意大利"),intent="compare"))
        send("备选改成八天",decision(("days",8,"八天"),intent="scenario"))
        self.assertEqual(state["scenario"]["destination"],"IT")
        self.assertEqual(state["scenario"]["days"],8)
        self.assertEqual(state["trip"]["stay_days"],10)
        self.assertIn("意大利",send("/scenario"))
        send("/adopt")
        self.assertEqual(state["profile"]["destination"],"FR")
        send("确认")
        self.assertEqual(state["profile"]["destination"],"IT")
        self.assertEqual(state["trip"]["stay_days"],8)
        send("/revert")
        self.assertEqual(state["trip"]["stay_days"],10)
        self.assertEqual(state["profile"]["destination"],"FR")

    def test_scenario_scope(self):
        self.send("十天",("days",10,"十天"))
        self.send("如果七天呢",("days",7,"七天"),intent="compare")
        self.send("备选八天",("days",8,"八天"))
        self.assertEqual(self.s.trip.stay_days,10)
        self.assertIsNone(self.s.pending_update)
        self.s.reply("/discard")
        self.s.reply("/adopt")
        self.assertIsNone(self.s.pending_update)
        self.assertIsNone(self.s.scenario)

    def test_scenario_reset(self):
        self.send("如果七天呢",("days",7,"七天"),intent="compare")
        self.s.reply("/reset")
        self.assertIsNone(self.s.scenario)
        self.assertIsNone(self.s.rollback)

    def test_scenario_rejects_private_fields(self):
        self.send("如果在职呢",("occupation","在职","在职"),intent="compare")
        self.assertIsNone(self.s.scenario)
        self.assertIsNone(self.s.intake.profile.occupation)

    def test_blind_review(self):
        q="旅费我爹妈全包了"
        self.s.interpreter.side_effect=[decision(("funding","父母出资",q)),json.dumps({"funding":"父母出资"})]
        self.s.reply(q)
        self.assertEqual(self.s.intake.profile.funding,"父母出资")
        self.assertNotIn("父母出资",self.s.interpreter.call_args.args[1])

    def test_review_failure_atomic(self):
        q="七天，主要靠家里"
        for raw in [TimeoutError(), "{}", json.dumps({"funding":"自费"})]:
            self.s.interpreter.side_effect=[decision(("days",7,"七天"),("funding","父母出资","靠家里")),raw]
            self.assertIn("费用",self.s.reply(q))
            self.assertIsNone(self.s.intake.profile.funding)
            self.assertIsNone(self.s.trip.stay_days)

    def test_scope_isolation(self):
        for response,expected in [('{"relation":"separate"}',20000),('{"relation":"linked"}',None),(TimeoutError(),None)]:
            s=VisaService()
            raw=decision(("destination","德国","德国","conditional"),("budget_cny",20000,"预算增加到两万","conditional"))
            s.interpreter=Mock(side_effect=[raw,response])
            s.reply("可能去德国，预算增加到两万")
            self.assertEqual(s.trip.budget_cny,expected)
            self.assertEqual(s.trip.destinations,())
            self.assertIsNotNone(s.pending_update)
