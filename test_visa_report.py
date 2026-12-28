import json
import unittest
from unittest.mock import Mock, patch
from functools import partial

import test_web_mvp
from travel_agent import france_reference
from travel_agent.visa_service import VisaService
from travel_agent.visa_report import VisaReport
from travel_agent.dialogue import Decision

FULL="法国旅游10天，中国普通护照，常住深圳，上海递交，成年在职，自费，独自出行，申请材料"


class ReportTests(unittest.TestCase):
    def test_complete_checklist_skips_dense_startup(self):
        from travel_agent.visa_trace import turn
        for q in (FULL,"荷兰旅游保险，上海递交","挪威旅游签证照片，上海递交"):
            s=VisaService()
            with patch("travel_agent.schengen_agent.worker.query",return_value=[]) as query, turn() as trace:
                s.reply(q)
                self.assertEqual(trace["worker"],"checklist")
                self.assertTrue(s.report["materials"])
                query.assert_not_called()

    def test_unavailable_resources_and_country_isolation(self):
        from travel_agent.rag_worker import decode_reply, IndexUnavailable
        with self.assertRaises(IndexUnavailable):
            decode_reply('{"error":"FileNotFoundError"}',"FR")
        with self.assertRaises(ValueError):
            decode_reply('{"country":"IT","hits":[]}',"FR")
        with patch("travel_agent.schengen_agent.worker.query",side_effect=IndexUnavailable()):
            s=VisaService()
            self.assertIn("向量检索不可用",s.reply("法国旅游签证照片，上海递交，成年"))
            self.assertFalse(s.report["materials"])

    def test_current_navigation_not_evidence(self):
        with patch("travel_agent.schengen_agent.worker.query") as query:
            s=VisaService()
            reply=s.reply("法国旅游签证费用，上海递交，成年")
            self.assertIn("官网入口，本轮未读取",reply)
            self.assertNotIn("历史快照",reply)
            self.assertTrue(s.report["sources"]["N1"]["navigation_only"])
            self.assertFalse(s.report["materials"])
            query.assert_not_called()

    def test_missing_pin_falls_back(self):
        with patch.dict(france_reference.SOURCES,clear=True),patch(
                "travel_agent.schengen_agent.worker.query",return_value=[]) as query:
            s=VisaService()
            s.reply(FULL)
            query.assert_called_once()
            self.assertFalse(s.report["materials"])

    def test_scoped_sources_and_worker_failure(self):
        s=VisaService(search=Mock(side_effect=FileNotFoundError("private_path")))
        answer=s.reply(FULL)
        self.assertIn("向量检索不可用",answer)
        self.assertNotIn("private_path",answer)
        r=s.report
        self.assertTrue(r["procedures"] and r["materials"])
        for item in r["materials"]:
            self.assertEqual(item["status"],"locator")
            self.assertEqual(r["sources"][item["refs"][0]]["scope"],"china_harmonized")
        self.assertEqual(r["sources"][r["procedures"][0]["refs"][0]]["scope"],"mainland_china")
        self.assertNotIn('"text":',json.dumps(r))
        s.reply("预算改成18000元")
        self.assertIsNone(s.report)

    def test_missing_region(self):
        with patch.dict(france_reference.SOURCES,clear=True,eu_cn_6135=france_reference.SOURCES["eu_cn_6135"]):
            s=VisaService(search=lambda *_:[])
            s.reply(FULL)
            self.assertFalse(s.report["procedures"])
            self.assertIn("缺少法国在华",s.report["warnings"][0])

    def test_narrow_query(self):
        s=VisaService(search=lambda *_:[])
        s.reply("荷兰旅游保险，上海递交")
        self.assertFalse(s.asked)
        self.assertEqual(len(s.report["materials"]),1)
        self.assertEqual(s.report["materials"][0]["status"],"historical")

    def test_exact_choice_shortcuts_only_open_fields(self):
        s=VisaService(search=lambda *_:[])
        s.interpreter=Mock(return_value='{"intent":"unclear"}')
        for q in ("法国旅游签证需要哪些材料？","十天，中国大陆普通护照，上海","上海，成年人，在读研究生"):
            s.reply(q)
        self.assertEqual(s.asked,["funding","alone"])
        s.reply("父母，是")
        s.interpreter.assert_not_called()
        self.assertTrue(s.intake.profile.alone)
        self.assertEqual(s.intake.profile.funding,"父母出资")
        self.assertTrue(s.report["materials"])
        s.reply("父母，是")
        s.interpreter.assert_called_once()

    def test_outside_destination_preserves_previous_trip(self):
        from travel_agent.visa_service import outside_visa
        s=VisaService(search=lambda *_:[])
        s.reply(FULL)
        s.interpreter=Mock()
        self.assertIn("暂不支持日本",s.reply("日本旅游签证需要什么材料？"))
        self.assertEqual(s.intake.profile.destination,"FR")
        s.interpreter.assert_not_called()
        self.assertIsNone(outside_visa("去日本转机，再去法国旅游要办签证吗？"))

    def test_clarify_residence_only(self):
        s=VisaService(search=lambda *_:[])
        s.reply(FULL)
        profile=s.intake.profile
        profile.residence=profile.application=None
        s.interpreter=Mock(return_value=json.dumps(dict(intent="visa",changes=[
            dict(field="residence",value="中国大陆",quote="在上海上学"),
            dict(field="application",value="中国大陆",quote="在这儿递签"),
            dict(field="days",value=12,quote="十二天")])))
        s.reply("在上海上学也在这儿递签，改成十二天")
        self.assertEqual(s.asked,["residence"])
        self.assertEqual(s.intake.profile.days,12)
        self.assertEqual(s.intake.profile.application,"中国大陆")
        self.assertIsNone(s.intake.profile.residence)
        s.reply("上海")
        s.interpreter.assert_called_once()
        self.assertTrue(s.report["materials"])

    def test_preserve_current_trip(self):
        s=VisaService(search=lambda *_:[])
        s.reply(FULL)
        for intent in ("update","scenario","unclear"):
            d=Decision(intent=intent,changes=[dict(field="destination",value="荷兰",quote="荷兰")])
            self.assertIn("已保留当前行程",s.reply("我可能改去荷兰，先别动法国的行程",decision=d))
            self.assertEqual(s.trip.destinations,("FR",))
            self.assertFalse(s.pending_update or s.scenario)

    def test_opening_recovery(self):
        s=VisaService(search=lambda *_:[])
        s.interpreter=Mock(side_effect=TimeoutError)
        answer=s.reply("我准备自己去法国旅游，办签证要准备什么？")
        self.assertIn("本轮使用本地识别",answer)
        self.assertTrue(s.intake.profile.alone)
        self.assertEqual(s.trip.destinations,("FR",))
        s.reply("我准备自己去荷兰旅游，办签证要准备什么？")
        self.assertEqual(s.trip.destinations,("FR",))
        for q in ("如果去法国旅游，签证需要什么？","我不去法国旅游，签证怎么办？","自己去递签，法国旅游签证"):
            a=VisaService()
            a.interpreter=s.interpreter
            a.reply(q)
            self.assertFalse(a.trip.destinations)
            self.assertIsNone(a.intake.profile.alone)

    def test_coverage_is_separate(self):
        s=VisaService(search=lambda *_:[])
        s.reply(FULL.replace("成年在职，自费","成年在读研究生，父母出资"))
        self.assertTrue({"护照","照片","在读证明","资助证明"}<=set(s.report["gaps"]))
        self.assertNotIn("住宿安排",s.report["gaps"])
        self.assertFalse(any(item["name"] in s.report["gaps"] for item in s.report["materials"]))

    def test_procedure_only(self):
        s=VisaService(search=lambda *_:[])
        s.reply("法国旅游签证办理流程，上海递交")
        self.assertFalse(s.asked)
        self.assertEqual(len(s.report["procedures"]),5)
        self.assertFalse(s.report["materials"])
        for row in s.report["procedures"]:
            self.assertEqual(s.report["sources"][row["refs"][0]]["scope"],"mainland_china")
        self.assertIn("问卷",s.reply("办理流程是什么？"))

    def test_no_unnecessary_intake(self):
        s=VisaService()
        self.assertIn("尚未收录",s.reply("德国旅游签证材料"))
        self.assertFalse(s.asked)
        self.assertIsNone(s.report)

    def test_document_date(self):
        s=VisaService(search=lambda *_:[])
        s.reply("挪威旅游机票，上海递交")
        src=s.report["sources"]["L1"]
        self.assertNotEqual(src["date"],src["document_date"])

    def test_no_unreviewed_draft(self):
        s=VisaService(search=lambda *_:[],ask=Mock(return_value="{}"))
        s.reply("荷兰旅游签证照片，上海递交")
        self.assertFalse(s.report["materials"])

    def test_latest_survives_short_answer(self):
        s=VisaService(search=lambda *_:[])
        s.reply("法国最新旅游材料")
        d=Decision(intent="visa",changes=[dict(field="days",value=10,quote="十天")])
        s.reply("十天",decision=d)
        self.assertTrue(s.fresh)
        self.assertIn("未联网",s.reply("中国普通护照，常住上海，上海递交，成年在职，自费，独自出行"))
        self.assertFalse(s.report["materials"])

    def test_safe_public_links(self):
        report=VisaReport(country="FR")
        report.source("L1",dict(url="javascript:alert(1)"))
        report.add("无效",["L1"])
        self.assertFalse(report.materials)

    def test_material_identity(self):
        keys=[]
        for sid,day in [("L1","2026-01-01"),("L2","2026-01-01"),("L1","2026-02-02")]:
            r=VisaReport(country="FR")
            r.source(sid,dict(scope="general",country="EU",url="https://example.org/",date=day))
            r.add("材料",[sid])
            keys.append(r.materials[0].key)
        self.assertEqual(keys[0],keys[1])
        self.assertNotEqual(keys[0],keys[2])


