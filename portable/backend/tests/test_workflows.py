import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from app.settings import Settings
from app.models import ModelRegistry
from app.store import Store,Conflict
from app.worker import tick
from app import workflows as w

class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Settings(str(Path(self.tmp.name)/"test.db"),"mock","deterministic-demo","","","test-token-not-a-real-secret")
        self.registry=ModelRegistry(self.s,[replace(self.s,profile_id="other")])
        self.store=Store(self.s.db);self.store.init();w.init(self.store)
        self.agents=[]
        for name in ("Research","Review"):
            j=self.store.create(name,"Synthetic",self.s)
            for _ in range(6): self.assertTrue(tick(self.store,self.s))
            self.approve(j["id"])
            self.agents.append(next(a for a in self.store.agents() if a["job_id"]==j["id"]))
        self.stages=[{"agent_id":a["id"],"model_profile":p,"instruction":task,"call_budget":2}
            for a,p,task in zip(self.agents,("default","other"),("Research","Review findings"))]
    def tearDown(self):
        self.tmp.cleanup()
    def approve(self,jid,decision="approve"):
        d=self.store.detail(jid)
        return self.store.review(jid,d["digest"],decision,"Reviewed")
    def start(self):
        t=w.create_template(self.store,self.registry,"Briefing",self.stages)
        return w.start(self.store,self.registry,t["id"],"Synthetic objective","SYNTHETIC")
    def first(self,r):
        self.assertEqual(w.advance(self.store,self.registry),1)
        return w.detail(self.store,r["id"])["steps"][0]["job_id"]
    def test_sequential_approval_handoff_and_completion(self):
        r=self.start();j1=self.first(r)
        self.assertEqual(w.advance(self.store,self.registry),0)
        self.assertTrue(tick(self.store,self.registry))
        self.assertEqual(w.advance(self.store,self.registry),0)
        self.assertIsNone(w.detail(self.store,r["id"])["steps"][1]["job_id"])
        approved=self.approve(j1)
        self.assertEqual(w.advance(self.store,self.registry),1)
        d=w.detail(self.store,r["id"]);j2=d["steps"][1]["job_id"]
        child=self.store.detail(j2)
        self.assertEqual(child["model_profile"],"other")
        self.assertEqual(child["workflow_context"]["content"],approved["phases"][0]["output"]["content"])
        self.assertEqual(child["workflow_context"]["review_digest"],approved["review_digest"])
        self.assertTrue(tick(self.store,self.registry));self.approve(j2)
        self.assertEqual(w.advance(self.store,self.registry),1)
        self.assertEqual(w.detail(self.store,r["id"])["status"],"completed")
        self.assertEqual(w.advance(self.store,self.registry),0)
    def test_restart_no_duplicate(self):
        r=self.start();jid=self.first(r)
        other=Store(self.s.db);other.init();w.init(other)
        self.assertEqual(w.advance(other,self.registry),0)
        self.assertEqual(w.detail(other,r["id"])["steps"][0]["job_id"],jid)
    def test_rejection_stops(self):
        r=self.start();j=self.first(r);tick(self.store,self.registry);self.approve(j,"reject")
        w.advance(self.store,self.registry)
        d=w.detail(self.store,r["id"])
        self.assertEqual(d["status"],"stopped")
        self.assertIsNone(d["steps"][1]["job_id"])
    def test_cancel_stops_and_cancels_child(self):
        r=self.start();j=self.first(r)
        self.assertEqual(w.cancel(self.store,r["id"])["status"],"cancelled")
        self.assertEqual(self.store.detail(j)["status"],"cancelled")
        self.assertEqual(w.advance(self.store,self.registry),0)
    def test_cannot_cancel_running(self):
        r=self.start();self.first(r)
        self.store.claim(self.registry)
        with self.assertRaises(Conflict): w.cancel(self.store,r["id"])
    def test_missing_profile_stops_before_handoff(self):
        r=self.start();j=self.first(r);tick(self.store,self.registry);self.approve(j)
        w.advance(self.store,ModelRegistry(self.s))
        d=w.detail(self.store,r["id"])
        self.assertEqual(d["status"],"stopped")
        self.assertIsNone(d["steps"][1]["job_id"])
    def test_revision_and_stale_parent(self):
        t=w.create_template(self.store,self.registry,"A",self.stages)
        v=w.create_template(self.store,self.registry,"B",self.stages,t["id"])
        self.assertEqual((v["family_id"],v["version"],v["parent_id"]),(t["id"],2,t["id"]))
        with self.assertRaises(Conflict): w.create_template(self.store,self.registry,"C",self.stages,t["id"])
        self.assertEqual(w.start(self.store,self.registry,t["id"],"Old","SYNTHETIC")["template"]["version"],1)
    def test_stage_budget_and_mode(self):
        invalid=[{**self.stages[0],"call_budget":4},self.stages[1]]
        with self.assertRaises(Conflict): w.create_template(self.store,self.registry,"X",invalid)
        live=replace(self.s,profile_id="live",mode="openai-compatible",model="test",base_url="https://example.com/v1")
        with self.assertRaises(Conflict):
            w.create_template(self.store,ModelRegistry(self.s,[live]),"X",[self.stages[0],{**self.stages[1],"model_profile":"live"}])
    def test_no_unapproved_output_in_next_job(self):
        r=self.start();j=self.first(r);tick(self.store,self.registry)
        self.assertEqual(w.advance(self.store,self.registry),0)
        self.assertIsNone(w.detail(self.store,r["id"])["steps"][1]["job_id"])

    def test_auto_intermediate_and_manual_final(self):
        stages=[{**self.stages[0],"auto_checks":[{"operator":"contains","text":"DEMO"}]},self.stages[1]]
        t=w.create_template(self.store,self.registry,"Auto",stages)
        r=w.start(self.store,self.registry,t["id"],"Synthetic","SYNTHETIC")
        j=self.first(r);tick(self.store,self.registry)
        self.assertEqual(w.advance(self.store,self.registry),1)
        self.assertTrue(self.store.detail(j)["review_note"].startswith("AUTO:"))
        j2=w.detail(self.store,r["id"])["steps"][1]["job_id"]
        tick(self.store,self.registry)
        self.assertEqual(w.advance(self.store,self.registry),0)
        self.assertEqual(self.store.detail(j2)["status"],"review")
    def test_failed_rule_requires_review(self):
        t=w.create_template(self.store,self.registry,"Auto",[{**self.stages[0],"auto_checks":[{"operator":"not_contains","text":"DEMO"}]},self.stages[1]])
        r=w.start(self.store,self.registry,t["id"],"Synthetic","SYNTHETIC");j=self.first(r);tick(self.store,self.registry)
        self.assertEqual(w.advance(self.store,self.registry),0)
        self.assertEqual(self.store.detail(j)["status"],"review")
    def test_final_auto_denied(self):
        with self.assertRaises(Conflict):
            w.create_template(self.store,self.registry,"Auto",[self.stages[0],{**self.stages[1],"auto_checks":[{"operator":"contains","text":"DEMO"}]}])

    def diamond(self):
        stages=[{**self.stages[0],"depends_on":[]},{**self.stages[1],"depends_on":[]},
                {**self.stages[0],"depends_on":[0,1]}]
        t=w.create_template(self.store,self.registry,"Diamond",stages)
        return w.start(self.store,self.registry,t["id"],"Synthetic","SYNTHETIC")
    def test_dag_join_waits_for_both_and_pins_evidence(self):
        r=self.diamond()
        self.assertEqual(w.advance(self.store,self.registry),2)
        d=w.detail(self.store,r["id"]);ids=[s["job_id"] for s in d["steps"][:2]]
        self.assertEqual(w.advance(self.store,self.registry),0)
        tick(self.store,self.registry)
        first=next(j for j in ids if self.store.detail(j)["status"]=="review")
        self.approve(first)
        self.assertEqual(w.advance(self.store,self.registry),0)
        tick(self.store,self.registry)
        self.approve(next(j for j in ids if j!=first))
        self.assertEqual(w.advance(self.store,self.registry),1)
        final=w.detail(self.store,r["id"])["steps"][2]["job_id"]
        context=self.store.detail(final)["workflow_context"]["sources"]
        self.assertEqual([x["source_job_id"] for x in context],ids)
        self.assertEqual([x["review_digest"] for x in context],[self.store.detail(j)["review_digest"] for j in ids])
        tick(self.store,self.registry);self.approve(final)
        w.advance(self.store,self.registry)
        self.assertEqual(w.detail(self.store,r["id"])["status"],"completed")
    def test_dag_rejection_cancels_queued_sibling(self):
        r=self.diamond();w.advance(self.store,self.registry)
        ids=[s["job_id"] for s in w.detail(self.store,r["id"])["steps"][:2]]
        tick(self.store,self.registry)
        first=next(j for j in ids if self.store.detail(j)["status"]=="review")
        self.approve(first,"reject");w.advance(self.store,self.registry)
        self.assertEqual(w.detail(self.store,r["id"])["status"],"stopped")
        self.assertEqual(self.store.detail(next(j for j in ids if j!=first))["status"],"cancelled")
        self.assertFalse(tick(self.store,self.registry))
    def test_invalid_graphs(self):
        for deps in ([[],[1]],[[],[]],[[],[0,0]],[[1],[0]]):
            with self.subTest(deps=deps),self.assertRaises(Conflict):
                w.create_template(self.store,self.registry,"Invalid",[{**s,"depends_on":d} for s,d in zip(self.stages,deps)])
    def test_dag_restart_idempotent(self):
        r=self.diamond();w.advance(self.store,self.registry)
        ids=[s["job_id"] for s in w.detail(self.store,r["id"])["steps"]]
        other=Store(self.s.db);other.init();w.init(other)
        self.assertEqual(w.advance(other,self.registry),0)
        self.assertEqual([s["job_id"] for s in w.detail(other,r["id"])["steps"]],ids)

    def delegation(self):
        j=self.store.create("Specialist","Synthetic",self.s)
        for _ in range(6): self.assertTrue(tick(self.store,self.s))
        self.approve(j["id"])
        specialist=next(a for a in self.store.agents() if a["job_id"]==j["id"])
        choices=[specialist["id"],self.agents[1]["id"]]
        stages=[self.stages[0],{**self.stages[1],"delegate_agents":choices}]
        template=w.create_template(self.store,self.registry,"Delegation",stages)
        run=w.start(self.store,self.registry,template["id"],"Synthetic","SYNTHETIC")
        return run,choices
    def test_delegation_chooses_allowlisted_agent(self):
        r,choices=self.delegation();self.first(r)
        self.assertTrue(tick(self.store,self.registry))
        self.assertEqual(w.advance(self.store,self.registry),1)
        d=w.detail(self.store,r["id"])
        self.assertEqual(d["steps"][0]["status"],"approved")
        self.assertEqual(d["steps"][1]["selected_agent_id"],choices[0])
        self.assertTrue(tick(self.store,self.registry))
        self.assertEqual(w.advance(self.store,self.registry),0)
        self.assertEqual(w.detail(self.store,r["id"])["steps"][1]["status"],"review")
    def test_delegation_invalid_decision_stops(self):
        r,choices=self.delegation();self.first(r)
        run=self.store.claim(self.registry)
        self.assertTrue(run["is_supervisor"])
        self.store.finish(run,output={"summary":"DELEGATE:99","content":"Invalid","blockers":[]})
        w.advance(self.store,self.registry)
        d=w.detail(self.store,r["id"])
        self.assertEqual(d["status"],"stopped")
        self.assertIsNone(d["steps"][1]["job_id"])
    def test_supervisor_cannot_delegate_to_self(self):
        with self.assertRaises(Conflict):
            w.create_template(self.store,self.registry,"Invalid",[self.stages[0],{**self.stages[1],"delegate_agents":[a["id"] for a in self.agents]}])
