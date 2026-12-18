"""Durable, human-gated static DAG workflows; no dynamic delegation."""
import json
import time
import uuid
from .catalog import SKILL_VERSION
from .store import Conflict,canonical,digest
from .models import resolve_settings
from . import knowledge,websearch
from .lifecycle import evaluate

SCHEMA = """
CREATE TABLE IF NOT EXISTS workflow_templates (
 id TEXT PRIMARY KEY,family_id TEXT NOT NULL,version INTEGER NOT NULL,
 parent_id TEXT REFERENCES workflow_templates(id),name TEXT NOT NULL,
 stages TEXT NOT NULL,skill_version TEXT NOT NULL,created REAL NOT NULL,
 UNIQUE(family_id,version)
);
CREATE TABLE IF NOT EXISTS workflow_runs (
 id TEXT PRIMARY KEY,template_id TEXT NOT NULL REFERENCES workflow_templates(id),
 objective TEXT NOT NULL,data_class TEXT NOT NULL,status TEXT NOT NULL,
 cursor INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,updated REAL NOT NULL,error TEXT
);
CREATE TABLE IF NOT EXISTS workflow_steps (
 run_id TEXT NOT NULL REFERENCES workflow_runs(id),seq INTEGER NOT NULL,
 job_id TEXT NOT NULL UNIQUE REFERENCES jobs(id),created REAL NOT NULL,
 PRIMARY KEY(run_id,seq)
);
CREATE INDEX IF NOT EXISTS workflow_run_queue ON workflow_runs(status,created);
"""

def init(store):
    with store.connection() as db:
        db.executescript(SCHEMA)
    with store.connection(True) as db:
        columns={r['name'] for r in db.execute('PRAGMA table_info(workflow_runs)')}
        if 'evidence' not in columns: db.execute('ALTER TABLE workflow_runs ADD COLUMN evidence TEXT')

def as_template(row):
    t=dict(row)
    t["stages"]=json.loads(t["stages"])
    for stage in t["stages"]:
        stage.pop("fingerprint",None)
    return t

def templates(store):
    with store.connection() as db:
        return [as_template(r) for r in db.execute("SELECT * FROM workflow_templates ORDER BY created DESC")]

def dependencies(stage,i):
    explicit=stage.get("depends_on")
    return ([i-1] if i else []) if explicit is None else explicit

def validate_graph(stages):
    parents=[]
    for i,stage in enumerate(stages):
        ds=dependencies(stage,i)
        if not isinstance(ds,list) or any(type(d) is not int or d<0 or d>=i for d in ds) or len(set(ds))!=len(ds):
            raise Conflict("Dependencies must be distinct earlier stage indices")
        parents.append(ds)
    # Every node must contribute to the sole terminal stage.
    if set(d for ds in parents for d in ds)!=set(range(len(stages)-1)):
        raise Conflict("All stages must lead to the final stage")
    return parents

def agent_ids(stages):
    return {s["agent_id"] for s in stages}|{a for s in stages for a in (s.get("delegate_agents") or [])}

def route_choice(output,options):
    summary=output.get("summary","")
    return next((o for i,o in enumerate(options,1) if summary=="DELEGATE:"+str(i)),None) if not output.get("blockers") else None

