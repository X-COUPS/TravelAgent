"""离线材料主题信号演示：不会验证签证政策，也不接入 Agent。"""
import json
import re
import sys
from pathlib import Path

GROUPS = {
    'passport': ('passport', '护照'),
    'application_form': ('application form', '签证申请表', '申请表'),
    'photo': ('photo', 'photograph', '照片'),
    'insurance': ('insurance', '保险'),
    'financial': ('financial means', 'proof of funds', '财力证明', '资金证明'),
    'accommodation': ('accommodation', '住宿证明', '住宿预订'),
}


def assess(text):
    """返回词面信号；阈值仅供演示，不判定准确性、适用性或完整性。"""
    normalized = ' '.join((text or '').casefold().split())
    hits = []
    for group, terms in GROUPS.items():
        if any(re.search(r'(?<![a-z])' + re.escape(term) + r'(?![a-z])', normalized) if term.isascii() else term in normalized for term in terms):
            hits.append(group)
    return {'topic': 'materials', 'matched_groups': hits,
            'signal': 'some_signals' if len(hits) >= 2 else 'insufficient_signals',
            'threshold': 2, 'policy_verified': False, 'scope_verified': False,
            'semantic_sufficiency_checked': False}


def main():
    if len(sys.argv) != 2:
        print('用法：python quality_lab.py day3_france_probe.json')
        return 2
    data = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    documents = ((data.get('live') or {}).get('data') or {}).get('documents', [])
    if not documents:
        print('没有找到联网正文；未评估。')
        return 1
    for doc in documents:
        print(json.dumps({'url': doc.get('url'), 'method': doc.get('method'),
                          'characters': len(doc.get('text') or ''),
                          'analysis': assess(doc.get('text'))}, ensure_ascii=False, indent=2))
    print('注意：命中只表示出现词语，不能证明这些是现行、适用或完整的要求。')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
