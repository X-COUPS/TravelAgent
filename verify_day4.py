"""Offline only. Run from project root."""
import json,sys,unittest
from datetime import datetime, timezone
from pathlib import Path
from langchain_core.tools import tool
from langchain_core.messages import HumanMessage
from travel_agent.validated_graph import build_materials_graph
from travel_agent.visa_knowledge import retrieve_knowledge

def replay():
    saved=json.loads(Path('day3_france_probe_v2.json').read_text(encoding='utf-8-sig'))
    @tool
    def retrieve_visa_knowledge(topic:str)->dict:
        """回放法国签证历史资料，禁止联网。"""
        return retrieve_knowledge('材料',topic,'current',saved['profile'],runner=lambda *a:saved)
    def plan(question):
        return dict(name='retrieve_visa_knowledge',args=dict(topic='materials'),id='demo4')
    def draft(question,docs):
        return dict(materials=[dict(name='必须提交六个月银行流水',source_ids=['W1']),
            dict(name='身份证',source_ids=['W8'])],procedures=[],unverified_items=[])
    def reviewer(prompt,payload):
        item,=json.loads(payload)
        quote='bank statements from the last 3 months'
        if quote not in item['evidence']['W1']:
            raise ValueError('历史样本变动')
        return json.dumps([dict(id=item['id'],claim=item['claim'],source_id='W1',
            verdict='insufficient_evidence',quote=quote,reason='原文未支持六个月')])
    log=[]
    graph=build_materials_graph(plan,draft,reviewer,tool=retrieve_visa_knowledge,audit=log.append,
                                as_of=datetime(2026, 12, 20, tzinfo=timezone.utc))
    state=graph.invoke({'messages':[HumanMessage(content='在中国大陆申请法国旅游签要哪些材料？')]})
    answer=state['messages'][-1].content
    print('历史资料回放 | 模拟规划、草稿、复核 | API 0')
    print(answer)
    record=log[0]
    rows=record['internal']['batch']['rows']
    if rows['materials.0'].get('record',{}).get('verdict')!='insufficient_evidence' or rows['materials.1']['status']!='hold':
        raise RuntimeError('回放未命中预期，请检查历史样本版本')
    Path('day4_trace.json').write_text(json.dumps(dict(mode='offline_replay',**record),ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASS | day4_trace.json')
if __name__=='__main__':
    suite=unittest.defaultTestLoader.discover('tests',pattern='test_day4_graph.py')
    if not suite.countTestCases() or not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        sys.exit(1)
    replay()
