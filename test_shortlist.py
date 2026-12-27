import unittest
from unittest.mock import patch
import test_web_mvp
from test_serp import sf, fake, args
from travel_agent.flight_intake import summarize


class SavedTests(unittest.TestCase):
    def setUp(self):
        case = self.case = test_web_mvp.WebTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.api = case.a
        self.path = case.path
        mock = patch.multiple(sf, session_key="mock-only", _choices={}, _cache={}, _remaining=6, request=fake)
        mock.start()
        self.addCleanup(mock.stop)
        q = dict(args, chat_id=case.chat["id"])
        for n in range(3):
            data=self.api.post("/api/flights/serp",json=q).json()
            if n<2:
                q["choice"]=data["rows"][0]["choice"]
        self.ref=data["rows"][0]["ref"]
        self.body=dict(version=0,fare=dict(action="save",ref=self.ref))

    def test_persist_and_compare(self):
        result=self.api.patch(self.path,json=self.body).json()
        self.assertEqual(result["savedFlights"][0]["price"],4300)
        self.assertEqual(result["trip"],self.case.chat["trip"])
        self.assertEqual(self.api.patch(self.path,json=self.body).status_code,409)
        self.case.chat=self.api.get(self.path).json()
        self.case.send("比较已保存的航班备选")
        self.assertIn("Demo",self.case.chat["messages"][-1]["answer"])
        self.assertEqual(sf._remaining,3)
        self.case.send("/reset")
        self.assertEqual(self.case.chat["savedFlights"],[])

    def test_untrusted(self):
        self.assertEqual(self.case.b.patch(self.path,json=self.body).status_code,404)
        chat=self.api.post("/api/chats").json()
        self.assertEqual(self.api.patch("/api/chats/"+chat["id"],json=self.body).status_code,409)
        self.body["fare"]["price"]=1
        self.assertEqual(self.api.patch(self.path,json=self.body).status_code,422)

    def test_expired(self):
        sf._cache.clear()
        self.assertEqual(self.api.patch(self.path,json=self.body).status_code,409)

    def test_compare_rules(self):
        a=self.api.patch(self.path,json=self.body).json()["savedFlights"][0]
        b=dict(a,price=5000,seller="Test")
        self.assertIn("相差 ¥700", summarize([a,b]))
        self.assertNotIn("相差 ¥",summarize([a,dict(b,legs=[["different"],["different"]])]))
        self.assertNotIn("相差 ¥",summarize([a,dict(b,received="2000-01-01T00:00:00Z")]))
        self.assertNotIn("相差 ¥",summarize([dict(a,adults=2),dict(b,adults=2)]))
