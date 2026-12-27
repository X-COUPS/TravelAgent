"""One lazy, serialized offline child per application process."""
import atexit
import json
import subprocess
from queue import Queue
from threading import Lock, Thread

from .schengen_rag import ROOT
from .visa_trace import record


def _read(stream, mailbox):
    try:
        for line in stream:
            mailbox.put(line)
    finally:
        mailbox.put(None)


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
        with self.lock:
            for attempt in range(2):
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
                    line = self.mail.get(timeout=180)
                    if not line:
                        raise EOFError
                    result = json.loads(line)
                    if result.get("country") != code:
                        raise ValueError("worker response mismatch")
                    record(rag_ms=result["timing"])
                    return result["hits"]
                except (EOFError, BrokenPipeError, OSError):
                    self.stop()
                    if attempt:
                        raise
                except Exception:
                    self.stop()
                    raise


worker = Worker()
atexit.register(worker.stop)
