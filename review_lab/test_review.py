import unittest,json
from demo import CASES,draft
from reviewer import run
from unittest.mock import Mock

class Tests(unittest.TestCase):
    def test_replay(self):
        for claim,text,label,why in CASES:
            ask=Mock(return_value=json.dumps(dict(verdict=label,quote=text,source_id='W1',reason=why)))
            d,r=run(draft(claim),{'W1':text,'W2':'无关'},ask)
            self.assertEqual(r[0]['verdict'],label)
            self.assertEqual(json.loads(ask.call_args.args[1]),dict(claim=claim,evidence={'W1':text}))
    def test_skip(self):
        for ref,expected in [('W8','repair'),('W1','no_trigger')]:
            ask=Mock()
            d,r=run(draft('护照',ref),{'W1':'护照'},ask)
            self.assertEqual(d['route'],expected)
            ask.assert_not_called()
    def test_invalid(self):
        for change in [dict(source_id='W8'),dict(quote='虚构'),dict(verdict='yes'),dict(extra=True)]:
            data=dict(verdict='supported',quote='近期照片',source_id='W1',reason='示例')
            data.update(change)
            self.check_failure(Mock(return_value=json.dumps(data)))
    def check_failure(self,ask):
        self.assertEqual(run(draft('一寸照片'),{'W1':'近期照片'},ask)[1][0]['verdict'],'review_failed')
    def test_timeout(self):
        self.check_failure(Mock(side_effect=TimeoutError))
    def test_bad_json(self):
        self.check_failure(Mock(return_value='oops'))

if __name__=='__main__':
    unittest.main(verbosity=2)
