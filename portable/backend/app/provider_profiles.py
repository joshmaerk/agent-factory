"""Operator allowlisted embedding/search profiles, UI selects only IDs.
Credentials stay in server processes (API and scheduled research worker). No browser supplied endpoints or keys.
"""
import json
import os
import re
from urllib.parse import urlsplit
from .store import Conflict,digest
from .vector_index import Embedder,Qdrant
from . import websearch

KINDS=("embedding","search")

def init(store):
    with store.connection() as db:
        db.execute("CREATE TABLE IF NOT EXISTS provider_selections(kind TEXT PRIMARY KEY,profile TEXT NOT NULL,fingerprint TEXT NOT NULL)")

def read_json(name,default):
    try: return json.loads(os.getenv(name) or default)
    except (ValueError,TypeError): raise ValueError("Invalid provider profile configuration") from None

def validate(kind,p,strict=True):
    mode=p.get("mode") if kind=="embedding" else p.get("provider")
    modes={"lexical","ollama","openai-compatible"} if kind=="embedding" else {"disabled","mock","brave","searxng","openai-web"}
    if mode not in modes: raise ValueError("Unsupported provider mode")
    model=p.get("model","");base=p.get("base_url","");key=p.get("key","")
    if any(not isinstance(x,str) or len(x)>n for x,n in ((model,200),(base,1000),(key,10000))):
        raise ValueError("Invalid provider settings")
    needs_model=mode in {"ollama","openai-compatible","openai-web"}
    needs_base=mode in {"openai-compatible","searxng"}
    if needs_model and not model.strip(): raise ValueError("Provider model required")
    if mode=="searxng":
        websearch.validate_searxng_endpoint(base,key)
    elif needs_base:
        u=urlsplit(base)
        if not u.hostname or u.username or u.password or u.query or u.fragment or (u.scheme!="https" and not (u.scheme=="http" and u.hostname in {"host.docker.internal","127.0.0.1","localhost"} and not key)):
            raise ValueError("Trusted HTTPS or keyless local endpoint required")
    if strict and ((not needs_model and model) or (not needs_base and base) or (key and mode not in {"openai-compatible","brave","openai-web"})):
        raise ValueError("Unexpected provider configuration")
    if strict and mode in {"brave","openai-web"} and not key: raise ValueError("Provider credential required")
    if kind=="embedding": Embedder(p)
    else: websearch.configuration(p)

def stamp(p):
    # Bind endpoint, model, provider and credential requirement, not secret value.
    p={**p}
    p["fingerprint"]=digest({k:v for k,v in p.items() if k!="key"}|{"key_present":bool(p.get("key"))})
    return p

class Profiles:
    def __init__(self):
        self.by_kind={}
        for kind in KINDS:
            prefix="EMBEDDING" if kind=="embedding" else "SEARCH"
            default=({"mode":os.getenv("RAG_EMBEDDING_MODE","lexical"),"model":os.getenv("RAG_EMBEDDING_MODEL",""),
                    "base_url":os.getenv("RAG_EMBEDDING_BASE_URL",""),"key":os.getenv("RAG_EMBEDDING_API_KEY","")}
                    if kind=="embedding" else websearch.default_config())
            validate(kind,default,strict=False)
            offline={"mode":"lexical"} if kind=="embedding" else {"provider":"disabled"}
            profiles={"default":stamp({"id":"default",**default}),"offline":stamp({"id":"offline",**offline})}
            rows=read_json(prefix+"_PROFILES_JSON","[]");keys=read_json(prefix+"_PROFILE_KEYS_JSON","{}")
            if not isinstance(rows,list) or len(rows)>20 or not isinstance(keys,dict): raise ValueError("Invalid provider registry")
            expected=set()
            for row in rows:
                mode_field="mode" if kind=="embedding" else "provider"
                if not isinstance(row,dict) or set(row)-{"id",mode_field,"model","base_url","key_required"}:
                    raise ValueError("Invalid provider profile fields")
                pid=row.get("id");required=row.get("key_required",False)
                if not isinstance(pid,str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}",pid) or pid in profiles or type(required) is not bool:
                    raise ValueError("Invalid provider profile ID")
                if required: expected.add(pid)
                key=keys.get(pid,"")
                if required and not key or not required and key: raise ValueError("Provider key configuration mismatch")
                p={**row,"key":key}
                validate(kind,p)
                profiles[pid]=stamp(p)
            if set(keys)-expected: raise ValueError("Unknown provider key")
            self.by_kind[kind]=profiles

    def metadata(self,kind):
        return [{"id":p["id"],"mode":p.get("mode",p.get("provider")),"model":p.get("model",""),
                "host":urlsplit(p.get("base_url","")).hostname,"key_required":bool(p.get("key")),
                "fingerprint":p["fingerprint"]} for p in self.by_kind[kind].values()]

    def selection(self,store):
        with store.connection() as db:
            return {r["kind"]:dict(r) for r in db.execute("SELECT * FROM provider_selections")}

    def resolve(self,store,kind):
        row=self.selection(store).get(kind)
        p=self.by_kind[kind].get(row["profile"] if row else "default")
        if not p or row and p["fingerprint"]!=row["fingerprint"]:
            raise Conflict("Selected "+kind+" profile changed or is missing; explicitly select again")
        return p

    def summary(self,store):
        rows=self.selection(store)
        result={}
        for kind in KINDS:
            row=rows.get(kind)
            pid=row["profile"] if row else "default"
            try: self.resolve(store,kind);available=True
            except Conflict: available=False
            result[kind]={"selected":pid,"available":available,"profiles":self.metadata(kind)}
        return result

    def configure(self,store,values):
        if set(values)!=set(KINDS): raise Conflict("Both provider selections required")
        records=[]
        for kind,pid in values.items():
            p=self.by_kind[kind][pid]
            records.append((kind,pid,p["fingerprint"]))
        with store.connection(True) as db:
            db.executemany("INSERT INTO provider_selections VALUES(?,?,?) ON CONFLICT(kind) DO UPDATE SET profile=excluded.profile,fingerprint=excluded.fingerprint",records)
        return self.summary(store)

    def index(self,store):
        from .sql_index import make_index
        return make_index(store,Embedder(self.resolve(store,"embedding")))
