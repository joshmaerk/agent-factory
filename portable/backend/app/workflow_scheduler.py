"""Bounded interval scheduling; one reserved occurrence, no retry after uncertain research."""
import json
import time
import uuid
from .store import Conflict,canonical
from .catalog import SKILL_VERSION
from . import workflows,knowledge,calendar_rules
from .vector_index import Qdrant,Embedder

def init(store):
    with store.connection() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS workflow_schedules(
          id TEXT PRIMARY KEY,template_id TEXT NOT NULL REFERENCES workflow_templates(id),
          objective TEXT NOT NULL,data_class TEXT NOT NULL,document_ids TEXT NOT NULL,search_query TEXT,
          pins TEXT NOT NULL,interval_minutes INTEGER NOT NULL,max_runs INTEGER NOT NULL,
          attempts INTEGER NOT NULL DEFAULT 0,enabled INTEGER NOT NULL DEFAULT 0,
          next_due REAL NOT NULL,created REAL NOT NULL,last_run_id TEXT REFERENCES workflow_runs(id),
          lease TEXT,lease_until REAL,last_error TEXT)""")

    with store.connection(True) as db:
        if "calendar_rule" not in {r["name"] for r in db.execute("PRAGMA table_info(workflow_schedules)")}:
            db.execute("ALTER TABLE workflow_schedules ADD COLUMN calendar_rule TEXT")

def next_occurrence(row,now):
    return calendar_rules.next_due(json.loads(row["calendar_rule"]),now) if row["calendar_rule"] else now+row["interval_minutes"]*60

def public(row):
    d=dict(row)
    for k in ("document_ids","pins"): d[k]=json.loads(d[k])
    d["calendar_rule"]=json.loads(d["calendar_rule"]) if d["calendar_rule"] else None
    d["preparing"]=bool(d.pop("lease"))
    d.pop("lease_until")
    return d

def list_schedules(store):
    with store.connection() as db:
        return [public(r) for r in db.execute("""SELECT s.*,t.name,t.version FROM workflow_schedules s
            JOIN workflow_templates t ON t.id=s.template_id ORDER BY s.created DESC""")]

class PinnedProviders:
    def __init__(self,profiles,pins):
        self.profiles=profiles
        self.pins=pins
    def resolve(self,store,kind):
        p=self.profiles.resolve(store,kind)
        if p["fingerprint"]!=self.pins.get(kind):
            raise Conflict("Selected research profile changed; recreate schedule")
        return p
    def index(self,store):
        from .sql_index import make_index
        return make_index(store,Embedder(self.resolve(store,"embedding")))

def create(store,registry,providers,template_id,objective,data_class,interval_minutes,max_runs,document_ids=(),search_query=None,calendar_rule=None):
    if (type(interval_minutes) is not int or not 15<=interval_minutes<=10080 or
        type(max_runs) is not int or not 1<=max_runs<=100 or data_class not in {"PUBLIC","SYNTHETIC"}
        or not 1<=len(objective.strip())<=4000 or len(document_ids)>10 or len(set(document_ids))!=len(document_ids)
        or search_query is not None and not 1<=len(search_query.strip())<=500):
        raise Conflict("Invalid workflow schedule")
    if calendar_rule is not None: calendar_rules.validate(calendar_rule)
    pins={}
    now=time.time();sid=uuid.uuid4().hex
    with store.connection(True) as db:
        t=db.execute("SELECT * FROM workflow_templates WHERE id=?",(template_id,)).fetchone()
        if not t: raise KeyError("Workflow template")
        stages=json.loads(t["stages"])
        need_rag,need_web=workflows.research_plan(stages,document_ids,search_query)
        if need_rag: pins["embedding"]=providers.resolve(store,"embedding")["fingerprint"]
        if need_web:
            p=providers.resolve(store,"search")
            if p["provider"]=="disabled": raise Conflict("Web search disabled")
            pins["search"]=p["fingerprint"]
        if t["skill_version"]!=SKILL_VERSION or any(registry.resolve(s["fingerprint"]) is None for s in stages):
            raise Conflict("Template configuration changed")
        if document_ids and not all(knowledge.allowed(db,a,document_ids) for a in workflows.agent_ids(stages)):
            raise Conflict("Every agent needs document grants")
        if need_web and p["provider"]=="mock" and stages[0]["mode"]!="mock":
            raise Conflict("Mock search cannot enter live workflow")
        if db.execute("SELECT count(*) FROM workflow_schedules").fetchone()[0]>=100:
            raise Conflict("Schedule registry limit")
        db.execute("""INSERT INTO workflow_schedules(id,template_id,objective,data_class,document_ids,search_query,pins,
                   interval_minutes,max_runs,next_due,created,calendar_rule) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (sid,template_id,objective.strip(),data_class,canonical(list(document_ids)),search_query,canonical(pins),
                    interval_minutes,max_runs,calendar_rules.next_due(calendar_rule,now) if calendar_rule else now+interval_minutes*60,now,canonical(calendar_rule) if calendar_rule else None))
        return public(db.execute("SELECT * FROM workflow_schedules WHERE id=?",(sid,)).fetchone())

