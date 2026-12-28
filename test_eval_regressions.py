import json
import unittest
from types import SimpleNamespace

from agent_bench.dialogue import session
from travel_agent.validation.repair import check_context, context_span


class RejectedTripTests(unittest.TestCase):
    def test_rejection(self):
        for text in ("先别改去德国玩15天", "不改成西班牙了", "别改成荷兰"):
            with self.subTest(text=text):
                agent=session(None)
                before=agent.trip.model_dump()
                agent.reply(text)
                self.assertEqual(before,agent.trip.model_dump())
                self.assertEqual(agent.intake.profile.destination,"FR")

    def test_stale_confirmation(self):
        agent=session(None)
        agent.reply("我可能改去荷兰")
        self.assertTrue(agent.pending_update or agent.intake.pending)
        agent.reply("别改成荷兰，确认")
        agent.reply("确认")
        self.assertEqual(agent.trip.destinations,("FR",))

    def test_independent_edit(self):
        agent=session(None)
        agent.reply("不要换去德国，预算改为18000元")
        self.assertEqual(agent.trip.budget_cny,18000)
        self.assertEqual(agent.trip.destinations,("FR",))
        agent.reply("别改成荷兰，改去意大利")
        self.assertEqual(agent.trip.destinations,("IT",))


class EvidenceTests(unittest.TestCase):
    prefix="Other facts. "*26
    fragment="provide bank statements from the last three months"
    sentence="Employees must "+fragment+" unless exempt."

    def test_literals(self):
        for fragment in (self.fragment,"照片尺寸为3.5厘米乘4.5厘米且须在最近六个月内拍摄并符合全部要求"):
            sentence="Condition: "+fragment+"。"
            text=self.prefix+sentence
            span=context_span(text,fragment.replace(" ","  "))
            self.assertIsNotNone(span)
            self.assertEqual(text[slice(*span)],sentence)
            self.assertIsNone(context_span(text+sentence,fragment))
            self.assertIsNone(context_span(text,fragment+"x"))
            self.assertIsNone(context_span(text[:-1],fragment))
            self.assertIsNone(context_span(text,fragment[:8]))

    def test_exception_requires_review(self):
        record=SimpleNamespace(quote=self.fragment,claim="一律提供三个月银行流水",source_id="D1")
        def review(prompt,payload):
            row=json.loads(payload)
            row.pop("evidence")
            return json.dumps(dict(row,verdict="contradicted",full_context_supports="no",reason="例外"))
        def timeout(*args):
            raise TimeoutError
        for ask,expected in [(review,"contradicted"),(timeout,"timeout"),(None,"context_required")]:
            calls=[]
            outcome=check_context("materials.0",record,self.prefix+self.sentence,ask,calls,1)
            self.assertEqual(outcome,expected)
            if ask:
                self.assertEqual((self.prefix+self.sentence)[slice(*calls[0]["span"])],self.sentence)


class PassageWindowTests(unittest.TestCase):
    def window(self,body,part):
        from travel_agent.schengen_rag import passage_window
        start=body.index(part)
        row=dict(start=start,end=start+len(part),text=part)
        result=passage_window(row,body)
        self.assertEqual(body[result["start"]:result["end"]],result["text"])
        self.assertEqual(row["text"],part)
        return result["text"]

    def test_exception(self):
        body="Other. Bring a photo 3.5 cm wide unless exempt. Next."
        self.assertEqual(self.window(body,"photo 3."),"Bring a photo 3.5 cm wide unless exempt.")
        self.assertEqual(self.window("前言。需提供证明，学生除外。备注。","提供证明，学"),"需提供证明，学生除外。")

    def test_bound(self):
        self.assertEqual(self.window("x"*300+"match"+"y"*600+".","match"),"match")

    def test_provenance(self):
        from travel_agent.schengen_rag import passage_window,evidence_window
        row=dict(doc_id="D",country="FR",start=0,end=3,text="abc")
        with self.assertRaises(ValueError):
            passage_window(row,"xyz")
        with self.assertRaises(ValueError):
            evidence_window(row,{"D":dict(country="NL",sha256="0"*64)})