class VisaPageTests(unittest.TestCase):
    def setUp(self):
        self.c=c=test_web_mvp.WebTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        p=patch("webapp.VisaService",partial(VisaService,search=lambda *_:[]))
        p.start()
        self.addCleanup(p.stop)
        c.send(FULL)
        self.assertEqual(c.chat["visaPage"]["list"],0)
        c.chat=c.a.patch(c.path,json=dict(version=c.chat["version"],checks=[0])).json()

    def test_duration_preserves_identical_material(self):
        c=self.c
        c.send("改成12天")
        self.assertEqual(c.chat["profile"]["days"],12)
        self.assertEqual(c.chat["checks"],[0])
        c.send("改去荷兰")
        self.assertFalse(c.chat["checks"])

    def test_form_duration_rechecks_before_restoring(self):
        c=self.c
        c.chat=c.a.patch(c.path,json=dict(version=c.chat["version"],fields={"stay_days":"12"})).json()
        self.assertFalse(c.chat["checks"])
        c.send("查询签证申请材料")
        self.assertEqual(c.chat["checks"],[0])

    def test_online_read_only(self):
        import os
        from travel_agent.visa_refresh import QUERY
        c=self.c
        old=c.chat["profile"]
        with patch.dict(os.environ,TRAVEL_WEB_VISA_ONLINE="0"),patch("travel_agent.visa_sources.fetch") as fetch:
            r=c.a.post(c.path+"/turn",json=dict(text=QUERY,online=True,version=c.chat["version"]))
            self.assertEqual(r.status_code,403)
            fetch.assert_not_called()
        data=dict(text="How much does a visa cost? EUR 88 for adults EUR 44 for children. "
                  "The visa fee can be waived for specific categories of applicants. "
                  "An additional fee may apply if you go through visa service centres",
                  source_identity_checked=True,truncated=False)
        with patch.dict(os.environ,TRAVEL_WEB_VISA_ONLINE="1"),patch("travel_agent.visa_sources.fetch",
                side_effect=[dict(status="ok",data=data),dict(status="http_error",data={"http_status":403})]) as fetch:
            c.send(QUERY,online=True)
            self.assertEqual([x.args for x in fetch.call_args_list],[("eu_schengen",),("france_china",)])
        msg=c.chat["messages"][-1]
        self.assertIn("88 欧元",msg["answer"])
        self.assertIn("HTTP 403",msg["answer"])
        self.assertEqual(msg["trace"]["model_calls"],0)
        self.assertEqual(c.chat["profile"],old)
        self.assertEqual(c.chat["checks"],[0])
        self.assertEqual(c.chat["visaPage"]["list"],0)
        self.assertEqual(c.chat["visaPage"]["timing"],1)
        self.assertFalse(c.chat["retry"])
        c.send("签证费多少？")
        self.assertEqual(c.chat["visaPage"]["official"],1)
        self.assertEqual(c.chat["visaPage"]["timing"],2)
        c.send("改去荷兰")
        self.assertNotIn("official",c.chat["visaPage"])

    def test_no_partial_source(self):
        import os
        from travel_agent.visa_refresh import QUERY
        with patch.dict(os.environ,TRAVEL_WEB_VISA_ONLINE="1"),patch("travel_agent.visa_sources.fetch",
                side_effect=[TimeoutError(),dict(status="ok",data=dict(text="PRIVATE",truncated=True,source_identity_checked=True))]):
            self.c.send(QUERY,online=True)
        msg=self.c.chat["messages"][-1]
        self.assertEqual(msg["trace"]["outcome"],"unavailable")
        self.assertNotIn("PRIVATE",msg["answer"])
        self.assertTrue(all(x["navigation_only"] for x in msg["visaReport"]["sources"].values()))

    def test_personal_checklist_scope(self):
        c=self.c
        record=dict(country="FR",items={"护照":[1],"照片":[1,2]},done=[1])
        def update(value):
            return c.a.patch(c.path,json=dict(version=c.chat["version"],personal=value))
        self.assertEqual(c.b.patch(c.path,json=dict(version=c.chat["version"],personal=record)).status_code,404)
        for bad in (dict(country="NO"),dict(items={"护照":[0]}),dict(items={"其他文本":[1]}),
                    dict(items={"护照":[21]}),dict(done=[2]),dict(done=[0,0]),dict(raw="private")):
            self.assertIn(update(record|bad).status_code,(409,422))
        c.chat=update(record).json()
        self.assertEqual(c.chat["checks"],[0])
        self.assertIsNone(c.a.post("/api/chats").json()["personal"])
        c.send("预算改成两万元")
        self.assertEqual(c.a.get(c.path).json()["personal"],record)
        c.send("改去荷兰")
        self.assertIsNone(c.chat["personal"])

    def test_unchanged_retry_keeps_personal(self):
        c=self.c
        record=dict(country="FR",items={"照片":[1]},done=[0])
        c.chat=c.a.patch(c.path,json=dict(version=c.chat["version"],personal=record)).json()
        c.send(FULL,retry=True)
        self.assertEqual(c.chat["personal"],record)
        self.assertEqual(c.chat["checks"],[0])

    def test_followups_preserve_materials(self):
        c=self.c
        c.send("只想知道保险需要什么材料？")
        self.assertEqual(c.chat["profile"]["topics"],["保险"])
        c.send("办理流程是什么？")
        self.assertEqual(c.chat["visaPage"]["process"],2)
        c.send("最新申请材料")
        self.assertEqual(c.chat["visaPage"]["retained"],3)
        self.assertEqual(c.chat["visaPage"]["list"],0)
        self.assertEqual(c.chat["checks"],[0])
        c.send("查询签证申请材料")
        self.assertNotIn("retained",c.chat["visaPage"])
        self.assertEqual(c.chat["checks"],[0])

    def test_personal_clear(self):
        c=self.c
        for action in ("remove","reset","form"):
            record=dict(country="FR",items={"照片":[1]})
            c.chat=c.a.patch(c.path,json=dict(version=c.chat["version"],personal=record)).json()
            self.assertTrue(c.chat["personal"])
            if action=="reset":
                c.send("/reset")
            else:
                data=dict(personal="remove") if action=="remove" else dict(fields={"occupation":"退休"})
                c.chat=c.a.patch(c.path,json=dict(version=c.chat["version"],**data)).json()
            self.assertIsNone(c.chat["personal"])
            if action=="reset":
                c.send(FULL)

    def test_progress(self):
        c=self.c
        c.send("预算改成两万")
        self.assertEqual(c.chat["visaPage"]["latest"],0)
        c.send("费用和办理时间呢？")
        self.assertEqual(c.chat["visaPage"]["timing"],2)
        self.assertEqual(c.chat["visaPage"]["list"],0)
        c.send("申请材料呢？")
        self.assertEqual(c.chat["visaPage"]["list"],3)
        self.assertEqual(c.a.get(c.path).json()["checks"],[0])
        c.send("改去荷兰")
        self.assertFalse(c.chat["checks"])
        self.assertFalse(c.chat["visaPage"])

    def test_retry_keeps_latest_progress(self):
        c=self.c
        c.send(FULL,retry=True)
        self.assertEqual(c.chat["checks"],[0])
        c.send("费用和办理时间呢？")
        c.chat=c.a.patch(c.path,json=dict(version=c.chat["version"],checks=[1])).json()
        c.send("费用和办理时间呢？",retry=True)
        self.assertEqual(c.chat["checks"],[1])
        self.assertEqual(c.chat["visaPage"]["list"],0)

    def test_check_bounds(self):
        for checks in [[-1],[0,0],[999],[False]]:
            self.assertEqual(self.c.a.patch(self.c.path,json=dict(version=self.c.chat["version"],checks=checks)).status_code,422)

    def test_bundle(self):
        c=self.c
        c.send("/bundle")
        msg=c.chat["messages"][-1]
        self.assertTrue(msg["visaReport"]["materials"])
        self.assertNotIn("第2天",str(msg["visaReport"]))
        self.assertEqual(c.chat["checks"],[0])
