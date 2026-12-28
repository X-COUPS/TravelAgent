"""Windows loopback launcher. Use --no-browser for automated smoke checks."""
import os
import sys
import threading
import time
import webbrowser
from http.client import HTTPConnection
import uvicorn
from webapp import app


def open_local():
    for _ in range(60):
        conn = HTTPConnection("127.0.0.1", 8765, timeout=1)
        try:
            conn.request("GET", "/openapi.json")
            if b"TravelAgent Web" in conn.getresponse().read():
                webbrowser.open("http://127.0.0.1:8765/")
                return
        except OSError:
            pass
        finally:
            conn.close()
        time.sleep(.25)


def running():
    from http.client import HTTPException
    import json
    conn = HTTPConnection("127.0.0.1", 8765, timeout=1)
    try:
        conn.request("GET", "/openapi.json")
        metadata = json.loads(conn.getresponse().read(500000))
        return isinstance(metadata, dict) and metadata.get("info", {}).get("title") == "TravelAgent Web"
    except (OSError, HTTPException, ValueError, AttributeError):
        return False
    finally:
        conn.close()


if __name__ == "__main__":
    os.environ.setdefault("TRAVEL_WEB_VISA_ONLINE","1")
    if running():
        print("TravelAgent is already running at http://127.0.0.1:8765/")
        if "--no-browser" not in sys.argv:
            webbrowser.open("http://127.0.0.1:8765/")
        sys.exit(0)
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_local, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=8765, access_log=False)
