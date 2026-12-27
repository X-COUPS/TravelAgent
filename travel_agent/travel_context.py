"""In-memory trip fields. No passport, occupation or financial documents."""
from datetime import date
from decimal import Decimal
import re

from pydantic import BaseModel, ConfigDict, PositiveInt
from .schengen_rag import COUNTRIES
from . import turn_rules as rules


class TravelContext(BaseModel):
    model_config = ConfigDict(extra="forbid",frozen=True)
    origin: str | None = None
    destinations: tuple[str,...] = ()
    departure: date | None = None
    return_date: date | None = None
    travelers: PositiveInt | None = None
    flight_budget_cny: Decimal | None = None
    budget_cny: Decimal | None = None
    purpose: str | None = None
    stay_days: int | None = None
    visa_status: str | None = None

    def update(self,text):
        values = self.model_dump()
        if re.search(rules.MAYBE,text):
            return self
        values["destinations"]=rules.destinations(text,self.destinations)
        origin=re.search(r"(?:从|出发地[是为：:]?)([\u4e00-\u9fff]{2,6}?)(?:出发|飞往|飞|去|到|[，,。 ]|$)",text)
        if origin and origin[1] not in ("中国大陆","中国"):
            values["origin"]=origin[1]
        people=re.search(r"(?<!\d)(\d{1,2})\s*(?:个人|人出行|人同行|人旅游|人(?:[，,。 ]|$))",text)
        if people:
            values["travelers"]=int(people[1])
        values.update(rules.budgets(text))
        for part in re.split("[，,。；;]",text):
            for match in re.finditer(r"(?<!\d)(\d{4})[-年/](\d{1,2})[-月/](\d{1,2})日?(?!\d)",part):
                before=part[:match.start()]
                after=part[match.end():]
                tag=re.match(r"\s*(出发|启程|返程|返回|回国)",after) or re.search(r"(出发|启程|返程|返回|回国)(?:日期|时间)?[是为：: ]*$",before)
                if tag:
                    field="departure" if tag[1] in ("出发","启程") else "return_date"
                    values[field]=date(*map(int,match.groups()))
        if values["departure"] and values["return_date"] and values["departure"]>values["return_date"]:
            raise ValueError("返程早于出发")
        if re.search("已获签|已出签|签证已办好",text):
            values["visa_status"]="已获签（自述）"
        elif re.search("签证办理中|签证已递交",text):
            values["visa_status"]="办理中（自述）"
        elif re.search("还没办签证|未办签证",text):
            values["visa_status"]="未办理（自述）"
        if values["destinations"]!=self.destinations:
            values["stay_days"]=None
            if values["visa_status"]==self.visa_status:
                values["visa_status"]=None
        return TravelContext(**values)

    def readiness(self):
        fields = [("出发地",self.origin),("目的地",self.destinations),
                  ("出发日期",self.departure),("返程日期或停留天数",self.return_date or self.stay_days),
                  ("人数",self.travelers),("总预算",self.budget_cny)]
        missing = [name for name,value in fields if value is None or value==()]
        lines = [self.summary()]
        if missing:
            lines.append("规划前建议补充："+"、".join(missing)+"。")
        else:
            lines.append("基础行程信息已记录，可继续确定城市和游览偏好。")
        if self.flight_budget_cny is not None and self.budget_cny is not None and self.flight_budget_cny>self.budget_cny:
            lines.append("机票预算上限高于总预算，请核对两者是否都按相同人数计算。")
        if not self.visa_status:
            lines.append("签证进度未记录。查询过材料不代表已获签。")
        return "\n".join(lines)

    def summary(self):
        fields = [("出发地",self.origin),("目的地","、".join(COUNTRIES[k] for k in self.destinations)),
                  ("目的",self.purpose),("停留天数",self.stay_days),("出发日期",self.departure),
                  ("返程日期",self.return_date),("人数",self.travelers),
                  ("预算（人民币元）",self.budget_cny),("机票预算上限（元）",self.flight_budget_cny),("签证状态",self.visa_status)]
        return "，".join(f"{k}：{v}" for k,v in fields if v) or "尚未记录行程。"
