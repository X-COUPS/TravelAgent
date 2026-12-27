import json, unittest, sys
from pathlib import Path
from travel_agent.validation.workflow import validate

def example():
    items=[('近期照片','W1'),('照片必须是一寸','W1'),('必须提交护照','W2'),('银行流水','W8')]
    return dict(draft=dict(materials=[dict(name=n,source_ids=[k]) for n,k in items],
                           procedures=[],unverified_items=[]),
                evidence={'W1':'请提供近期照片。','W2':'必须提交护照。'})

def mock(_,payload):
    out=[]
    for q in json.loads(payload):
        key,text=next(iter(q['evidence'].items()))
        verdict='insufficient_evidence' if q['id']=='materials.1' else 'supported'
        out.append(dict(id=q['id'],claim=q['claim'],source_id=key,quote=text,
                        verdict=verdict,reason='人工标签'))
    return json.dumps(out)

if __name__=='__main__':
    for name in ['travel_agent/validation/reviewer.py','tests/test_validation_reviewer.py']:
        if not Path(name).is_file():
            sys.exit('缺少逐条复核文件：'+name)
    suite=unittest.TestSuite()
    for path,pattern in [('tests','test_validation*.py'),('risk_lab','test_router.py')]:
        suite.addTests(unittest.TestLoader().discover(path,pattern))
    if not unittest.TextTestRunner().run(suite).wasSuccessful():
        sys.exit(1)
    r=validate(example(),mock,critical={'materials.0'})
    print('虚构证据，离线回放，API 调用 0 次')
    print(r['public'])
    Path('day3_workflow_demo.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
