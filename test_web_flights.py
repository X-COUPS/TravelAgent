"""No external requests. The Duffel fixtures below are synthetic."""
from unittest import TestCase
from unittest.mock import patch
import json
import httpx
from fastapi.testclient import TestClient
from travel_agent import flight_search as fs
import webapp


def query(**changes):
    return dict(dict(origin="北京",arrival="巴黎",back="里昂",start="2030-05-01",end="2030-05-07",
                adults=2,source="test",consent=True),**changes)


def fixture():
    def segment(a,b,start,end):
        return dict(origin=a,destination=b,departing_at=start,arriving_at=end,marketing_carrier={"iata_code":"XX"},
                    marketing_carrier_flight_number="123",stops=[],passengers=[
                        dict(passenger_id=p,cabin_class="economy",baggages=[dict(type="checked",quantity=1)])
                        for p in ["a","b"]])
    pek=dict(iata_code="PEK",iata_city_code="BJS",time_zone="Asia/Shanghai")
    cdg=dict(iata_code="CDG",iata_city_code="PAR",time_zone="Europe/Paris")
    lys=dict(iata_code="LYS",time_zone="Europe/Paris")
    return dict(live_mode=False,expires_at="2030-01-01T00:00:00Z",total_amount="4999.90",total_currency="CNY",
        passengers=[{"id":"a"},{"id":"b"}],slices=[
          dict(segments=[segment(pek,cdg,"2030-05-01T10:00:00","2030-05-01T16:00:00")]),
          dict(segments=[segment(lys,pek,"2030-05-07T12:00:00","2030-05-08T06:00:00")])])


class SearchTests(TestCase):
    def setUp(self):
        fs._cache.clear()
        fs._last=0
        self.addCleanup(fs._cache.clear)
        self.api=TestClient(webapp.app,headers={"x-travel":"1"})

    def call(self,offers,**changes):
        def handle(r):
            self.assertEqual(str(r.url).split("?")[0],fs.URL)
            self.assertEqual(json.loads(r.content)["data"]["slices"][0]["origin"],"BJS")
            return httpx.Response(201,json={"data":{"offers":offers,"live_mode":False}})
        with patch.dict("os.environ",{"TRAVEL_FLIGHTS":"test","DUFFEL_ACCESS_TOKEN":"duffel_test_SYNTHETIC"}):
            with httpx.Client(transport=httpx.MockTransport(handle)) as client:
                return fs.search(fs.Query(**query(**changes)),webapp.quotes,client)["days"][0]

    def test_provider(self):
        r=self.call([fixture(),fixture()])
        self.assertEqual(r["count"],1)
        offer=r["offers"][0]
        self.assertEqual(offer["duration"],1440)
        self.assertEqual(offer["average"],"2499.95")
        self.assertTrue(offer["bag"])
        self.assertNotIn("SYNTHETIC",str(r))
        self.assertTrue(self.call([],budget=100)["cached"])
        self.assertEqual(self.call([],budget=100)["count"],0)

    def test_bad_rows(self):
        broken=[]
        for key,value in [("partial",True),("expires_at","2000-01-01T00:00:00Z"),("live_mode",True),
                          ("total_amount","NaN"),("slices",[]),("passengers",[])]:
            broken.append(fixture()|{key:value})
        wrong=fixture()
        wrong["slices"][0]["segments"][0]["destination"]["iata_city_code"]="XXX"
        result=self.call(broken+[wrong,fixture()])
        self.assertEqual(result["rejected"],7)
        self.assertEqual(result["count"],1)

    def test_currency(self):
        self.assertEqual(self.call([fixture()|{"total_currency":"GBP"}],budget=10000)["count"],0)

    def test_unknown_bag(self):
        o=fixture()
        o["slices"][1]["segments"][0]["passengers"][0]["baggages"]=[]
        self.assertEqual(self.call([o],bag=True)["count"],0)

    def test_consent_and_limit(self):
        for args in (dict(consent=False),dict(radius=2),dict(adults=0),dict(end="2029-01-01"),dict(api_key="SYNTHETIC")):
            response=self.api.post("/api/flights/search",json=query(**args))
            self.assertEqual(response.status_code,422)
            self.assertNotIn("SYNTHETIC",response.text)

    def test_unavailable(self):
        with patch.object(fs,"mode",return_value="off"):
            r=self.api.post("/api/flights/search",json=query())
            self.assertEqual(r.status_code,503)
            self.assertNotIn("offers",r.text)

    def test_errors(self):
        with patch.dict("os.environ",{"TRAVEL_FLIGHTS":"test","DUFFEL_ACCESS_TOKEN":"duffel_test_SYNTHETIC"}):
            for code in [401,429,500]:
                fs._last=0
                with httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(code,text="SYNTHETIC"))) as client:
                    with self.assertRaises(fs.ProviderError) as e:
                        fs.search(fs.Query(**query()),webapp.quotes,client)
                    self.assertNotIn("SYNTHETIC",str(e.exception))

    def test_calendar(self):
        def local(**kwargs):
            params=query(start="2027-05-01",end="2027-05-07",source="local",radius=3,budget=6000,**kwargs)
            return self.api.post("/api/flights/search",json=params).json()
        result=local()
        self.assertEqual(result["source"],"sample")
        self.assertEqual([x["count"] for x in result["days"]],[0,0,0,2,0,0,0])
        self.assertEqual(result["days"][3]["offers"][0]["total"],"4700")
        self.assertEqual(local(fastest=True)["days"][3]["offers"][0]["total"],"5800")
        self.assertEqual(local(max_stops=0)["days"][3]["count"],1)

    def test_no_live_token_in_test_mode(self):
        with patch.dict("os.environ",{"TRAVEL_FLIGHTS":"test","DUFFEL_ACCESS_TOKEN":"duffel_live_SYNTHETIC"}):
            r=self.api.get("/api/flights/config")
            self.assertEqual(r.json()["mode"],"off")
            self.assertNotIn("SYNTHETIC",r.text)

    def test_timeout(self):
        def timeout(request):
            raise httpx.ReadTimeout("SYNTHETIC")
        with patch.dict("os.environ",{"TRAVEL_FLIGHTS":"test","DUFFEL_ACCESS_TOKEN":"duffel_test_SYNTHETIC"}):
            with httpx.Client(transport=httpx.MockTransport(timeout)) as client:
                with self.assertRaisesRegex(fs.ProviderError,"超时"):
                    fs.search(fs.Query(**query()),webapp.quotes,client)
