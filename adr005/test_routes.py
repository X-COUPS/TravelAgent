import unittest
from .run import *
from .worker import nearest
class Tests(unittest.TestCase):
    def test_metrics(self):
        self.assertEqual(stats(rows(TEST),[True]*24)['extra'],12)
    def test_nearest(self):
        self.assertEqual(nearest([0,1],[[1,0],[0,1]]),(1,1))
    def test_split(self):
        a,b=rows(DEV),rows(TEST)
        self.assertFalse({x['claim'] for x in a}&{x['claim'] for x in b})
    def test_threshold(self):
        dev=[dict(keyword=False,score=.9,error=True),dict(keyword=False,score=.8,error=False)]
        self.assertEqual(calibrate(dev),.9)
    def test_vector_flow(self):
        from unittest.mock import patch
        def fake(items):
            for x in items:
                if not x['keyword']: x.update(score=.85,nearest='模拟')
            return {}
        with patch('adr005.run.vectorize',fake),patch.object(Path,'write_text') as save,patch('builtins.print'),patch.object(sys,'argv',['run']):
            main()
            self.assertEqual(len(json.loads(save.call_args.args[0])['metrics']),5)
