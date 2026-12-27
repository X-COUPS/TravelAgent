"""Local process-boundary and cancellation smoke tests, using synthetic data."""
import os, socket, sys, tempfile, subprocess, time, json
from pathlib import Path
from contextlib import contextmanager
import httpx

@contextmanager
def server(db,port,client):
    p=subprocess.Popen([sys.executable,"-B","-m","uvicorn","webapp:app","--port",str(port),
                        "--log-level","error"],env=dict(os.environ,TRAVEL_WEB_DB=str(db)))
    try:
        for i in range(100):
            try:
                if client.get("/api/chats").status_code==200: break
            except httpx.ConnectError:
                pass
            time.sleep(.15)
        else: raise RuntimeError("server startup timeout")
        yield
    finally:
        p.terminate()
        p.wait(timeout=15)

def main():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    with tempfile.TemporaryDirectory() as tmp, httpx.Client(base_url=f"http://127.0.0.1:{port}",headers={"X-Travel":"1"},trust_env=False) as client:
        db=Path(tmp)/"test.sqlite3"
        with server(db,port,client):
            path="/api/chats/"+client.post("/api/chats").json()["id"]
            r=client.post(path+"/turn",json={"text":"法国旅游签证","version":0})
            assert "done" in r.text
            before=client.get(path).json()
        with server(db,port,client):
            assert client.get(path).json()==before
            print("PASS restart: same cookie and state after process restart")
            with client.stream("POST",path+"/turn",json={"text":"我持中国普通护照，常住中国大陆，在中国大陆递交，28岁在职，独自旅游10天，自费","version":1}) as r:
                for line in r.iter_lines():
                    if line.startswith("data:"):
                        assert client.post(path+"/cancel").json()["stopped"]
                        break
            time.sleep(.45)
            assert client.get(path).json()==before
            print("PASS cancellation: no partial commit")
            # Let an already dispatched offline encoder finish before terminating uvicorn.
            time.sleep(15)
            assert client.get(path).json()==before
            print("PASS cancellation: no late commit")
if __name__=="__main__": main()
