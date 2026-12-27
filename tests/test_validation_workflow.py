import unittest
from unittest.mock import Mock
from verify_workflow import example,mock,validate
from travel_agent.validation.repair import repair
from travel_agent.validation.schemas import ValidationInput

class WorkflowTests(unittest.TestCase):
    def test_partial(self):
        r=validate(example(),mock,critical={'materials.0'})
        self.assertEqual(len(r['internal']['result']['kept']),2)
        self.assertIn('近期照片',r['public'])
        for bad in ('一寸','银行流水','人工标签'):
            self.assertNotIn(bad,r['public'])
    def test_unreviewed(self):
        self.assertNotIn('近期照片',validate(example(),mock)['public'])
    def test_bad(self):
        ask=Mock()
        self.assertIsNone(validate({},ask)['internal'])
        ask.assert_not_called()
    def test_missing(self):
        self.assertFalse(repair(ValidationInput(**example()),{})['kept'])
    def test_timeout(self):
        ask=Mock(side_effect=TimeoutError)
        r=validate(example(),ask,critical={'materials.2'})
        self.assertEqual(ask.call_count,2)
        self.assertFalse(r['internal']['result']['kept'])
    def test_recheck(self):
        data=example()
        rows=validate(data,mock)['internal']['batch']['rows']
        rows['materials.2']['record']['source_id']='W1'
        self.assertFalse(repair(ValidationInput(**data),rows)['kept'])
    def test_conflict(self):
        data=example()
        rows=validate(data,mock)['internal']['batch']['rows']
        rows['materials.2']['record']['verdict']='contradicted'
        self.assertFalse(repair(ValidationInput(**data),rows)['kept'])
    def test_context(self):
        data=example()
        rows=validate(data,mock)['internal']['batch']['rows']
        data['evidence']['W2']='仅特殊情况：必须提交护照。'
        self.assertFalse(repair(ValidationInput(**data),rows)['kept'])
