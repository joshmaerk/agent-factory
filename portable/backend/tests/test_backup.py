import io
import os
from pathlib import Path
import sqlite3
import tarfile
import tempfile
import unittest
from unittest.mock import patch
from app import backup
from app.store import Store

class BackupTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.roots={k:self.root/k for k in backup.ROOTS}
        for p in self.roots.values(): p.mkdir()
        Store(self.roots["data"]/"factory.sqlite3").init()
        (self.roots["vectors"]/"fixture").mkdir()
        (self.roots["vectors"]/"fixture"/"point").write_bytes(b"synthetic vector")
        self.archive=self.root/"backup.tar.gz"
    def tearDown(self): self.tmp.cleanup()
    def test_roundtrip(self):
        n=backup.create(self.archive,self.roots)
        self.assertEqual(len(backup.verify(self.archive)),n)
        dest={k:self.root/("restored-"+k) for k in self.roots}
        for p in dest.values(): p.mkdir()
        with patch("app.backup.os.chown"):
            self.assertEqual(backup.restore(self.archive,dest),n)
        self.assertEqual((dest["vectors"]/"fixture"/"point").read_bytes(),b"synthetic vector")
        self.assertEqual(Store(dest["data"]/"factory.sqlite3").jobs(),[])
        with self.assertRaises(ValueError): backup.restore(self.archive,dest)
        with self.assertRaises(ValueError): backup.create(self.archive,self.roots)
    def test_reject_traversal_and_links(self):
        for name,kind in (("data/../escaped",tarfile.REGTYPE),("data/link",tarfile.SYMTYPE)):
            with tarfile.open(self.archive,"w:gz") as tar:
                info=tarfile.TarInfo(name);info.type=kind
                tar.addfile(info,io.BytesIO(b""))
            with self.assertRaises(ValueError): backup.verify(self.archive)
    def test_missing_database(self):
        (self.roots["data"]/"factory.sqlite3").unlink()
        with self.assertRaises(ValueError): backup.create(self.archive,self.roots)
