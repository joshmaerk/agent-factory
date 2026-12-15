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
    stopping=False
    def stop(*args):
        nonlocal stopping
        stopping=True
    for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,stop)
    try:
        children.append(subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host",
                                         "0.0.0.0" if cloud else "127.0.0.1","--port",str(port)]))
        for _ in range(120):
            if stopping or children[0].poll() is not None:return 1
            try:
                with urllib.request.urlopen("http://127.0.0.1:"+str(port)+"/api/health",timeout=2) as r:
                    if r.status==200:break
            except OSError:pass
            time.sleep(1)
        else:return 1
        children.append(subprocess.Popen([sys.executable,"-m","app.worker"]))
        while not stopping and all(c.poll() is None for c in children):time.sleep(0.5)
        return 0 if stopping else 1
    finally:
        for c in reversed(children):
            if c.poll() is None:c.terminate()
        for c in reversed(children):
            try:c.wait(timeout=10)
            except subprocess.TimeoutExpired:c.kill();c.wait()

if __name__=="__main__":raise SystemExit(main())
