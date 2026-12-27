import unittest
from quality_lab import assess

class QualityLabTests(unittest.TestCase):
    def test_transit_example_has_insufficient_signals(self):
        # 人工改写的机场过境示例，不冒充真实 Fetch 原文。
        text = 'Some travelers may need an airport transit visa during a connection.'
        result = assess(text)
        self.assertEqual(result['signal'], 'insufficient_signals')
        self.assertFalse(result['policy_verified'])

    def test_materials_example_has_signals(self):
        text = 'Applicants may need a passport, application form and medical insurance.'
        result = assess(text)
        self.assertEqual(result['signal'], 'some_signals')
        self.assertIn('passport', result['matched_groups'])
        self.assertFalse(result['scope_verified'])

    def test_chinese_materials(self):
        self.assertEqual(assess('准备护照与签证申请表。')['signal'], 'some_signals')

    def test_word_boundaries(self):
        self.assertNotIn('photo', assess('photocopy of a document')['matched_groups'])

    def test_keyword_false_positive_is_visible(self):
        # 仅测试已知局限：这些词出现，但句子明确表示不能提供清单。
        result = assess('No passport or insurance requirements are available here.')
        self.assertEqual(result['signal'], 'some_signals')
        self.assertFalse(result['semantic_sufficiency_checked'])

    def test_paraphrase_false_negative_is_visible(self):
        # 未覆盖的近义表达仍然可能被漏掉。
        result = assess('Bring your travel document and the completed official paperwork.')
        self.assertEqual(result['signal'], 'insufficient_signals')

    def test_empty_input(self):
        self.assertEqual(assess('')['signal'], 'insufficient_signals')

if __name__ == '__main__':
    unittest.main()
