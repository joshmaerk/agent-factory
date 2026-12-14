"""SQLite transactional state machine. Only server/worker code changes state."""
from contextlib import contextmanager
import hashlib
import json
import sqlite3
import time
import uuid
from .catalog import FACTORY_PHASES, MAX_ATTEMPTS, LEASE_SECONDS, SKILLS, SKILL_VERSION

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
CREATE INDEX IF NOT EXISTS phase_queue ON phases(status, ready);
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

    @contextmanager
    def connection(self, write=False):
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
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    def create(self, title, requirement, settings, agent_id=None):
        now, job_id = time.time(), uuid.uuid4().hex
        with self.connection(True) as db:
            if agent_id:
                agent = db.execute("SELECT * FROM agents WHERE id=?", (agent_id,)).fetchone()
                if not agent:
                    raise KeyError("Agent not found")
                if agent["mode"] == "mock" and settings.mode != "mock":
                    raise Conflict("Demo agents cannot run against a live provider; redesign first")
            codes = ("RUN",) if agent_id else FACTORY_PHASES
            db.execute("""INSERT INTO jobs(id,title,requirement,kind,agent_id,mode,model,
                fingerprint,skill_version,status,created,updated)
                VALUES(?,?,?,?,?,?,?,?,?,'queued',?,?)""",
                (job_id,title,requirement,"agent" if agent_id else "factory",agent_id,
                 settings.mode,settings.model,settings.fingerprint,SKILL_VERSION,now,now))
            db.executemany("INSERT INTO phases(job_id,seq,code,status) VALUES(?,?,?,?)",
                [(job_id,i,code,"queued" if i == 0 else "pending") for i,code in enumerate(codes)])
        return self.detail(job_id)

    def jobs(self):
        with self.connection() as db:
            return [dict(x) for x in db.execute("""SELECT j.id,j.title,j.kind,j.status,j.mode,j.model,j.created,j.updated,
                (SELECT count(*) FROM phases p WHERE p.job_id=j.id AND p.status='done') AS completed,
                (SELECT count(*) FROM phases p WHERE p.job_id=j.id) AS total
                FROM jobs j ORDER BY created DESC LIMIT 100""")]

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
            phases = [dict(x) for x in db.execute("SELECT * FROM phases WHERE job_id=? ORDER BY seq", (job_id,))]
            for p in phases:
                p.pop("lease")
                p["output"] = json.loads(p["output"]) if p["output"] else None
            job["phases"] = phases
            job["runs"] = [dict(x) for x in db.execute("SELECT id,seq,attempt,status,started,finished,call_reservations,error FROM runs WHERE job_id=? ORDER BY started", (job_id,))]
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

    def claim(self, settings, now=None):
        now = time.time() if now is None else now
        with self.connection(True) as db:
            for row in db.execute("SELECT * FROM phases WHERE status='running' AND expires<=?", (now,)).fetchall():
                self._fail_attempt(db,row,"Lease expired; model outcome unknown",now)
            # One active run, including across worker processes.
            if db.execute("SELECT 1 FROM phases WHERE status='running' LIMIT 1").fetchone():
                return None
            row = db.execute("""SELECT p.*,j.requirement,j.title,j.fingerprint,j.skill_version,j.agent_id
                FROM phases p JOIN jobs j ON j.id=p.job_id
                WHERE p.status='queued' AND p.ready<=? AND j.status='queued'
                ORDER BY j.created,p.seq LIMIT 1""",(now,)).fetchone()
            if not row:
                return None
            if row["fingerprint"] != settings.fingerprint or row["skill_version"] != SKILL_VERSION:
                db.execute("UPDATE phases SET status='failed',error='Configuration changed; recreate request' WHERE job_id=? AND seq=?", (row["job_id"],row["seq"]))
                db.execute("UPDATE jobs SET status='failed',updated=? WHERE id=?",(now,row["job_id"]))
                return None
            lease = uuid.uuid4().hex
            db.execute("""UPDATE phases SET status='running',attempts=attempts+1,lease=?,expires=?,error=NULL
                WHERE job_id=? AND seq=?""",(lease,now+LEASE_SECONDS,row["job_id"],row["seq"]))
            db.execute("UPDATE jobs SET status='running',updated=? WHERE id=?",(now,row["job_id"]))
            db.execute("""INSERT INTO runs(id,job_id,seq,attempt,status,started,call_reservations)
                VALUES(?,?,?,?,'running',?,?)""",
                (lease,row["job_id"],row["seq"],row["attempts"]+1,now,0 if settings.mode=="mock" else 1))
            previous = [json.loads(x["output"]) for x in db.execute("SELECT output FROM phases WHERE job_id=? AND status='done' ORDER BY seq",(row["job_id"],))]
            agent = db.execute("SELECT instructions FROM agents WHERE id=?", (row["agent_id"],)).fetchone() if row["agent_id"] else None
            return {**dict(row),"lease":lease,"previous":previous,"instructions":agent["instructions"] if agent else None}

    def finish(self, run, output=None, error=None, now=None):
        from .provider import validate_output
        now = time.time() if now is None else now
        with self.connection(True) as db:
            row = db.execute("SELECT * FROM phases WHERE job_id=? AND seq=?", (run["job_id"],run["seq"])).fetchone()
            if not row or row["status"]!="running" or row["lease"]!=run["lease"] or row["expires"]<=now:
                raise Conflict("Stale lease; result discarded")
            if error is not None:
                self._fail_attempt(db,row,error[:300],now)
                return
            output = validate_output(output, row["code"])
            blocked = bool(output["blockers"])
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
                db.execute("INSERT INTO agents VALUES(?,?,?,?,?,?,?,?)",
                    (uuid.uuid4().hex,job_id,candidate["name"],candidate["instructions"],job["mode"],job["model"],1,now))
            db.execute("UPDATE jobs SET status=?,reviewed=?,updated=?,review_note=?,review_digest=? WHERE id=?",
                       ("approved" if decision=="approve" else "rejected",now,now,note,expected_digest,job_id))
        return self.detail(job_id)
