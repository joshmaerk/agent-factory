import tempfile
import time
import unittest
from pathlib import Path
from dataclasses import replace
from app.settings import Settings
from app.models import ModelRegistry
from app.store import Store
from app import costs

class CostsTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Settings(str(Path(self.tmp.name)/"test.db"),"mock","deterministic-demo","","","test-token-not-a-real-secret")
        self.live=replace(self.s,profile_id="live",mode="openai-compatible",model="fixture",base_url="https://example.com/v1")
        self.registry=ModelRegistry(self.s,[self.live]);self.store=Store(self.s.db);self.store.init()
        self.now=time.time()
        self.rate={"profile":"live","reserve_cents":10,"input_micros":2000000,"output_micros":4000000}
    def tearDown(self): self.tmp.cleanup()
    def reserve(self,key,model=None,now=None):
        with self.store.connection(True) as db: return costs.reserve(db,model or self.live,key,"agent",self.now if now is None else now)
    def test_limit_no_refund_and_estimates(self):
        costs.configure(self.store,self.registry,True,20,[self.rate])
        self.assertTrue(self.reserve("one"));self.assertTrue(self.reserve("two"));self.assertFalse(self.reserve("three"))
        with self.store.connection(True) as db: costs.usage(db,"one",{"prompt_tokens":1000000,"completion_tokens":1000000})
        r=costs.report(self.store,self.registry,self.now)
        self.assertEqual(r["reserved_cents"],20);self.assertEqual(r["estimated_eur"],6);self.assertEqual(r["unknown_estimates"],1)
        self.assertTrue(self.reserve("next",now=self.now+86400))
    def test_unknown_attempt_fails_closed_when_enabled(self):
        self.assertTrue(self.reserve("unpriced"))
        costs.configure(self.store,self.registry,True,100,[self.rate])
        self.assertFalse(self.reserve("blocked"))
        self.assertEqual(costs.report(self.store,self.registry,self.now)["unknown_reservations"],1)
    def test_mock_never_reserved_and_missing_live_rate_blocked(self):
        costs.configure(self.store,self.registry,True,100,[])
        self.assertTrue(self.reserve("mock",self.s));self.assertFalse(self.reserve("live"))
        self.assertEqual(costs.report(self.store,self.registry,self.now)["rows"],[])
    def test_rate_snapshot_immutable(self):
        costs.configure(self.store,self.registry,False,0,[self.rate]);self.reserve("one")
        costs.configure(self.store,self.registry,False,0,[{**self.rate,"input_micros":9000000}])
        with self.store.connection(True) as db: costs.usage(db,"one",{"prompt_tokens":1000000,"completion_tokens":0})
        self.assertEqual(costs.report(self.store,self.registry,self.now)["estimated_eur"],2)
    def test_actual_claim_blocked_before_provider(self):
        costs.configure(self.store,self.registry,True,100,[])
        j=self.store.create("Test","Synthetic",self.live)
        self.assertIsNone(self.store.claim(self.registry))
        self.assertEqual(self.store.detail(j["id"])["status"],"blocked")
