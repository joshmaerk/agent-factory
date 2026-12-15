import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from app.settings import Settings
from app.store import Store, Conflict
from app.provider import generate, validate_output
from app.worker import tick
from app.catalog import FACTORY_PHASES, MAX_ATTEMPTS

class FactoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Settings(str(Path(self.tmp.name)/"test.db"),"mock","deterministic-demo","","","test-token-not-a-real-secret")
        self.store=Store(self.s.db)
        self.store.init()

    def tearDown(self):
        self.tmp.cleanup()

    def create(self):
        return self.store.create("Test","Synthetic report",self.s)

    def complete(self):
        j=self.create()
        for _ in FACTORY_PHASES:
            self.assertTrue(tick(self.store,self.s))
        return self.store.detail(j["id"])

    def test_pipeline_and_approval(self):
        j=self.complete()
        self.assertEqual(j["status"],"review")
        self.assertEqual(len(j["runs"]),6)
        self.assertEqual(sum(r["call_reservations"] for r in j["runs"]),0)
        self.assertEqual(self.store.agents(),[])
        self.store.review(j["id"],j["digest"],"approve","Manual review")
        a=self.store.agents()[0]
        self.assertEqual(a["mode"],"mock")
        task=self.store.create("Run","Synthetic task",self.s,a["id"])
        self.assertTrue(tick(self.store,self.s))
        self.assertEqual(self.store.detail(task["id"])["status"],"review")
        with self.assertRaises(Conflict):
            self.store.create("Live","Synthetic task",replace(self.s,mode="openai-compatible"),a["id"])

    def test_agent_activity_counts_and_focus(self):
        j=self.complete()
        self.store.review(j["id"],j["digest"],"approve","Manual review")
        a=self.store.agents()[0]
        self.assertEqual(self.store.agent_activity()[0]["focus_job_id"],None)
        job=self.store.create("Activity","Synthetic task",self.s,a["id"])
        activity=self.store.agent_activity()[0]
        self.assertEqual((activity["queued"],activity["review"],activity["focus_job_id"]),(1,0,job["id"]))
        self.assertTrue(tick(self.store,self.s))
        activity=self.store.agent_activity()[0]
        self.assertEqual((activity["queued"],activity["review"]),(0,1))
        detail=self.store.detail(job["id"])
        self.store.review(job["id"],detail["digest"],"approve","Manual review")
        self.assertIsNone(self.store.agent_activity()[0]["focus_job_id"])

    def test_activity_index_additive_migration_and_full_history(self):
        j=self.complete()
        self.store.review(j["id"],j["digest"],"approve","Manual review")
        a=self.store.agents()[0]
        old=self.store.create("Old active job","Synthetic task",self.s,a["id"])
        # Create newer closed jobs without model calls to exceed the capped jobs list.
        with self.store.connection(True) as db:
            for i in range(105):
                db.execute("""INSERT INTO jobs(id,title,requirement,kind,agent_id,mode,model,
                    fingerprint,skill_version,status,created,updated)
                    SELECT ?,title,requirement,kind,agent_id,mode,model,fingerprint,
                    skill_version,'approved',created+1,updated+1 FROM jobs WHERE id=?""",
                    (f"history-{i}",old["id"]))
            db.execute("DROP INDEX jobs_agent_activity")
        self.store.init()
        self.assertNotIn(old["id"],{row["id"] for row in self.store.jobs()})
        activity=self.store.agent_activity()[0]
        self.assertEqual((activity["queued"],activity["focus_job_id"]),(1,old["id"]))
        with self.store.connection() as db:
            plan=db.execute("EXPLAIN QUERY PLAN SELECT count(*) FROM jobs WHERE agent_id=? AND status='queued'",(a["id"],)).fetchall()
            self.assertTrue(any("jobs_agent_activity" in row["detail"] for row in plan),[dict(row) for row in plan])

    def test_review_hash_and_duplicate(self):
        j=self.complete()
        with self.assertRaises(Conflict):
            self.store.review(j["id"],"0"*64,"approve","Wrong hash")
        self.store.review(j["id"],j["digest"],"reject","Not acceptable")
        with self.assertRaises(Conflict):
            self.store.review(j["id"],j["digest"],"approve","Duplicate")
        self.assertEqual(self.store.agents(),[])

    def test_exclusive_claim_and_restart(self):
        j=self.create()
        a=self.store.claim(self.s,now=100)
        self.assertIsNone(self.store.claim(self.s,now=101))
        other=Store(self.s.db)
        other.init()
        self.assertIsNone(other.claim(self.s,now=102))
        other.finish(a,output=generate(self.s,a),now=103)
        b=other.claim(self.s,now=104)
        self.assertEqual(b["code"],"F02")
        self.assertEqual(b["job_id"],j["id"])

    def test_expired_lease(self):
        self.create()
        a=self.store.claim(self.s,now=100)
        self.assertIsNone(self.store.claim(self.s,now=281))
        b=self.store.claim(self.s,now=284)
        self.assertEqual(b["code"],"F01")
        with self.assertRaises(Conflict):
            self.store.finish(a,output=generate(self.s,a),now=285)
        self.store.finish(b,output=generate(self.s,b),now=285)

    def test_retry_limit(self):
        j=self.create()
        for i in range(MAX_ATTEMPTS):
            now=100+i*100
            run=self.store.claim(self.s,now=now)
            self.store.finish(run,error="Failure",now=now+1)
        self.assertEqual(self.store.detail(j["id"])["status"],"failed")
        self.assertIsNone(self.store.claim(self.s,now=1000))

    def test_blocker_stops_pipeline(self):
        j=self.create()
        run=self.store.claim(self.s)
        out=generate(self.s,run)
        out["blockers"]=["Needs review"]
        self.store.finish(run,output=out)
        self.assertEqual(self.store.detail(j["id"])["status"],"blocked")
        self.assertIsNone(self.store.claim(self.s))

    def test_changed_model_fails_closed(self):
        j=self.create()
        self.assertIsNone(self.store.claim(replace(self.s,model="changed")))
        self.assertEqual(self.store.detail(j["id"])["status"],"failed")

    def test_reject_extra_fields(self):
        with self.assertRaises(ValueError):
            validate_output({"summary":"x","content":"y","blockers":[],"tool_calls":[]},"RUN")

    def test_missing_candidate_rejected(self):
        with self.assertRaises(ValueError):
            validate_output({"summary":"x","content":"y","blockers":[]},"F06")

if __name__=="__main__":
    unittest.main()
