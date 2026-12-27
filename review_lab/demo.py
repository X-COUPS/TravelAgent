import argparse, json, os
from reviewer import run

# 全部为虚构数据。预期标签和解释只用于离线演示及人工对照。
CASES = [
 ('一寸照片','请提供近期照片。','insufficient_evidence','未说明尺寸'),
 ('一寸照片','请提供一寸照片。','supported','明确要求一寸'),
 ('一寸照片','仅接受二寸照片，不接受一寸照片。','contradicted','明确排除一寸'),
 ('必须提供六个月银行流水','仅接受三个月银行流水，不接受六个月流水。','contradicted','明确排除六个月'),
 ('必须使用 Visa Wizard','请提交有效护照。','insufficient_evidence','没有提及申请工具'),
]

def live_client():
    from dotenv import load_dotenv
    from langchain_openai import ChatOpenAI
    load_dotenv('.env')
    url = os.getenv('OPENAI_BASE_URL','').rstrip('/')
    if url not in ('https://api.deepseek.com','https://api.deepseek.com/v1'):
        raise SystemExit('仅支持项目已配置的 DeepSeek 官方 OPENAI_BASE_URL')
    client = ChatOpenAI(model=os.environ['TRAVEL_MODEL'],api_key=os.environ['OPENAI_API_KEY'],
        base_url=url,timeout=30,max_retries=0,use_responses_api=False,
        extra_body={'thinking':{'type':'disabled'}})
    return lambda system,data: client.invoke([('system',system),('human',data)]).content

def draft(claim, ref='W1'):
    return json.dumps(dict(materials=[dict(name=claim,source_ids=[ref])],
                           procedures=[],unverified_items=[]))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true')
    args = parser.parse_args()
    ask_live = live_client() if args.live else None
    print('虚构证据 |', '真实模型复核' if args.live else '离线回放人工标签，未调用模型')
    for claim, text, expected, why in CASES:
        def mock(system,data):
            return json.dumps(dict(verdict=expected,source_id='W1',quote=text,reason=why))
        decision, results = run(draft(claim),{'W1':text},ask_live or mock)
        print('\n草稿',claim,'| W1',text,'| 路由',decision['route'])
        print('复核输出', results, '\n人工预期',expected)
