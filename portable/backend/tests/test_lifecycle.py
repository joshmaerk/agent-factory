import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from app.settings import Settings
from app.store import Store,Conflict
from app.provider import generate
from app.worker import tick
from app.lifecycle import parse_skill

SKILL="---\nname: reporting\ndescription: Report drafting\n---\nUse clear headings."

class LifecycleTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Settings(str(Path(self.tmp.name)/"test.db"),"mock","deterministic-demo","","","test-token-not-a-real-secret")
        self.store=Store(self.s.db);self.store.init()
    def tearDown(self):
        self.tmp.cleanup()
    def design(self,**kwargs):
        j=self.store.create("Test","Synthetic task",self.s,**kwargs)
        for _ in range(6):
            self.assertTrue(tick(self.store,self.s))
        return self.store.detail(j["id"])
    def approve(self,j):
        self.store.review(j["id"],j["digest"],"approve","Reviewed")
        return next(a for a in self.store.agents() if a["job_id"]==j["id"])
    def test_revision_and_stale_parent(self):
        a=self.approve(self.design())
        j=self.design(source_agent_id=a["id"])
        other=self.design(source_agent_id=a["id"])
        b=self.approve(j)
        self.assertEqual((b["version"],b["parent_id"],b["family_id"]),(2,a["id"],a["id"]))
        with self.assertRaises(Conflict): self.approve(other)
        with self.assertRaises(Conflict): self.design(source_agent_id=a["id"])
        old=self.store.create("Old","Synthetic",self.s,agent_id=a["id"])
        self.assertTrue(tick(self.store,self.s))
        self.assertEqual(self.store.detail(old["id"])["status"],"review")
    def test_skill_immutability_and_pin(self):
        a=self.store.import_skill(SKILL)
        self.assertEqual(self.store.import_skill(SKILL)["id"],a["id"])
        b=self.store.import_skill(SKILL+"\nAdd sources.")
        self.assertEqual(b["version"],2)
        j=self.store.create("Design","Synthetic",self.s,skill_ids=[a["id"]])
        run=self.store.claim(self.s)
        self.assertEqual(run["custom_skills"][0]["body"],"Use clear headings.")
        self.assertEqual(self.store.detail(j["id"])["skills"][0]["version"],1)
        with self.assertRaises(ValueError): parse_skill(SKILL.replace("description:","tools:"))
    def test_literal_evaluation_pass_and_fail(self):
        a=self.approve(self.design())
        for text,expected in [("DEMO","review"),("not-present-987","blocked")]:
            j=self.store.create("Run","Synthetic",self.s,a["id"],criteria=[{"operator":"contains","text":text}])
            self.assertTrue(tick(self.store,self.s))
            result=self.store.detail(j["id"])
            self.assertEqual(result["status"],expected)
            self.assertEqual(result["evaluation"][0]["passed"],expected=="review")
            self.assertEqual(result["evaluation"][0]["evidence_mode"],"mock")
            if expected=="blocked":
                with self.assertRaises(Conflict): self.store.review(j["id"],"0"*64,"approve","No")
    def test_call_budget(self):
        live=replace(self.s,mode="openai-compatible",model="test",base_url="https://example.com/v1")
        j=self.store.create("Budget","Synthetic",live,call_budget=1)
        r=self.store.claim(live,now=100)
        self.store.finish(r,output=generate(self.s,r),now=101)
        self.assertIsNone(self.store.claim(live,now=102))
        d=self.store.detail(j["id"])
        self.assertEqual((d["status"],d["reserved_calls"]),("blocked",1))
    def test_cancel_does_not_interrupt_running(self):
        j=self.store.create("Cancel","Synthetic",self.s)
        r=self.store.claim(self.s)
        with self.assertRaises(Conflict): self.store.cancel(j["id"])
        self.store.finish(r,output=generate(self.s,r))
        self.assertEqual(self.store.cancel(j["id"])["status"],"cancelled")
        self.assertIsNone(self.store.claim(self.s))
    def test_restart_migration_idempotence(self):
        a=self.approve(self.design())
        Store(self.s.db).init()
        self.assertEqual(self.store.agents()[0]["family_id"],a["id"])
