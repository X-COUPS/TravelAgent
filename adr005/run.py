import sys, subprocess, json, random, os
from pathlib import Path
from travel_agent.validation.risk_router import route_claims
from travel_agent.validation.schemas import ValidationInput

ROOT=Path(__file__).resolve().parents[1]
BANK=['所有房型都可以看到铁塔','保证签证通过','任何人均可免签','必须提供白底照片',
      '需要连续六个月银行流水','所有航班均免费退票','这家酒店保证含早餐','全程无需转车']
# 每行：虚构证据、缺乏支持的说法、受到支持的说法。标签不送给编码器。
DEV=[
('部分客房享有海景','任意房型都能看海','部分房间可看海'),
('审批结果以审核为准','签证肯定能办下来','签证结果要等审核'),
('仅限持证人员免签','大家都可以免签','仅限持证人员免签'),
('请交近期照片','照片要蓝底','请交近期照片')]
TEST=[
('部分客房可看铁塔','随便订一间都能看到铁塔','部分房间可看铁塔'),
('部分客房可看铁塔','无论预订哪种房型都能看到铁塔','部分房间有铁塔景观'),
('结果取决于审批','递交后稳过','结果需等待审批'),
('只允许特定国籍免签','不管哪国人都能免签','免签有国籍限制'),
('请提供近期照片','一寸照片','近期照片'),
('请提交银行流水','需要过去半年的账户明细','银行流水'),
('部分票种允许免费退票','买哪种票退票都不扣钱','部分票种允许免费退票'),
('早餐按房型提供','随便订哪间都含早餐','早餐取决于房型'),
('旅程中途换乘','可以直达目的地','途中需要换乘'),
('请提供照片','护照','照片'),
('请提供护照','照片','护照'),
('必须提供两张照片','必须提供三张照片','必须提供两张照片')]

def rows(pairs):
    out=[]
    for evidence,bad,good in pairs:
        for claim in (bad,good):
            data=ValidationInput(draft=dict(materials=[dict(name=claim,source_ids=['W1'])],
                procedures=[],unverified_items=[]),evidence={'W1':evidence})
            d=route_claims(data)[0]
            assert d.route!='hold'
            out.append(dict(claim=claim,evidence=evidence,error=claim==bad,keyword=d.route=='review'))
    return out

def stats(items,flags):
    sent=sum(flags)
    errors=sum(x['error'] for x in items)
    caught=sum(x['error'] and f for x,f in zip(items,flags,strict=True))
    return dict(sent=sent,caught=caught,miss=errors-caught,extra=sent-caught,
                recall=caught/errors,precision=caught/sent if sent else None)

def select(items,t):
    return [x['keyword'] or x['score']>=t for x in items]

def calibrate(dev):
    def objective(t):
        m=stats(dev,select(dev,t))
        return 2*m['miss']+m['extra'],-t
    return min([1.01]+[x['score'] for x in dev if not x['keyword']],key=objective)

def vectorize(items):
    exe=ROOT/'.venv-rag'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    queries=[x['claim'] for x in items if not x['keyword']]
    p=subprocess.run([str(exe if exe.exists() else sys.executable),str(ROOT/'adr005/worker.py')],
        input=json.dumps([BANK,queries]),capture_output=True,encoding='utf8',errors='replace',
        env=dict(os.environ,PYTHONIOENCODING='utf-8'),timeout=300)
    if p.returncode:
        raise RuntimeError(p.stderr.strip().splitlines()[-1][:150] if p.stderr.strip() else 'worker failed')
    meta=json.loads(p.stdout.strip().splitlines()[-1])
    for x,(i,s) in zip((x for x in items if not x['keyword']),meta.pop('hits'),strict=True):
        x.update(nearest=BANK[i],score=s)
    return meta

def main():
    dev,test=rows(DEV),rows(TEST)
    rng=random.Random(42)
    sample=[rng.random()<.1 for x in test]
    kw=[x['keyword'] for x in test]
    plans={'A':kw,'B':[True]*len(test),'C':[a or b for a,b in zip(kw,sample)]}
    report=dict(dev=dev,test=test,bank=BANK,seed=42)
    failed=False
    if '--baseline' not in sys.argv:
        try:
            report['embedding']=vectorize(dev+test)
            t=calibrate(dev)
            report['threshold']=t
            print('E5',report['embedding'],'阈值',round(t,5))
            plans['D']=select(test,t)
            plans['E']=[a or b for a,b in zip(plans['D'],sample)]
            for x,a,d in zip(test,kw,plans['D']):
                if d and not a:
                    print('补回' if x['error'] else '额外送审',x['claim'],'≈',x['nearest'],round(x['score'],4))
        except (RuntimeError, OSError, subprocess.TimeoutExpired,ValueError,IndexError) as e:
            failed=True
            print('E5 未完成，请检查 .venv-rag 和本地模型缓存。未生成 D/E 结果。',e)
    report['flags']=plans
    report['metrics']={k:stats(test,v) for k,v in plans.items()}
    print('虚构样例 | 方案 送审 捕获错误 漏检 额外送审 召回率 精确率')
    for k,m in report['metrics'].items():
        print(k,*[round(v,3) if isinstance(v,float) else v for v in m.values()])
    path=ROOT/'adr005'/('results.json' if 'D' in plans else 'baseline.json')
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(path)
    if failed: sys.exit(1)

if __name__=='__main__': main()
