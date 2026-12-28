"""State transitions for a single what-if trip. No tools or provider calls."""
from copy import copy
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .schengen_rag import COUNTRIES


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    destination: str | None = None
    days: int | None = Field(None, ge=1, le=90)
    travelers: int | None = Field(None, ge=1, le=99)
    budget_cny: int | None = Field(None, gt=0, le=100000000)
    flight_budget_cny: int | None = Field(None, gt=0, le=100000000)

    def patch(self):
        return self.model_dump(exclude_none=True)


COMMANDS = {"/scenario":"show", "/discard":"discard", "/adopt":"adopt",
            "查看备选行程":"show","放弃备选行程":"discard","采用备选行程":"adopt"}


def scenario_turn(service, action: Literal["show","discard","adopt","compare","scenario"], changes=None):
    from .dialogue import commit

    if action=="discard":
        service.scenario=None
        return "已保留正式行程。"+service.trip.summary()
    if service.pending_update or service.pending_date or service.intake.pending:
        return "请先确认或取消已有候选修改。正式行程不变。"
    base=service.scenario
    if action=="compare" and not changes:
        return "本轮仅作比较，原行程不变。未查询实时报价。"
    if not base and not changes:
        return "暂无备选行程，正式行程不变。"
    fields=base.patch() if base and action!="compare" else {}
    candidate=Scenario.model_validate(fields | (changes or {}))
    fields=candidate.patch()
    if candidate.destination and candidate.destination not in COUNTRIES:
        raise ValueError
    if candidate.destination and "days" not in fields and service.trip.stay_days:
        fields["days"]=service.trip.stay_days
    preview=copy(service)
    preview.intake=copy(service.intake)
    commit(preview,fields,[])
    summary="正式行程："+service.trip.summary()+"\n备选行程："+preview.trip.summary()
    if action=="adopt":
        if preview.trip.travelers and preview.trip.travelers>1 and service.intake.profile.alone:
            return "备选人数与独自出行冲突，请先核对同行信息。正式行程不变。"
        service.pending_update=dict(fields=fields,topics=[],intent="update",current=False)
        service.scenario=None
        return summary+"\n请回复确认以采用备选，或取消。"
    service.scenario=candidate
    return summary+"\n仅作假设，原行程不变。未查询实时报价。输入 /adopt 申请采用，/discard 放弃。"
