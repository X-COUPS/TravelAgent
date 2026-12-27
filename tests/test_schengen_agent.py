import json
import unittest
from unittest.mock import Mock
from langchain_core.messages import HumanMessage
from travel_agent.schengen_agent import build_agent,route


class AgentTests(unittest.TestCase):
    def run_graph(self,question,**kwargs):
        g=build_agent(**kwargs)
        return g.invoke({"messages":[HumanMessage(content=question)]})["messages"][-1].content

    def test_route(self):
        self.assertEqual(route("荷兰旅游"),"NL")
        self.assertIsNone(route("法国和挪威"))
        self.assertIsNone(route("荷兰学生签证"))
        search=Mock()
        self.assertIn("尚未收录",self.run_graph("德国旅游",search=search))
        search.assert_not_called()

    def test_failed_live(self):
        ask=Mock()
        reply=self.run_graph("挪威旅游",search=lambda *_:[],fetch=Mock(side_effect=TimeoutError),ask=ask)
        ask.assert_not_called()
        self.assertIn("历史快照",reply)
        self.assertNotIn("[W",reply)

    def test_validate(self):
        for quote in ("请提交护照。","不存在的原文"):
            def ask(prompt,payload):
                if payload.startswith("["):
                    return json.dumps([dict(id="materials.0",claim="必须提交护照",source_id="W1",
                          verdict="supported",quote=quote,reason="测试")])
                return json.dumps(dict(materials=[dict(name="必须提交护照",source_ids=["W1"])],
                                       procedures=[],unverified_items=[]))
            log=[]
            reply=self.run_graph("荷兰旅游",search=lambda *_:[],fetch=lambda *_:"请提交护照。",
                                 ask=ask,audit=log.append)
            self.assertEqual("必须提交护照" in reply,quote=="请提交护照。")
            self.assertIsNotNone(log[0]["validation"]["internal"])
            self.assertNotIn("norway.no",reply)

    def test_general_only(self):
        def fetch(key,doc):
            return "申根签证" if key=="EU" else None
        ask=Mock()
        self.run_graph("法国旅游",search=lambda *_:[],fetch=fetch,ask=ask)
        ask.assert_not_called()
