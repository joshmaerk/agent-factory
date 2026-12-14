"""Exercise actual cold Docker volume backup and restore, in ephemeral CI only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request

assert os.getenv("CI")=="true","Only ephemeral CI"
root=Path(__file__).resolve().parents[1]
project="portable-restore-ci"
base="http://127.0.0.1:8080/api/"
def api(path,body=None):
    req=urllib.request.Request(base+path,headers={"Authorization":"Bearer "+os.environ["FACTORY_TOKEN"],"Content-Type":"application/json"},
        data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req,timeout=10) as r: return json.load(r)
def run(*cmd): subprocess.run(cmd,cwd=root,check=True)
with tempfile.TemporaryDirectory() as d:
    archive=Path(d)/"ci.tar.gz"
    run("docker","compose","stop","web","worker","api","qdrant")
    try:
        run(sys.executable,"scripts/backup-restore.py","backup",str(archive))
        run(sys.executable,"scripts/backup-restore.py","restore",str(archive),"--project",project)
        run("docker","compose","-p",project,"up","-d","--build","web","worker","api","qdrant")
        for _ in range(60):
            try:
                if api("health")["status"]=="ok": break
            except OSError: pass
            time.sleep(2)
        else: raise RuntimeError("Restore API timeout")
        lib=api("knowledge")
        doc=next(d for d in lib["documents"] if d["name"]=="Synthetic revenue.txt")
        grant=next(g for g in lib["grants"] if g["document_id"]==doc["id"] and g["enabled"])
        sources=api("knowledge/search",{"agent_id":grant["agent_id"],"document_ids":[doc["id"]],"query":"Umsatz Revenue"})
        assert any("12345" in s["text"] for s in sources)
        assert any(r["status"]=="approved" for r in api("engineering/releases"))
        print("PASS: cold volume backup, restored SQLite evidence and actual Qdrant retrieval")
    finally:
        run("docker","compose","-p",project,"down","-v")
