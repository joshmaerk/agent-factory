"""Evidence-bound release candidates, explicit approval and text-only export."""
import difflib
import json
import time
import uuid
from .store import Conflict,canonical,digest
from .lifecycle import parse_skill,asset_hash

def init(store):
    with store.connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS engineering_releases(
            id TEXT PRIMARY KEY,agent_id TEXT NOT NULL REFERENCES agents(id),
            evidence_id TEXT NOT NULL REFERENCES quality_runs(id),status TEXT NOT NULL,
            snapshot TEXT NOT NULL,digest TEXT NOT NULL,note TEXT,created REAL NOT NULL,updated REAL NOT NULL);
        """)

def view(r):
    if not r: raise KeyError("Engineering release")
    return {**dict(r),"snapshot":json.loads(r["snapshot"])}

def list_releases(store):
    with store.connection() as db:
        return [view(r) for r in db.execute("SELECT * FROM engineering_releases ORDER BY created DESC LIMIT 100")]

def create(store,agent_id,evidence_id,skill_ids,change_summary,data_class):
    if data_class not in {"PUBLIC","SYNTHETIC"} or not 1<=len(change_summary.strip())<=2000:
        raise Conflict("Change summary and public or synthetic classification required")
    if len(skill_ids)>5 or len(set(skill_ids))!=len(skill_ids): raise Conflict("Select at most five unique skills")
    now=time.time();rid=uuid.uuid4().hex
    with store.connection(True) as db:
        if db.execute("SELECT count(*) FROM engineering_releases").fetchone()[0]>=200: raise Conflict("Release limit")
        a=db.execute("SELECT * FROM agents WHERE id=?",(agent_id,)).fetchone()
        q=db.execute("SELECT * FROM quality_runs WHERE id=?",(evidence_id,)).fetchone()
        if not a or not q: raise KeyError("Agent or evaluation")
        if q["agent_id"]!=agent_id or q["status"]!="done": raise Conflict("Completed evaluation for exact agent version required")
        j=db.execute("SELECT * FROM jobs WHERE id=?",(q["job_id"],)).fetchone()
        if not j or j["kind"]!="agent" or j["agent_id"]!=agent_id or j["status"]!="approved":
            raise Conflict("Evidence job must be human-approved")
        if db.execute("SELECT 1 FROM workflow_steps WHERE job_id=?",(j["id"],)).fetchone() if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='workflow_steps'").fetchone() else False:
            raise Conflict("Use standalone human-reviewed regression jobs, not workflow steps")
        if j["mode"]!=a["mode"]: raise Conflict("Evidence mode must match agent version")
        if j["knowledge_context"] or j["web_context"] or j["workflow_context"]:
            raise Conflict("Use standalone regression jobs without source snapshots")
        checks=json.loads(q["checks"]);snap=json.loads(q["snapshot"])
        if not checks or not all(c.get("passed") is True for c in checks):
            raise Conflict("All deterministic checks must pass")
        if snap["job_digest"]!=j["review_digest"] or snap["output"].get("blockers"):
            raise Conflict("Evidence digest mismatch or blockers")
        tested={r["skill_id"] for r in db.execute("SELECT skill_id FROM job_skills WHERE job_id=?",(j["id"],))}
        if tested!=set(skill_ids): raise Conflict("Release skills must match exact tested skill revisions")
        assets=[]
        for sid in sorted(skill_ids):
            s=db.execute("SELECT * FROM custom_skills WHERE id=?",(sid,)).fetchone()
            if not s: raise KeyError("Skill")
            parse_skill(s["markdown"])
            if asset_hash(s["markdown"])!=s["sha256"]: raise Conflict("Skill hash mismatch")
            assets.append({k:s[k] for k in ("id","slug","version","markdown","sha256")})
        parent=db.execute("SELECT instructions FROM agents WHERE id=?",(a["parent_id"],)).fetchone() if a["parent_id"] else None
        change=list(difflib.unified_diff((parent["instructions"] if parent else "").splitlines(),a["instructions"].splitlines(),
                    fromfile="previous instructions",tofile="candidate instructions",lineterm=""))
        snapshot={"format":"agent-factory-engineering-v1","release_id":rid,"data_class":data_class,
                  "change_summary":change_summary.strip(),"agent":{k:a[k] for k in ("id","family_id","parent_id","version","name","instructions","mode","model")},
                  "skills":assets,"instruction_diff":"\n".join(change),
                  "evidence":{"id":q["id"],"job_id":j["id"],"suite_id":q["suite_id"],"job_digest":snap["job_digest"],
                    "model":j["model"],"model_profile":j["model_profile"],"mode":j["mode"],
                    "checks":[{k:c[k] for k in ("operator","text","passed","method","evidence_mode")} for c in checks],
                    "judge":json.loads(q["judge"]) if q["judge"] else None}}
        # Never include the raw source/job outputs, tool grants, credentials or runtime configuration.
        # Judge prose may reproduce prompts; retain only score/evidence label.
        if snapshot["evidence"]["judge"]:
            judge=snapshot["evidence"]["judge"]
            snapshot["evidence"]["judge"]={k:judge[k] for k in ("score","evidence")}
        if a["mode"]=="mock" and data_class!="SYNTHETIC": raise Conflict("Demo releases must be synthetic")
        sha=digest(snapshot)
        db.execute("INSERT INTO engineering_releases VALUES(?,?,?,'review',?,?,NULL,?,?)",
                   (rid,agent_id,evidence_id,canonical(snapshot),sha,now,now))
        return view(db.execute("SELECT * FROM engineering_releases WHERE id=?",(rid,)).fetchone())

def review(store,rid,expected_digest,decision,note):
    if decision not in {"approve","reject"} or not 1<=len(note.strip())<=1000: raise Conflict("Review note required")
    with store.connection(True) as db:
        r=db.execute("SELECT * FROM engineering_releases WHERE id=?",(rid,)).fetchone()
        if not r: raise KeyError("Release")
        if r["status"]!="review" or expected_digest!=r["digest"] or digest(json.loads(r["snapshot"]))!=r["digest"]:
            raise Conflict("Review snapshot changed or already decided")
        db.execute("UPDATE engineering_releases SET status=?,note=?,updated=? WHERE id=?",
                   ("approved" if decision=="approve" else "rejected",note.strip(),time.time(),rid))
        return view(db.execute("SELECT * FROM engineering_releases WHERE id=?",(rid,)).fetchone())

def package(store,rid):
    with store.connection() as db:
        r=db.execute("SELECT * FROM engineering_releases WHERE id=?",(rid,)).fetchone()
        if not r: raise KeyError("Release")
        if r["status"]!="approved": raise Conflict("Release approval required")
        s=json.loads(r["snapshot"])
        if digest(s)!=r["digest"]: raise Conflict("Release digest mismatch")
        return {"snapshot":s,"sha256":r["digest"],"review_note":r["note"],"status":"approved",
                "warning":"Text-only handoff. No runtime privileges. Mock evidence is not model validation. Human review before Git publication."}