def toggle(store,registry,providers,sid,enabled,now=None):
    now=time.time() if now is None else now
    with store.connection(True) as db:
        s=db.execute("SELECT * FROM workflow_schedules WHERE id=?",(sid,)).fetchone()
        if not s: raise KeyError("Schedule")
        if enabled and not s["enabled"]:
            if s["attempts"]>=s["max_runs"]: raise Conflict("Schedule attempt limit reached")
            if s["lease"]: raise Conflict("Research preparation in progress")
            t=db.execute("SELECT * FROM workflow_templates WHERE id=?",(s["template_id"],)).fetchone()
            if t["skill_version"]!=SKILL_VERSION or any(registry.resolve(x["fingerprint"]) is None for x in json.loads(t["stages"])):
                raise Conflict("Template configuration changed")
            if db.execute("SELECT count(*) FROM workflow_schedules WHERE enabled=1").fetchone()[0]>=20:
                raise Conflict("Maximum 20 enabled workflow schedules")
            # Read-only lookup on another connection is safe under SQLite WAL.
            pinned=PinnedProviders(providers,json.loads(s["pins"]))
            for kind in pinned.pins: pinned.resolve(store,kind)
            db.execute("UPDATE workflow_schedules SET enabled=1,next_due=?,last_error=NULL WHERE id=?",(next_occurrence(s,now),sid))
        elif not enabled:
            # In-flight network requests cannot be recalled; invalidating lease prevents job creation.
            db.execute("UPDATE workflow_schedules SET enabled=0,lease=NULL,lease_until=NULL WHERE id=?",(sid,))
        return public(db.execute("SELECT * FROM workflow_schedules WHERE id=?",(sid,)).fetchone())

def tick(store,registry,providers,now=None):
    now=time.time() if now is None else now
    with store.connection(True) as db:
        db.execute("""UPDATE workflow_schedules SET enabled=0,lease=NULL,lease_until=NULL,
            last_error='Interrupted research preparation; no automatic retry' WHERE lease IS NOT NULL AND lease_until<=?""",(now,))
        if db.execute("SELECT 1 FROM workflow_schedules WHERE lease IS NOT NULL LIMIT 1").fetchone(): return False
        s=db.execute("SELECT * FROM workflow_schedules WHERE enabled=1 AND lease IS NULL AND next_due<=? ORDER BY next_due LIMIT 1",(now,)).fetchone()
        if not s: return False
        sid=s["id"];due=next_occurrence(s,now)
        if s["calendar_rule"] and now-s["next_due"]>300:
            db.execute("UPDATE workflow_schedules SET next_due=?,last_error='Missed calendar occurrence; skipped' WHERE id=?",(due,sid));return True
        if s["attempts"]>=s["max_runs"]:
            db.execute("UPDATE workflow_schedules SET enabled=0 WHERE id=?",(sid,));return True
        if s["last_run_id"] and db.execute("SELECT 1 FROM workflow_runs WHERE id=? AND status='active'",(s["last_run_id"],)).fetchone():
            db.execute("UPDATE workflow_schedules SET next_due=?,last_error='Previous workflow active; occurrence skipped' WHERE id=?",(due,sid));return True
        if db.execute("SELECT count(*) FROM workflow_runs WHERE status='active'").fetchone()[0]>=20:
            db.execute("UPDATE workflow_schedules SET next_due=?,last_error='Workflow queue full; occurrence skipped' WHERE id=?",(due,sid));return True
        lease=uuid.uuid4().hex
        db.execute("UPDATE workflow_schedules SET attempts=attempts+1,next_due=?,lease=?,lease_until=?,last_error=NULL WHERE id=?",
                   (due,lease,now+900,sid))
    try:
        pinned=PinnedProviders(providers,json.loads(s["pins"]))
        workflows.start(store,registry,s["template_id"],s["objective"],s["data_class"],
                        document_ids=json.loads(s["document_ids"]),search_query=s["search_query"],
                        providers=pinned,schedule_claim=(sid,lease))
    except Exception:
        # Never persist remote response body, secret or exception string.
        with store.connection(True) as db:
            db.execute("""UPDATE workflow_schedules SET enabled=0,lease=NULL,lease_until=NULL,
                last_error='Research or configuration failed; inspect permissions/provider and explicitly re-enable'
                WHERE id=? AND lease=?""",(sid,lease))
    return True
