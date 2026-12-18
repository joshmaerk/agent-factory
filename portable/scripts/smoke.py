"""Run against the loopback Compose port; requires mock mode."""
import json, os, time, urllib.request, urllib.error
base=os.getenv("SMOKE_URL","http://127.0.0.1:8080")
token=os.environ["FACTORY_TOKEN"]
def api(path,method="GET",body=None,auth=True):
    r=urllib.request.Request(base+"/api/"+path,method=method,
        headers={"Content-Type":"application/json",**({"Authorization":"Bearer "+token} if auth else {})},
        data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(r,timeout=10) as res:
        return json.load(res)
for _ in range(60):
    try:
        assert api("health",auth=False)["status"]=="ok"
        break
    except (OSError,AssertionError):
        time.sleep(2)
else: raise RuntimeError("API health timeout")
with urllib.request.urlopen(base+"/",timeout=10) as r:
    assert "Agent Factory" in r.read().decode()
try:
    api("jobs",auth=False)
    raise AssertionError("Anonymous API access allowed")
except urllib.error.HTTPError as e:
    assert e.code==401
assert api("config")["mode"]=="mock"
j=api("jobs","POST",{"title":"CI mock","requirement":"Synthetic reporting agent","data_class":"SYNTHETIC"})
def wait(j):
    for _ in range(60):
        d=api("jobs/"+j["id"])
        if d["status"]=="review": return d
        assert d["status"] not in {"blocked","failed"},d["status"]
        time.sleep(1)
    raise RuntimeError("Worker timeout")
d=wait(j)
assert len(d["phases"])==6 and len(d["runs"])==6
assert api("jobs/"+j["id"]+"/review","POST",{"decision":"approve","digest":d["digest"],"note":"CI smoke"})["status"]=="approved"
agent=next(a for a in api("agents") if a["job_id"]==j["id"])
j2=api("jobs","POST",{"title":"CI agent run","requirement":"Synthetic test","data_class":"SYNTHETIC","agent_id":agent["id"]})
assert len(wait(j2)["phases"])==1
activity=next(x for x in api("agent-activity") if x["agent_id"]==agent["id"])
assert activity["review"]>=1 and activity["focus_job_id"]==j2["id"],activity
asset=api("custom-skills","POST",{"markdown":"---\nname: smoke-skill\ndescription: Synthetic test\n---\nText only."})
rev=api("jobs","POST",{"title":"CI revision","requirement":"Improve clarity","data_class":"SYNTHETIC","source_agent_id":agent["id"],"skill_ids":[asset["id"]]})
rd=wait(rev)
assert rd["skills"][0]["id"]==asset["id"]
assert api("jobs/"+rev["id"]+"/review","POST",{"decision":"approve","digest":rd["digest"],"note":"CI revision"})["status"]=="approved"
assert api("jobs/"+rev["id"]+"/package")["agent"]["version"]==2
check=api("jobs","POST",{"title":"CI check","requirement":"Synthetic","data_class":"SYNTHETIC","agent_id":agent["id"],"criteria":[{"operator":"contains","text":"DEMO"}]})
assert wait(check)["evaluation"][0]["passed"]
print("PASS: UI, health, auth, six phases, approval, registry and agent run")

profiles=api("models")
assert any(p["id"]=="default" and p["mode"]=="mock" for p in profiles)
assert all("api_key" not in p and "base_url" not in p for p in profiles)

if any(p["id"]=="ci-demo" for p in profiles):
    job=api("jobs","POST",{"title":"CI named model","requirement":"Synthetic routing test","data_class":"SYNTHETIC","agent_id":agent["id"],"model_profile":"ci-demo"})
    assert wait(job)["model_profile"]=="ci-demo"
    plan=api("schedules","POST",{"title":"CI profile schedule","requirement":"Synthetic schedule","agent_id":agent["id"],"interval_minutes":15,"max_runs":2,"call_budget":1,"data_class":"SYNTHETIC","model_profile":"ci-demo"})
    assert plan["model_profile"]=="ci-demo" and plan["enabled"]==0
    assert api("schedules/"+plan["id"]+"/enabled","POST",{"enabled":True})["enabled"]==1
    assert api("schedules/"+plan["id"]+"/enabled","POST",{"enabled":False})["enabled"]==0
    try:
        api("jobs","POST",{"title":"Unknown profile","requirement":"Synthetic","data_class":"SYNTHETIC","model_profile":"not-configured"})
        raise AssertionError("Unknown model profile accepted")
    except urllib.error.HTTPError as exc:
        assert exc.code==404
    assert any(u["model_profile"]=="ci-demo" for u in api("metrics")["usage"])
    print("PASS: named model profile, schedule binding, metrics, unknown profile rejection")

tools=api("tools")
assert any(t["id"]=="text-stats" for t in tools)
assert all("token" not in t and "url" not in t for t in tools)
try:
    api("tool-calls","POST",{"agent_id":agent["id"],"tool_id":"text-stats","text":"one two","data_class":"SYNTHETIC"})
    raise AssertionError("Ungrantable tool called")
except urllib.error.HTTPError as e:
    assert e.code==409
api("tool-grants","POST",{"agent_id":agent["id"],"tool_id":"text-stats","enabled":True,"budget":2})
call=api("tool-calls","POST",{"agent_id":agent["id"],"tool_id":"text-stats","text":"one two","data_class":"SYNTHETIC"})
assert call["status"]=="review"
api("tool-calls/"+call["id"]+"/review","POST",{"digest":call["digest"],"decision":"approve","note":"CI tool review"})
for _ in range(30):
    call=next(c for c in api("tool-calls") if c["id"]==call["id"])
    if call["status"]=="done": break
    assert call["status"] not in {"unknown","blocked"}
    time.sleep(1)
else: raise RuntimeError("Tool timeout")
assert json.loads(call["result"])["words"]==2
assert any(e["call_id"]==call["id"] and e["event"]=="completed" for e in api("tool-audit"))
print("PASS: tool grant, approval, execution and audit")

# Reusable two-step workflow; exact approved output must reach step two.
stages=[{"agent_id":agent["id"],"model_profile":"default","instruction":"Draft report","call_budget":2},
        {"agent_id":agent["id"],"model_profile":"default","instruction":"Review report","call_budget":2}]
tpl=api("workflow-templates","POST",{"name":"CI briefing workflow","stages":stages})
wr=api("workflow-runs","POST",{"template_id":tpl["id"],"objective":"Synthetic briefing","data_class":"SYNTHETIC"})
def wait_step(rid,index):
    for _ in range(60):
        d=api("workflow-runs/"+rid)
        s=d["steps"][index]
        if s["status"]=="review": return d,s
        assert d["status"]=="active"
        time.sleep(1)
    raise RuntimeError("Workflow step timeout")
wd,s1=wait_step(wr["id"],0)
assert wd["steps"][1]["job_id"] is None
api("jobs/"+s1["job_id"]+"/review","POST",{"decision":"approve","digest":s1["approval_digest"],"note":"CI workflow stage 1"})
wd,s2=wait_step(wr["id"],1)
assert api("jobs/"+s2["job_id"])["workflow_context"]["content"]==s1["output"]["content"]
api("jobs/"+s2["job_id"]+"/review","POST",{"decision":"approve","digest":s2["approval_digest"],"note":"CI workflow stage 2"})
for _ in range(30):
    wd=api("workflow-runs/"+wr["id"])
    if wd["status"]=="completed": break
    time.sleep(1)
else: raise RuntimeError("Workflow completion timeout")
assert wd["reserved_calls"]==0 and wd["call_budget"]==4
print("PASS: persisted workflow, approval gates, exact handoff and completion")

import base64
collection=api("knowledge/collections","POST",{"name":"CI Knowledge"})
doc=api("knowledge/documents","POST",{"collection_id":collection["id"],"name":"Synthetic revenue.txt","content_base64":base64.b64encode(b"Revenue Umsatz 12345 synthetic").decode(),"data_class":"SYNTHETIC"})
q={"agent_id":agent["id"],"document_ids":[doc["id"]],"query":"Umsatz Revenue"}
try:
    api("knowledge/search","POST",q)
    raise AssertionError("Ungrantable knowledge retrieved")
except urllib.error.HTTPError as e: assert e.code==409
api("knowledge/grants","POST",{"agent_id":agent["id"],"document_id":doc["id"],"enabled":True})
sources=api("knowledge/search","POST",q)
assert sources and sources[0]["locator"]=="Zeilen 1–1" and "12345" in sources[0]["text"]
j=api("knowledge/jobs","POST",{**q,"title":"CI RAG","data_class":"SYNTHETIC","model_profile":"default"})
r=wait(j)
assert r["knowledge_context"]["sources"][0]["document_id"]==doc["id"] and "[S1]" in r["phases"][0]["output"]["content"]
print("PASS: real Qdrant indexing, grants, retrieval and RAG source snapshot")

# Role defaults apply to new requests, not previously pinned jobs.
routes=api("routing")["routes"]
if any(p["id"]=="ci-demo" for p in api("models")):
    custom={**routes,"factory":"ci-demo","agent":"ci-demo","rag":"ci-demo","search":"ci-demo","evaluation":"ci-demo"}
    assert api("routing","POST",{"routes":custom})==custom
    try:
        job=api("jobs","POST",{"title":"Role route","requirement":"Synthetic","agent_id":agent["id"],"data_class":"SYNTHETIC"})
        assert wait(job)["model_profile"]=="ci-demo"
        suite=api("quality/suites","POST",{"name":"CI quality","criteria":[{"operator":"contains","text":"DEMO"}],"rubric":"Test rubric"})
        e=api("quality/runs","POST",{"suite_id":suite["id"],"job_id":job["id"],"use_judge":True})
        for _ in range(30):
            e=next(x for x in api("quality/runs") if x["id"]==e["id"])
            if e["status"]=="done": break
            assert e["status"] not in {"unknown","failed"}
            time.sleep(1)
        else: raise RuntimeError("Quality timeout")
        assert e["checks"][0]["passed"] and e["model_profile"]=="ci-demo" and e["judge"]["score"] is None
        if api("routing")["search"]["provider"]=="mock":
            sr=api("web-search","POST",{"query":"Synthetic web query","data_class":"SYNTHETIC"})
            j=api("web-search/jobs","POST",{"search_id":sr["id"],"agent_id":agent["id"]})
            d=wait(j)
            assert d["model_profile"]=="ci-demo" and d["web_context"]["provider"]=="mock"
            assert "[W1]" in d["phases"][0]["output"]["content"]
        print("PASS: role defaults, web search snapshot, independent quality profile")
    finally:
        api("routing","POST",{"routes":routes})

# Exact agent/skill evidence and independent release review.
import pathlib
reg=api("jobs","POST",{"title":"CI release regression","requirement":"Synthetic","agent_id":agent["id"],"data_class":"SYNTHETIC"})
rd=wait(reg)
api("jobs/"+reg["id"]+"/review","POST",{"decision":"approve","digest":rd["digest"],"note":"CI regression approved"})
suite=api("quality/suites","POST",{"name":"Release gate","criteria":[{"operator":"contains","text":"DEMO"}]})
ev=api("quality/runs","POST",{"suite_id":suite["id"],"job_id":reg["id"],"use_judge":False})
release=api("engineering/releases","POST",{"agent_id":agent["id"],"evidence_id":ev["id"],"skill_ids":[],"change_summary":"CI engineering release","data_class":"SYNTHETIC"})
try:
    api("engineering/releases/"+release["id"]+"/package")
    raise AssertionError("Unapproved release exported")
except urllib.error.HTTPError as ex: assert ex.code==409
api("engineering/releases/"+release["id"]+"/review","POST",{"decision":"approve","digest":release["digest"],"note":"CI release approved"})
package=api("engineering/releases/"+release["id"]+"/package")
assert package["snapshot"]["agent"]["id"]==agent["id"] and package["sha256"]==release["digest"]
# Validate and stage in a temporary fake checkout; never write generated assets to repository.
import importlib.util
import tempfile
with tempfile.TemporaryDirectory() as directory:
    root=pathlib.Path(directory);(root/".git").mkdir();(root/"portable").mkdir()
    (root/"portable"/"README.md").write_text("fixture")
    p=root/"package.json";p.write_text(json.dumps(package),encoding="utf-8")
    spec=importlib.util.spec_from_file_location("stage",pathlib.Path(__file__).with_name("stage-engineering-package.py"))
    stage=importlib.util.module_from_spec(spec);spec.loader.exec_module(stage)
    out=stage.stage(p,root)
    assert (out/"HANDOFF.md").is_file() and (out/"release.json").is_file()
    package["snapshot"]["change_summary"]="tampered"
    p.write_text(json.dumps(package),encoding="utf-8")
    try:
        stage.read_package(p);raise AssertionError("Tampered package accepted")
    except ValueError: pass
print("PASS: exact release evidence, approval gate, export and safe staging")

options=api("provider-profiles")
if any(p["id"]=="ci-search" for p in options["search"]["profiles"]):
    api("provider-profiles","POST",{"selections":{"embedding":"offline","search":"ci-search"}})
    try:
        assert api("routing")["embedding"]["identity"]=="lexical-hash-v1-384"
        sr=api("web-search","POST",{"query":"Profile selection fixture","data_class":"SYNTHETIC"})
        assert sr["provider_profile"]=="ci-search" and sr["provider"]=="mock"
        try:
            api("provider-profiles","POST",{"selections":{"embedding":"default","search":"not-configured"}})
            raise AssertionError("Unknown provider accepted")
        except urllib.error.HTTPError as ex: assert ex.code==404
        assert api("provider-profiles")["embedding"]["selected"]=="offline"
    finally:
        api("provider-profiles","POST",{"selections":{"embedding":"default","search":"default"}})
    print("PASS: persisted embedding/search selection, profile snapshot and atomic rejection")

# Shared workflow evidence is retrieved once and remains identical in every child.
tpl=api("workflow-templates","POST",{"name":"CI research workflow","stages":[
    {"agent_id":agent["id"],"model_profile":"default","instruction":"Analyze","call_budget":1},
    {"agent_id":agent["id"],"model_profile":"default","instruction":"Review","call_budget":1}]})
lib=api("knowledge")
doc=next(d for d in lib["documents"] if d["name"]=="Synthetic revenue.txt")
api("knowledge/grants","POST",{"agent_id":agent["id"],"document_id":doc["id"],"enabled":True})
wr=api("workflow-runs","POST",{"template_id":tpl["id"],"objective":"Umsatz Revenue","data_class":"SYNTHETIC",
    "document_ids":[doc["id"]],"search_query":"Synthetic research"})
assert wr["evidence"]["knowledge"]["sources"] and wr["evidence"]["web"]["provider"]=="mock"
first=None
for i in range(2):
    wd,step=wait_step(wr["id"],i)
    child=api("jobs/"+step["job_id"])
    assert child["knowledge_context"]==wr["evidence"]["knowledge"]
    assert child["web_context"]==wr["evidence"]["web"]
    assert "[S1]" in step["output"]["content"] and "[W1]" in step["output"]["content"]
    if i: assert child["workflow_context"]["source_job_id"]==first
    first=step["job_id"]
    api("jobs/"+step["job_id"]+"/review","POST",{"decision":"approve","digest":step["approval_digest"],"note":"CI shared sources"})
print("PASS: workflow shared RAG and web snapshot, stable citations, approval handoff")

# Permission must cover every workflow agent, including downstream recipients.
other=next(a for a in api("agents") if a["id"]!=agent["id"] and a["mode"]=="mock")
tpl=api("workflow-templates","POST",{"name":"CI permission workflow","stages":[
    {"agent_id":agent["id"],"model_profile":"default","instruction":"Analyze","call_budget":1},
    {"agent_id":other["id"],"model_profile":"default","instruction":"Review","call_budget":1}]})
api("knowledge/grants","POST",{"agent_id":other["id"],"document_id":doc["id"],"enabled":False})
try:
    api("workflow-runs","POST",{"template_id":tpl["id"],"objective":"Umsatz Revenue","data_class":"SYNTHETIC","document_ids":[doc["id"]]})
    raise AssertionError("Downstream agent without grant accepted")
except urllib.error.HTTPError as ex: assert ex.code==409
print("PASS: downstream workflow document permission enforced")

auto={"agent_id":agent["id"],"model_profile":"default","instruction":"Research","call_budget":1}
tpl=api("workflow-templates","POST",{"name":"CI auto handoff","stages":[{**auto,"auto_checks":[{"operator":"contains","text":"DEMO"}]},auto]})
wr=api("workflow-runs","POST",{"template_id":tpl["id"],"objective":"Synthetic","data_class":"SYNTHETIC"})
wd,step=wait_step(wr["id"],1)
assert wd["steps"][0]["status"]=="approved" and wd["steps"][0]["review_note"].startswith("AUTO:")
api("jobs/"+step["job_id"]+"/review","POST",{"decision":"approve","digest":step["approval_digest"],"note":"CI final approval"})
s=api("workflow-schedules","POST",{"template_id":tpl["id"],"objective":"Synthetic scheduled research","data_class":"SYNTHETIC","interval_minutes":15,"max_runs":2,"search_query":"Synthetic"})
assert not s["enabled"]
api("workflow-schedules/"+s["id"]+"/enabled","POST",{"enabled":True})
assert next(x for x in api("workflow-schedules") if x["id"]==s["id"])["enabled"]
api("workflow-schedules/"+s["id"]+"/enabled","POST",{"enabled":False})
print("PASS: automatic intermediate handoff, final human approval and schedule API")

assert api("costs")["rows"]==[]
api("costs","POST",{"enabled":True,"daily_cents":100,"rates":[]})
try:
    j=api("jobs","POST",{"title":"CI mock budget exemption","requirement":"Synthetic","agent_id":agent["id"],"data_class":"SYNTHETIC"})
    assert wait(j)["status"]=="review" and api("costs")["reserved_cents"]==0
finally:
    api("costs","POST",{"enabled":False,"daily_cents":0,"rates":[]})
print("PASS: persisted monetary reservation settings and mock exemption")

dag=api("workflow-templates","POST",{"name":"CI DAG workflow","stages":[{**auto,"depends_on":[]},{**auto,"depends_on":[]},{**auto,"depends_on":[0,1]}]})
wr=api("workflow-runs","POST",{"template_id":dag["id"],"objective":"Synthetic DAG","data_class":"SYNTHETIC"})
parents=[]
for i in range(2):
    wd,step=wait_step(wr["id"],i)
    assert wd["steps"][2]["job_id"] is None
    parents.append(step["job_id"])
    api("jobs/"+step["job_id"]+"/review","POST",{"decision":"approve","digest":step["approval_digest"],"note":"CI branch"})
wd,step=wait_step(wr["id"],2)
assert [s["source_job_id"] for s in api("jobs/"+step["job_id"])["workflow_context"]["sources"]]==parents
api("jobs/"+step["job_id"]+"/review","POST",{"decision":"approve","digest":step["approval_digest"],"note":"CI join"})
calendar={"timezone":"Europe/Vienna","time":"08:00","weekdays":[0]}
s=api("workflow-schedules","POST",{"template_id":dag["id"],"objective":"Synthetic Monday briefing","data_class":"SYNTHETIC","interval_minutes":1440,"max_runs":2,"calendar_rule":calendar})
assert s["calendar_rule"]==calendar and not s["enabled"]
api("workflow-schedules/"+s["id"]+"/enabled","POST",{"enabled":True})
api("workflow-schedules/"+s["id"]+"/enabled","POST",{"enabled":False})
print("PASS: DAG join and timezone-aware calendar schedule API")

stage_tpl=api("workflow-templates","POST",{"name":"CI stage research","stages":[
    {**auto,"rag_query":"Umsatz Revenue","web_query":"Stage-specific fixture"},
    {**auto,"web_query":"Another fixture"}]})
stage_run=api("workflow-runs","POST",{"template_id":stage_tpl["id"],"objective":"Umsatz Revenue","data_class":"SYNTHETIC","document_ids":[doc["id"]]})
assert stage_run["evidence"]["stages"]["0"]["knowledge"]["sources"][0]["source"]=="S101"
for i in range(2):
    wd,step=wait_step(stage_run["id"],i)
    child=api("jobs/"+step["job_id"])
    assert child["web_context"]["results"][0]["source"]=="W"+str(101+10*i)
    assert ("[W"+str(101+10*i)+"]") in step["output"]["content"]
    assert child["knowledge_context"]["sources"][0]["source"]==("S101" if i==0 else "S1")
    api("jobs/"+step["job_id"]+"/review","POST",{"decision":"approve","digest":step["approval_digest"],"note":"CI stage research"})
print("PASS: stage-specific RAG/web source snapshots and unique citation IDs")

runtime=api("runtime")
assert runtime["configured_model_slots"]==2 and runtime["database"]==os.getenv("EXPECTED_DATABASE","sqlite")
assert len(runtime["active"])<=2
print("PASS: configured two-slot model runtime")

specialist_job=api("jobs","POST",{"title":"CI specialist","requirement":"Synthetic specialist","data_class":"SYNTHETIC"})
specialist_detail=wait(specialist_job)
api("jobs/"+specialist_job["id"]+"/review","POST",{"decision":"approve","digest":specialist_detail["digest"],"note":"CI specialist"})
delegates=api("agents")
supervisor=next(a for a in delegates if a["mode"]=="mock")
specialists=[a for a in delegates if a["id"]!=supervisor["id"] and a["mode"]=="mock"][:2]
assert len(specialists)==2
tpl=api("workflow-templates","POST",{"name":"CI Supervisor Delegation","stages":[
    {**auto,"agent_id":supervisor["id"],"instruction":"Choose appropriate specialist"},
    {**auto,"agent_id":specialists[1]["id"],"delegate_agents":[a["id"] for a in specialists],"instruction":"Execute selected task"}]})
run=api("workflow-runs","POST",{"template_id":tpl["id"],"objective":"Synthetic delegation","data_class":"SYNTHETIC"})
wd,step=wait_step(run["id"],1)
assert wd["steps"][0]["review_note"].startswith("AUTO: supervisor selected")
assert wd["steps"][0]["output"]["summary"]=="DELEGATE:1"
assert step["selected_agent_id"]==specialists[0]["id"]
assert api("jobs/"+step["job_id"])["agent_id"]==specialists[0]["id"]
api("jobs/"+step["job_id"]+"/review","POST",{"decision":"approve","digest":step["approval_digest"],"note":"CI specialist final"})
print("PASS: bounded autonomous supervisor choice and final human approval")
