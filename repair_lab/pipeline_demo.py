from repair import pipeline
import json
from pathlib import Path

def example(name='一寸照片',text='请提供近期照片。',suggestion='近期照片',
            verdict='insufficient_evidence',ref='W1',fault='',quote=None):
    raw=json.dumps(dict(materials=[dict(name=name,source_ids=[ref]),dict(name='护照',source_ids=['W2'])],
                        procedures=[],unverified_items=[]))
    def mock(prompt,data):
        if fault=='timeout': raise TimeoutError
        if fault=='json': return 'bad'
        return json.dumps(dict(verdict=verdict,source_id='W1',quote=quote or text,
                               supported_text=suggestion,reason='人工模拟'))
    return pipeline(raw,{'W1':text,'W2':'请提供护照。'},mock)

cases={'partial':{},'white':dict(suggestion='白底近期照片'),
       'negative':dict(text='不接受一寸照片。',verdict='supported',suggestion=None),
       'supported':dict(text='请提供一寸照片。',verdict='supported',suggestion=None),
       'conflict':dict(text='只接受二寸照片。',verdict='contradicted',suggestion=None),
       'missing':dict(ref='W8'),'timeout':dict(fault='timeout'),'invalid':dict(fault='json')}
if __name__=='__main__':
    reports={k:example(**v) for k,v in cases.items()}
    for k,r in reports.items():
        print(k,r['trace'][0]['action'],[x['name'] for x in r['materials']],r['unverified_items'])
    # A 对照只针对第一个案例，删除整条证据不足的照片要求。
    baseline=[x for x in reports['partial']['materials'] if x['source_ids']!=['W1']]
    print('A 删除整条',baseline,'D 局部保留',reports['partial']['materials'])
    path=Path(__file__).with_name('day3_validation_result.json')
    path.write_text(json.dumps(dict(mode='offline_mock',A_partial=baseline,D=reports),ensure_ascii=False,indent=2),encoding='utf8')
    print(path)
