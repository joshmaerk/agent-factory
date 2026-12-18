import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from app.settings import Settings
from app.store import Store, Conflict
from app.fleet import create_schedule, set_enabled, enqueue_due, schedules, metrics
from app.worker import tick
from app.provider import generate

class FleetTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Settings(str(Path(self.tmp.name)/"test.db"),"mock","deterministic-demo","","","test-token-not-a-real-secret")
        self.store=Store(self.s.db);self.store.init()
        job=self.store.create("Test","Synthetic",self.s)
        for _ in range(6): self.assertTrue(tick(self.store,self.s))
        d=self.store.detail(job["id"])
        self.store.review(d["id"],d["digest"],"approve","Reviewed")
        self.a=self.store.agents()[0]
    def tearDown(self):
        self.tmp.cleanup()
    def schedule(self,limit=2):
        return create_schedule(self.store,self.s,"Briefing","Synthetic brief",self.a["id"],15,limit,2,"SYNTHETIC")
    def test_paused_by_default(self):
        key=self.schedule()
        self.assertEqual(schedules(self.store)[0]["enabled"],0)
        self.assertEqual(enqueue_due(self.store,self.s,now=9999999999),[])
        set_enabled(self.store,self.s,key,True,now=100)
        self.assertEqual(enqueue_due(self.store,self.s,now=999),[])
        self.assertEqual(len(enqueue_due(self.store,self.s,now=1000)),1)
        self.assertEqual(enqueue_due(self.store,self.s,now=1000),[])
    def test_open_job_skip_and_maximum(self):
        key=self.schedule()
        set_enabled(self.store,self.s,key,True,now=100)
        first=enqueue_due(self.store,self.s,now=1000)[0]
        self.assertEqual(enqueue_due(self.store,self.s,now=1900),[])
        self.store.cancel(first)
        self.assertEqual(len(enqueue_due(self.store,self.s,now=2800)),1)
        self.assertEqual(schedules(self.store)[0]["enabled"],0)
        with self.assertRaises(Conflict): set_enabled(self.store,self.s,key,True)
    def test_configuration_change_pauses(self):
        key=self.schedule()
        set_enabled(self.store,self.s,key,True,now=100)
        self.assertEqual(enqueue_due(self.store,replace(self.s,model="changed"),now=1000),[])
        self.assertEqual(schedules(self.store)[0]["enabled"],0)
    def test_metrics_and_unknown_usage(self):
        d=metrics(self.store)
        self.assertEqual((d["total"],d["agents"],d["reserved_calls"]),(1,1,0))
        self.assertIsNone(d["usage"][0]["prompt_tokens"])
    def test_usage_persisted(self):
        live=replace(self.s,mode="openai-compatible",model="test",base_url="https://example.com/v1")
        job=self.store.create("Live","Synthetic",live)
        r=self.store.claim(live)
        self.store.finish(r,output=generate(self.s,r),usage={"prompt_tokens":12,"completion_tokens":8})
        u=next(x for x in metrics(self.store)["usage"] if x["mode"]=="openai-compatible")
        self.assertEqual((u["reported_runs"],u["prompt_tokens"],u["completion_tokens"]),(1,12,8))
        self.assertEqual(self.store.detail(job["id"])["runs"][0]["prompt_tokens"],12)
    def test_limits(self):
        with self.assertRaises(Conflict):
            create_schedule(self.store,self.s,"X","Y",self.a["id"],14,2,2,"SYNTHETIC")
