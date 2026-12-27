import unittest
from demo import sample, route

class RouterTests(unittest.TestCase):
    def test_same_claim_distinct_evidence(self):
        for text in ['请提供近期照片','请提供一寸照片']:
            r=route(sample('一寸照片'),{'W1':text,'W2':'无关文字'})
            self.assertEqual(r['route'],'review')
            self.assertEqual(r['review'][0]['evidence'],{'W1':text})
    def test_missing_reference_first(self):
        self.assertEqual(route(sample('一寸照片','W8'),{'W1':'照片'})['route'],'repair')
    def test_bad_json(self):
        self.assertEqual(route('{',{})['route'],'repair')
    def test_blank_source(self):
        self.assertEqual(route(sample('照片'),{'W1':' '})['route'],'repair')
    def test_basic_claim(self):
        self.assertEqual(route(sample('护照'),{'W1':'护照'})['route'],'no_trigger')
    def test_flag(self):
        for claim in ['35×45 mm','近六个月','学生免交','必须提交','Visa Wizard']:
            with self.subTest(claim=claim):
                self.assertEqual(route(sample(claim),{'W1':'示例'})['route'],'review')
    def test_uncertain_only(self):
        raw='{"materials":[],"procedures":[],"unverified_items":["未知"]}'
        self.assertEqual(route(raw,{})['route'],'insufficient_evidence')
    def test_documented_miss(self):
        self.assertEqual(route(sample('红底照片'),{'W1':'照片'})['route'],'no_trigger')

if __name__ == '__main__':
    unittest.main(verbosity=2)
