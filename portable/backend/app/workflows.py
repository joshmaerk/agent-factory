"""Durable, human-gated sequential agent workflows; no dynamic delegation."""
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

def create_template(store,registry,name,stages,parent_id=None):
    if not isinstance(name,str) or not 1<=len(name.strip())<=100 or not 2<=len(stages)<=6:
        raise Conflict("Choose a name and 2–6 stages")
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
            if set(stage)-{'auto_checks'}!={"agent_id","model_profile","instruction","call_budget"}:
                raise Conflict("Invalid workflow stage")
            checks=stage.get("auto_checks",[])
            if not isinstance(checks,list) or len(checks)>10 or any(not isinstance(c,dict) or set(c)!={"operator","text"} or c["operator"] not in {"contains","not_contains"} or not isinstance(c["text"],str) or not 1<=len(c["text"].strip())<=200 for c in checks):
                raise Conflict("Invalid automatic handoff rules")
            if checks and i==len(stages)-1:
                raise Conflict("Final step always requires human approval")
            instruction=stage["instruction"]
            budget=stage["call_budget"]
            if not isinstance(instruction,str) or not 1<=len(instruction.strip())<=2000 or type(budget) is not int or not 1<=budget<=3:
                raise Conflict("Stage instruction and budget 1–3 required")
            agent=db.execute("SELECT * FROM agents WHERE id=?",(stage["agent_id"],)).fetchone()
            if not agent: raise KeyError("Agent version")
            model=registry.get(stage["model_profile"])
            if agent["mode"]!=model.mode:
                raise Conflict("Agent and selected profile must use the same mode")
            snapshot.append({**stage,"agent_name":agent["name"],"agent_version":agent["version"],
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
        p.output,p.error,(SELECT COALESCE(SUM(call_reservations),0) FROM runs WHERE job_id=j.id) AS reserved
        FROM workflow_steps w JOIN jobs j ON j.id=w.job_id JOIN phases p ON p.job_id=j.id AND p.seq=0
        WHERE w.run_id=?""",(rid,))}
    result["steps"]=[]
    for i,stage in enumerate(result["template"]["stages"]):
        row=rows.get(i,{"seq":i,"job_id":None,"status":"pending","review_note":None,"review_digest":None,"output":None,"error":None,"reserved":0})
        row["output"]=json.loads(row["output"]) if row["output"] else None
        row["approval_digest"]=digest([row["output"]]) if row["status"]=="review" and row["output"] else None
        result["steps"].append({**stage,**row})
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
        if document_ids and not all(knowledge.allowed(db,s["agent_id"],document_ids) for s in stages):
            raise Conflict("Every workflow agent must have grants for all shared documents")
    evidence=None
    if document_ids or search_query:
        evidence={"knowledge":None,"web":None}
        if document_ids:
            index=providers.index(store)
            sources=knowledge.search(store,index,stages[0]["agent_id"],list(document_ids),objective)
            if not sources: raise Conflict("No matching workflow document source")
            evidence["knowledge"]={"document_ids":list(document_ids),"embedding":index.identity,
                                   "data_class":data_class,"sources":sources}
        if search_query:
            profile=providers.resolve(store,"search")
            if profile["provider"]=="mock" and stages[0]["mode"]!="mock":
                raise Conflict("Mock search cannot be sent to a live workflow")
            result=websearch.search(store,search_query,data_class,profile)
            if not result["results"]: raise Conflict("No workflow web results")
            evidence["web"]=result
    now=time.time();rid=uuid.uuid4().hex
    with store.connection(True) as db:
        t=db.execute("SELECT * FROM workflow_templates WHERE id=?",(template_id,)).fetchone()
        if not t: raise KeyError("Workflow template")
        if t["skill_version"]!=SKILL_VERSION or any(registry.resolve(s["fingerprint"]) is None for s in json.loads(t["stages"])):
            raise Conflict("Template configuration changed; create a new revision")
        if db.execute("SELECT count(*) FROM workflow_runs WHERE status='active'").fetchone()[0]>=20:
            raise Conflict("Maximum 20 active workflows")
        if document_ids and not all(knowledge.allowed(db,s["agent_id"],document_ids) for s in json.loads(t["stages"])):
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
    db.execute("UPDATE workflow_runs SET status=?,error=?,updated=? WHERE id=?",(status,reason,now,rid))

def advance(store,registry):
    """Atomic link+job creation; repeat ticks or restarts cannot duplicate a step."""
    now=time.time();changed=0
    with store.connection(True) as db:
        active=db.execute("""SELECT r.*,t.name,t.stages,t.skill_version FROM workflow_runs r
            JOIN workflow_templates t ON t.id=r.template_id WHERE r.status='active' ORDER BY r.created LIMIT 20""").fetchall()
        for run in active:
            rid=run["id"];seq=run["cursor"];stages=json.loads(run["stages"])
            linked=db.execute("""SELECT j.id,j.status,j.review_digest,p.output FROM workflow_steps w
                JOIN jobs j ON j.id=w.job_id JOIN phases p ON p.job_id=j.id AND p.seq=0
                WHERE w.run_id=? AND w.seq=?""",(rid,seq)).fetchone()
            if linked:
                if linked["status"]=="review" and seq<len(stages)-1 and stages[seq].get("auto_checks"):
                    output=json.loads(linked["output"])
                    evidence=json.loads(run["evidence"]) if run["evidence"] else {}
                    docs=evidence.get("knowledge")
                    if docs and not knowledge.allowed(db,stages[seq]["agent_id"],docs["document_ids"]):
                        stop(db,rid,"stopped","Workflow knowledge grant revoked",now);changed+=1
                        continue
                    checks=evaluate(output,stages[seq]["auto_checks"],stages[seq]["mode"])
                    # Literal checks are not semantic verification. Only intermediate agent jobs.
                    if not output["blockers"] and all(c["passed"] for c in checks):
                        sha=digest([output])
                        db.execute("UPDATE jobs SET status='approved',reviewed=?,updated=?,review_note=?,review_digest=? WHERE id=? AND status='review'",
                                   (now,now,"AUTO: operator-configured literal handoff rules passed; not human review",sha,linked["id"]))
                        linked={**dict(linked),"status":"approved","review_digest":sha}
                if linked["status"] in {"queued","running","review"}:
                    continue
                if linked["status"]!="approved":
                    stop(db,rid,"stopped","Stage "+str(seq+1)+" "+linked["status"],now);changed+=1
                    continue
                if seq+1==len(stages):
                    stop(db,rid,"completed",None,now);changed+=1
                    continue
                seq+=1
            stage=stages[seq]
            model=registry.resolve(stage["fingerprint"])
            if model is None or run["skill_version"]!=SKILL_VERSION:
                stop(db,rid,"stopped","Pinned configuration unavailable; no new job",now);changed+=1
                continue
            context=None
            if seq:
                prior=json.loads(linked["output"])
                if linked["review_digest"]!=digest([prior]):
                    stop(db,rid,"stopped","Previous approval evidence mismatch",now);changed+=1
                    continue
                context=canonical({"source_job_id":linked["id"],"review_digest":linked["review_digest"],
                                   "summary":prior["summary"],"content":prior["content"]})
            evidence=json.loads(run["evidence"]) if run["evidence"] else {}
            docs=evidence.get("knowledge")
            if docs and not knowledge.allowed(db,stage["agent_id"],docs["document_ids"]):
                stop(db,rid,"stopped","Workflow knowledge grant revoked",now);changed+=1
                continue
            jid=uuid.uuid4().hex
            requirement=canonical({"workflow_objective":run["objective"],"stage_instruction":stage["instruction"]})
            db.execute("""INSERT INTO jobs(id,title,requirement,kind,agent_id,mode,model,fingerprint,skill_version,
                status,created,updated,call_budget,model_profile,workflow_context,knowledge_context,web_context)
                VALUES(?,?,?,'agent',?,?,?,?,?,'queued',?,?,?,?,?,?,?)""",
                (jid,(run["name"]+" · "+str(seq+1)+" / "+str(len(stages)))[:100],requirement,stage["agent_id"],
                 model.mode,model.model,model.fingerprint,SKILL_VERSION,now,now,stage["call_budget"],model.profile_id,context,
                 canonical(docs) if docs else None,canonical(evidence["web"]) if evidence.get("web") else None))
            db.execute("INSERT INTO phases(job_id,seq,code,status) VALUES(?,0,'RUN','queued')",(jid,))
            db.execute("INSERT INTO workflow_steps VALUES(?,?,?,?)",(rid,seq,jid,now))
            db.execute("UPDATE workflow_runs SET cursor=?,updated=? WHERE id=?",(seq,now,rid))
            changed+=1
    return changed

def cancel(store,rid):
    now=time.time()
    with store.connection(True) as db:
        run=db.execute("SELECT * FROM workflow_runs WHERE id=?",(rid,)).fetchone()
        if not run: raise KeyError("Workflow run")
        if run["status"]!="active": raise Conflict("Workflow is not active")
        child=db.execute("""SELECT j.id,j.status FROM workflow_steps w JOIN jobs j ON j.id=w.job_id
            WHERE w.run_id=? AND w.seq=?""",(rid,run["cursor"])).fetchone()
        if child and child["status"]=="running":
            raise Conflict("Cannot interrupt an active model call")
        if child and child["status"] in {"queued","review","blocked"}:
            db.execute("UPDATE phases SET status='cancelled' WHERE job_id=? AND status IN ('queued','pending')",(child["id"],))
            db.execute("UPDATE jobs SET status='cancelled',updated=? WHERE id=?",(now,child["id"]))
        stop(db,rid,"cancelled","Operator cancelled remaining stages",now)
        return _detail(db,rid)
