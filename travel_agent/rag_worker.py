"""One lazy, serialized offline child per application process."""
import atexit
import json
import subprocess
from queue import Queue, Empty
from time import monotonic
from contextlib import contextmanager
from threading import Lock, Thread

from .schengen_rag import ROOT
from .visa_trace import record


def _read(stream, mailbox):
    try:
        for line in stream:
            mailbox.put(line)
    finally:
        mailbox.put(None)


class IndexUnavailable(RuntimeError):
    """Local resources failed; callers may still use independently verified sources."""


def decode_reply(line,code):
    result=json.loads(line)
    if isinstance(result,dict) and "error" in result:
        raise IndexUnavailable("local retrieval failed")
    if not isinstance(result,dict) or result.get("country")!=code:
        raise ValueError("worker response mismatch")
    return result


@contextmanager
def retrieval_slot(lock,timeout=40):
    # Count queueing and restart time against the same budget.
    deadline=monotonic()+timeout
    if not lock.acquire(timeout=timeout):
        raise TimeoutError("index busy")
    try:
        yield deadline
    finally:
        lock.release()


class Worker:
    def __init__(self):
        self.lock = Lock()
        self.child = None

    def stop(self):
        child, self.child = self.child, None
        if child is not None:
            child.stdin.close()
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            self.reader.join()
            child.stdout.close()

    def query(self, code, query):
        with retrieval_slot(self.lock) as deadline:
            for attempt in range(2):
                if monotonic()>=deadline:
                    raise TimeoutError("index timeout")
                cold = self.child is None or self.child.poll() is not None
                if cold:
                    self.stop()
                    root = ROOT.parents[1]
                    self.child = subprocess.Popen(
                        [str(root/".venv-rag/Scripts/python.exe"), "-B", "-m",
                         "travel_agent.schengen_rag", "--worker"],
                        cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                    self.mail = Queue()
                    self.reader = Thread(target=_read,args=(self.child.stdout,self.mail),daemon=True)
                    self.reader.start()
                record(worker="cold" if cold else "warm", worker_retry=attempt)
                try:
                    self.child.stdin.write(json.dumps([code,query]).encode()+b"\n")
                    self.child.stdin.flush()
                    line = self.mail.get(timeout=max(0,deadline-monotonic()))
                    if not line:
                        raise EOFError
                    result = decode_reply(line,code)
                    record(rag_ms=result["timing"])
                    return result["hits"]
                except Empty:
                    self.stop()
                    raise TimeoutError("index timeout") from None
                except (EOFError, BrokenPipeError, OSError):
                    self.stop()
                    if attempt:
                        raise
                except Exception:
                    self.stop()
                    raise


worker = Worker()
atexit.register(worker.stop)