def create_template(store,registry,name,stages,parent_id=None):
    if not isinstance(name,str) or not 1<=len(name.strip())<=100 or not 2<=len(stages)<=6:
        raise Conflict("Choose a name and 2–6 stages")
    validate_graph(stages)
    if any(s.get("delegate_agents") for s in stages):
        if len(stages)!=2 or stages[0].get("delegate_agents") or dependencies(stages[1],1)!=[0] or stages[0].get("auto_checks"):
            raise Conflict("Delegation requires two stages: supervisor and one specialist slot; no separate supervisor auto checks")
    now=time.time();tid=uuid.uuid4().hex;family=tid;version=1
    with store.connection(True) as db:
        if db.execute("SELECT count(*) FROM workflow_templates").fetchone()[0]>=200:
            raise Conflict("Workflow template limit reached")
        if parent_id:
            parent=db.execute("SELECT * FROM workflow_templates WHERE id=?",(parent_id,)).fetchone()
            if not parent: raise KeyError("Parent template")
            family=parent["family_id"]
            latest=db.execute("SELECT MAX(version) FROM workflow_templates WHERE family_id=?",(family,)).fetchone()[0]
            if parent["version"]!=latest:
                raise Conflict("Revise the latest workflow template")
            version=latest+1
        snapshot=[]
        for i,stage in enumerate(stages):
            if set(stage)-{'auto_checks','depends_on','rag_query','web_query','delegate_agents'}!={"agent_id","model_profile","instruction","call_budget"}:
                raise Conflict("Invalid workflow stage")
            checks=stage.get("auto_checks",[])
            if not isinstance(checks,list) or len(checks)>10 or any(not isinstance(c,dict) or set(c)!={"operator","text"} or c["operator"] not in {"contains","not_contains"} or not isinstance(c["text"],str) or not 1<=len(c["text"].strip())<=200 for c in checks):
                raise Conflict("Invalid automatic handoff rules")
            if checks and i==len(stages)-1:
                raise Conflict("Final step always requires human approval")
            for field in ("rag_query","web_query"):
                query=stage.get(field)
                if query is not None and (not isinstance(query,str) or not 1<=len(query.strip())<=500):
                    raise Conflict("Stage research query must contain 1–500 characters")
            instruction=stage["instruction"]
            budget=stage["call_budget"]
            if not isinstance(instruction,str) or not 1<=len(instruction.strip())<=2000 or type(budget) is not int or not 1<=budget<=3:
                raise Conflict("Stage instruction and budget 1–3 required")
            agent=db.execute("SELECT * FROM agents WHERE id=?",(stage["agent_id"],)).fetchone()
            if not agent: raise KeyError("Agent version")
            model=registry.get(stage["model_profile"])
            if agent["mode"]!=model.mode:
                raise Conflict("Agent and selected profile must use the same mode")
            candidates=stage.get("delegate_agents") or []
            options=[]
            if candidates:
                if not isinstance(candidates,list) or not 2<=len(candidates)<=3 or len(set(candidates))!=len(candidates) or stage["agent_id"] not in candidates or stages[0]["agent_id"] in candidates:
                    raise Conflict("Choose 2–3 distinct specialist agents including the stage agent and excluding supervisor")
                for aid in candidates:
                    a=db.execute("SELECT id,name,version,mode FROM agents WHERE id=?",(aid,)).fetchone()
                    if not a or a["mode"]!=model.mode: raise Conflict("Specialist agent unavailable or incompatible")
                    options.append(dict(a))
            snapshot.append({**stage,"delegate_options":options,"agent_name":agent["name"],"agent_version":agent["version"],
                             "mode":model.mode,"model":model.model,"fingerprint":model.fingerprint})
        if len({s["mode"] for s in snapshot})!=1:
            raise Conflict("Do not mix demo and live stages")
        db.execute("INSERT INTO workflow_templates VALUES(?,?,?,?,?,?,?,?)",
                   (tid,family,version,parent_id,name.strip(),canonical(snapshot),SKILL_VERSION,now))
        return as_template(db.execute("SELECT * FROM workflow_templates WHERE id=?",(tid,)).fetchone())

