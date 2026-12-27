"""Expose review outcomes without publishing draft text or private model responses."""
import re
from collections import Counter

from .schemas import VisaDraft


def live_keys(raw):
    draft=VisaDraft.model_validate(raw)
    keys=[f"{section}.{i}" for section in ("materials","procedures")
          for i,_ in enumerate(getattr(draft,section))]
    if len(keys)>8:
        raise ValueError("draft_limit")
    return keys


def check_photo(claim, quote):
    if not re.search("照片|相片|photo",claim,re.I):
        return True
    # For numeric photo specifications require the literal unit and dimensions.
    def normalize(s):
        return re.sub(r"\s+","",s.lower()).replace("×","x").replace("*","x").replace("毫米","mm").replace("厘米","cm")
    specs=re.findall(r"\d+(?:\.\d+)?(?:x\d+(?:\.\d+)?)?(?:mm|cm|寸|像素|px)|\d+x\d+",normalize(claim))
    return all(re.search(r"(?<![\d.])"+re.escape(spec)+r"(?!\d)",normalize(quote)) for spec in specs)


def diagnostics(internal):
    rows=internal["batch"]["rows"]
    result=internal["result"]
    counts=Counter()
    reasons=dict(result["pending"]+result["blocked"])
    for key,row in rows.items():
        last=(row["history"] or [""])[-1]
        reason=reasons.get(key,"")
        if row["status"]=="hold" or last in ("invalid_suggestion","quote_not_found","source_not_cited","unknown_source","claim_mismatch"):
            counts["引用错误"]+=1
        elif last in ("timeout","provider_error","invalid_json","invalid_record") or row.get("context") in ("timeout","provider_error","invalid_context") or result.get("applicability",{}).get(key)=="failed":
            counts["复核调用异常"]+=1
        elif last=="unsupported_photo_spec":
            counts["证据不足"]+=1
        elif "冲突" in reason:
            counts["证据冲突"]+=1
        elif row["status"] in ("unreviewed","pending"):
            counts["未复核"]+=1
        elif reason:
            counts["适用性未通过" if "适用" in reason else "证据不足"]+=1
    return dict(counts)


def expand_quote(raw,evidence,*,min_length=30):
    """Only extend unique exact spans outwards. Full context review remains mandatory."""
    import json
    from .repair import complete_quote
    try:
        rows=json.loads(raw)
    except (TypeError,ValueError):
        return raw
    if not isinstance(rows,list):
        return raw
    for row in rows:
        if not isinstance(row,dict) or row.get("verdict")!="supported":
            continue
        quote=row.get("quote")
        sid=row.get("source_id")
        if not isinstance(sid,str) or not isinstance(quote,str) or len(quote)<min_length:
            continue
        text=evidence.get(sid,"")
        if len(text)<=300 or text.count(quote)!=1 or complete_quote(text,quote):
            continue
        start=text.index(quote)
        end=start+len(quote)
        boundaries=[m.end() for m in re.finditer(r"[.!?。！？](?=\s|$)",text)]
        left=max([0]+[n for n in boundaries if n<=start])
        right=min([len(text)]+[n for n in boundaries if n>=end])
        extended=text[left:right].strip()
        if len(extended)<=1200 and quote in extended and complete_quote(text,extended):
            row["quote"]=extended
    return json.dumps(rows,ensure_ascii=False)


def bind_photo_conditions(draft, evidence):
    """Keep conditional submission rules together through applicability review."""
    parsed=VisaDraft.model_validate(draft)
    if len(parsed.materials)+len(parsed.procedures)>8:
        raise ValueError("draft_limit")
    for sid,text in evidence.items():
        if not re.search(r"do not need to submit a photo",text,re.I):
            continue
        linked=[c for c in parsed.materials+parsed.procedures if sid in c.source_ids and "照片" in c.name]
        if not linked:
            continue
        merged=" ".join(c.name for c in linked)
        if (any(c.source_ids!=[sid] for c in linked) or
                not re.search("外部|服务商|服务提供|第三方",merged) or
                not re.search("无需|不必|不用|不需要",merged)):
            raise ValueError("missing_photo_exception")
        linked[0].name=merged
        parsed.materials=[c for c in parsed.materials if c not in linked[1:]]
        parsed.procedures=[c for c in parsed.procedures if c not in linked[1:]]
    return parsed.model_dump()
