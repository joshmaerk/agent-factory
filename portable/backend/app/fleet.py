"""Persistent schedules and observed runtime statistics for a single-operator fleet."""
import time
import uuid
from .catalog import SKILL_VERSION
from .store import Conflict
from .models import resolve_settings

def schedules(store):
    with store.connection() as db:
        return [dict(r) for r in db.execute("""SELECT s.*,a.name AS agent_name,a.version AS agent_version
            FROM schedules s JOIN agents a ON a.id=s.agent_id ORDER BY s.created DESC""")]

def create_schedule(store, settings, title, requirement, agent_id, interval_minutes, max_runs, call_budget, data_class):
    if (type(interval_minutes) is not int or not 15<=interval_minutes<=10080 or
        type(max_runs) is not int or not 1<=max_runs<=100 or type(call_budget) is not int or not 1<=call_budget<=3 or
        data_class not in {"PUBLIC","SYNTHETIC"} or not 1<=len(title.strip())<=100 or not 1<=len(requirement.strip())<=12000):
        raise Conflict("Invalid schedule settings")
    with store.connection(True) as db:
        agent=db.execute("SELECT * FROM agents WHERE id=?",(agent_id,)).fetchone()
        if not agent:
            raise KeyError("Agent not found")
        if agent["mode"]!=settings.mode:
            raise Conflict("Agent provider mode differs; redesign first")
        if db.execute("SELECT count(*) FROM schedules").fetchone()[0]>=100:
            raise Conflict("Schedule registry limit reached")
        key=uuid.uuid4().hex
        now=time.time()
        db.execute("""INSERT INTO schedules(id,title,requirement,agent_id,interval_minutes,max_runs,call_budget,
            data_class,fingerprint,skill_version,enabled,created,next_due,created_runs,model_profile)
            VALUES(?,?,?,?,?,?,?,?,?,?,0,?,?,0,?)""",
            (key,title,requirement,agent_id,interval_minutes,max_runs,call_budget,data_class,settings.fingerprint,SKILL_VERSION,now,now+interval_minutes*60,settings.profile_id))
        return key

def set_enabled(store, settings, schedule_id, enabled, now=None):
    now=time.time() if now is None else now
    with store.connection(True) as db:
        row=db.execute("SELECT * FROM schedules WHERE id=?",(schedule_id,)).fetchone()
        if not row:
            raise KeyError("Schedule not found")
        if enabled:
            if resolve_settings(settings,row["fingerprint"]) is None or row["skill_version"]!=SKILL_VERSION:
                raise Conflict("Model or skill configuration changed; recreate schedule")
            if row["created_runs"]>=row["max_runs"]:
                raise Conflict("Schedule run limit reached")
            if not row["enabled"] and db.execute("SELECT count(*) FROM schedules WHERE enabled=1").fetchone()[0]>=20:
                raise Conflict("Maximum 20 enabled schedules")
        if bool(row["enabled"])!=enabled:
            db.execute("UPDATE schedules SET enabled=?,next_due=?,last_error=NULL WHERE id=?",
                (int(enabled),now+row["interval_minutes"]*60 if enabled else row["next_due"],schedule_id))
        return schedule_id

def enqueue_due(store, settings, now=None):
    """Atomic job+schedule advancement; skip missed occurrences; one open job per schedule."""
    now=time.time() if now is None else now
    with store.connection(True) as db:
        rows=db.execute("SELECT * FROM schedules WHERE enabled=1 AND next_due<=? ORDER BY next_due LIMIT 20",(now,)).fetchall()
        made=[]
        for row in rows:
            key=row["id"]
            selected=resolve_settings(settings,row["fingerprint"])
            if selected is None or row["skill_version"]!=SKILL_VERSION:
                db.execute("UPDATE schedules SET enabled=0,last_error='Configuration changed; recreate schedule' WHERE id=?",(key,))
                continue
            if row["created_runs"]>=row["max_runs"]:
                db.execute("UPDATE schedules SET enabled=0 WHERE id=?",(key,))
                continue
            if db.execute("SELECT 1 FROM jobs WHERE schedule_id=? AND status IN ('queued','running','review','blocked') LIMIT 1",(key,)).fetchone():
                db.execute("UPDATE schedules SET next_due=?,last_error='Previous request still open; skipped occurrence' WHERE id=?",
                           (now+row["interval_minutes"]*60,key))
                continue
            agent=db.execute("SELECT mode FROM agents WHERE id=?",(row["agent_id"],)).fetchone()
            if not agent or agent["mode"]!=selected.mode:
                db.execute("UPDATE schedules SET enabled=0,last_error='Agent unavailable or mode changed' WHERE id=?",(key,))
                continue
            jid=uuid.uuid4().hex
            db.execute("""INSERT INTO jobs(id,title,requirement,kind,agent_id,mode,model,fingerprint,skill_version,
                status,created,updated,call_budget,schedule_id,model_profile)
                VALUES(?,?,?,'agent',?,?,?,?,?,'queued',?,?,?,?,?)""",
                (jid,row["title"],row["requirement"],row["agent_id"],selected.mode,selected.model,
                 selected.fingerprint,SKILL_VERSION,now,now,row["call_budget"],key,selected.profile_id))
            db.execute("INSERT INTO phases(job_id,seq,code,status) VALUES(?,0,'RUN','queued')",(jid,))
            count=row["created_runs"]+1
            db.execute("UPDATE schedules SET created_runs=?,enabled=?,next_due=?,last_job_id=?,last_error=NULL WHERE id=?",
                (count,int(count<row["max_runs"]),now+row["interval_minutes"]*60,jid,key))
            made.append(jid)
        return made

def metrics(store):
    with store.connection() as db:
        db.execute("BEGIN")
        counts={r["status"]:r["n"] for r in db.execute("SELECT status,count(*) AS n FROM jobs GROUP BY status")}
        usage=[dict(r) for r in db.execute("""SELECT j.mode,j.model,j.model_profile,count(*) AS attempts,
            sum(r.call_reservations) AS reserved_calls,
            sum(CASE WHEN r.prompt_tokens IS NOT NULL AND r.completion_tokens IS NOT NULL THEN 1 ELSE 0 END) AS reported_runs,
            sum(r.prompt_tokens) AS prompt_tokens,sum(r.completion_tokens) AS completion_tokens
            FROM runs r JOIN jobs j ON j.id=r.job_id GROUP BY j.mode,j.model,j.model_profile ORDER BY j.mode,j.model,j.model_profile""")]
        return {"counts":counts,"total":sum(counts.values()),"agents":db.execute("SELECT count(*) FROM agents").fetchone()[0],
                "families":db.execute("SELECT count(DISTINCT family_id) FROM agents").fetchone()[0],
                "active_schedules":db.execute("SELECT count(*) FROM schedules WHERE enabled=1").fetchone()[0],
                "schedules":db.execute("SELECT count(*) FROM schedules").fetchone()[0],
                "usage":usage,"reserved_calls":sum(x["reserved_calls"] for x in usage),
                "budget_total":db.execute("SELECT COALESCE(sum(call_budget),0) FROM jobs").fetchone()[0]}
