"""Conservative UTC day reservations, not billing or a provider-enforced spending cap."""
import time
from datetime import datetime,timezone
from .store import Conflict

def init(store):
    with store.connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS cost_policy(id INTEGER PRIMARY KEY CHECK(id=1),enabled INTEGER NOT NULL,daily_cents INTEGER NOT NULL);
        INSERT OR IGNORE INTO cost_policy VALUES(1,0,0);
        CREATE TABLE IF NOT EXISTS cost_rates(fingerprint TEXT PRIMARY KEY,profile TEXT NOT NULL,model TEXT NOT NULL,
            reserve_cents INTEGER NOT NULL,input_micros INTEGER NOT NULL,output_micros INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS cost_attempts(id TEXT PRIMARY KEY,day TEXT NOT NULL,profile TEXT NOT NULL,model TEXT NOT NULL,
            category TEXT NOT NULL,reserve_cents INTEGER,input_micros INTEGER,output_micros INTEGER,
            prompt_tokens INTEGER,completion_tokens INTEGER,created REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS cost_attempts_day ON cost_attempts(day);
        """)

def day(now): return datetime.fromtimestamp(now,timezone.utc).date().isoformat()

def configure(store,registry,enabled,daily_cents,rates):
    if type(enabled) is not bool or type(daily_cents) is not int or not 0<=daily_cents<=100000000 or enabled and daily_cents==0 or len(rates)>21:
        raise Conflict("Invalid daily reservation limit")
    records=[];seen=set()
    for r in rates:
        if set(r)!={"profile","reserve_cents","input_micros","output_micros"} or r["profile"] in seen:
            raise Conflict("Invalid or duplicate cost rate")
        model=registry.get(r["profile"])
        if model.mode=="mock": raise Conflict("Mock profiles do not reserve money")
        if type(r["reserve_cents"]) is not int or not 1<=r["reserve_cents"]<=100000000 or any(type(r[k]) is not int or not 0<=r[k]<=10000000000 for k in ("input_micros","output_micros")):
            raise Conflict("Invalid cost rate")
        records.append((model.fingerprint,model.profile_id,model.model,r["reserve_cents"],r["input_micros"],r["output_micros"]))
        seen.add(r["profile"])
    with store.connection(True) as db:
        db.execute("UPDATE cost_policy SET enabled=?,daily_cents=? WHERE id=1",(int(enabled),daily_cents))
        db.execute("DELETE FROM cost_rates")
        db.executemany("INSERT INTO cost_rates VALUES(?,?,?,?,?,?)",records)
    return report(store,registry)

def reserve(db,model,key,category,now):
    if model.mode=="mock": return True
    policy=db.execute("SELECT * FROM cost_policy WHERE id=1").fetchone()
    rate=db.execute("SELECT * FROM cost_rates WHERE fingerprint=?",(model.fingerprint,)).fetchone()
    d=day(now)
    if policy["enabled"]:
        if not rate: return False
        used,unknown=db.execute("SELECT COALESCE(SUM(reserve_cents),0),COUNT(*)-COUNT(reserve_cents) FROM cost_attempts WHERE day=?",(d,)).fetchone()
        if unknown or used+rate["reserve_cents"]>policy["daily_cents"]: return False
    db.execute("INSERT INTO cost_attempts(id,day,profile,model,category,reserve_cents,input_micros,output_micros,created) VALUES(?,?,?,?,?,?,?,?,?)",
               (key,d,model.profile_id,model.model,category,rate["reserve_cents"] if rate else None,
                rate["input_micros"] if rate else None,rate["output_micros"] if rate else None,now))
    return True

def usage(db,key,values):
    if not values or set(values)!={"prompt_tokens","completion_tokens"} or any(type(x) is not int or not 0<=x<=100000000 for x in values.values()): return
    db.execute("UPDATE cost_attempts SET prompt_tokens=?,completion_tokens=? WHERE id=?",
               (values["prompt_tokens"],values["completion_tokens"],key))

def report(store,registry,now=None):
    now=time.time() if now is None else now
    d=day(now)
    with store.connection() as db:
        db.execute("BEGIN")
        policy=dict(db.execute("SELECT enabled,daily_cents FROM cost_policy WHERE id=1").fetchone())
        rates=[]
        for r in db.execute("SELECT * FROM cost_rates ORDER BY profile"):
            if registry.resolve(r["fingerprint"]):
                rates.append({k:r[k] for k in ("profile","reserve_cents","input_micros","output_micros")})
        rows=[dict(r) for r in db.execute("""SELECT profile,model,category,COUNT(*) AS attempts,
          COUNT(reserve_cents) AS priced_attempts,COALESCE(SUM(reserve_cents),0) AS reserved_cents,
          SUM(CASE WHEN prompt_tokens IS NOT NULL AND completion_tokens IS NOT NULL AND input_micros IS NOT NULL AND output_micros IS NOT NULL THEN 1 ELSE 0 END) AS estimated_attempts,
          SUM(CASE WHEN prompt_tokens IS NOT NULL AND completion_tokens IS NOT NULL AND input_micros IS NOT NULL AND output_micros IS NOT NULL
              THEN (prompt_tokens*1.0*input_micros + completion_tokens*1.0*output_micros)/1000000000000.0 ELSE NULL END) AS estimated_eur
          FROM cost_attempts WHERE day=? GROUP BY profile,model,category ORDER BY profile,category""",(d,))]
    return {**policy,"day":d,"rates":rates,"rows":rows,"reserved_cents":sum(r["reserved_cents"] for r in rows),
            "unknown_reservations":sum(r["attempts"]-r["priced_attempts"] for r in rows),
            "unknown_estimates":sum(r["attempts"]-r["estimated_attempts"] for r in rows),
            "estimated_eur":sum(r["estimated_eur"] or 0 for r in rows) if any(r["estimated_eur"] is not None for r in rows) else None}
