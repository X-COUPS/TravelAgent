"""Historical checklist topics only. No free-form policy text is published."""
from datetime import date
from hashlib import sha256
import re

from .schengen_rag import ROOT
from .validation.repair import CATEGORIES
from .validation.schemas import VisaDraft

TOPICS = ("护照","签证申请表","签证照片","医疗保险","住宿证明","交通预订","财力证明")


def checklist(doc):
    if doc["scope"] != "china_tourism":
        return None
    try:
        today = date.today()
        if any(date.fromisoformat(value)>today for value in
               (doc["retrieved_at"][:10], doc.get("document_date") or doc["retrieved_at"][:10])):
            return None
        raw = (ROOT/"snapshots"/(doc["sha256"]+".txt")).read_bytes()
        if sha256(raw).hexdigest()==doc["sha256"]:
            return raw.decode()
    except (ValueError, OSError, KeyError, TypeError):
        pass
    return None


def select(docs, code, question):
    if not re.search("材料|清单|护照要求|护照规格|照片|保险|住宿|酒店|流水|资金|财力|对账单|机票|航班|交通",question) or re.search(
            "费用|多少钱|签证费|预约|时长|出签|多久|免签|有效期|最新|现在|目前|当前|实时",question):
        return {}
    return {k:d for k,d in docs.items() if k.startswith("L") and d["country"]==code
            and d["scope"]=="china_tourism" and d.get("verified_snapshot")}


def topics(doc):
    return [name for name in TOPICS if re.search(CATEGORIES[name],doc["text"],re.I)]


def restricted(raw, chosen):
    draft = VisaDraft.model_validate(raw)
    if draft.procedures or draft.unverified_items or not 1 <= len(draft.materials) <= len(TOPICS):
        raise ValueError("invalid snapshot sections")
    for claim in draft.materials:
        if len(claim.source_ids)!=1 or claim.source_ids[0] not in chosen or claim.name not in topics(chosen[claim.source_ids[0]]):
            raise ValueError("invalid snapshot topic")
    return [f"materials.{i}" for i in range(len(draft.materials))]
