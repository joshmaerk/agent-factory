import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from app.settings import Settings
from app.models import ModelRegistry
from app.store import Store,Conflict
from app.worker import tick
from app import workflows as w,workflow_scheduler as sched,provider_profiles,websearch

class SchedulerTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Settings(str(Path(self.tmp.name)/"test.db"),"mock","deterministic-demo","","","test-token-not-a-real-secret")
        self.registry=ModelRegistry(self.s);self.store=Store(self.s.db);self.store.init()
        w.init(self.store);sched.init(self.store);provider_profiles.init(self.store);websearch.init(self.store)
        with patch.dict("os.environ",{"SEARCH_PROVIDER":"mock"},clear=True): self.providers=provider_profiles.Profiles()
        j=self.store.create("Test","Synthetic",self.s)
        for _ in range(6): tick(self.store,self.s)
        d=self.store.detail(j["id"]);self.store.review(d["id"],d["digest"],"approve","Reviewed")
        a=self.store.agents()[0]["id"]
        stage={"agent_id":a,"model_profile":"default","instruction":"Research","call_budget":1}
        self.t=w.create_template(self.store,self.registry,"Research",[stage,stage])
    def tearDown(self): self.tmp.cleanup()
    def create(self,max_runs=2):
        return sched.create(self.store,self.registry,self.providers,self.t["id"],"Synthetic","SYNTHETIC",15,max_runs,search_query="Synthetic search")
    def due(self,s):
        with self.store.connection(True) as db: db.execute("UPDATE workflow_schedules SET next_due=? WHERE id=?",(time.time()-1,s["id"]))
    def row(self): return sched.list_schedules(self.store)[0]
    def enable(self,s): sched.toggle(self.store,self.registry,self.providers,s["id"],True);self.due(s)
    def test_disabled_then_one_shared_research(self):
        s=self.create();self.due(s);self.assertFalse(sched.tick(self.store,self.registry,self.providers))
        self.enable(s);self.assertTrue(sched.tick(self.store,self.registry,self.providers))
        row=self.row();self.assertEqual(row["attempts"],1)
        r=w.detail(self.store,row["last_run_id"]);self.assertEqual(r["evidence"]["web"]["provider"],"mock")
        self.due(s);sched.tick(self.store,self.registry,self.providers)
        self.assertEqual(self.row()["attempts"],1)
        self.assertEqual(len(w.runs(self.store)),1)
    def test_maximum_attempts(self):
        s=self.create(1);self.enable(s);sched.tick(self.store,self.registry,self.providers)
        self.assertFalse(self.row()["enabled"])
        with self.assertRaises(Conflict): sched.toggle(self.store,self.registry,self.providers,s["id"],True)
    def test_profile_change_pauses(self):
        s=self.create();self.enable(s)
        self.providers.configure(self.store,{"embedding":"default","search":"offline"})
        sched.tick(self.store,self.registry,self.providers)
        self.assertFalse(self.row()["enabled"]);self.assertEqual(w.runs(self.store),[])
    def test_interrupted_no_retry(self):
        s=self.create();self.enable(s)
        with self.store.connection(True) as db: db.execute("UPDATE workflow_schedules SET lease='lost',lease_until=?,attempts=1 WHERE id=?",(time.time()-1,s["id"]))
        self.assertFalse(sched.tick(self.store,self.registry,self.providers))
        self.assertFalse(self.row()["enabled"]);self.assertEqual(self.row()["attempts"],1)
    def test_provider_failure_pauses(self):
        s=self.create();self.enable(s)
        with patch("app.websearch.search",side_effect=RuntimeError("secret not exposed")): sched.tick(self.store,self.registry,self.providers)
        self.assertFalse(self.row()["enabled"]);self.assertNotIn("secret",self.row()["last_error"])
        self.assertEqual(w.runs(self.store),[])

    def test_calendar_missed_occurrence_skipped(self):
        rule={"timezone":"Europe/Vienna","time":"08:00","weekdays":[0]}
        s=sched.create(self.store,self.registry,self.providers,self.t["id"],"Synthetic","SYNTHETIC",15,2,calendar_rule=rule)
        sched.toggle(self.store,self.registry,self.providers,s["id"],True)
        with self.store.connection(True) as db: db.execute("UPDATE workflow_schedules SET next_due=? WHERE id=?",(time.time()-600,s["id"]))
        self.assertTrue(sched.tick(self.store,self.registry,self.providers))
        self.assertEqual(self.row()["attempts"],0)
        self.assertEqual(self.row()["calendar_rule"],rule)
        self.assertIn("Missed",self.row()["last_error"])
        self.assertGreater(self.row()["next_due"],time.time())

    def test_stage_search_pinned_without_shared_query(self):
        stages=[{**self.t["stages"][0],"web_query":"Stage query"},self.t["stages"][1]]
        stages=[{k:v for k,v in x.items() if k in {"agent_id","model_profile","instruction","call_budget","web_query"}} for x in stages]
        t=w.create_template(self.store,self.registry,"Stage",stages)
        s=sched.create(self.store,self.registry,self.providers,t["id"],"Synthetic","SYNTHETIC",15,2)
        self.assertIn("search",s["pins"])
        self.enable(s);sched.tick(self.store,self.registry,self.providers)
        r=w.detail(self.store,self.row()["last_run_id"])
        self.assertEqual(r["evidence"]["stages"]["0"]["web"]["results"][0]["source"],"W101")
    def test_research_bound_and_missing_docs(self):
        with self.assertRaises(Conflict): w.research_plan([{"rag_query":"query"}],[],None)
        with self.assertRaises(Conflict): w.research_plan([{"rag_query":"a","web_query":"b"}]*3,["id"],"shared")