def _detail(db,rid):
    run=db.execute("SELECT * FROM workflow_runs WHERE id=?",(rid,)).fetchone()
    if not run: raise KeyError("Workflow run")
    result=dict(run)
    result["evidence"]=json.loads(result["evidence"]) if result["evidence"] else None
    t=db.execute("SELECT * FROM workflow_templates WHERE id=?",(run["template_id"],)).fetchone()
    result["template"]=as_template(t)
    rows={r["seq"]:dict(r) for r in db.execute("""SELECT w.seq,w.job_id,j.status,j.review_note,j.review_digest,
        p.output,p.error,j.agent_id AS selected_agent_id,(SELECT COALESCE(SUM(call_reservations),0) FROM runs WHERE job_id=j.id) AS reserved
        FROM workflow_steps w JOIN jobs j ON j.id=w.job_id JOIN phases p ON p.job_id=j.id AND p.seq=0
        WHERE w.run_id=?""",(rid,))}
    result["steps"]=[]
    for i,stage in enumerate(result["template"]["stages"]):
        row=rows.get(i,{"seq":i,"job_id":None,"status":"pending","review_note":None,"review_digest":None,"output":None,"error":None,"reserved":0})
        row["output"]=json.loads(row["output"]) if row["output"] else None
        row["approval_digest"]=digest([row["output"]]) if row["status"]=="review" and row["output"] else None
        chosen=next((a for a in stage.get("delegate_options",[]) if a["id"]==row.get("selected_agent_id")),None)
        result["steps"].append({**stage,**row,"depends_on":dependencies(stage,i),**({"agent_name":chosen["name"],"agent_version":chosen["version"]} if chosen else {})})
    result["call_budget"]=sum(s["call_budget"] for s in result["steps"])
    result["reserved_calls"]=sum(s["reserved"] for s in result["steps"])
    return result

def detail(store,rid):
    with store.connection() as db:
        db.execute("BEGIN")
        return _detail(db,rid)

def runs(store):
    with store.connection() as db:
        return [dict(r) for r in db.execute("""SELECT r.id,r.template_id,r.status,r.cursor,r.created,r.updated,r.error,
            t.name,t.version,(SELECT count(*) FROM workflow_steps WHERE run_id=r.id) AS started
            FROM workflow_runs r JOIN workflow_templates t ON t.id=r.template_id
            ORDER BY r.created DESC LIMIT 100""")]

def research_plan(stages,document_ids,search_query):
    rag=any(s.get("rag_query") for s in stages)
    web=any(s.get("web_query") for s in stages)
    if rag and not document_ids: raise Conflict("Stage RAG requires selected documents")
    # Shared retrieval is still available to steps that do not override it.
    count=int(bool(document_ids))+int(bool(search_query))+sum(bool(s.get("rag_query"))+bool(s.get("web_query")) for s in stages)
    if count>6: raise Conflict("Maximum six research operations per workflow start")
    return bool(document_ids),bool(search_query or web)

