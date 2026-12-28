"""Public visa view. Never export document bodies, raw drafts or model reviews."""
from hashlib import sha256
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

SCOPES = {"mainland_china":"法国在华递交指引", "china_harmonized":"中国递交统一附件摘录",
          "china":"中国递交", "china_tourism":"中国旅游申请清单",
          "tourism_background":"旅游门户背景","general":"申根通用"}


class Source(BaseModel):
    scope: str
    label: str
    country: str
    url: str
    date: str | None
    document_date: str | None
    live: bool
    navigation_only: bool = False


class Entry(BaseModel):
    key: str
    name: str
    refs: list[str]
    status: Literal["locator","historical","reviewed"]


class VisaReport(BaseModel):
    country: str
    sources: dict[str,Source] = Field(default_factory=dict)
    materials: list[Entry] = Field(default_factory=list)
    procedures: list[Entry] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    wizard: str | None = None
    guidance: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)

    def check_coverage(self,profile):
        """Audit visible entries only. A hit is not proof of a personal requirement."""
        targets={"护照":("护照",),"照片":("照片",),"签证申请表":("申请表",),
                 "旅行医疗保险":("保险",),"资金证明":("银行对账单","银行流水","资金证明"),
                 "住宿安排":("住宿","酒店"),"往返交通":("往返","机票"),"行程":("旅行计划","行程单")}
        identity={"在读学生":("在读证明","学校证明"),"在职":("雇主信","在职证明"),
                  "退休":("养老金","退休证明")}.get(profile.get("occupation"))
        if identity:
            targets[identity[0]]=identity
        if profile.get("funding")=="父母出资":
            targets.update({"资助证明":("资助声明","资助证明"),"亲属关系":("亲属关系","出生证明")})
        self.gaps=[label for label,terms in targets.items()
                   if not any(term in item.name for item in self.materials for term in terms)]

    def source(self,sid,doc):
        parts=urlsplit(doc["url"])
        if parts.scheme!="https" or not parts.hostname or parts.username or parts.password:
            return
        scope=doc["scope"]
        self.sources[sid]=Source(scope=scope,label=SCOPES.get(scope,"国家背景"),
            country=doc["country"],url=doc["url"],navigation_only=doc.get("navigation_only",False),
            date=doc.get("retrieved") or doc.get("date"),document_date=doc.get("document_date"),live=sid.startswith("W"))

    def add(self,name,refs,*,procedure=False,locator=False):
        if not refs or any(sid not in self.sources for sid in refs):
            return
        sources=[self.sources[sid] for sid in refs]
        if any(s.navigation_only for s in sources):
            return
        status="locator" if locator else "reviewed" if all(s.live for s in sources) else "historical"
        # Stable across source reordering, invalidated by a changed claim or snapshot.
        stamp=(self.country,name,status,sorted(s.model_dump_json() for s in sources))
        key=sha256(repr(stamp).encode()).hexdigest()[:24]
        target=self.procedures if procedure else self.materials
        if not any(row.key==key for row in target):
            target.append(Entry(key=key,name=name,refs=refs,status=status))

    def clause(self,match):
        self.add(match.rule.claim(),[match.sid],procedure=match.rule.topic=="流程")


def scope(state):
    return {k:v for k,v in state["profile"].items() if k!="topics"}


def checked_keys(body):
    index=body.get("visaPage",{}).get("list")
    if index is None:
        return set()
    items=body["messages"][index]["visaReport"]["materials"]
    return {item["key"] for i,item in enumerate(items) if i in body["checks"]}


def carry_progress(body,old,state):
    # Discard old answers but carry exact source-bound keys until a new list arrives.
    before,after=scope(old) if old else {},scope(state)
    if (before.get("destination") and before.get("days") and after.get("days")
            and before | {"days":after["days"]} == after):
        page=body.get("visaPage",{})
        keys=checked_keys(body) if "list" in page else page.get("carry",[])
        if keys:
            return {"carry":sorted(keys)}
    return {}


def remember(body,old,state,msg,retry_progress=None):
    """Keep a narrow follow-up separate from the broad checklist and its progress."""
    if old is None or scope(old)!=scope(state):
        body["visaPage"]=carry_progress(body,old,state)
        body["checks"]=[]
        body["invalidated"]=len(body["messages"])
    page=body.setdefault("visaPage",{})
    if retry_progress is not None and retry_progress[0]==scope(state) and "list" in page:
        items=body["messages"][page["list"]]["visaReport"]["materials"]
        body["checks"]=[i for i,item in enumerate(items) if item["key"] in retry_progress[1]]
    report=msg.get("visaReport")
    if report is None:
        return
    index=len(body["messages"])
    page["latest"]=index
    if msg.get("officialCheck"):
        page["timing"]=index
        page["official"]=index
        return
    topics=set(state["profile"].get("topics") or ["申请材料"])
    if topics & {"费用","签证费","办理时间"}:
        page["timing"]=index
    broad=bool(topics & {"申请材料","递交材料"})
    if broad and not report["materials"] and "list" in page:
        prior=body["messages"][page["list"]]["visaReport"]
        if prior["materials"]:
            page["retained"]=index
            return
    if report["procedures"]:
        page["process"]=index
    elif topics & {"申请材料","递交材料"}:
        page.pop("process",None)
    if broad or ("list" not in page and report["materials"]):
        page.pop("retained",None)
        selected=checked_keys(body) | set(page.pop("carry",[]))
        if retry_progress is not None and retry_progress[0]==scope(state):
            selected=retry_progress[1]
        body["checks"]=[i for i,row in enumerate(report["materials"]) if row["key"] in selected]
        page["list"]=index
