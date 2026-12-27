import json
from router import route

def sample(name, ref='W1'):
    return json.dumps(dict(materials=[dict(name=name,source_ids=[ref])],
                           procedures=[], unverified_items=[]))

if __name__ == '__main__':
    print('以下均为虚构示例。人工答案供比较，程序只决定是否送审。')
    for name, text, ref, label in [
        ('一寸照片','请提供近期照片。','W1','未说明尺寸'),
        ('一寸照片','请提供一寸照片。','W1','原文支持'),
        ('护照','请提供护照。','W8','引用不存在'),
        ('护照','请提供护照。','W1','原文支持'),
        ('红底照片','请提供近期照片。','W1','未说明底色，本例漏检')]:
        result = route(sample(name,ref), {'W1':text})
        print(f'\n草稿 {name} [{ref}]    证据 [W1] {text}')
        print('路由', result['route'])
        for item in result['review']:
            print('触发原因', '、'.join(item['reasons']))
        print('人工对照',label)
