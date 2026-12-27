import unittest
from pipeline_demo import example,cases
class Tests(unittest.TestCase):
    def test_partial(self):
        r=example()
        self.assertEqual(r['materials'][0]['name'],'近期照片')
        self.assertIn('照片规格待核实',r['unverified_items'])
    def test_keep(self):
        self.assertEqual(example(**cases['supported'])['materials'][0]['name'],'一寸照片')
    def test_wrong_quote(self):
        self.assertEqual(example(quote='请提供白底照片。')['trace'][0]['action'],'hold')
    def test_condition(self):
        self.assertEqual(example(text='仅学生请提供近期照片。')['trace'][0]['action'],'hold')
def make_test(key):
    def check(self):
        r=example(**cases[key])
        self.assertEqual([x['name'] for x in r['materials']],['护照'])
        self.assertEqual(r['materials'][0]['status'],'未复核')
        self.assertEqual(r['trace'][0]['action'],'hold')
        self.assertTrue(r['unverified_items'])
        self.assertEqual(r['calls'],int(key!='missing'))
    return check
for key in ('white','negative','missing','timeout','invalid','conflict'):
    setattr(Tests,'test_'+key,make_test(key))
if __name__=='__main__': unittest.main(verbosity=2)
