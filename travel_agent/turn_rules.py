"""Shared lexical rules. Only parse numbers inside typed fields."""
import re
from decimal import Decimal
from .schengen_rag import COUNTRIES

DIGITS="零一二三四五六七八九"
CN="[零〇一二两三四五六七八九十百千万]+"
COUNTRY="(?:"+"|".join(COUNTRIES.values())+")"
MAYBE=r"可能|也许|考虑|打算改|不确定|或许|要不要|想改|如果|假如|假设|要是|若"
CONDITION=r"如果|假如|假设|要是|若|的话|才把|就把"
CHANGE=rf"(?:改(?:成|为|去|到)|换(?:成|去|到)|决定去|确定去|改目的地为?)\s*(?:去)?{COUNTRY}"
NEGATED_CHANGE=re.compile(rf"(?:别再?|不要|不用|不想|不必|不打算|不再|不能|禁止|(?<!不得)不)(?:把目的地)?\s*{CHANGE}")
ADD=r"再加|增加(?:目的地|一站)|新增|加上|还要去|再去"
APPROX=rf"半个?月|(?:大约|大概|约)\s*(?:{CN}|\d+)\s*(?:天|周)|(?:{CN}|\d+)\s*(?:天|周)(?:左右|上下|多)"
PARTIAL=r"(?<![\d./年-])(\d{1,2})(?:月|\.)(\d{1,2})(?:日|号)?(?=\s*(?:从|出发|启程|返程|回国|返回))"


def number(token):
    token=token.replace("两","二").replace("〇","零")
    if token.isdigit():
        return int(token)
    value=0
    digit=None
    last=100000
    for c in token:
        if c in DIGITS:
            if digit:
                raise ValueError("ambiguous digits")
            digit=DIGITS.index(c)
        else:
            unit={"十":10,"百":100,"千":1000,"万":10000}[c]
            if unit>=last or (not digit and unit!=10):
                raise ValueError("invalid unit")
            value+=(digit or 1)*unit
            last=unit
            digit=None
    return value+(digit or 0)


def accepted_clauses(text):
    """Discard the whole rejected alternative, including its dates and cost."""
    if not NEGATED_CHANGE.search(text):
        return text
    if re.search(CONDITION,text):
        return ""
    parts=re.split(r"[，,。；;！？!?\n]",text)
    return "，".join(p.strip() for p in parts if p.strip() and not NEGATED_CHANGE.search(p))


def clean(text):
    text=re.sub(rf"(?:在|经由|经|途经)?(?:{COUNTRY}|英国|日本|美国|加拿大|澳大利亚|土耳其)(?:机场)?(?:转机|中转|过境)", "", text)
    text=accepted_clauses(text)
    text=re.sub(rf"(?:不去|不考虑|不想去|不要去|不是去|取消去?){COUNTRY}", "",text)
    text=re.sub(r"今年\s*(\d{1,2})(?=[，,。\s]|$)",r"\1岁",text)
    def convert(m):
        n=number(m[1])
        return str(n*7)+"天" if m[2]=="周" else str(n)+m[2]
    return re.sub(rf"({CN}|\d+)\s*(岁|天|周|日游)",convert,text)


def comparison(text):
    return bool(re.search("比较|对比|更便宜|更贵|便宜吗|天气|多少钱|价格|询价|贵不贵|哪个|哪个更",text)
                and not re.search(CHANGE+"|"+ADD,text))


def destinations(text,old):
    text=clean(text)
    if re.search(MAYBE,text) or (old and comparison(text)):
        return old
    codes=tuple(dict.fromkeys(c for m in re.finditer(COUNTRY+r"|(?<![A-Za-z])[A-Z]{2}(?![A-Za-z])",text)
                              for c,n in COUNTRIES.items() if m[0] in (c,n)))
    if not codes:
        return old
    if re.search(ADD,text):
        return tuple(dict.fromkeys(old+codes))
    if old and len(codes)==1 and codes!=old and not re.search(CHANGE,text):
        return old if re.search("吗|呢|如何|怎样|怎么样|[?？]",text) else codes
    return codes


BUDGET=rf"(机票|航班)?(?:总?预算|(?<=机票)|(?<=航班))(?:最好|请|尽量)?(?:控制在|增加到|调整为|改为|改成|提高到|降到|是|为|：|:)?\s*(?:人民币|￥|¥)?\s*(-?\d+(?:\.\d+)?万?|{CN})(?:人民币|元)?(?:以内)?(?=$|[，,。；;\s])"


def budgets(text):
    result={}
    for m in re.finditer(BUDGET,text):
        token=m[2]
        field="flight_budget_cny" if m[1] else "budget_cny"
        if re.fullmatch(CN,token):
            if re.fullmatch("[一二两三四五六七八九]万[一二两三四五六七八九]",token):
                token+="千"
            amount=Decimal(number(token))
        else:
            amount=Decimal(token.rstrip("万"))*(10000 if token.endswith("万") else 1)
        if amount<=0 or result.get(field,amount)!=amount:
            raise ValueError("invalid budget")
        result[field]=amount
    return result
