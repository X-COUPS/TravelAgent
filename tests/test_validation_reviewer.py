import json, unittest
from unittest.mock import Mock
from travel_agent.validation.reviewer import review_claims
from travel_agent.validation.schemas import ValidationInput

def fixture(**changes):
    args=dict(verdict='insufficient_evidence',source_id='W1',quote='近期照片',reason='未写规格')
    args.update(changes)
    return json.dumps(args)

def sample():
    return ValidationInput(draft=dict(materials=[dict(name=n,source_ids=[s]) for n,s in
        [('护照','W2'),('一寸照片','W1'),('必须提供','W8')]],procedures=[],unverified_items=[]),
        evidence={'W1':'请提供近期照片。','W2':'请提供护照。'})

class ReviewerTests(unittest.TestCase):
    def test_scope(self):
        ask=Mock(return_value=fixture())
        a,b,c=review_claims(sample(),ask,limit=3)
        self.assertEqual(ask.call_count,1)
        self.assertEqual(json.loads(ask.call_args.args[1])['evidence'],{'W1':'请提供近期照片。'})
        self.assertIsNone(a.record)
        self.assertIsNone(c.record)
        self.assertIsNone(b.record.supported_text)

    def test_priority(self):
        a,b,c=review_claims(sample(),Mock(return_value=fixture()),limit=1,audit_untriggered=True)
        self.assertEqual(a.record.error,'budget_exhausted')
        self.assertTrue(b.attempted)
        self.assertFalse(c.attempted)

    def test_zero(self):
        ask=Mock()
        review_claims(sample(),ask,limit=0)
        ask.assert_not_called()

    def test_failures(self):
        for raw,code in [('bad','invalid_response'),(fixture(source_id='W2'),'source_not_cited'),
                         (fixture(quote='护照'),'quote_not_found'),
                         (fixture(supported_text='白底照片'),'invalid_suggestion')]:
            with self.subTest(code=code):
                row=review_claims(sample(),Mock(return_value=raw),limit=1)[1]
                self.assertEqual(row.record.error,code)

    def test_timeout(self):
        row=review_claims(sample(),Mock(side_effect=TimeoutError),limit=1)[1]
        self.assertEqual(row.record.error,'timeout')

    def test_suggestion(self):
        row=review_claims(sample(),Mock(return_value=fixture(supported_text='近期照片')),limit=1)[1]
        self.assertEqual(row.record.supported_text,'近期照片')
