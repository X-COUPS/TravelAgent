"""Public demo entry point. No vector worker, supplier or LLM credentials required."""
import os
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ.update(
    HF_HUB_OFFLINE="1", TRAVEL_FLIGHTS="off", TRAVEL_WEB_EXTRACT="0", TRAVEL_WEB_VISA_ONLINE="0",
    TRAVEL_MARKET_DIR="", TRAVEL_QUOTE_FILE="",
)
os.environ.setdefault("TRAVEL_WEB_DB", str(ROOT / "travel_demo.sqlite3"))

import uvicorn
import webapp


def no_dense_hits(*_):
    # No model or generated evidence. The existing source loader checks pinned files.
    return []


# Scope the dependency injection to this script process.
if __name__ == "__main__":
    if not (ROOT / "webui/dist/api-docs.html").is_file():
        raise SystemExit("Build the frontend first: cd webui && npm ci && npm run build")
    webapp.VisaService = partial(webapp.VisaService, search=no_dense_hits)
    print("Offline demo: http://127.0.0.1:8768/ | historical references only")
    uvicorn.run(webapp.app, host="127.0.0.1", port=8768)
