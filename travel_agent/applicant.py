"""短期旅游对话。只把明确识别出的字段带到下一轮。"""
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict
from .schengen_rag import COUNTRIES
from . import turn_rules as rules

QUESTIONS = {
    "destination": "这次只去哪个申根国家？多国行程暂不支持。",
    "purpose": "这次出行的目的是旅游吗？",
    "days": "计划停留多少天？请写成“10天”这样的形式。",
    "passport": "持哪种护照？例如“中国普通护照”，不用提供号码。",
    "residence": "目前在哪里常住？",
    "application": "准备在哪里递交申请？",
    "age": "申请人是成年人还是未成年人？",
    "occupation": "目前是在读、在职、退休、自由职业还是无业？",
    "funding": "费用由本人、父母还是其他人承担？",
    "alone": "是否独自出行？",
}
MAINLAND = "中国大陆|大陆|中国境内|中国|北京|上海|广州|深圳|杭州|成都|重庆|武汉|南京|西安|沈阳|长沙|济南|昆明|福州|天津|青岛"
OTHER = "香港|澳门|台湾|海外|国外|境外|日本|美国|英国|新加坡|加拿大|澳大利亚|" + "|".join(COUNTRIES.values())
FOCI = ("办理流程","护照要求","护照规格","办理时间","申请材料", "财力证明", "签证费", "是否免签", "银行流水", "资金", "保险", "住宿", "照片", "预约", "费用", "护照有效期", "机票", "递交材料")


def focused_topics(topics,text):
    """An explicit single-topic question must not invalidate a broad checklist."""
    detail=[t for t in topics if t not in ("申请材料","递交材料")]
    if detail and re.search("只问|只想|仅问|只看",text) and not re.search("全部|整套|完整",text):
        return detail
    return list(topics)


def last(text, options, default):
    hits = [(m.end(), value) for pattern, value in options for m in re.finditer(pattern, text)]
    return max(hits, key=lambda pair: pair[0])[1] if hits else default


class ApplicantProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)
    destination: str | None = None
    purpose: Literal["旅游","其他"] | None = None
    days: int | None = None
    passport: Literal["中国普通护照","其他"] | None = None
    residence: Literal["中国大陆","其他"] | None = None
    application: Literal["中国大陆","其他"] | None = None
    age: Literal["成年","未成年"] | None = None
    occupation: Literal["在读学生","在职","退休","自由职业","无业"] | None = None
    funding: Literal["自费","父母出资","他人资助"] | None = None
    alone: bool | None = None
    topics: tuple[str,...] = ()

    marital: Literal["已婚","未婚","跳过"] | None = None

    def needs_marital(self):
        return (self.destination=="NO" and self.occupation=="无业" and self.age=="成年"
                and (not self.topics or bool(set(self.topics) & {"申请材料","递交材料","资金","财力证明","银行流水"})))

    def missing(self):
        required = {"destination"}
        for topic in self.topics:
            if topic=="办理流程":
                required.update(("application","purpose"))
            elif topic in ("预约","办理时间"):
                required.add("application")
            elif topic in ("费用", "签证费"):
                required.update(("application", "age", "purpose"))
            elif topic in ("照片","护照有效期","保险","住宿","机票","护照规格","护照要求"):
                required.update(("purpose", "application"))
            elif topic == "是否免签":
                required.update(("passport", "purpose", "days"))
            elif topic in ("银行流水", "资金", "财力证明"):
                required.update(("days", "age", "occupation", "funding", "application", "purpose", "alone"))
            else:
                required.update(QUESTIONS)
        if not self.topics:
            required.update(QUESTIONS)
        return [key for key in QUESTIONS if key in required and getattr(self, key) is None]

    def update_turn(self, text):
        if re.search(rules.MAYBE,text) or (self.destination and rules.comparison(text) and any(n in text and c!=self.destination for c,n in COUNTRIES.items())):
            return
        text = rules.clean(re.sub(rules.APPROX,"",text.strip()))
        text = re.sub(rules.BUDGET,"",text)
        missing = self.missing()
        if missing and missing[0] in ("residence","application") and re.fullmatch(MAINLAND+"|"+OTHER,text):
            setattr(self,missing[0],"中国大陆" if re.fullmatch(MAINLAND,text) else "其他")
            return
        if missing and missing[0] == "funding" and text in ("父母","本人","其他人"):
            text = {"父母":"父母出资","本人":"自费","其他人":"他人资助"}[text]
        if missing == ["alone"] and text in ("是","否","不是"):
            self.alone = text=="是"
            return
        if missing and missing[0]=="purpose" and text in ("是","不是","否"):
            self.purpose = "旅游" if text=="是" else "其他"
            return
        if missing and missing[0]=="passport" and text in ("中国护照","中国大陆护照"):
            return
        if missing == ["application"] and re.fullmatch("(在)?("+MAINLAND+")(办|办理)?",text):
            self.application="中国大陆"
            return
        places = rules.destinations(text,(self.destination,) if self.destination else ())
        if places:
            if len(places)!=1:
                self.destination = None
            else:
                if self.destination and self.destination != places[0]:
                    self.days, self.topics = None, ()
                self.destination = places[0]
        if re.search("去英国|去美国|去日本|去加拿大|去澳大利亚",text):
            self.destination = None
        self.purpose = last(text, [("(?<!不是)旅游|旅行(?!开销|费用)|观光","旅游"),
            ("不是旅游|留学|学生签|工作签|探亲|商务|长期签","其他")], self.purpose)
        days = re.findall(r"(?<![0-9])([0-9]{1,4})\s*(?:天|日游)",text)
        if days:
            self.days = int(days[-1])
        self.passport = last(text,[("中国(?:大陆)?(?:的)?普通护照|普通中国护照","中国普通护照"),
            ("外交护照|公务护照|香港护照|美国护照|英国护照|日本护照|不是中国普通护照","其他")],self.passport)
        for field,verb in (("residence","常住|居住|定居|生活|住"),("application","递交|递签|送签|提交申请|申请")):
            patterns=[]
            for location,label in [(OTHER,"其他"),(MAINLAND,"中国大陆")]:
                patterns.append((f"(?:{location})(?:常住并|居住并|居住和|常住和|当地)?(?:{verb})|(?:{verb})(?:地|在|地在|地是|：|:)(?:{location})",label))
            setattr(self,field,last(text,patterns,getattr(self,field)))
        self.age = last(text,[("(?<!未)成年","成年"),("未成年","未成年")],self.age)
        ages = re.findall(r"(?<![0-9])([0-9]{1,2})岁",text)
        if ages:
            self.age = "成年" if int(ages[-1])>=18 else "未成年"
        if re.search(r"不是(?:在读|学生|研究生|在职|退休|自由职业|无业)",text):
            self.occupation = None
        if re.search(r"不是(?:父母出资|自费|本人出资)", text):
            self.funding = None
            text = re.sub(r"不是(?:父母出资|自费|本人出资)", "", text)
        text = re.sub(r"不是(?:在读|学生|研究生|在职|退休|自由职业|无业)", "", text)
        self.occupation = last(text,[("研究生|大学生|学生|在读","在读学生"),("在职|上班","在职"),
            ("退休","退休"),("自由职业","自由职业"),("无业|待业","无业")],self.occupation)
        self.funding = last(text,[("自费|本人出资|自己(?:出资|承担)|自己付","自费"),
            ("父母(?:承担|出资|资助|支付|付钱)|爸妈出资","父母出资"),
            ("他人资助|公司出资|朋友资助|配偶出资","他人资助")],self.funding)
        self.alone = last(text,[("(?<!不)独自|独行|一个人",True),("同行|一起去|不独自|结伴",False)], self.alone)
        if re.search("需要什么材料|哪些材料|材料清单|准备什么材料|所需材料",text):
            text += "申请材料"
        if re.search("多少钱|收费",text):
            text += "签证费"
        if re.search("需要签证吗|要签证吗|免签吗",text):
            text += "是否免签"
        topic_text = re.sub("承担费用|支付费用|费用由|旅行费用|旅游费用", "", text)
        if "流程" in topic_text:
            topic_text+=" 办理流程"
        topics = tuple(term for term in FOCI if term in topic_text)
        if topics:
            self.topics = tuple(focused_topics(topics,topic_text))

        if self.destination!="NO" or self.occupation!="无业" or self.age!="成年":
            self.marital = None
        elif self.needs_marital():
            answers = {part.strip() for part in re.split("[，,。；;]",text)}
            values = answers & {"已婚","未婚","跳过"}
            if len(values)==1:
                self.marital = values.pop()
            elif values:
                self.marital = None

    def clarify(self):
        if self.purpose=="其他" or "其他" in (self.passport,self.residence,self.application):
            return "此入口仅支持中国普通护照、中国大陆常住并递交的短期旅游场景。可更正条件或输入 /reset。"
        if self.days is not None and not 1 <= self.days <= 90:
            return "此入口只处理 1 至 90 天的旅游咨询，请核对停留天数。"
        missing = [QUESTIONS[field] for field in self.missing()]
        if not missing and self.needs_marital() and self.marital is None:
            return "挪威历史清单按婚姻状况区分无业人员的资金证明。请回复“已婚”或“未婚”，其他情况或不愿提供可回复“跳过”，仅查看通用材料。"
        return "请补充以下信息，已说明的条件不用重复。\n"+"\n".join(missing[:3]) if missing else ""

    def summary(self):
        values = [COUNTRIES.get(self.destination), self.purpose, f"{self.days}天" if self.days else None,
                  self.passport, "常住"+self.residence if self.residence else None,
                  self.application+"递交" if self.application else None, self.age,self.occupation,
                  self.marital if self.needs_marital() and self.marital!="跳过" else None,
                  self.funding, None if self.alone is None else ("独自出行" if self.alone else "结伴出行")]
        return "，".join(v for v in values if v)

