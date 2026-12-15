"""CI-only native supervisor test on Windows/macOS/Linux; no Docker or live providers."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import urllib.error

assert os.getenv("CI")=="true"
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("native",root/"scripts/native.py")
native=importlib.util.module_from_spec(spec);spec.loader.exec_module(native)
values=native.config(root)
# Ephemeral CI installation; no inherited real provider credentials.
values.update(FACTORY_PROVIDER="mock",FACTORY_MODEL_CONCURRENCY="2",SEARCH_PROVIDER="mock",
    MODEL_PROFILES_JSON='[{"id":"ci-demo","mode":"mock"}]',SEARCH_PROFILES_JSON='[{"id":"ci-search","provider":"mock"}]')
with socket.socket() as sock:
    sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
values["FACTORY_PORT"]=str(port)
env=native.environment(root,values)
env.pop("FACTORY_POSTGRES_DSN",None)
env["SMOKE_URL"]=env["OFFICE_SMOKE_URL"]="http://127.0.0.1:"+str(port)
env["EXPECTED_DATABASE"]="sqlite"
py=root/".native-venv"/("Scripts/python.exe" if os.name=="nt" else "bin/python")
kwargs={"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=="nt" else {"start_new_session":True}
host=subprocess.Popen([str(py),"-m","app.serve"],cwd=root/"backend",env=env,**kwargs)
def api(path,body=None):
    req=urllib.request.Request(env["SMOKE_URL"]+"/api/"+path,
        headers={"Authorization":"Bearer "+env["FACTORY_TOKEN"],"Content-Type":"application/json"},
        data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req,timeout=10) as r:return json.load(r)
try:
    for _ in range(90):
        if host.poll() is not None:raise RuntimeError("Native supervisor exited")
        try:
            if api("health")["status"]=="ok":break
        except OSError:pass
        time.sleep(1)
    else:raise RuntimeError("Native startup timeout")
    with urllib.request.urlopen(env["SMOKE_URL"],timeout=10) as r:
        assert "Agent Factory" in r.read().decode()
        assert r.headers.get("X-Content-Type-Options")=="nosniff"
    d=api("deployment");assert d["mode"]=="native" and d["vector_backend"]=="sql" and d["static_frontend"] and not d["blob_archive"]
    try:
        urllib.request.urlopen(env["SMOKE_URL"]+"/api/jobs",timeout=10)
        raise AssertionError("Anonymous API accepted")
    except urllib.error.HTTPError as e:assert e.code==401
    j=api("jobs",{"title":"Native smoke","requirement":"Synthetic","data_class":"SYNTHETIC"})
    for _ in range(90):
        d=api("jobs/"+j["id"])
        if d["status"]=="review":break
        assert d["status"] not in {"failed","blocked"}
        time.sleep(1)
    else:raise RuntimeError("Native worker timeout")
    api("jobs/"+j["id"]+"/review",{"decision":"approve","digest":d["digest"],"note":"CI"})
    a=api("agents")[0]["id"]
    c=api("knowledge/collections",{"name":"Native fixture"})["id"]
    doc=api("knowledge/documents",{"collection_id":c,"name":"Native.txt","content_base64":base64.b64encode(b"Revenue 12345").decode(),"data_class":"SYNTHETIC"})
    api("knowledge/grants",{"agent_id":a,"document_id":doc["id"],"enabled":True})
    assert any("12345" in s["text"] for s in api("knowledge/search",{"agent_id":a,"document_ids":[doc["id"]],"query":"Revenue"}))
    subprocess.run([str(py),str(root/"scripts/knowledge-office-smoke.py")],env=env,cwd=root,check=True)
    print("PASS: native React/API, worker, token authentication, SQL vector search and Office RAG")
finally:
    if host.poll() is None:
        if os.name=="nt":host.send_signal(signal.CTRL_BREAK_EVENT)
        else:host.send_signal(signal.SIGTERM)
        try:host.wait(timeout=25)
        except subprocess.TimeoutExpired:
            if os.name=="nt":subprocess.run(["taskkill","/PID",str(host.pid),"/T","/F"],check=False)
            else:os.killpg(host.pid,signal.SIGKILL)
            host.wait()
