import tempfile
import unittest
from pathlib import Path
from app.settings import Settings
from app.models import ModelRegistry
from app.store import Store,Conflict
from app.worker import tick
from app import quality,engineering

class EngineeringTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Settings(str(Path(self.tmp.name)/"test.db"),"mock","deterministic-demo","","","test-token-not-a-real-secret")
        self.store=Store(self.s.db);self.store.init();quality.init(self.store);engineering.init(self.store)
        j=self.store.create("Test","Synthetic",self.s)
        for _ in range(6): tick(self.store,self.s)
        d=self.store.detail(j["id"]);self.store.review(d["id"],d["digest"],"approve","Reviewed")
        self.agent=self.store.agents()[0]["id"]
        self.skill=self.store.import_skill("---\nname: example\ndescription: Example\n---\nText instructions")["id"]
        self.job=self.store.create("Regression","Synthetic",self.s,agent_id=self.agent,skill_ids=[self.skill])
        tick(self.store,self.s)
        self.suite=quality.add_suite(self.store,"Test",[{"operator":"contains","text":"DEMO"}],"")
        self.q=quality.start(self.store,self.s,self.suite["id"],self.job["id"],False)
    def tearDown(self): self.tmp.cleanup()
    def approve_job(self):
        j=self.store.detail(self.job["id"])
        self.store.review(j["id"],j["digest"],"approve","Regression reviewed")
    def create(self,skills=None,classification="SYNTHETIC",evidence=None):
        return engineering.create(self.store,self.agent,evidence or self.q["id"],[self.skill] if skills is None else skills,"Test change",classification)
    def test_release_review_and_export(self):
        self.approve_job();r=self.create()
        with self.assertRaises(Conflict): engineering.package(self.store,r["id"])
        with self.assertRaises(Conflict): engineering.review(self.store,r["id"],"0"*64,"approve","Bad")
        engineering.review(self.store,r["id"],r["digest"],"approve","Reviewed")
        p=engineering.package(self.store,r["id"])
        self.assertEqual(p["sha256"],r["digest"])
        self.assertEqual(p["snapshot"]["skills"][0]["id"],self.skill)
        self.assertNotIn("output",p["snapshot"]["evidence"])
        self.assertEqual(p["snapshot"]["agent"]["mode"],"mock")
        with self.assertRaises(Conflict): engineering.review(self.store,r["id"],r["digest"],"reject","Late")
    def test_unapproved_job_denied(self):
        with self.assertRaises(Conflict): self.create()
    def test_exact_skill_versions(self):
        self.approve_job()
        with self.assertRaises(Conflict): self.create([])
    def test_failed_checks_denied(self):
        self.approve_job()
        s=quality.add_suite(self.store,"Fail",[{"operator":"not_contains","text":"DEMO"}],"")
        q=quality.start(self.store,self.s,s["id"],self.job["id"],False)
        with self.assertRaises(Conflict): self.create(evidence=q["id"])
    def test_mock_cannot_be_public(self):
        self.approve_job()
        with self.assertRaises(Conflict): self.create(classification="PUBLIC")
    def test_reject_never_exports(self):
        self.approve_job();r=self.create()
        engineering.review(self.store,r["id"],r["digest"],"reject","Not ready")
        with self.assertRaises(Conflict): engineering.package(self.store,r["id"])
