import unittest, tempfile, json, time
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import webapp as w

class WebTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=patch.object(w,'DB',str(Path(tmp.name)/'db.sqlite'))
        db.start()
        self.addCleanup(db.stop)
        w.sql("CREATE TABLE chats(id TEXT PRIMARY KEY,owner TEXT,title TEXT,stamp REAL,version INTEGER,body TEXT)",write=True)
        self.a=TestClient(w.app,headers={"x-travel":"1"})
        self.b=TestClient(w.app,headers={"x-travel":"1"})
        self.chat=self.a.post('/api/chats').json()
        self.path='/api/chats/'+self.chat["id"]

    def send(self,q,**extra):
        r=self.a.post(self.path+"/turn",json=dict(text=q,version=self.chat["version"],**extra))
        self.assertEqual(r.status_code,200)
        events=[json.loads(line[6:]) for line in r.text.splitlines() if line]
        if "done" in events[-1]: self.chat=events[-1]["done"]
        return events

    def test_isolation(self):
        self.assertEqual(self.b.get(self.path).status_code,404)
        self.assertEqual(self.b.delete(self.path).status_code,404)
        self.assertEqual(self.a.post('/api/chats',headers={"Origin":"https://invalid.test"}).status_code,403)
        self.assertEqual(self.a.get('/api/capabilities/map').json()["status"],"not_available")
        self.assertEqual(self.a.delete(self.path).status_code,200)
        self.assertEqual(self.a.get(self.path).status_code,404)

    def test_profile_and_history(self):
        self.send("从北京出发去法国旅游7天，2人，预算20000元")
        old=self.chat
        self.assertTrue(old["missing"])
        self.chat=self.a.patch(self.path,json={"version":old["version"],"fields":{"budget_cny":"19000"}}).json()
        self.assertEqual(self.chat["profile"],old["profile"])
        self.assertEqual(self.chat["trip"],old["trip"]|{"budget_cny":"19000"})
        self.assertEqual(self.a.patch(self.path,json={"version":old["version"]}).status_code,409)
        self.send('/flights 北京 巴黎 里昂 2027-05-01 2027-05-07 2 6000')
        self.assertEqual(self.chat["trip"]["destinations"],["FR"])
        self.assertIn("4700",self.chat["messages"][-1]["answer"])
        self.assertEqual(self.a.get(self.path).json(),self.chat)
        self.assertFalse(self.a.post('/api/chats').json()["messages"])

    def test_restore(self):
        q="/route 去法国旅游7天；城市=巴黎、里昂"
        self.send(q)
        route=self.chat["route"]
        self.send(q,retry=True)
        self.assertEqual(len(self.chat["messages"]),1)
        self.send("/edit 节奏=轻松")
        self.send("/undo")
        self.assertEqual(self.chat["route"],route)
        self.assertEqual(self.a.patch(self.path,json={"version":self.chat["version"],"fields":{"passport":"其他"}}).status_code,200)

    def test_failure_and_trace(self):
        with patch.object(w.VisaService,"reply",side_effect=RuntimeError("PRIVATE_SENTINEL")):
            events=self.send("测试")
            self.assertIn("error",events[-1])
            self.assertNotIn("PRIVATE_SENTINEL",str(events))
        self.send("法国旅游签证")
        self.assertNotIn("passport",str(self.chat["messages"][-1]["trace"].get("events")))
        self.assertNotIn("API_KEY",str(self.chat))

    def test_timeout(self):
        with patch.object(w,"TIMEOUT",0):
            self.assertIn("超时",self.send("法国旅游签证")[-1]["error"])
        self.assertEqual(self.a.get(self.path).json()["version"],0)
