import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from app.settings import Settings
from app.models import ModelRegistry
from app.store import Store,Conflict
from app.worker import tick
from app import routing,websearch,quality
from app.vector_index import Embedder

class RoutingQualityTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Settings(str(Path(self.tmp.name)/"test.db"),"mock","deterministic-demo","","","test-token-not-a-real-secret")
        self.extra=replace(self.s,profile_id="alternate")
        self.registry=ModelRegistry(self.s,[self.extra])
        self.store=Store(self.s.db);self.store.init()
        routing.init(self.store);websearch.init(self.store);quality.init(self.store)
        j=self.store.create("Test","Synthetic",self.s)
        for _ in range(6): tick(self.store,self.s)
        d=self.store.detail(j["id"])
        self.store.review(d["id"],d["digest"],"approve","Reviewed")
        self.agent=self.store.agents()[0]["id"]
    def tearDown(self): self.tmp.cleanup()
    def test_role_defaults_override_and_persistence(self):
        self.assertEqual(routing.select(self.store,self.registry,"search").profile_id,"default")
        r=routing.routes(self.store);r["search"]="alternate";r["evaluation"]="alternate"
        routing.configure(self.store,self.registry,r)
        self.assertEqual(routing.select(Store(self.s.db),self.registry,"search").profile_id,"alternate")
        self.assertEqual(routing.select(self.store,self.registry,"search","default").profile_id,"default")
        with self.assertRaises(KeyError): routing.select(self.store,ModelRegistry(self.s),"search")
        with self.assertRaises(Conflict): routing.configure(self.store,self.registry,{"agent":"default"})
    def test_search_mock_snapshot(self):
        with patch.dict(os.environ,{"SEARCH_PROVIDER":"mock"}):
            result=websearch.search(self.store,"Synthetic query")
        self.assertEqual(websearch.get(self.store,result["id"]),result)
        j=self.store.create("Search","Synthetic query",self.extra,agent_id=self.agent,web_context=result)
        self.assertTrue(tick(self.store,self.registry))
        d=self.store.detail(j["id"])
        self.assertEqual(d["web_context"]["provider"],"mock")
        self.assertIn("[W1]",d["phases"][0]["output"]["content"])
        self.assertEqual(d["model_profile"],"alternate")
    def test_disabled_search(self):
        with patch.dict(os.environ,{"SEARCH_PROVIDER":"disabled"}):
            with self.assertRaises(Conflict): websearch.search(self.store,"Synthetic")
    def test_brave_normalization_and_url_filter(self):
        fixture={"web":{"results":[{"title":"Test","url":"https://example.com","description":"Example"},{"url":"javascript:alert(1)"}]}}
        with patch.dict(os.environ,{"SEARCH_PROVIDER":"brave","SEARCH_API_KEY":"synthetic-fixture"}),patch("app.websearch.request",return_value=fixture) as request:
            r=websearch.search(self.store,"public query")
            self.assertEqual(len(r["results"]),1)
            self.assertEqual(r["results"][0]["source"],"W1")
            self.assertIn("api.search.brave.com",request.call_args.args[0])
            self.assertNotIn("synthetic-fixture",str(r))
    def test_quality_results_and_mock_judge(self):
        j=self.store.create("Agent run","Synthetic",self.s,agent_id=self.agent)
        tick(self.store,self.s)
        suite=quality.add_suite(self.store,"Regression",[{"operator":"contains","text":"DEMO"},{"operator":"not_contains","text":"DEMO"}],"Review")
        r=quality.start(self.store,self.extra,suite["id"],j["id"],True)
        self.assertEqual([x["passed"] for x in r["checks"]],[True,False])
        self.assertTrue(quality.tick(self.store,self.registry))
        r=quality.runs(self.store)[0]
        self.assertEqual(r["status"],"done")
        self.assertIsNone(r["judge"]["score"])
        self.assertEqual(r["reserved"],0)
        self.assertEqual(self.store.detail(j["id"])["status"],"review")
    def test_judge_profile_removed(self):
        j=self.store.create("Run","Synthetic",self.s,agent_id=self.agent);tick(self.store,self.s)
        suite=quality.add_suite(self.store,"Test",[{"operator":"contains","text":"DEMO"}],"")
        quality.start(self.store,self.extra,suite["id"],j["id"],True)
        quality.tick(self.store,ModelRegistry(self.s))
        self.assertEqual(quality.runs(self.store)[0]["status"],"failed")
    def test_compatible_embedding_order_and_endpoint_identity(self):
        env={"RAG_EMBEDDING_MODE":"openai-compatible","RAG_EMBEDDING_MODEL":"fixture","RAG_EMBEDDING_BASE_URL":"https://example.com/v1","RAG_EMBEDDING_API_KEY":"synthetic-fixture"}
        with patch.dict(os.environ,env),patch("app.vector_index.request",return_value={"data":[{"index":1,"embedding":[0.,1.]},{"index":0,"embedding":[1.,0.]}]}) as request:
            e=Embedder()
            self.assertEqual(e.vectors(["first","second"]),[[1.,0.],[0.,1.]])
            self.assertEqual(request.call_args.args[0],"https://example.com/v1/embeddings")
            self.assertNotIn("synthetic-fixture",e.identity)
        with patch.dict(os.environ,{**env,"RAG_EMBEDDING_BASE_URL":"http://example.com/v1"}):
            with self.assertRaises(ValueError): Embedder()

    def test_native_search_requires_tool_and_citations(self):
        fixture={"status":"completed","output":[{"type":"web_search_call","action":{"type":"search"}},
            {"type":"message","content":[{"type":"output_text","text":"Synthetic result.","annotations":[
                {"type":"url_citation","url":"https://example.com","title":"Fixture","start_index":0,"end_index":16}]}]}]}
        env={"SEARCH_PROVIDER":"openai-web","SEARCH_MODEL":"fixture","SEARCH_API_KEY":"synthetic-fixture"}
        with patch.dict(os.environ,env),patch("app.websearch.request",return_value=fixture) as request:
            r=websearch.search(self.store,"public query")
            self.assertEqual(r["results"][0]["url"],"https://example.com")
            self.assertEqual(websearch.get(self.store,r["id"])["search_model"],"fixture")
            self.assertIn("kein Originalzitat",r["results"][0]["snippet"])
            body=request.call_args.args[2]
            self.assertEqual(body["model"],"fixture")
            self.assertEqual(body["max_tool_calls"],2)
            self.assertFalse(body["store"])
        with patch.dict(os.environ,env),patch("app.websearch.request",return_value={"status":"completed","output":[]}):
            with self.assertRaises(ValueError): websearch.search(self.store,"public query")
