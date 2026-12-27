import unittest
from travel_agent.validation.schemas import ValidationInput
from travel_agent.validation.risk_router import route_claims


def data(*names, refs=("W1",), section="materials"):
    draft = dict(materials=[], procedures=[], unverified_items=["待查"])
    draft[section] = [dict(name=n, source_ids=list(refs)) for n in names]
    return ValidationInput(draft=draft, evidence={"W1":"请提供近期照片。"})


class RiskTests(unittest.TestCase):
    def test_signals(self):
        for n in ("一寸照片","红底照片","至少三个月","90欧元","学生","Visa Wizard","服务费","免交材料"):
            with self.subTest(name=n):
                self.assertEqual(route_claims(data(n))[0].route,"review")

    def test_priority(self):
        d=route_claims(data("必须提交",refs=("W1","W8")))[0]
        self.assertEqual((d.route,d.reasons),("hold",("unknown_source",)))

    def test_category(self):
        self.assertEqual(route_claims(data("指纹采集"))[0].route,"hold")
        self.assertEqual(route_claims(data("指纹采集",section="procedures"))[0].route,"review")

    def test_position(self):
        v=data("照片","照片")
        v.draft.materials[1].source_ids=["W8"]
        self.assertEqual([(d.index,d.route) for d in route_claims(v)],[(0,"no_trigger"),(1,"hold")])

    def test_no_mutation(self):
        v=data("一寸照片")
        before=v.model_dump()
        self.assertEqual(len(route_claims(v)[0].reasons),2)
        self.assertEqual(v.model_dump(),before)

    def test_known_miss(self):
        self.assertEqual(route_claims(data("护照"))[0].route,"no_trigger")

    def test_uncertain_only(self):
        self.assertEqual(route_claims(data()),[])