def bind_place_answers(profile, asked, text):
    """Label short location answers only in the context of the previous prompt."""
    if not asked or re.search(rules.MAYBE + "|否认|不是|不在|不去|或者|还是|[?？]", text):
        return text
    slots = [k for k in asked if k in ("residence","application") and getattr(profile,k) is None]
    parts = [part.strip() for part in re.split(r"[，,、；;\n]+",text.strip().rstrip("。"))]
    if not slots or len(parts)<2 or any(not item for item in parts):
        return text
    places = [i for i,part in enumerate(parts) if re.fullmatch(MAINLAND,part)]
    if not places or any(re.fullmatch(OTHER,item) for item in parts):
        return text
    # Only accept a list of profile answers, not arbitrary city mentions.
    for i,part in enumerate(parts):
        if i not in places:
            probe=ApplicantProfile()
            probe.update_turn(part)
            if not any(getattr(probe,k) is not None for k in ("days","passport","age","occupation","funding","alone","purpose")):
                return text
    # An explicit statement takes precedence over positional interpretation.
    if re.search("常住|居住|定居|递交|递签|送签|申请|出发|转机|途经|改去|打算去",text):
        return text
    if len(slots)==1 and len(places)>1 and len({parts[i] for i in places})==1:
        places=places[:1]
    if len(places)!=len(slots):
        return text
    for i,field in zip(places,slots):
        parts[i]=("常住在" if field=="residence" else "递交在")+parts[i]
    return "，".join(parts)

SHORT_CHOICES = {
    "age":{v:v for v in ("成年","成年人","未成年","未成年人")},
    "passport":{v:v for v in ("中国普通护照","中国大陆普通护照")},
    "occupation":{v:v for v in ("在职","退休","在读","学生","在读学生","研究生","在读研究生","自由职业","无业")},
    "funding":{"父母":"父母出资","本人":"自费","自己":"自费","其他人":"他人资助"},
    "alone":{"是":"独自出行","否":"结伴出行","不是":"结伴出行"},
}


def exact_choices(profile, asked, text):
    """Only skip model interpretation when every prompt has an exact menu answer."""
    parts=[p.strip() for p in re.split(r"[，,、；;\n]+",text.strip().rstrip("。"))]
    if not asked or len(asked)!=len(parts):
        return False
    missing=set(profile.missing())
    for field,value in zip(asked,parts):
        if field not in missing:
            return False
        if field in ("residence","application") and re.fullmatch(MAINLAND,value):
            continue
        if field=="days" and re.fullmatch(r"(\d{1,2}|"+rules.CN+r")天",value):
            try:
                if 1<=rules.number(value[:-1])<=90:
                    continue
            except ValueError:
                return False
        if value not in SHORT_CHOICES.get(field,{}):
            return False
    return True


def bind_short_answers(profile, asked, text):
    """Use the last prompt only for exact, ordered replies to still-open fields."""
    parts = [part.strip() for part in re.split(r"[，,、；;\n]+",text.strip().rstrip("。"))]
    if not asked or len(asked)!=len(parts) or any(not x for x in parts):
        return text
    answers=[]
    for field,part in zip(asked,parts):
        if field not in profile.missing():
            return text
        replacement=SHORT_CHOICES.get(field,{}).get(part)
        if replacement is None:
            probe=ApplicantProfile()
            probe.update_turn(part)
            if getattr(probe,field) is None:
                return text
        answers.append(replacement or part)
    return "，".join(answers)
