import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app.store import Store,Conflict
from app import provider_profiles as pp,websearch

class ProviderProfilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(str(Path(self.tmp.name)/"test.db"));self.store.init()
        pp.init(self.store);websearch.init(self.store)
        self.env={"RAG_EMBEDDING_MODE":"lexical","SEARCH_PROVIDER":"disabled",
            "EMBEDDING_PROFILES_JSON":json.dumps([{"id":"local","mode":"ollama","model":"fixture"}]),
            "SEARCH_PROFILES_JSON":json.dumps([{"id":"test","provider":"mock"},{"id":"cloud","provider":"openai-web","model":"fixture","key_required":True}]),
            "SEARCH_PROFILE_KEYS_JSON":'{"cloud":"synthetic-secret"}'}
    def tearDown(self): self.tmp.cleanup()
    def registry(self,env=None):
        with patch.dict(os.environ,env or self.env,clear=True): return pp.Profiles()
    def test_select_and_persist(self):
        p=self.registry()
        self.assertEqual(p.resolve(self.store,"embedding")["id"],"default")
        p.configure(self.store,{"embedding":"local","search":"test"})
        p=self.registry()
        self.assertEqual(p.index(self.store).identity,"ollama:fixture")
        r=websearch.search(self.store,"synthetic",profile=p.resolve(self.store,"search"))
        self.assertEqual(r["provider_profile"],"test")
        self.assertEqual(websearch.get(self.store,r["id"]),r)
    def test_no_secret_in_metadata(self):
        p=self.registry()
        meta=json.dumps(p.summary(self.store))
        self.assertNotIn("synthetic-secret",meta)
        self.assertIn("cloud",meta)
    def test_changed_selection_fails_closed(self):
        p=self.registry();p.configure(self.store,{"embedding":"local","search":"cloud"})
        changed={**self.env,"EMBEDDING_PROFILES_JSON":'[{"id":"local","mode":"ollama","model":"different"}]'}
        q=self.registry(changed)
        self.assertFalse(q.summary(self.store)["embedding"]["available"])
        with self.assertRaises(Conflict): q.index(self.store)
        q.configure(self.store,{"embedding":"local","search":"cloud"})
        self.assertEqual(q.index(self.store).identity,"ollama:different")
    def test_invalid_selection_atomic(self):
        p=self.registry()
        with self.assertRaises(KeyError): p.configure(self.store,{"embedding":"local","search":"bad"})
        self.assertEqual(p.resolve(self.store,"embedding")["id"],"default")
    def test_key_and_url_policy(self):
        with self.assertRaises(ValueError): self.registry({**self.env,"SEARCH_PROFILE_KEYS_JSON":"{}"})
        bad={**self.env,"EMBEDDING_PROFILES_JSON":'[{"id":"bad","mode":"openai-compatible","model":"fixture","base_url":"http://example.com/v1"}]'}
        with self.assertRaises(ValueError): self.registry(bad)
    def test_native_searxng_policy_at_registry_and_runtime(self):
        for host in ("127.0.0.1","localhost","host.docker.internal"):
            with self.subTest(host=host):
                profile={"provider":"searxng","base_url":f"http://{host}:8888","key":""}
                pp.validate("search",profile)
                with patch("app.websearch.request",return_value={"results":[]}) as request:
                    self.assertEqual(websearch.search(self.store,"synthetic",profile=profile)["results"],[])
                    request.assert_called_once_with(f"http://{host}:8888/search?q=synthetic&format=json")
        for base,key in (("http://192.168.1.1:8888",""),("http://localhost.evil.test",""),("http://localhost:8888","synthetic-key"),("https://user:pw@example.test",""),("http://localhost:8888?x=1",""),("http://localhost:8888#fragment","")):
            with self.subTest(base=base):
                profile={"provider":"searxng","base_url":base,"key":key}
                with self.assertRaises(ValueError): pp.validate("search",profile)
                with patch("app.websearch.request") as request:
                    with self.assertRaises(Conflict): websearch.search(self.store,"synthetic",profile=profile)
                    request.assert_not_called()
    def test_searxng_redirect_not_followed(self):
        from app.provider import NoRedirect
        self.assertIsNone(NoRedirect().redirect_request(None,None,302,"",{},"http://192.168.1.1/"))
    def test_offline_switch_disables_search(self):
        p=self.registry();p.configure(self.store,{"embedding":"offline","search":"offline"})
        with self.assertRaises(Conflict): websearch.search(self.store,"test",profile=p.resolve(self.store,"search"))
        self.assertEqual(p.index(self.store).identity,"lexical-hash-v1-384")
