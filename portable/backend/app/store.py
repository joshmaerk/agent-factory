"""SQLite transactional state machine. Only server/worker code changes state."""
from contextlib import contextmanager
import hashlib
import json
import sqlite3
import time
import uuid
from .catalog import FACTORY_PHASES, MAX_ATTEMPTS, LEASE_SECONDS, SKILLS, SKILL_VERSION
from .lifecycle import parse_skill, evaluate, asset_hash
from .models import resolve_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, requirement TEXT NOT NULL,
 kind TEXT NOT NULL, agent_id TEXT REFERENCES agents(id), mode TEXT NOT NULL,
 model TEXT NOT NULL, fingerprint TEXT NOT NULL, skill_version TEXT NOT NULL,
 status TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL,
 reviewed REAL, review_note TEXT, review_digest TEXT
);
CREATE TABLE IF NOT EXISTS phases (
 job_id TEXT NOT NULL REFERENCES jobs(id), seq INTEGER NOT NULL, code TEXT NOT NULL,
 status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, ready REAL NOT NULL DEFAULT 0,
 lease TEXT, expires REAL, output TEXT, error TEXT,
 PRIMARY KEY(job_id, seq)
);
CREATE TABLE IF NOT EXISTS runs (
 id TEXT PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id), seq INTEGER NOT NULL,
 attempt INTEGER NOT NULL, status TEXT NOT NULL, started REAL NOT NULL, finished REAL,
 call_reservations INTEGER NOT NULL, error TEXT, UNIQUE(job_id, seq, attempt)
);
CREATE TABLE IF NOT EXISTS agents (
 id TEXT PRIMARY KEY, job_id TEXT NOT NULL UNIQUE REFERENCES jobs(id),
 name TEXT NOT NULL, instructions TEXT NOT NULL, mode TEXT NOT NULL,
 model TEXT NOT NULL, version INTEGER NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS custom_skills (
 id TEXT PRIMARY KEY, slug TEXT NOT NULL, version INTEGER NOT NULL,
 description TEXT NOT NULL, body TEXT NOT NULL, markdown TEXT NOT NULL,
 sha256 TEXT NOT NULL, created REAL NOT NULL, UNIQUE(slug,version)
);
CREATE TABLE IF NOT EXISTS job_skills (
 job_id TEXT NOT NULL REFERENCES jobs(id), skill_id TEXT NOT NULL REFERENCES custom_skills(id),
 PRIMARY KEY(job_id,skill_id)
);
CREATE TABLE IF NOT EXISTS schedules (
 id TEXT PRIMARY KEY,title TEXT NOT NULL,requirement TEXT NOT NULL,
 agent_id TEXT NOT NULL REFERENCES agents(id),interval_minutes INTEGER NOT NULL,
 max_runs INTEGER NOT NULL,call_budget INTEGER NOT NULL,data_class TEXT NOT NULL,
 fingerprint TEXT NOT NULL,skill_version TEXT NOT NULL,enabled INTEGER NOT NULL,
 created REAL NOT NULL,next_due REAL NOT NULL,created_runs INTEGER NOT NULL,
 last_job_id TEXT REFERENCES jobs(id),last_error TEXT
);
CREATE INDEX IF NOT EXISTS phase_queue ON phases(status, ready);
CREATE INDEX IF NOT EXISTS jobs_agent_activity ON jobs(agent_id,status,updated,id);
"""

def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

def digest(outputs):
    return hashlib.sha256(canonical(outputs).encode()).hexdigest()

class Conflict(ValueError):
    pass

class Store:
    def __init__(self, path):
        self.path = str(path)
        self.engine="postgresql" if self.path.startswith(("postgresql://","postgres://")) else "sqlite"

    @contextmanager
    def connection(self, write=False):
        if self.engine=="postgresql":
            from .postgres import connection
            with connection(self.path,write) as db: yield db
            return
        db = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=15000")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.commit()
        except BaseException:
            if write:
                db.rollback()
            raise
        finally:
            db.close()

    def init(self):
        with self.connection() as db:
            if self.engine=="sqlite": db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
        # Additive migration; existing v0.1 jobs and approved agent IDs are preserved.
        with self.connection(True) as db:
            if self.engine=="postgresql":
                from .postgres import ensure_job_fk
                ensure_job_fk(db)
            migrations={
                "jobs":{"source_agent_id":"TEXT REFERENCES agents(id)",
                        "call_budget":"INTEGER NOT NULL DEFAULT 18",
                        "criteria":"TEXT NOT NULL DEFAULT '[]'",
                        "evaluation":"TEXT NOT NULL DEFAULT '[]'",
                        "schedule_id":"TEXT REFERENCES schedules(id)",
                        "model_profile":"TEXT NOT NULL DEFAULT 'default'",
                        "workflow_context":"TEXT",
                        "knowledge_context":"TEXT","web_context":"TEXT"},
                "schedules":{"model_profile":"TEXT NOT NULL DEFAULT 'default'"},
                "agents":{"family_id":"TEXT","parent_id":"TEXT REFERENCES agents(id)"},
                "runs":{"prompt_tokens":"INTEGER","completion_tokens":"INTEGER"}
            }
            for table, columns in migrations.items():
                existing={r["name"] for r in db.execute(f"PRAGMA table_info({table})")}
                for name, declaration in columns.items():
                    if name not in existing:
                        db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")
            db.execute("UPDATE agents SET family_id=id WHERE family_id IS NULL")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS agent_family_version ON agents(family_id,version)")

        from . import costs
        costs.init(self)

    def import_skill(self, markdown):
        slug,description,body=parse_skill(markdown)
        sha=asset_hash(markdown)
        with self.connection(True) as db:
            existing=db.execute("SELECT * FROM custom_skills WHERE slug=? AND sha256=?",(slug,sha)).fetchone()
            if existing:
                return dict(existing)
            version=db.execute("SELECT COALESCE(MAX(version),0)+1 FROM custom_skills WHERE slug=?",(slug,)).fetchone()[0]
            key=uuid.uuid4().hex
            db.execute("INSERT INTO custom_skills VALUES(?,?,?,?,?,?,?,?)",(key,slug,version,description,body,markdown,sha,time.time()))
            return dict(db.execute("SELECT * FROM custom_skills WHERE id=?",(key,)).fetchone())

    def custom_skills(self):
        with self.connection() as db:
            return [dict(r) for r in db.execute("SELECT * FROM custom_skills ORDER BY slug,version DESC")]

    def create(self, title, requirement, settings, agent_id=None, source_agent_id=None,
               skill_ids=(), criteria=(), call_budget=None, knowledge_context=None, web_context=None):
        if agent_id and source_agent_id:
            raise Conflict("Choose execution or revision, not both")
        if len(skill_ids)>5 or len(set(skill_ids))!=len(skill_ids) or len(criteria)>10:
            raise Conflict("Too many or duplicate selections")
        if criteria and not agent_id:
            raise Conflict("Literal evaluation is available for agent execution only")
        for c in criteria:
            if not isinstance(c,dict) or set(c)!={"operator","text"} or c["operator"] not in {"contains","not_contains"} or not isinstance(c["text"],str) or not 1<=len(c["text"].strip())<=200:
                raise Conflict("Invalid evaluation criterion")
        call_budget=(3 if agent_id else 18) if call_budget is None else call_budget
        if type(call_budget) is not int or not 1<=call_budget<=18:
            raise Conflict("Call budget must be 1–18")
        now, job_id = time.time(), uuid.uuid4().hex
        with self.connection(True) as db:
            if agent_id:
                agent = db.execute("SELECT * FROM agents WHERE id=?", (agent_id,)).fetchone()
                if not agent:
                    raise KeyError("Agent not found")
                if agent["mode"] == "mock" and settings.mode != "mock":
                    raise Conflict("Demo agents cannot run against a live provider; redesign first")
            if source_agent_id:
                source=db.execute("SELECT * FROM agents WHERE id=?",(source_agent_id,)).fetchone()
                if not source:
                    raise KeyError("Source agent not found")
                if source["mode"]!=settings.mode:
                    raise Conflict("Revision requires the same provider mode; design a new agent instead")
                latest=db.execute("SELECT MAX(version) FROM agents WHERE family_id=?",(source["family_id"],)).fetchone()[0]
                if source["version"]!=latest:
                    raise Conflict("Revise the latest approved version")
            for skill_id in skill_ids:
                if not db.execute("SELECT 1 FROM custom_skills WHERE id=?",(skill_id,)).fetchone():
                    raise KeyError("Skill revision not found")
            if knowledge_context:
                from .knowledge import allowed
                if not agent_id or not allowed(db,agent_id,knowledge_context["document_ids"]):
                    raise Conflict("Missing knowledge grant")
            codes = ("RUN",) if agent_id else FACTORY_PHASES
            db.execute("""INSERT INTO jobs(id,title,requirement,kind,agent_id,mode,model,
                fingerprint,skill_version,status,created,updated)
                VALUES(?,?,?,?,?,?,?,?,?,'queued',?,?)""",
                (job_id,title,requirement,"agent" if agent_id else "factory",agent_id,
                 settings.mode,settings.model,settings.fingerprint,SKILL_VERSION,now,now))
            db.execute("UPDATE jobs SET source_agent_id=?,call_budget=?,criteria=?,model_profile=? WHERE id=?",
                       (source_agent_id,call_budget,canonical(list(criteria)),settings.profile_id,job_id))
            if knowledge_context:
                db.execute("UPDATE jobs SET knowledge_context=? WHERE id=?",(canonical(knowledge_context),job_id))
            if web_context:
                if not agent_id: raise Conflict("Search synthesis requires an approved agent")
                db.execute("UPDATE jobs SET web_context=? WHERE id=?",(canonical(web_context),job_id))
            db.executemany("INSERT INTO job_skills VALUES(?,?)",[(job_id,k) for k in skill_ids])
            db.executemany("INSERT INTO phases(job_id,seq,code,status) VALUES(?,?,?,?)",
                [(job_id,i,code,"queued" if i == 0 else "pending") for i,code in enumerate(codes)])
        return self.detail(job_id)

    def jobs(self):
        with self.connection() as db:
            return [dict(x) for x in db.execute("""SELECT j.id,j.title,j.kind,j.status,j.mode,j.model,j.created,j.updated,j.call_budget,j.model_profile,
                (SELECT count(*) FROM phases p WHERE p.job_id=j.id AND p.status='done') AS completed,
                (SELECT count(*) FROM phases p WHERE p.job_id=j.id) AS total
                FROM jobs j ORDER BY created DESC LIMIT 100""")]

    def agent_activity(self):
        """Counts across the complete job history, not the capped job list."""
        with self.connection() as db:
            return [dict(r) for r in db.execute("""SELECT a.id AS agent_id,
                (SELECT count(*) FROM jobs j WHERE j.agent_id=a.id AND j.status='running') AS running,
                (SELECT count(*) FROM jobs j WHERE j.agent_id=a.id AND j.status='queued') AS queued,
                (SELECT count(*) FROM jobs j WHERE j.agent_id=a.id AND j.status='review') AS review,
                (SELECT count(*) FROM jobs j WHERE j.agent_id=a.id AND j.status='blocked') AS blocked,
                (SELECT j.id FROM jobs j WHERE j.agent_id=a.id AND j.status IN ('running','queued','review','blocked')
                 ORDER BY CASE j.status WHEN 'running' THEN 0 WHEN 'review' THEN 1 WHEN 'blocked' THEN 2 ELSE 3 END,
                 j.updated DESC,j.id LIMIT 1) AS focus_job_id
                FROM agents a ORDER BY a.created DESC""")]

    def agents(self):
        with self.connection() as db:
            return [dict(x) for x in db.execute("SELECT * FROM agents ORDER BY created DESC")]

    def detail(self, job_id):
        with self.connection() as db:
            db.execute("BEGIN")
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not row:
                raise KeyError("Request not found")
            job = dict(row)
            job.pop("fingerprint")
            job["web_context"]=json.loads(job["web_context"]) if job["web_context"] else None
            job["knowledge_context"]=json.loads(job["knowledge_context"]) if job["knowledge_context"] else None
            job["workflow_context"]=json.loads(job["workflow_context"]) if job["workflow_context"] else None
            job["criteria"]=json.loads(job["criteria"])
            job["evaluation"]=json.loads(job["evaluation"])
            job["skills"]=[dict(r) for r in db.execute("SELECT s.id,s.slug,s.version,s.sha256 FROM custom_skills s JOIN job_skills j ON s.id=j.skill_id WHERE j.job_id=? ORDER BY s.slug,s.version",(job_id,))]
            phases = [dict(x) for x in db.execute("SELECT * FROM phases WHERE job_id=? ORDER BY seq", (job_id,))]
            for p in phases:
                p.pop("lease")
                p["output"] = json.loads(p["output"]) if p["output"] else None
            job["phases"] = phases
            job["runs"] = [dict(x) for x in db.execute("SELECT id,seq,attempt,status,started,finished,call_reservations,error,prompt_tokens,completion_tokens FROM runs WHERE job_id=? ORDER BY started", (job_id,))]
            job["reserved_calls"]=sum(r["call_reservations"] for r in job["runs"])
            job["digest"] = digest([p["output"] for p in phases]) if all(p["status"]=="done" for p in phases) else None
            return job

    def _fail_attempt(self, db, row, reason, now, retryable=True):
        retry = retryable and row["attempts"] < MAX_ATTEMPTS
        state = "queued" if retry else "failed"
        db.execute("UPDATE runs SET status=?,finished=?,error=? WHERE id=?",
                   ("retry" if retry else "failed",now,reason,row["lease"]))
        db.execute("""UPDATE phases SET status=?,ready=?,lease=NULL,expires=NULL,error=?
            WHERE job_id=? AND seq=?""",
            (state,now+min(30,2**row["attempts"]) if retry else now,reason,row["job_id"],row["seq"]))
        db.execute("UPDATE jobs SET status=?,updated=? WHERE id=?", (state,now,row["job_id"]))

    @staticmethod
    def stopped_workflow(db,job_id):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='workflow_steps'").fetchone():
            return False
        return bool(db.execute("""SELECT 1 FROM workflow_steps s JOIN workflow_runs w ON w.id=s.run_id
            WHERE s.job_id=? AND w.status!='active'""",(job_id,)).fetchone())

    def claim(self, settings, now=None, max_active=1):
        if type(max_active) is not int or not 1<=max_active<=3:
            raise ValueError("Model concurrency must be 1–3")
        now = time.time() if now is None else now
        with self.connection(True) as db:
            for row in db.execute("SELECT * FROM phases WHERE status='running' AND expires<=?", (now,)).fetchall():
                if self.stopped_workflow(db,row["job_id"]):
                    self.cancel_claim(db,row,now,"Workflow stopped; expired result discarded")
                else:
                    self._fail_attempt(db,row,"Lease expired; model outcome unknown",now)
            # Atomic count and reservation under BEGIN IMMEDIATE; default remains serial.
            if db.execute("SELECT count(*) FROM phases WHERE status='running'").fetchone()[0]>=max_active:
                return None
            row = db.execute("""SELECT p.*,j.requirement,j.title,j.fingerprint,j.skill_version,j.agent_id,j.source_agent_id,j.call_budget,j.criteria,j.mode,j.workflow_context,j.knowledge_context,j.web_context
                FROM phases p JOIN jobs j ON j.id=p.job_id
                WHERE p.status='queued' AND p.ready<=? AND j.status='queued'
                ORDER BY j.created,p.seq LIMIT 1""",(now,)).fetchone()
            if not row:
                return None
            if self.stopped_workflow(db,row["job_id"]):
                db.execute("UPDATE phases SET status='cancelled' WHERE job_id=? AND seq=?",(row["job_id"],row["seq"]))
                db.execute("UPDATE jobs SET status='cancelled',updated=? WHERE id=?",(now,row["job_id"]))
                return None
            selected=resolve_settings(settings,row["fingerprint"])
            if selected is None or row["skill_version"] != SKILL_VERSION:
                db.execute("UPDATE phases SET status='failed',error='Configuration changed; recreate request' WHERE job_id=? AND seq=?", (row["job_id"],row["seq"]))
                db.execute("UPDATE jobs SET status='failed',updated=? WHERE id=?",(now,row["job_id"]))
                return None
            knowledge=json.loads(row["knowledge_context"]) if row["knowledge_context"] else None
            if knowledge:
                from .knowledge import allowed
                if not allowed(db,row["agent_id"],knowledge["document_ids"]):
                    db.execute("UPDATE phases SET status='blocked',error='Knowledge permission revoked' WHERE job_id=? AND seq=?",(row["job_id"],row["seq"]))
                    db.execute("UPDATE jobs SET status='blocked',updated=? WHERE id=?",(now,row["job_id"]))
                    return None
            reserved=db.execute("SELECT COALESCE(SUM(call_reservations),0) FROM runs WHERE job_id=?",(row["job_id"],)).fetchone()[0]
            if selected.mode!="mock" and reserved>=row["call_budget"]:
                db.execute("UPDATE phases SET status='blocked',error='Model call budget exhausted' WHERE job_id=? AND seq=?",(row["job_id"],row["seq"]))
                db.execute("UPDATE jobs SET status='blocked',updated=? WHERE id=?",(now,row["job_id"]))
                return None
            lease = uuid.uuid4().hex
            from . import costs
            if not costs.reserve(db,selected,lease,"agent",now):
                db.execute("UPDATE phases SET status='blocked',error='Daily cost reservation limit or missing rate' WHERE job_id=? AND seq=?",(row["job_id"],row["seq"]))
                db.execute("UPDATE jobs SET status='blocked',updated=? WHERE id=?",(now,row["job_id"]))
                return None
            db.execute("""UPDATE phases SET status='running',attempts=attempts+1,lease=?,expires=?,error=NULL
                WHERE job_id=? AND seq=?""",(lease,now+LEASE_SECONDS,row["job_id"],row["seq"]))
            db.execute("UPDATE jobs SET status='running',updated=? WHERE id=?",(now,row["job_id"]))
            db.execute("""INSERT INTO runs(id,job_id,seq,attempt,status,started,call_reservations)
                VALUES(?,?,?,?,'running',?,?)""",
                (lease,row["job_id"],row["seq"],row["attempts"]+1,now,0 if selected.mode=="mock" else 1))
            previous = [json.loads(x["output"]) for x in db.execute("SELECT output FROM phases WHERE job_id=? AND status='done' ORDER BY seq",(row["job_id"],))]
            agent = db.execute("SELECT instructions FROM agents WHERE id=?", (row["agent_id"],)).fetchone() if row["agent_id"] else None
            source=db.execute("SELECT name,instructions,version FROM agents WHERE id=?",(row["source_agent_id"],)).fetchone() if row["source_agent_id"] else None
            assets=[dict(r) for r in db.execute("SELECT s.slug,s.version,s.body,s.sha256 FROM custom_skills s JOIN job_skills j ON s.id=j.skill_id WHERE j.job_id=? ORDER BY s.slug,s.version",(row["job_id"],))]
            supervisor=False
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='workflow_steps'").fetchone():
                linked=db.execute("""SELECT s.seq,t.stages FROM workflow_steps s JOIN workflow_runs r ON r.id=s.run_id JOIN workflow_templates t ON t.id=r.template_id WHERE s.job_id=?""",(row["job_id"],)).fetchone()
                supervisor=bool(linked and linked["seq"]==0 and json.loads(linked["stages"])[-1].get("delegate_options"))
            return {**dict(row),"is_supervisor":supervisor,"lease":lease,"previous":previous,"instructions":agent["instructions"] if agent else None,
                    "source_agent":dict(source) if source else None,"custom_skills":assets,
                    "workflow_context":json.loads(row["workflow_context"]) if row["workflow_context"] else None,
                    "knowledge_context":knowledge,"web_context":json.loads(row["web_context"]) if row["web_context"] else None}

    @staticmethod
    def cancel_claim(db,row,now,reason):
        db.execute("UPDATE runs SET status='failed',finished=?,error=? WHERE id=?",(now,reason,row["lease"]))
        db.execute("UPDATE phases SET status='cancelled',lease=NULL,expires=NULL,error=? WHERE job_id=? AND seq=?",
                   (reason,row["job_id"],row["seq"]))
        db.execute("UPDATE jobs SET status='cancelled',updated=? WHERE id=?",(now,row["job_id"]))

    def finish(self, run, output=None, error=None, now=None, usage=None):
        from .provider import validate_output
        now = time.time() if now is None else now
        with self.connection(True) as db:
            row = db.execute("SELECT * FROM phases WHERE job_id=? AND seq=?", (run["job_id"],run["seq"])).fetchone()
            if not row or row["status"]!="running" or row["lease"]!=run["lease"] or row["expires"]<=now:
                raise Conflict("Stale lease; result discarded")
            if usage is not None:
                if set(usage)!={"prompt_tokens","completion_tokens"} or any(type(v) is not int or not 0<=v<=100000000 for v in usage.values()):
                    raise ValueError("Invalid usage")
                db.execute("UPDATE runs SET prompt_tokens=?,completion_tokens=? WHERE id=?",
                           (usage["prompt_tokens"],usage["completion_tokens"],row["lease"]))
                from . import costs
                costs.usage(db,row["lease"],usage)
            if self.stopped_workflow(db,row["job_id"]):
                self.cancel_claim(db,row,now,"Workflow stopped; in-flight result discarded")
                return
            if error is not None:
                self._fail_attempt(db,row,error[:300],now)
                return
            output = validate_output(output, row["code"])
            job=db.execute("SELECT criteria,mode FROM jobs WHERE id=?",(row["job_id"],)).fetchone()
            checks=evaluate(output,json.loads(job["criteria"]),job["mode"]) if row["code"]=="RUN" else []
            if row["code"]=="RUN":
                db.execute("UPDATE jobs SET evaluation=? WHERE id=?",(canonical(checks),row["job_id"]))
            blocked = bool(output["blockers"]) or any(not c["passed"] for c in checks)
            db.execute("UPDATE phases SET status=?,output=?,lease=NULL,expires=NULL WHERE job_id=? AND seq=?",
                       ("blocked" if blocked else "done",canonical(output),row["job_id"],row["seq"]))
            db.execute("UPDATE runs SET status=?,finished=? WHERE id=?",("blocked" if blocked else "done",now,row["lease"]))
            next_row = db.execute("SELECT seq FROM phases WHERE job_id=? AND seq=?",(row["job_id"],row["seq"]+1)).fetchone()
            if blocked:
                state = "blocked"
            elif next_row:
                db.execute("UPDATE phases SET status='queued',ready=? WHERE job_id=? AND seq=?",(now,row["job_id"],next_row["seq"]))
                state = "queued"
            else:
                state = "review"
            db.execute("UPDATE jobs SET status=?,updated=? WHERE id=?",(state,now,row["job_id"]))

    def cancel(self,job_id):
        with self.connection(True) as db:
            row=db.execute("SELECT status FROM jobs WHERE id=?",(job_id,)).fetchone()
            if not row:
                raise KeyError("Request not found")
            if row["status"] not in {"queued","blocked","review"}:
                raise Conflict("Only queued, blocked or review jobs may be cancelled; a running model call cannot be interrupted")
            db.execute("UPDATE phases SET status='cancelled' WHERE job_id=? AND status IN ('queued','pending')",(job_id,))
            db.execute("UPDATE jobs SET status='cancelled',updated=? WHERE id=?",(time.time(),job_id))
        return self.detail(job_id)

    def review(self, job_id, expected_digest, decision, note):
        if decision not in {"approve","reject"}:
            raise ValueError("Invalid decision")
        now = time.time()
        with self.connection(True) as db:
            job = db.execute("SELECT * FROM jobs WHERE id=?",(job_id,)).fetchone()
            if not job:
                raise KeyError("Request not found")
            phases = db.execute("SELECT status,output FROM phases WHERE job_id=? ORDER BY seq",(job_id,)).fetchall()
            if job["status"]!="review" or not phases or any(p["status"]!="done" for p in phases):
                raise Conflict("Request is not ready for review")
            outputs = [json.loads(p["output"]) for p in phases]
            if digest(outputs)!=expected_digest or any(p["blockers"] for p in outputs):
                raise Conflict("Review snapshot changed or has blockers")
            if decision=="approve" and job["kind"]=="factory":
                from .provider import validate_output
                candidate = validate_output(outputs[-1],"F06")["candidate"]
                agent_id=uuid.uuid4().hex
                parent=job["source_agent_id"]
                family=agent_id
                version=1
                if parent:
                    src=db.execute("SELECT family_id,version FROM agents WHERE id=?",(parent,)).fetchone()
                    latest=db.execute("SELECT MAX(version) FROM agents WHERE family_id=?",(src["family_id"],)).fetchone()[0]
                    if src["version"]!=latest:
                        raise Conflict("A newer revision was approved; recreate from latest")
                    family=src["family_id"]
                    version=latest+1
                db.execute("""INSERT INTO agents(id,job_id,name,instructions,mode,model,version,created,family_id,parent_id)
                    VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (agent_id,job_id,candidate["name"],candidate["instructions"],job["mode"],job["model"],version,now,family,parent))
            db.execute("UPDATE jobs SET status=?,reviewed=?,updated=?,review_note=?,review_digest=? WHERE id=?",
                       ("approved" if decision=="approve" else "rejected",now,now,note,expected_digest,job_id))
        return self.detail(job_id)
