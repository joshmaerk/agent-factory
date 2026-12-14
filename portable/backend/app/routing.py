"""Persistent role defaults. Explicit per-job profiles take precedence."""
from .store import Conflict
ROLES=("factory","agent","rag","search","evaluation")
def init(store):
    with store.connection() as db:
        db.execute("CREATE TABLE IF NOT EXISTS model_routes(role TEXT PRIMARY KEY,profile TEXT NOT NULL)")
def routes(store):
    with store.connection() as db:
        return {**dict.fromkeys(ROLES,"default"),**{r["role"]:r["profile"] for r in db.execute("SELECT * FROM model_routes")}}
def configure(store,registry,values):
    if set(values)!=set(ROLES): raise Conflict("All model roles required")
    for p in values.values(): registry.get(p)
    with store.connection(True) as db:
        db.executemany("INSERT INTO model_routes VALUES(?,?) ON CONFLICT(role) DO UPDATE SET profile=excluded.profile",values.items())
    return routes(store)
def select(store,registry,role,explicit=None):
    if role not in ROLES: raise ValueError("Invalid model role")
    return registry.get(explicit or routes(store)[role])