def start(store,registry,template_id,objective,data_class,document_ids=(),search_query=None,providers=None,schedule_claim=None):
    if not isinstance(objective,str) or not 1<=len(objective.strip())<=4000 or data_class not in {"PUBLIC","SYNTHETIC"}:
        raise Conflict("Objective and allowed data class required")
    if len(document_ids)>10 or len(set(document_ids))!=len(document_ids):
        raise Conflict("Choose at most ten unique documents")
    if search_query is not None and not 1<=len(search_query.strip())<=500:
        raise Conflict("Search query 1–500 characters required")
    if (document_ids or search_query) and providers is None:
        raise Conflict("Provider registry unavailable")
    # Read configuration and grants before any outbound request. No write lock over HTTP.
    with store.connection() as db:
        t=db.execute("SELECT * FROM workflow_templates WHERE id=?",(template_id,)).fetchone()
        if not t: raise KeyError("Workflow template")
        stages=json.loads(t["stages"])
        if t["skill_version"]!=SKILL_VERSION or any(registry.resolve(s["fingerprint"]) is None for s in stages):
            raise Conflict("Template configuration changed; create a new revision")
        if db.execute("SELECT count(*) FROM workflow_runs WHERE status='active'").fetchone()[0]>=20:
            raise Conflict("Maximum 20 active workflows")
        if document_ids and not all(knowledge.allowed(db,a,document_ids) for a in agent_ids(stages)):
            raise Conflict("Every workflow agent must have grants for all shared documents")
    need_rag,need_web=research_plan(stages,document_ids,search_query)
    if (need_rag or need_web) and providers is None: raise Conflict("Provider registry unavailable")
    evidence=None
    if need_rag or need_web:
        evidence={"knowledge":None,"web":None}
        # Resolve selected profiles once per start, so an operator switch cannot mix them.
        profile=providers.resolve(store,"search") if need_web else None
        if profile and (profile["provider"]=="disabled" or profile["provider"]=="mock" and stages[0]["mode"]!="mock"):
            raise Conflict("Selected search profile is disabled or incompatible")
        index=providers.index(store) if need_rag else None
        if document_ids:
            sources=knowledge.search(store,index,stages[0]["agent_id"],list(document_ids),objective)
            if not sources: raise Conflict("No matching workflow document source")
            evidence["knowledge"]={"document_ids":list(document_ids),"embedding":index.identity,
                                   "data_class":data_class,"sources":sources}
        if search_query:
            result=websearch.search(store,search_query,data_class,profile)
            if not result["results"]: raise Conflict("No workflow web results")
            evidence["web"]=result
        overrides={}
        for i,stage in enumerate(stages):
            local={}
            if stage.get("rag_query"):
                query=stage["rag_query"]
                sources=knowledge.search(store,index,stage["agent_id"],list(document_ids),query)
                if not sources: raise Conflict("No matching stage document source")
                # Distinct IDs across the run; predecessor citations cannot silently alias new sources.
                sources=[{**s,"source":"S"+str(100+10*i+j)} for j,s in enumerate(sources,1)]
                local["knowledge"]={"document_ids":list(document_ids),"embedding":index.identity,
                                    "data_class":data_class,"query":query,"sources":sources}
            if stage.get("web_query"):
                result=websearch.search(store,stage["web_query"],data_class,profile)
                if not result["results"]: raise Conflict("No stage web results")
                local["web"]={**result,"results":[{**s,"source":"W"+str(100+10*i+j)} for j,s in enumerate(result["results"],1)]}
            if local: overrides[str(i)]=local
        if overrides: evidence["stages"]=overrides
    now=time.time();rid=uuid.uuid4().hex
    with store.connection(True) as db:
        t=db.execute("SELECT * FROM workflow_templates WHERE id=?",(template_id,)).fetchone()
        if not t: raise KeyError("Workflow template")
        if t["skill_version"]!=SKILL_VERSION or any(registry.resolve(s["fingerprint"]) is None for s in json.loads(t["stages"])):
            raise Conflict("Template configuration changed; create a new revision")
        if db.execute("SELECT count(*) FROM workflow_runs WHERE status='active'").fetchone()[0]>=20:
            raise Conflict("Maximum 20 active workflows")
        if document_ids and not all(knowledge.allowed(db,a,document_ids) for a in agent_ids(json.loads(t["stages"]))):
            raise Conflict("Workflow knowledge permission changed")
        if schedule_claim:
            sid,lease=schedule_claim
            s=db.execute("SELECT * FROM workflow_schedules WHERE id=?",(sid,)).fetchone()
            if not s or not s["enabled"] or s["lease"]!=lease or s["lease_until"]<=now:
                raise Conflict("Schedule claim no longer valid")
        db.execute("""INSERT INTO workflow_runs(id,template_id,objective,data_class,status,created,updated,evidence)
            VALUES(?,?,?,?,'active',?,?,?)""",(rid,template_id,objective.strip(),data_class,now,now,canonical(evidence) if evidence else None))
        if schedule_claim:
            db.execute("UPDATE workflow_schedules SET last_run_id=?,lease=NULL,lease_until=NULL,enabled=CASE WHEN attempts>=max_runs THEN 0 ELSE enabled END,last_error=NULL WHERE id=?",(rid,sid))
        return _detail(db,rid)

