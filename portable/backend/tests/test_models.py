import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from app.settings import Settings
from app.models import ModelRegistry
from app.store import Store
from app.worker import tick
from app.fleet import create_schedule, set_enabled, enqueue_due, schedules

class ModelRegistryTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.default=Settings(str(Path(self.tmp.name)/"test.db"),"mock","deterministic-demo","","","test-token-not-a-real-secret")
        self.extra=replace(self.default,profile_id="other")
        self.registry=ModelRegistry(self.default,[self.extra])
        self.store=Store(self.default.db);self.store.init()
    def tearDown(self):
        self.tmp.cleanup()
    def test_selected_profile_runs(self):
        job=self.store.create("Test","Synthetic",self.extra)
        for _ in range(6): self.assertTrue(tick(self.store,self.registry))
        result=self.store.detail(job["id"])
        self.assertEqual((result["status"],result["model_profile"]),("review","other"))
    def test_removed_profile_fails_closed(self):
        job=self.store.create("Test","Synthetic",self.extra)
        self.assertFalse(tick(self.store,self.default))
        self.assertEqual(self.store.detail(job["id"])["status"],"failed")
    def test_schedule_profile_pinned(self):
        job=self.store.create("Test","Synthetic",self.extra)
        for _ in range(6): tick(self.store,self.registry)
        result=self.store.detail(job["id"])
        self.store.review(job["id"],result["digest"],"approve","Reviewed")
        agent=self.store.agents()[0]
        sid=create_schedule(self.store,self.extra,"Daily","Synthetic",agent["id"],15,2,2,"SYNTHETIC")
        set_enabled(self.store,self.registry,sid,True,now=100)
        jid=enqueue_due(self.store,self.registry,now=1000)[0]
        self.assertEqual(self.store.detail(jid)["model_profile"],"other")
        self.assertEqual(schedules(self.store)[0]["model_profile"],"other")
    def test_credentials_worker_only(self):
        data=[{"id":"cloud","mode":"openai-compatible","model":"test","base_url":"https://example.com/v1","key_required":True}]
        with patch.dict(os.environ,{"MODEL_PROFILES_JSON":json.dumps(data),"MODEL_PROFILE_KEYS_JSON":'{"cloud":"synthetic-fixture"}'}):
            api=ModelRegistry.load(self.default)
            worker=ModelRegistry.load(self.default,require_keys=True)
            self.assertEqual(api.get("cloud").api_key,"")
            self.assertEqual(worker.get("cloud").api_key,"synthetic-fixture")
            self.assertEqual(api.get("cloud").fingerprint,worker.get("cloud").fingerprint)
            self.assertNotIn("synthetic-fixture",json.dumps(worker.metadata()))
        with patch.dict(os.environ,{"MODEL_PROFILES_JSON":json.dumps(data),"MODEL_PROFILE_KEYS_JSON":"{}"}):
            with self.assertRaises(ValueError): ModelRegistry.load(self.default,require_keys=True)
    def test_http_with_key_rejected(self):
        data=[{"id":"cloud","mode":"openai-compatible","model":"test","base_url":"http://example.com/v1","key_required":True}]
        with patch.dict(os.environ,{"MODEL_PROFILES_JSON":json.dumps(data)}):
            with self.assertRaises(ValueError): ModelRegistry.load(self.default)
