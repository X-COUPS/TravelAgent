import unittest
from unittest.mock import Mock
from langchain_core.messages import AIMessage
from travel_agent.schengen_agent import Consultation, build_agent

FULL = "中国大陆普通护照，在中国大陆居住并递交，成年在读研究生，父母出资，独自去荷兰旅游10天"


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.graph = Mock()
        self.graph.invoke.return_value={"messages":[AIMessage(content="模拟")] }
        self.chat = Consultation(self.graph)

    def test_followup(self):
        self.assertIn("多少天",self.chat.reply("荷兰旅游，银行流水"))
        self.assertNotIn("多少天",self.chat.reply("10天，中国普通护照，上海居住并递交"))
        self.assertIn("独自",self.chat.reply("22岁研究生，父母出资"))
        self.graph.invoke.assert_not_called()
        self.assertIn("模拟",self.chat.reply("是"))
        query=self.graph.invoke.call_args.args[0]["messages"][0].content
        self.assertIn("银行流水",query)
        self.assertIn("在读学生",query)

    def test_change(self):
        self.assertIn("模拟", self.chat.reply(FULL))
        self.assertNotIn("父母",self.chat.reply("改为自费，和朋友同行"))
        self.assertFalse(self.chat.profile.alone)
        self.assertIn("多少天",self.chat.reply("改去挪威"))
        self.assertEqual(self.graph.invoke.call_count,2)

    def test_isolation(self):
        self.chat.reply(FULL+"，号码123456789")
        self.assertNotIn("123456789", str(self.graph.invoke.call_args))
        self.assertNotIn("荷兰",Consultation(self.graph).reply("/profile"))
        self.chat.reply("/reset")
        self.assertIsNone(self.chat.profile.destination)

    def test_limits(self):
        for text in ("香港递交","100天","改成商务签","改去法国和挪威","改去英国"):
            with self.subTest(text=text):
                self.chat.reply("/reset")
                self.chat.reply(FULL+"，"+text)
        self.graph.invoke.assert_not_called()

    def test_negative_correction(self):
        self.chat.reply(FULL)
        self.assertIn("费用由",self.chat.reply("不是父母出资"))
        self.assertIn("模拟",self.chat.reply("本人"))
        self.assertIn("没有识别",self.chat.reply("谢谢"))
        self.assertEqual(self.graph.invoke.call_count,2)

    def test_real_tool(self):
        search=Mock(return_value=[])
        session=Consultation(build_agent(search=search))
        session.reply("荷兰旅游")
        search.assert_not_called()
        self.assertIn("中国旅游申请清单",session.reply(FULL))
        self.assertEqual(search.call_count,1)