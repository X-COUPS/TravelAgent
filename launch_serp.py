import getpass
import sys
import warnings
import webbrowser
from threading import Timer

import uvicorn
from webapp import app, serp_flights

if __name__ == "__main__":
    warnings.simplefilter("error", getpass.GetPassWarning)
    if not sys.stdin.isatty():
        sys.exit("Please run start_serp.cmd in a local terminal.")
    serp_flights.session_key = getpass.getpass("New SerpApi key (hidden): ").strip()
    if not serp_flights.session_key:
        sys.exit("No key entered.")
    class Server(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            if self.started:
                Timer(.3, webbrowser.open, args=("http://127.0.0.1:8767/",)).start()
    Server(uvicorn.Config(app, host="127.0.0.1", port=8767)).run()