def stop(db,rid,status,reason,now):
    if status in {"stopped","cancelled"}:
        # No queued sibling may execute after a failed branch. Preserve failed/blocked evidence.
        db.execute("""UPDATE phases SET status='cancelled' WHERE status IN ('queued','pending')
            AND job_id IN (SELECT job_id FROM workflow_steps WHERE run_id=?)""",(rid,))
        db.execute("""UPDATE jobs SET status='cancelled',updated=? WHERE status IN ('queued','review')
            AND id IN (SELECT job_id FROM workflow_steps WHERE run_id=?)""",(now,rid))
    db.execute("UPDATE workflow_runs SET status=?,error=?,updated=? WHERE id=?",(status,reason,now,rid))

def advance(store,registry):
    """Atomically enqueue dependency-ready nodes; unique run/seq links prevent duplicates."""
    now=time.time();changed=0
    with store.connection(True) as db:
        active=db.execute("""SELECT r.*,t.name,t.stages,t.skill_version FROM workflow_runs r
            JOIN workflow_templates t ON t.id=r.template_id WHERE r.status='active' ORDER BY r.created LIMIT 20""").fetchall()
        for run in active:
            rid=run["id"];stages=json.loads(run["stages"])
            parents=validate_graph(stages)
            linked={r["seq"]:dict(r) for r in db.execute("""SELECT w.seq,j.id,j.status,j.review_digest,p.output
                FROM workflow_steps w JOIN jobs j ON j.id=w.job_id JOIN phases p ON p.job_id=j.id AND p.seq=0
                WHERE w.run_id=?""",(rid,))}
            evidence=json.loads(run["evidence"]) if run["evidence"] else {}
            docs=evidence.get("knowledge")
            if docs and not all(knowledge.allowed(db,a,docs["document_ids"]) for a in agent_ids(stages)):
                stop(db,rid,"stopped","Workflow knowledge grant revoked",now);changed+=1
                continue
            failed=next((i for i,r in linked.items() if r["status"] not in {"queued","running","review","approved"}),None)
            if failed is not None:
                stop(db,rid,"stopped","Stage "+str(failed+1)+" "+linked[failed]["status"],now);changed+=1
                continue
            options=stages[-1].get("delegate_options",[])
            if options and 0 in linked and linked[0]["status"]=="review":
                r=linked[0];out=json.loads(r["output"]);chosen=route_choice(out,options)
                if not chosen:
                    stop(db,rid,"stopped","Supervisor returned no allowed delegation decision",now);changed+=1
                    continue
                sha=digest([out])
                db.execute("UPDATE jobs SET status='approved',reviewed=?,updated=?,review_note=?,review_digest=? WHERE id=? AND status='review'",(now,now,"AUTO: supervisor selected "+chosen["name"]+" · v"+str(chosen["version"]),sha,r["id"]))
                r.update(status="approved",review_digest=sha)
            for i,r in linked.items():
                if r["status"]!="review" or i==len(stages)-1 or not stages[i].get("auto_checks"): continue
                output=json.loads(r["output"])
                checks=evaluate(output,stages[i]["auto_checks"],stages[i]["mode"])
                if not output["blockers"] and all(c["passed"] for c in checks):
                    sha=digest([output])
                    db.execute("UPDATE jobs SET status='approved',reviewed=?,updated=?,review_note=?,review_digest=? WHERE id=? AND status='review'",
                               (now,now,"AUTO: operator-configured literal handoff rules passed; not human review",sha,r["id"]))
                    r.update(status="approved",review_digest=sha)
            if len(linked)==len(stages) and all(r["status"]=="approved" for r in linked.values()):
                stop(db,rid,"completed",None,now);changed+=1
                continue
            ready=[i for i,ds in enumerate(parents) if i not in linked and all(d in linked and linked[d]["status"]=="approved" for d in ds)]
            prepared=[]
            for i in ready:
                stage=stages[i]
                if stage.get("delegate_options"):
                    chosen=route_choice(json.loads(linked[0]["output"]),stage["delegate_options"])
                    if not chosen:
                        stop(db,rid,"stopped","Invalid delegation decision",now);changed+=1
                        break
                    stage={**stage,"agent_id":chosen["id"],"agent_name":chosen["name"],"agent_version":chosen["version"]}
                model=registry.resolve(stage["fingerprint"])
                if model is None or run["skill_version"]!=SKILL_VERSION:
                    stop(db,rid,"stopped","Pinned configuration unavailable; no new job",now);changed+=1
                    break
                sources=[]
                for d in parents[i]:
                    r=linked[d];prior=json.loads(r["output"])
                    if r["review_digest"]!=digest([prior]) or prior["blockers"]:
                        break
                    sources.append({"source_job_id":r["id"],"review_digest":r["review_digest"],
                                    "summary":prior["summary"],"content":prior["content"]})
                if len(sources)!=len(parents[i]):
                    stop(db,rid,"stopped","Previous approval evidence mismatch",now);changed+=1
                    break
                # Preserve the old single-parent contract. Multi-parent inputs are individually identified.
                context=canonical(sources[0] if len(sources)==1 else {"sources":sources}) if sources else None
                prepared.append((i,stage,model,context))
            else:
                for seq,stage,model,context in prepared:
                    jid=uuid.uuid4().hex
                    task={"workflow_objective":run["objective"],"stage_instruction":stage["instruction"]}
                    if seq==0 and options:
                        task["factory_supervisor_options"]=[{"choice":i,"name":o["name"],"version":o["version"]} for i,o in enumerate(options,1)]
                    requirement=canonical(task)
                    db.execute("""INSERT INTO jobs(id,title,requirement,kind,agent_id,mode,model,fingerprint,skill_version,
                        status,created,updated,call_budget,model_profile,workflow_context,knowledge_context,web_context)
                        VALUES(?,?,?,'agent',?,?,?,?,?,'queued',?,?,?,?,?,?,?)""",
                        (jid,(run["name"]+" · "+str(seq+1)+" / "+str(len(stages)))[:100],requirement,stage["agent_id"],
                         model.mode,model.model,model.fingerprint,SKILL_VERSION,now,now,stage["call_budget"],model.profile_id,context,
                         canonical(evidence.get("stages",{}).get(str(seq),{}).get("knowledge",docs)) if docs else None,
                         canonical(evidence.get("stages",{}).get(str(seq),{}).get("web",evidence.get("web"))) if evidence.get("stages",{}).get(str(seq),{}).get("web",evidence.get("web")) else None))
                    db.execute("INSERT INTO phases(job_id,seq,code,status) VALUES(?,0,'RUN','queued')",(jid,))
                    db.execute("INSERT INTO workflow_steps VALUES(?,?,?,?)",(rid,seq,jid,now))
                    db.execute("UPDATE workflow_runs SET cursor=MAX(cursor,?),updated=? WHERE id=?",(seq,now,rid))
                    changed+=1
    return changed

def cancel(store,rid):
    now=time.time()
    with store.connection(True) as db:
        run=db.execute("SELECT * FROM workflow_runs WHERE id=?",(rid,)).fetchone()
        if not run: raise KeyError("Workflow run")
        if run["status"]!="active": raise Conflict("Workflow is not active")
        if db.execute("""SELECT 1 FROM workflow_steps w JOIN jobs j ON j.id=w.job_id
            WHERE w.run_id=? AND j.status='running'""",(rid,)).fetchone():
            raise Conflict("Cannot interrupt an active model call")
        stop(db,rid,"cancelled","Operator cancelled remaining stages",now)
        return _detail(db,rid)
