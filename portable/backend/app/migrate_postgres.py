"""Offline one-way migration from a verified RC7 SQLite copy into an empty PostgreSQL database."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from .store import Store,Conflict,canonical
from . import tools_gateway,workflows,knowledge,routing,websearch,quality,engineering,provider_profiles,workflow_scheduler

def initialize(store):
    store.init()
    for module in (tools_gateway,workflows,knowledge,routing,websearch,quality,engineering,provider_profiles,workflow_scheduler):
        module.init(store)

def identifier(name):
    if not re.fullmatch(r"[a-z_][a-z0-9_]*",name): raise Conflict("Unexpected schema identifier")
    return '"'+name+'"'

def digest_rows(rows):
    h=hashlib.sha256()
    for value in sorted(canonical(list(r)) for r in rows):
        h.update(value.encode());h.update(b"\n")
    return h.hexdigest()

def migrate(source,target):
    source=Path(source)
    if not source.is_file() or source.is_symlink() or target.engine!="postgresql":
        raise Conflict("Verified offline SQLite copy and PostgreSQL target required")
    with sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True) as src:
        src.execute("BEGIN")
        if src.execute("PRAGMA quick_check").fetchall()!=[("ok",)] or src.execute("PRAGMA foreign_key_check").fetchone():
            raise Conflict("Source integrity check failed")
        tables=[r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        if "jobs" not in tables or "workflow_schedules" not in tables: raise Conflict("Upgrade the offline copy to RC7 schema first")
        if src.execute("SELECT 1 FROM jobs WHERE status IN ('queued','running') LIMIT 1").fetchone() or src.execute("SELECT 1 FROM workflow_runs WHERE status='active' LIMIT 1").fetchone():
            raise Conflict("Drain active jobs/workflows before migration")
        for table in ("schedules","workflow_schedules"):
            if src.execute("SELECT 1 FROM "+identifier(table)+" WHERE enabled=1 LIMIT 1").fetchone(): raise Conflict("Pause all schedules first")
        if src.execute("SELECT 1 FROM workflow_schedules WHERE lease IS NOT NULL LIMIT 1").fetchone() or src.execute("SELECT 1 FROM quality_runs WHERE status IN ('queued','running') LIMIT 1").fetchone() or src.execute("SELECT 1 FROM tool_calls WHERE status IN ('review','queued','running','approved') LIMIT 1").fetchone():
            raise Conflict("Drain research, tools and quality calls before migration")
        initialize(target)
        with target.connection(True) as db:
            pg_tables=[r[0] for r in db.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=current_schema() AND table_type='BASE TABLE' ORDER BY table_name")]
            if tables!=pg_tables: raise Conflict("Source and destination schemas differ")
            for table in tables:
                n=db.execute("SELECT count(*) FROM "+identifier(table)).fetchone()[0]
                if n and table!="cost_policy": raise Conflict("Destination must be empty")
                if table=="cost_policy" and db.execute("SELECT enabled,daily_cents FROM cost_policy WHERE id=1").fetchone().values!=(0,0): raise Conflict("Destination policy is not default")
            db.execute("SET CONSTRAINTS ALL DEFERRED")
            db.execute("DELETE FROM cost_policy")
            report=[]
            for table in tables:
                cols=[r[1] for r in src.execute("PRAGMA table_info("+identifier(table)+")")]
                dst=[r[0] for r in db.execute("SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name=? ORDER BY ordinal_position",(table,))]
                if set(cols)!=set(dst): raise Conflict("Column mismatch: "+table)
                selected=",".join(map(identifier,cols));name=identifier(table)
                data=src.execute("SELECT "+selected+" FROM "+name).fetchall()
                if len(data)>100000: raise Conflict("Migration table limit exceeded")
                if data:
                    db.executemany("INSERT INTO "+name+" ("+selected+") VALUES("+",".join("?" for _ in cols)+")",data)
                actual=db.execute("SELECT "+selected+" FROM "+name).fetchall()
                if len(actual)!=len(data) or digest_rows(actual)!=digest_rows(data):
                    raise Conflict("Row verification failed: "+table)
                report.append({"table":table,"rows":len(data),"sha256":digest_rows(data)})
            db.execute("SELECT setval(pg_get_serial_sequence('tool_audit','seq'),COALESCE((SELECT MAX(seq) FROM tool_audit),1),(SELECT count(*)>0 FROM tool_audit))")
            db.execute("SET CONSTRAINTS ALL IMMEDIATE")
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source");a=p.parse_args()
    dsn=os.environ.get("FACTORY_POSTGRES_DSN","")
    print(json.dumps({"tables":migrate(a.source,Store(dsn))},indent=2))
