import unittest
from types import SimpleNamespace
from travel_agent.visa_composer import approved, next_step
from travel_agent.visa_eval import invoke
from travel_agent.validation.renderer import render


class ComposerTests(unittest.TestCase):
    def offline(self, question):
        return invoke(question,search=lambda *_:[])

    def test_topic(self):
        answer=self.offline("挪威旅游保险")
        self.assertIn("医疗保险 [L1]",answer)
        self.assertIn("2024-03-22",answer)
        self.assertNotIn("交通预订",answer)
        self.assertNotIn("必交材料",answer)

    def test_grouped_lookup(self):
        answer=self.offline("挪威旅游签证材料")
        self.assertIn("基础材料",answer)
        self.assertIn("行程与保障",answer)
        self.assertIn("搜索“Flight reservation”",answer)
        self.assertIn("不代表必交",answer)

    def test_dynamic(self):
        answer=self.offline("荷兰签证多少钱")
        self.assertIn("未核实最新费用",answer)
        self.assertNotIn("原文片段",answer)
        self.assertNotIn("检索线索",answer)

    def test_missing(self):
        answer=self.offline("意大利旅游签证材料")
        self.assertIn("没有找到可用资料",answer)
        self.assertNotIn("以下仅为来源导航",answer)

    def test_multi(self):
        items=[dict(id="materials.0",name="护照",source_id="W1",source_ids=["W1","W2"]),
               dict(id="procedures.0",name="预约",source_id="W3")]
        text="\n".join(approved(items))
        self.assertIn("护照 [W1] [W2]",text)
        self.assertIn("办理流程\n- 预约 [W3]",text)

    def test_private_pending(self):
        data=SimpleNamespace(draft=SimpleNamespace(unverified_items=["签证费用999元"]))
        result=dict(kept=[],reference=[],pending=[("unverified_items.0","未核实")],
                    blocked=[("materials.0","内部拒绝原因")])
        text=render(data,result,format_kept=approved)
        self.assertIn("签证费用",text)
        self.assertNotIn("999",text)
        self.assertNotIn("内部拒绝原因",text)

    def test_profile(self):
        text=next_step(dict(occupation="在读学生",funding="父母出资"))
        self.assertIn("在读学生",text)
        self.assertIn("由谁提供资金证明",text)
        self.assertNotIn("必须",text)
