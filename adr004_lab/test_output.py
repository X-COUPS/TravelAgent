import json
import unittest
from visa_output import check

# 模拟片段只用于测试，不能作为真实政策依据。
evidence = {'W1': '申请材料包括照片。', 'L1': '递交流程中涉及指纹采集。'}
def sample(name='照片', refs=('W1',), section='materials'):
    obj = dict(materials=[], procedures=[], unverified_items=[])
    item = dict(name=name)
    if refs is not None:
        item['source_ids'] = list(refs)
    obj[section].append(item)
    return json.dumps(obj, ensure_ascii=False)

cases = [
    ('格式和编号正确', sample(), None),
    ('缺少来源字段', sample(refs=None), '结构错误'),
    ('空来源列表', sample(refs=[]), '结构错误'),
    ('来源编号不存在', sample(refs=['W8']), '引用不存在'),
    ('指纹误列为材料', sample('指纹采集',['L1']), '应归入'),
    ('指纹归入流程', sample('指纹采集',['L1'],'procedures'), None),
    ('已知漏检：W1 没写一寸', sample('一寸照片'), None),
    ('已知漏检：W1 没提 Visa Wizard', sample('请使用 Visa Wizard',['W1'],'procedures'), None),
]
class Tests(unittest.TestCase):
    def test_examples(self):
        for label, raw, expected in cases:
            with self.subTest(label=label):
                issues = check(raw, evidence)
                print(label, '→', '，'.join(issues) or '规则未发现问题（语义未核实）')
                if expected:
                    self.assertIn(expected, str(issues))
                else:
                    self.assertEqual(issues, [])
    def test_malformed_json(self):
        self.assertTrue(check('{', evidence))
    def test_no_evidence(self):
        self.assertTrue(check(sample(), {}))
    def test_explicit_uncertainty(self):
        self.assertFalse(check('{"materials":[],"procedures":[],"unverified_items":["未取得适用资料"]}', {}))

if __name__ == '__main__':
    unittest.main(verbosity=2)
