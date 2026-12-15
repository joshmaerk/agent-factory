"""Supervised API/UI and one worker for native desktop and single-instance Azure."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import socket
import urllib.request

def main():
    cloud=os.getenv("FACTORY_DEPLOYMENT")=="azure"
    if cloud:
        from urllib.parse import urlsplit,parse_qs
        u=urlsplit(os.getenv("FACTORY_POSTGRES_DSN",""))
        if u.scheme not in {"postgres","postgresql"} or parse_qs(u.query).get("sslmode")!=["verify-full"]:
            raise RuntimeError("Azure requires a dedicated PostgreSQL DSN with sslmode=verify-full")
        if not os.getenv("FACTORY_AZURE_STORAGE_ACCOUNT"):raise RuntimeError("Azure storage account required")
        if os.getenv("WEBSITE_SLOT_NAME","Production").lower()!="production":
            raise RuntimeError("Staging slot requires isolated state; not supported")
    os.environ.setdefault("FACTORY_VECTOR_BACKEND","sql")
    os.environ.setdefault("FACTORY_UI_DIR",str(Path(__file__).resolve().parents[1]/"ui"))
    if cloud and os.environ["FACTORY_VECTOR_BACKEND"]!="sql":raise RuntimeError("Azure requires SQL vectors")
    port=int(os.getenv("PORT","8000") if cloud else os.getenv("FACTORY_PORT","8080"))
    if not 1<=port<=65535:raise ValueError("Invalid port")
    with socket.socket() as sock:sock.bind(("127.0.0.1",port))
    children=[]
    owner=None
    stopping=False
    def stop(*args):
        nonlocal stopping
        stopping=True
    signals=[signal.SIGINT,signal.SIGTERM]
    if hasattr(signal,"SIGBREAK"):signals.append(signal.SIGBREAK)
    for sig in signals:signal.signal(sig,stop)
    try:
        if os.getenv("FACTORY_POSTGRES_DSN"):
            import psycopg
            owner=psycopg.connect(os.environ["FACTORY_POSTGRES_DSN"],autocommit=True,connect_timeout=10)
            for _ in range(45):
                if owner.execute("SELECT pg_try_advisory_lock(1783642502)").fetchone()[0]:break
                if stopping:return 0
                time.sleep(2)
            else:raise RuntimeError("Another native host owns this database")
        api_env={k:v for k,v in os.environ.items() if k not in {"MODEL_API_KEY","MODEL_PROFILE_KEYS_JSON","MCP_TOOL_KEYS_JSON"}}
        children.append(subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host",
                                         "0.0.0.0" if cloud else "127.0.0.1","--port",str(port)],env=api_env))
        for _ in range(120):
            if stopping or children[0].poll() is not None:return 1
            try:
                with urllib.request.urlopen("http://127.0.0.1:"+str(port)+"/api/health",timeout=2) as r:
                    if r.status==200:break
            except OSError:pass
            time.sleep(1)
        else:return 1
        children.append(subprocess.Popen([sys.executable,"-m","app.worker"]))
        while not stopping and all(c.poll() is None for c in children):
            if owner:owner.execute("SELECT 1")
            time.sleep(1)
        return 0 if stopping else 1
    finally:
        for c in reversed(children):
            if c.poll() is None:c.terminate()
        for c in reversed(children):
            try:c.wait(timeout=10)
            except subprocess.TimeoutExpired:c.kill();c.wait()
        if owner:owner.close()

if __name__=="__main__":raise SystemExit(main())
