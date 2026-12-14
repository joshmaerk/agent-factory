"""Read-only SQLite migration inventory; no PostgreSQL transfer or schema conversion."""
import argparse
import json
from pathlib import Path
import sqlite3
def assess(path):
    if not path.is_file() or path.is_symlink(): raise ValueError("Use a local SQLite database from a verified cold backup")
    with sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        integrity=db.execute("PRAGMA quick_check").fetchall()==[("ok",)]
        foreign=db.execute("PRAGMA foreign_key_check").fetchall()
        tables=[]
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
            ident='"'+name.replace('"','""')+'"'
            count=db.execute("SELECT count(*) FROM "+ident).fetchone()[0]
            columns=db.execute("PRAGMA table_info("+ident+")").fetchall()
            tables.append({"table":name,"rows":count,"columns":[{"name":c[1],"type":c[2],"primary_key":c[5]} for c in columns]})
        if "jobs" not in {t["table"] for t in tables}: raise ValueError("Not a Factory database")
        return {"sqlite_version":sqlite3.sqlite_version,"integrity_ok":integrity,
                "foreign_key_violations":len(foreign),"tables":tables,
                "migration_status":"inventory only; PostgreSQL runtime not implemented"}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("database",type=Path);a=p.parse_args()
    result=assess(a.database);print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["integrity_ok"] and result["foreign_key_violations"]==0 else 1)
