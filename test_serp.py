import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import webapp
from travel_agent import serp_flights as sf

args=dict(origin="PEK",destination="CDG",start="2032-04-10",end="2032-04-17",consent=True)
def flight(a,b,d):
    return dict(flights=[dict(departure_airport=dict(id=a,time=d+" 09:30"),
        arrival_airport=dict(id=b,time=d+" 16:30"),travel_class="Economy",flight_number="XX 111")],price=4200)
out=flight("PEK","CDG",args["start"])
back=flight("CDG","PEK",args["end"])
def fake(params):
    data=dict(search_parameters=dict(currency="CNY", adults=params["adults"]))
    if "booking_token" in params:
        return dict(data,selected_flights=[out,back],booking_options=[
            dict(together=dict(book_with="Demo",price=4300)),
            dict(separate_tickets=True,together=dict(book_with="Ignore",price=5))])
    if "departure_token" in params:
        return dict(data,other_flights=[dict(back,booking_token="private-b")])
    return dict(data,best_flights=[dict(out,total_duration=750,departure_token="private-a"),
        dict(out,flights=[dict(out["flights"][0],flight_number="XX 222")],
             total_duration=650,price=4500,departure_token="private-fast")],
        price_insights=dict(typical_price_range=[4000,6000],lowest_price=4200))

class TestSerp(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(webapp.app,headers={"X-Travel":"1"})
        p=patch.multiple(sf,session_key="mock-secret",_cache={},_choices={},_remaining=6)
        p.start()
        self.addCleanup(p.stop)
        r=patch.object(sf,"request",side_effect=fake)
        self.req=r.start()
        self.addCleanup(r.stop)
    def post(self,**kw):
        response=self.client.post("/api/flights/serp",json=dict(args,**kw))
        self.assertNotIn("private-",response.text)
        self.assertNotIn("mock-secret",response.text)
        return response
    def test_chain(self):
        a=self.post().json()["rows"][0]["choice"]
        self.assertTrue(self.post().json()["cached"])
        b=self.post(choice=a).json()["rows"][0]["choice"]
        self.assertEqual(self.post(choice=b).json()["rows"],[dict(seller="Demo",price=4300)])
        self.assertEqual(self.req.call_count,3)
    def test_isolation(self):
        a=self.post().json()["rows"][0]["choice"]
        self.client.cookies.clear()
        self.assertEqual(self.post(choice=a).status_code,503)
        self.assertEqual(self.req.call_count,1)
    def test_denied(self):
        self.assertEqual(self.post(consent=False).status_code,422)
        sf.session_key=""
        self.assertEqual(self.post().status_code,503)
        self.req.assert_not_called()
    def test_quota(self):
        sf._remaining=1
        self.req.side_effect=TimeoutError("mock-secret")
        self.assertEqual(self.post().status_code,503)
        self.assertEqual(self.post().status_code,503)
        self.assertEqual(self.req.call_count,1)
    def test_mismatch(self):
        a=self.post().json()["rows"][0]["choice"]
        b=self.post(choice=a).json()["rows"][0]["choice"]
        self.req.side_effect=lambda p:dict(fake(p),selected_flights=[back,out])
        self.assertEqual(self.post(choice=b).status_code,503)

    def test_party_cache_and_chain(self):
        single=self.post().json()
        group=self.post(adults=2).json()
        self.assertEqual(single["insight"]["low"],4000)
        self.assertEqual(single["rows"][1]["duration"],650)
        self.assertIsNone(group["insight"])
        self.assertFalse(group["cached"])
        self.assertEqual(self.post(adults=2,choice=single["rows"][0]["choice"]).status_code,503)
        b=self.post(adults=2,choice=group["rows"][0]["choice"]).json()
        self.assertEqual(self.post(adults=2,choice=b["rows"][0]["choice"]).json()["stage"],2)
        self.assertEqual([c.args[0]["adults"] for c in self.req.call_args_list],[1,2,2,2])

    def test_party_validation(self):
        for value in (0,10,True,"2"):
            self.assertEqual(self.post(adults=value).status_code,422)
        self.req.assert_not_called()
        self.req.side_effect=lambda p:dict(fake(p),search_parameters=dict(currency="CNY"))
        self.assertEqual(self.post(adults=2).status_code,503)

    def test_all_candidates(self):
        self.req.side_effect=lambda p:dict(fake(p),best_flights=[
            dict(out,departure_token=str(i),price=4000+i,total_duration=600-i) for i in range(25)])
        rows=self.post().json()["rows"]
        self.assertEqual(len(rows),25)
        self.assertEqual(rows[-1]["duration"],576)

    def test_echo_validation(self):
        self.req.side_effect=lambda p:dict(fake(p),search_parameters=dict(currency="CNY",arrival_id="AMS"))
        self.assertEqual(self.post().status_code,503)
