"""离线实验，输入为模拟的模型 JSON 和本轮证据编号。"""
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

class Item(StrictModel):
    name: Text
    source_ids: list[Text] = Field(min_length=1)

class VisaAnswer(StrictModel):
    materials: list[Item]
    procedures: list[Item]
    unverified_items: list[Text]

def check(raw_json, evidence_ids):
    # 第一关：结构是否符合约定？
    try:
        answer = VisaAnswer.model_validate_json(raw_json)
    except ValidationError as exc:
        return ['结构错误 ' + '.'.join(map(str, e['loc'])) + ' ' + e['type']
                for e in exc.errors(include_input=False)]
    # 第二关：引用是否存在？是否违反已知分类规则？
    issues = []
    for section in ('materials', 'procedures'):
        for i, item in enumerate(getattr(answer, section)):
            for ref in item.source_ids:
                if ref not in evidence_ids:
                    issues.append(f'{section}[{i}] 引用不存在 {ref}')
            if section == 'materials' and item.name in {'指纹采集','采集指纹','现场递交'}:
                issues.append(f'{section}[{i}] 应归入 procedures')
    if not (answer.materials or answer.procedures or answer.unverified_items):
        issues.append('空回答，需说明证据缺口')
    return issues
