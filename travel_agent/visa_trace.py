"""Turn-local, allowlisted diagnostics. Never persist prompts or document text."""
import json
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from time import perf_counter
from uuid import uuid4

observer = ContextVar("web_stage_observer",default=None)
_active = ContextVar("visa_trace", default=None)


def record(**fields):
    row = _active.get()
    if row is not None:
        row.update(fields)


@contextmanager
def stage(name):
    row = _active.get()
    if row is None:
        yield
        return
    if observer.get():
        observer.get()(name)
    event = {"stage": name}
    row["events"].append(event)
    start = perf_counter()
    try:
        yield
    except Exception as exc:
        event["error"] = type(exc).__name__
        raise
    finally:
        event["ms"] = round((perf_counter()-start)*1000, 2)


def usage(metadata):
    row = _active.get()
    if row is not None and metadata and isinstance(metadata.get("total_tokens"), int):
        row["reported_calls"] += 1
        row["reported_tokens"] += metadata["total_tokens"]


@contextmanager
def turn(path=None):
    row = dict(version=1, trace_id=uuid4().hex, outcome="early_return", events=[],
               reported_calls=0, reported_tokens=0)
    token = _active.set(row)
    try:
        with stage("turn"):
            yield row
    except Exception:
        row["outcome"] = "error"
        raise
    finally:
        _active.reset(token)
        row["model_calls"] = sum(e["stage"].startswith("model.") for e in row["events"])
        row["total_tokens"] = row["reported_tokens"] if row["reported_calls"] == row["model_calls"] else None
        if path:
            with Path(path).open("a", encoding="utf8") as stream:
                stream.write(json.dumps(row, ensure_ascii=False)+"\n")


def measured(name, fn, *args, **kwargs):
    with stage(name):
        return fn(*args, **kwargs)
