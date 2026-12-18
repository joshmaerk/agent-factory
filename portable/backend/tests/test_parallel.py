import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor,wait
from pathlib import Path
from unittest.mock import patch
from app.settings import Settings,model_concurrency
from app.models import ModelRegistry
from app.store import Store
from app.provider import generate
from app.worker import fill_slots,tick
from app import workflows

class ParallelTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Settings(str(Path(self.tmp.name)/"test.db"),"mock","deterministic-demo","","","test-token-not-a-real-secret")
        self.registry=ModelRegistry(self.s);self.store=Store(self.s.db);self.store.init();workflows.init(self.store)
    def tearDown(self): self.tmp.cleanup()
    def test_atomic_cap_and_unique_claim(self):
        jobs=[self.store.create("Test "+str(i),"Synthetic",self.s) for i in range(3)]
        with ThreadPoolExecutor(max_workers=3) as pool:
            claims=list(pool.map(lambda _:self.store.claim(self.registry,max_active=2),range(3)))
        active=[c for c in claims if c]
        self.assertEqual(len(active),2)
        self.assertEqual(len({c["job_id"] for c in active}),2)
        for c in active:self.store.finish(c,output=generate(self.s,c))
    def test_two_model_tasks_overlap(self):
        jobs=[self.store.create("Test "+str(i),"Synthetic",self.s) for i in range(2)]
        barrier=threading.Barrier(2,timeout=5)
        def model(settings,run,usage):
            barrier.wait()
            return generate(settings,run,usage)
        with patch("app.worker.generate",side_effect=model),ThreadPoolExecutor(max_workers=2) as pool:
            pending=set()
            self.assertTrue(fill_slots(self.store,self.registry,pool,pending,2))
            done,_=wait(pending,timeout=10)
            self.assertEqual(len(done),2)
            for future in done:future.result()
        for j in jobs:self.assertEqual(self.store.detail(j["id"])["phases"][0]["status"],"done")
    def test_inflight_sibling_discarded_after_rejection(self):
        j=self.store.create("Agent","Synthetic",self.s)
        for _ in range(6):tick(self.store,self.s)
        d=self.store.detail(j["id"]);self.store.review(d["id"],d["digest"],"approve","Reviewed")
        a=self.store.agents()[0]["id"]
        stage={"agent_id":a,"model_profile":"default","instruction":"Research","call_budget":1}
        t=workflows.create_template(self.store,self.registry,"Parallel",[{**stage,"depends_on":[]},{**stage,"depends_on":[]},{**stage,"depends_on":[0,1]}])
        r=workflows.start(self.store,self.registry,t["id"],"Synthetic","SYNTHETIC")
        workflows.advance(self.store,self.registry)
        first=self.store.claim(self.registry,max_active=2);second=self.store.claim(self.registry,max_active=2)
        self.store.finish(first,output=generate(self.s,first))
        d=self.store.detail(first["job_id"]);self.store.review(d["id"],d["digest"],"reject","Rejected")
        workflows.advance(self.store,self.registry)
        self.store.finish(second,output=generate(self.s,second))
        self.assertEqual(self.store.detail(second["job_id"])["status"],"cancelled")
        self.assertEqual(workflows.detail(self.store,r["id"])["status"],"stopped")
    def test_concurrency_setting_bounds(self):
        with patch.dict("os.environ",{"FACTORY_MODEL_CONCURRENCY":"3"}):self.assertEqual(model_concurrency(),3)
        with patch.dict("os.environ",{"FACTORY_MODEL_CONCURRENCY":"4"}),self.assertRaises(ValueError):model_concurrency()
