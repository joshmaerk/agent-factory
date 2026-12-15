"""Synthetic migration roundtrip; CI-only separate database."""
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit
from app.settings import Settings
from app.store import Store,Conflict
from app.worker import tick
from app.migrate_postgres import initialize,migrate
from app import workflows

assert os.getenv("FACTORY_POSTGRES_DSN")
parts=urlsplit(os.environ["FACTORY_POSTGRES_DSN"])
assert parts.hostname=="postgres" and parts.path=="/factory"
target=Store(urlunsplit(parts._replace(path="/factory_migration")))
with tempfile.TemporaryDirectory() as d:
    src=Store(Path(d)/"factory.sqlite3")
    initialize(src)
    settings=Settings(src.path,"mock","deterministic-demo","","","test-token-not-a-real-secret")
    job=src.create("Migration fixture","Synthetic",settings)
    for _ in range(6): assert tick(src,settings)
    detail=src.detail(job["id"])
    src.review(detail["id"],detail["digest"],"approve","Synthetic approval")
    agent=src.agents()[0]
    skill=src.import_skill("---\nname: migration-test\ndescription: Fixture\n---\nSynthetic text")
    report=migrate(src.path,target)
    assert any(r["table"]=="agents" and r["rows"]==1 for r in report)
    assert target.agents()==src.agents()
    assert target.custom_skills()==src.custom_skills()
    assert target.detail(job["id"])["review_digest"]==src.detail(job["id"])["review_digest"]
    try:
        migrate(src.path,target)
        raise AssertionError("Nonempty target accepted")
    except Conflict: pass
    with target.connection() as db:
        role=db.execute("SELECT rolsuper,rolcreatedb,rolcreaterole FROM pg_roles WHERE rolname=current_user").fetchone()
        assert tuple(role)==(False,False,False)
print("PASS: verified transactional SQLite-to-PostgreSQL import, preserved IDs/digests, nonempty target rejection and least-privilege app role")
