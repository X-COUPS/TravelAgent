import json
import socket
import unittest
from unittest.mock import Mock,patch
from travel_agent.visa_service import VisaService
from travel_agent.visa_trace import turn
from travel_agent.schengen_agent import build_agent
from langchain_core.messages import HumanMessage

FUND="父母负责全部旅行开销"
def suggestion(text=FUND):
    return dict(field="funding",value="父母出资",quote=text)


class BatchTests(unittest.TestCase):
    def setUp(self):
        block=patch.object(socket.socket,"connect",side_effect=AssertionError("network"))
        self.net=block.start()
        self.addCleanup(block.stop)
        self.search=Mock(return_value=[])
        self.ask=Mock(return_value=json.dumps(suggestion()))
        self.s=VisaService(search=self.search,ask=self.ask)

    def tearDown(self):
        self.net.assert_not_called()

    def test_rules(self):
        self.s.reply("二十四岁，在荷兰转机，去法国旅游十天，预算一万五，机票控制在4000以内")
        self.assertEqual((self.s.trip.destinations,self.s.trip.stay_days,self.s.trip.budget_cny,
                          self.s.trip.flight_budget_cny,self.s.intake.profile.age),(("FR",),10,15000,4000,"成年"))
        self.ask.assert_not_called()

    def test_comparison_condition(self):
        self.s.reply("法国旅游十天，预算15000元")
        before=self.s.trip
        for q in ("意大利旅游是不是更便宜？","如果改去荷兰，我就把预算增加到18000元"):
            self.s.reply(q)
            self.assertEqual(before,self.s.trip)
        self.search.assert_not_called()

    def test_confirm(self):
        self.assertIn("确认",self.s.reply(FUND))
        self.assertIsNone(self.s.intake.profile.funding)
        self.s.reply("/profile")
        self.s.reply("确认")
        self.assertEqual(self.s.intake.profile.funding,"父母出资")
        self.assertIsNone(self.s.intake.pending)
        self.ask.assert_called_once()

    def test_stale(self):
        for cmd in ("拒绝","/reset","改为自己出资","谢谢"):
            self.s.reply("/reset")
            self.s.reply(FUND)
            self.s.reply(cmd)
            self.s.reply("确认")
            self.assertNotEqual(self.s.intake.profile.funding,"父母出资")

    def test_fabrication(self):
        for obj in [dict(suggestion(),field="passport"),dict(suggestion(),quote="虚构原文"),
                    dict(suggestion(),value="自费"),dict(suggestion(),value=1)]:
            self.ask.return_value=json.dumps(obj)
            self.s.reply(FUND)
            self.assertIsNone(self.s.intake.pending)
            self.assertIsNone(self.s.intake.profile.funding)
        self.s.reply("并非父母负责全部旅行开销")
        self.assertIsNone(self.s.intake.pending)

    def test_failure(self):
        for side in (TimeoutError(),RuntimeError(),None):
            self.ask.side_effect=side
            self.ask.return_value="{"
            self.assertIn("未能",self.s.reply(FUND))
            self.assertIsNone(self.s.intake.pending)
        self.search.assert_not_called()

    def test_multi(self):
        self.ask.return_value=json.dumps(dict(intent="conditional",changes=[suggestion(),
             dict(field="occupation",value="在读学生",quote="我还在念书")]))
        self.s.reply("如果"+FUND+"，我还在念书")
        self.assertIsNone(self.s.intake.profile.funding)
        self.s.reply("确认")
        self.assertEqual(self.s.intake.profile.occupation,"在读学生")
        self.assertEqual(self.s.intake.profile.funding,"父母出资")

    def test_overwrite(self):
        self.s.reply("自费")
        self.s.reply(FUND)
        self.assertEqual(self.s.intake.profile.funding,"自费")
        self.s.reply("确认")
        self.assertEqual(self.s.intake.profile.funding,"父母出资")

    def test_conflict(self):
        self.s.reply("自费，父母负责全部旅行开销")
        self.assertIsNone(self.s.intake.profile.funding)

    def test_offline(self):
        s=VisaService(search=self.search)
        with turn() as row:
            s.reply(FUND)
        self.assertEqual(row["model_calls"],0)

    def flow(self,name="必须提交护照",sid="W1",verdict="supported",quote="请提交护照。",exception=False):
        def ask(prompt,payload):
            obj=json.loads(payload)
            if isinstance(obj,list):
                if exception:
                    raise TimeoutError
                return json.dumps([dict(id="materials.0",claim=name,source_id=sid,verdict=verdict,quote=quote,reason="模拟")])
            if "documents" in obj:
                self.assertTrue(all(d["country"]=="NL" for d in obj["documents"].values()))
                return json.dumps(dict(materials=[dict(name=name,source_ids=[sid])],procedures=[],unverified_items=[]))
            return json.dumps(dict(id=obj["id"],claim=name,applicability="applicable"))
        s=VisaService(search=self.search,fetch=lambda *_:"请提交护照。",ask=ask)
        with turn() as row:
            s.reply("去荷兰旅游10天，需要哪些材料")
            self.search.assert_not_called()
            a=s.reply("中国普通护照，常住深圳，上海递交，成年在职，自费，结伴")
        return a,row

    def test_integration(self):
        a,row=self.flow()
        self.assertIn("必须提交护照 [W1]",a)
        self.assertEqual(row["kept_refs"],["W1"])
        self.assertEqual(row["visa_route"],"live")
        self.assertIn("repair",[e["stage"] for e in row["events"]])

    def test_wrong_source(self):
        a,row=self.flow(sid="W99")
        self.assertIn("引用错误",a)
        self.assertNotIn("必须提交护照",a)

    def test_photo(self):
        a,row=self.flow(name="照片尺寸为35×45毫米")
        self.assertNotIn("35",a)
        self.assertIn("证据不足",a)

    def test_reasons(self):
        for args,label in [({"quote":"不存在"},"引用错误"),({"exception":True},"复核调用异常"),
                           ({"verdict":"contradicted"},"证据冲突"),({"verdict":"insufficient_evidence"},"证据不足")]:
            a,row=self.flow(**args)
            self.assertIn(label,a)
            self.assertFalse(row["kept_refs"])
            self.search.reset_mock()

    def test_no_region(self):
        graph=build_agent(search=self.search,fetch=lambda key,d:"general visa" if key in ("FR","EU") else None,ask=self.ask)
        answer=graph.invoke({"messages":[HumanMessage(content="法国旅游材料")]})["messages"][-1].content
        self.assertIn("缺少可用",answer)
        self.ask.assert_not_called()

    def test_expand_only_unique(self):
        from travel_agent.validation.review_status import expand_quote
        quote="This example contains an original passage for testing"
        raw=json.dumps([dict(quote=quote,source_id="W1",verdict="supported")])
        text=("Prior. "*50)+"Heading "+quote+" end."
        for body in (text+text,text.replace("example","error")):
            self.assertEqual(json.loads(expand_quote(raw,{"W1":body}))[0]["quote"],quote)
        self.assertEqual(json.loads(expand_quote(raw,{"W1":text}))[0]["quote"],"Heading "+quote+" end.")

    def test_france_fallback(self):
        graph=build_agent(search=self.search,fetch=Mock(side_effect=TimeoutError),ask=self.ask)
        answer=graph.invoke({"messages":[HumanMessage(content="法国旅游材料")]})["messages"][-1].content
        self.assertIn("历史参考",answer)
        self.assertIn("bank statements",answer)
        self.ask.assert_not_called()

    def test_funding_not_purpose(self):
        self.s.reply(FUND)
        self.s.reply("确认")
        self.assertIsNone(self.s.intake.profile.purpose)

    def test_photo_condition(self):
        from travel_agent.validation.review_status import bind_photo_conditions
        d=dict(materials=[dict(name="要求提交照片",source_ids=["W1"])],procedures=[],unverified_items=[])
        evidence={"W1":"You do not need to submit a photo."}
        with self.assertRaises(ValueError):
            bind_photo_conditions(d,evidence)
        d["materials"].append(dict(name="通过外部服务商无需提交照片",source_ids=["W1"]))
        result=bind_photo_conditions(d,evidence)
        self.assertEqual(len(result["materials"]),1)
        self.assertIn("无需提交",result["materials"][0]["name"])

    def test_photo_source_boundary(self):
        from travel_agent.visa_clauses import verified_photo
        from travel_agent.schengen_rag import ROOT
        doc=json.loads((ROOT/"approved.json").read_bytes())["NL-tourism"]
        doc["text"]=(ROOT/"snapshots"/(doc["sha256"]+".txt")).read_bytes().decode()
        def find(code="NL",topics=("照片",),sid="W1"):
            return verified_photo(code,{sid:doc},"",dict(topics=topics))
        result=find()
        self.assertIn("external service provider",result.quote)
        self.assertIn("3.5cm by 4.5cm",result.quote)
        self.assertIsNone(find(code="FR"))
        self.assertIsNone(find(sid="L1"))
        self.assertIsNone(find(topics=("照片","预约")))
        doc["text"]+=" changed"
        self.assertIsNone(find())
