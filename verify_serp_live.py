"""Manual free-tier smoke test. No persisted credentials or raw upstream responses."""
import getpass
import warnings
import json
from datetime import date, timedelta
from http.client import HTTPSConnection
from urllib.parse import urlencode

from travel_agent import serp_flights as sf


def main():
    warnings.simplefilter("error", getpass.GetPassWarning)
    sf.session_key = getpass.getpass("Key (hidden): ").strip()
    if not sf.session_key:
        return
    conn = HTTPSConnection("serpapi.com", timeout=12)
    try:
        conn.request("GET", "/account.json?" + urlencode({"api_key":sf.session_key}))
        res = conn.getresponse()
        print("Account HTTP", res.status)
        if res.status != 200:
            return
        account = json.loads(res.read(100000))
    finally:
        conn.close()
    if "free" not in str(account.get("plan_name","")).lower() or account.get("plan_searches_left",0)<3:
        print("Free allowance not confirmed. No searches.")
        return
    print("Free quota confirmed.")
    start=date.today()+timedelta(days=75)
    args=dict(origin="PEK",destination="CDG",start=start,end=start+timedelta(days=7),consent=True)
    print("PEK CDG", start, args["end"], "1 adult")
    for i in range(3):
        response=sf.search(sf.Lookup(**args),"manual")
        rows=response["rows"]
        print("stage",i,"count",len(rows))
        if not rows:
            break
        for item in rows[:3]:
            print(item.get("seller") or item.get("lines"),item["price"],"CNY")
        if i<2:
            args["choice"]=rows[0]["choice"]


if __name__=="__main__":
    try:
        main()
    except sf.ProviderError as exc:
        print(str(exc))
    except Exception as exc:
        print("Stopped:",type(exc).__name__)
    finally:
        sf.session_key=""
