import json, os, tempfile, unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from fastapi.testclient import TestClient
import webapp
from travel_agent.fare_market import Feed, MarketQuery, market, ProviderError, ROOT

args=dict(origin="北京",arrival="巴黎",back="里昂",start="2027-05-01",end="2027-05-07",adults=2)
now=datetime(2026,1,1,0,30,tzinfo=timezone.utc)


class MarketTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.data=json.loads((ROOT/"market_samples/0.json").read_bytes())
        self.data["kind"]="snapshot"
        self.data["offers"]=self.data["offers"][:1]
        self.offer=self.data["offers"][0]

    def save(self,name):
        self.data["source"]=name
        (self.folder/(name+".json")).write_text(json.dumps(self.data),encoding="utf8")

    def rows(self):
        return market(MarketQuery(**args),self.folder,now)["days"][0]["offers"]

    def test_fees(self):
        days=market(MarketQuery(**args,radius=1))["days"]
        self.assertEqual([d["offers"][0]["total"] for d in days],["4700","4800","4900"])
        self.assertEqual([(p["name"],p["difference"]) for p in days[1]["offers"][0]["platforms"]],
                         [("模拟乙",0),("模拟甲",100),("模拟丙",300)])
        self.assertEqual(sorted(o["kg"] for o in days[1]["offers"]),[0,20,23])

    def test_filter(self):
        self.assertEqual(market(MarketQuery(**args,budget=4799))["days"][0]["count"],0)
        self.assertEqual(market(MarketQuery(**args,bag=True,max_stops=0))["days"][0]["count"],2)

    def test_terms(self):
        self.save("A")
        self.offer["change"]="免费"
        self.save("B")
        self.offer["rules_id"]="OTHER"
        self.save("C")
        self.offer["inbound"][0]["flight"]="YY111"
        self.save("D")
        self.assertEqual(len(self.rows()),4)

    def test_time(self):
        self.save("A")
        self.offer["inbound"][0]["arrive"]="2027-05-08T00:30Z"
        self.save("B")
        self.offer["inbound"][0]["arrive"]="2027-05-08T00:31Z"
        self.save("C")
        self.assertEqual(sorted(len(o["platforms"]) for o in self.rows()),[1,2])

    def test_same_seller(self):
        self.data["offers"].append(dict(self.offer,id="dup",fee_cny=0))
        self.save("A")
        self.assertEqual(self.rows()[0]["total"],"4700")
        self.assertEqual(len(self.rows()[0]["platforms"]),1)

    def test_invalid_and_duplicate(self):
        self.save("A")
        del self.offer["rules_id"]
        self.save("B")
        self.assertEqual(len(self.rows()),1)
        (self.folder/"dup.json").write_bytes((self.folder/"A.json").read_bytes())
        with self.assertRaises(ProviderError): self.rows()

    def test_expired(self):
        self.offer["expires"]=now.isoformat()
        self.save("A")
        self.assertFalse(self.rows())

    def test_skew(self):
        self.save("A")
        self.data["captured"]=now.isoformat()
        self.save("B")
        with self.assertRaises(ProviderError): self.rows()

    def test_api(self):
        api=TestClient(webapp.app,headers={"x-travel":"1"})
        url="/api/flights/market"
        with patch.dict(os.environ,TRAVEL_MARKET_DIR=""):
            self.assertEqual(api.post(url,json=args).json()["source"],"sample")
            self.assertEqual(api.post(url,json=dict(args,source="live")).status_code,422)
        with patch.dict(os.environ,TRAVEL_MARKET_DIR=str(self.folder)):
            self.assertEqual(api.post(url,json=args).status_code,503)
