"""Local script tests on temporary fixtures; no real Docker operations."""
import importlib.util
import os
from pathlib import Path
import sqlite3
import tempfile
from unittest.mock import patch

def load(name):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+".py"))
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

deploy=load("deploy")
migration=load("migration-assessment")
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    (root/".env.example").write_text("# fixture\nFACTORY_TOKEN=\nFACTORY_PROVIDER=mock\n")
    env=deploy.init(root)
    original=env.read_bytes()
    assert len(env.read_text().split("FACTORY_TOKEN=")[1].splitlines()[0])==64
    if os.name!="nt": assert env.stat().st_mode & 0o077==0
    try:
        deploy.init(root);raise AssertionError("Existing configuration overwritten")
    except ValueError: pass
    assert env.read_bytes()==original
    with patch.object(deploy,"command") as command:
        deploy.check(root)
        assert [x.args for x in command.call_args_list]==[("version",),("config","--quiet")]
    db=root/"factory.sqlite3"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY, secret TEXT)")
        conn.execute("INSERT INTO jobs VALUES('one','fixture-content-never-exported')")
    before=db.read_bytes()
    report=migration.assess(db)
    assert report["integrity_ok"] and report["tables"][0]["rows"]==1
    assert "fixture-content-never-exported" not in str(report)
    assert db.read_bytes()==before
print("PASS: safe deployment initialization, quiet checks, read-only migration inventory")
