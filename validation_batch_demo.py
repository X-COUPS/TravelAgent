import json
from travel_agent.validation.batch_review import batch_review
from travel_agent.validation.schemas import ValidationInput

def sample():
    names=['必须提交护照','必须提交照片','必须提交申请表','必须提交住宿证明',
           '必须提交保险证明','必须提交行程单','必须提交景观证明','必须提交资金证明']
    return ValidationInput(draft=dict(materials=[dict(name=n,source_ids=[f'W{i}'])
        for i,n in enumerate(names,1)],procedures=[],unverified_items=[]),
        evidence={f'W{i}':n+'。' for i,n in enumerate(names,1)})

def reply(item):
    ref,text=next(iter(item['evidence'].items()))
    return dict(id=item['id'],claim=item['claim'],source_id=ref,quote=text,
                reason='模拟回放',verdict='supported')

def simulate(mode='recover',budget=2):
    def ask(prompt,payload):
        items=json.loads(payload)
        if len(items)==1 and mode=='fail':
            raise TimeoutError
        return json.dumps([reply(i) for i in reversed(items)
                           if len(items)==1 or i['id'] not in ('materials.4','materials.6')])
    return batch_review(sample(),ask,critical={'materials.4'},size=8,budget=budget)

if __name__=='__main__':
    print('虚构测试数据，非签证要求。仅模拟复核，实际 API 调用 0。')
    for title,r in [('重试成功',simulate()),('重试超时',simulate('fail')),('预算仅一次',simulate(budget=1))]:
        print('\n'+title)
        for c in r['calls']:
            print(c['phase'],[int(k.split('.')[1])+1 for k in c['ids']])
        for i in (5,7):
            print('第',i,'条',r['rows'][f'materials.{i-1}']['history'])
        n=sum(x['status']=='received' for x in r['rows'].values())
        print('收到合规复核记录',n,'待核实',8-n)
