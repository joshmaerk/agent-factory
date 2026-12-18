import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app.store import Store,Conflict
from app.settings import Settings
from app.worker import tick
from app import knowledge
from app.sql_index import SQLIndex
from app.vector_index import Embedder

class SQLIndexTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Settings(str(Path(self.tmp.name)/"test.db"),"mock","deterministic-demo","","","test-token-not-a-real-secret")
        self.store=Store(self.s.db);self.store.init();knowledge.init(self.store)
        j=self.store.create("Test","Synthetic",self.s)
        for _ in range(6):tick(self.store,self.s)
        d=self.store.detail(j["id"]);self.store.review(d["id"],d["digest"],"approve","Reviewed")
        self.a=self.store.agents()[0]["id"]
        self.c=knowledge.create_collection(self.store,"Test")["id"]
        self.idx=SQLIndex(self.store,Embedder({"mode":"lexical"}))
    def tearDown(self): self.tmp.cleanup()
    def test_ingest_retrieve_and_revoke(self):
        d=knowledge.ingest(self.store,self.idx,self.c,"test.txt",b"Umsatz Revenue 12345","SYNTHETIC")
        with self.assertRaises(Conflict):knowledge.search(self.store,self.idx,self.a,[d["id"]],"Revenue")
        knowledge.grant(self.store,self.a,d["id"],True)
        reopened=SQLIndex(Store(self.s.db),Embedder({"mode":"lexical"}))
        self.assertIn("12345",knowledge.search(self.store,reopened,self.a,[d["id"]],"Revenue")[0]["text"])
        knowledge.grant(self.store,self.a,d["id"],False)
        with self.assertRaises(Conflict):knowledge.search(self.store,self.idx,self.a,[d["id"]],"Revenue")
    def test_atomic_failure(self):
        with patch.object(self.idx,"commit",side_effect=RuntimeError("fixture")):
            with self.assertRaises(RuntimeError):knowledge.ingest(self.store,self.idx,self.c,"test.txt",b"Revenue","SYNTHETIC")
        self.assertEqual(knowledge.library(self.store)["documents"],[])
    def test_archive_failure_denies_import(self):
        with patch("app.azure_archive.archive_document",side_effect=RuntimeError("fixture")):
            with self.assertRaises(RuntimeError):knowledge.ingest(self.store,self.idx,self.c,"test.txt",b"Revenue","SYNTHETIC")
        self.assertEqual(knowledge.library(self.store)["documents"],[])
