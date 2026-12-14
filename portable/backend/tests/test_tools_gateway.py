import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from app.settings import Settings
from app.store import Store,Conflict
from app.worker import tick
from app import tools_gateway as g

class GatewayTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Settings(str(Path(self.tmp.name)/"test.db"),"mock","deterministic-demo","","","test-token-not-a-real-secret")
        self.store=Store(self.s.db);self.store.init();g.init(self.store)
        j=self.store.create("Test","Synthetic",self.s)
        for _ in range(6): tick(self.store,self.s)
        d=self.store.detail(j["id"])
        self.store.review(d["id"],d["digest"],"approve","Reviewed")
        self.agent=self.store.agents()[0]["id"]
        self.r=g.ToolRegistry()
    def tearDown(self):
        self.tmp.cleanup()
    def allow(self,budget=2,enabled=True):
        return g.grant(self.store,self.r,self.agent,"text-stats",enabled,budget)
    def request(self):
        return g.request(self.store,self.r,self.agent,"text-stats","one two")
    def approve(self,c):
        return g.review(self.store,self.r,c["id"],c["digest"],"approve","Reviewed")
    def test_denied_default(self):
        with self.assertRaises(Conflict): self.request()
    def test_approval_and_budget(self):
        self.allow(1);c=self.request()
        self.assertIsNone(g.claim(self.store,self.r))
        self.approve(c)
        self.assertTrue(g.tick(self.store,self.r))
        self.assertEqual(g.get_call(self.store,c["id"])["status"],"done")
        self.assertIn('"words": 2',g.get_call(self.store,c["id"])["result"])
        self.assertEqual([x["event"] for x in reversed(g.events(self.store))],["requested","approve","reserved","completed"])
        self.allow(1,False);self.allow(1)
        with self.assertRaises(Conflict): self.request()
    def test_revocation_before_execution(self):
        self.allow();c=self.request();self.approve(c)
        self.allow(enabled=False)
        self.assertIsNone(g.claim(self.store,self.r))
        self.assertEqual(g.get_call(self.store,c["id"])["status"],"blocked")
        self.assertEqual(g.grants(self.store)[0]["used"],0)
    def test_digest_and_reject(self):
        self.allow();c=self.request()
        with self.assertRaises(Conflict): g.review(self.store,self.r,c["id"],"0"*64,"approve","Bad")
        g.review(self.store,self.r,c["id"],c["digest"],"reject","No")
        with self.assertRaises(Conflict): self.approve(c)
    def test_interruption_never_replayed(self):
        self.allow();c=self.request();self.approve(c)
        g.claim(self.store,self.r,now=100)
        self.assertIsNone(g.claim(self.store,self.r,now=221))
        self.assertEqual(g.get_call(self.store,c["id"])["status"],"unknown")
        with self.assertRaises(Conflict): g.finish(self.store,c["id"],result="late",now=222)
        self.assertEqual(g.grants(self.store)[0]["used"],1)
    def test_two_approved_calls_one_reservation(self):
        self.allow(1);a=self.request();b=self.request();self.approve(a);self.approve(b)
        g.tick(self.store,self.r);g.tick(self.store,self.r)
        self.assertEqual({g.get_call(self.store,x["id"])["status"] for x in (a,b)},{"done","blocked"})
        self.assertEqual(g.grants(self.store)[0]["used"],1)
