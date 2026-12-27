import json
import unittest
from unittest.mock import Mock
from langchain_core.messages import AIMessage
from travel_agent.schengen_agent import Consultation, build_agent
from travel_agent.profile_review import propose
from travel_agent.applicant import ApplicantProfile


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.graph=Mock()
        self.graph.invoke.return_value={"messages":[AIMessage(content="完成")]}

    def test_short(self):
        c=Consultation(self.graph)
        question=c.reply("荷兰怎么预约")
        self.assertIn("递交",question)
        self.assertNotIn("费用",question)
        self.assertIn("完成",c.reply("上海"))
        self.assertIn("多少天",c.reply("那需要什么材料"))

    def test_fee(self):
        c=Consultation(self.graph)
        reply=c.reply("荷兰旅游签证多少钱，在上海递交")
        self.assertIn("成年",reply)
        self.assertNotIn("职业",reply)
        self.assertIn("完成",c.reply("成年"))

    def test_confirmation(self):
        ask=Mock(return_value=json.dumps(dict(field="funding",value="父母出资",quote="爸妈负责旅费")))
        c=Consultation(self.graph,ask)
        self.assertIn("确认",c.reply("爸妈负责旅费"))
        self.assertIsNone(c.profile.funding)
        c.reply("确认")
        self.assertEqual(c.profile.funding,"父母出资")
        self.graph.invoke.assert_not_called()

    def test_invalid(self):
        for quote,value in [("编造的","父母出资"),("负责旅费","100元")]:
            ask=Mock(return_value=json.dumps(dict(field="funding",value=value,quote=quote)))
            self.assertIsNone(propose(ApplicantProfile(),"爸妈负责旅费",ask))
        ask=Mock()
        self.assertIsNone(propose(ApplicantProfile(),"护照号12345678爸妈负责旅费",ask))
        ask.assert_not_called()

    def test_profile_gate(self):
        for verdict in ("applicable","unknown","not_applicable","timeout","wrong_id"):
            def ask(prompt,payload):
                data=json.loads(payload)
                if isinstance(data,list):
                    return json.dumps([dict(id="materials.0",claim="必须提交护照",source_id="W1",
                          verdict="supported",quote="请提交护照。",reason="模拟")])
                if "claim" in data:
                    if verdict=="timeout":
                        raise TimeoutError
                    return json.dumps(dict(id="x" if verdict=="wrong_id" else data["id"],claim=data["claim"],
                             applicability="applicable" if verdict=="wrong_id" else verdict))
                return json.dumps(dict(materials=[dict(name="必须提交护照",source_ids=["W1"])],
                                       procedures=[],unverified_items=[]))
            log=[]
            c=Consultation(build_agent(search=lambda *_:[],fetch=lambda *_:"请提交护照。",ask=ask,audit=log.append))
            answer=c.reply("荷兰旅游10天，中国普通护照，上海居住并递交，成年学生，父母出资，独自出行")
            self.assertEqual("必须提交护照" in answer,verdict=="applicable")
            self.assertEqual(log[0]["validation"]["internal"]["metrics"]["applicability_call_count"],1)