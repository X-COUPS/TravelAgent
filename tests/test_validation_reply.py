import unittest
from unittest.mock import Mock
from travel_agent.validation.workflow import validate


class ReplyTests(unittest.TestCase):
    def answer(self, question):
        claim = dict(name="护照", source_ids=["W1"])
        draft = dict(materials=[claim, claim], procedures=[],
                     unverified_items=["父母出资999元", "在读研究生", "酒店住宿"])
        ask = Mock()
        answer = validate(dict(draft=draft, evidence={"W1": "Passport."}),
                          ask, question=question)["public"]
        ask.assert_not_called()
        return answer

    def test_priorities(self):
        answer = self.answer("在读学生，父母出资")
        self.assertLess(answer.index("学生身份证明"), answer.index("住宿及行程证明"))
        self.assertIn("由谁提供财力证明", answer)
        self.assertEqual(answer.count("护照 [W1]"), 1)
        self.assertNotIn("999", answer)

    def test_no_assumed_profile(self):
        answer = self.answer("旅游材料")
        self.assertNotIn("你提到的个人情况", answer)
        self.assertNotIn("学校开具", answer)