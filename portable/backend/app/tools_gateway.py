"""Operator-only tool playground. No LLM-driven invocation or automatic replay."""
from dataclasses import dataclass
import asyncio
import hashlib
import json
import logging
import os
import re
import time
import uuid
from urllib.parse import urlsplit
from .store import Conflict

SCHEMA = """
CREATE TABLE IF NOT EXISTS tool_grants (
 agent_id TEXT NOT NULL REFERENCES agents(id), tool_id TEXT NOT NULL,
 fingerprint TEXT NOT NULL, enabled INTEGER NOT NULL, budget INTEGER NOT NULL,
 used INTEGER NOT NULL DEFAULT 0, updated REAL NOT NULL,
 PRIMARY KEY(agent_id,tool_id)
);
CREATE TABLE IF NOT EXISTS tool_calls (
 id TEXT PRIMARY KEY, agent_id TEXT NOT NULL REFERENCES agents(id),tool_id TEXT NOT NULL,
 fingerprint TEXT NOT NULL, input TEXT NOT NULL, digest TEXT NOT NULL, status TEXT NOT NULL,
 created REAL NOT NULL,updated REAL NOT NULL,note TEXT,result TEXT,error TEXT
);
CREATE TABLE IF NOT EXISTS tool_audit (
 seq INTEGER PRIMARY KEY AUTOINCREMENT, call_id TEXT NOT NULL REFERENCES tool_calls(id),
 event TEXT NOT NULL, created REAL NOT NULL
);
"""
MAX_INPUT=2000
MAX_OUTPUT=12000
LEASE=120

def hash_value(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

@dataclass(frozen=True)
class Tool:
    id:str
    name:str
    server:str
    url:str=""
    remote_name:str=""
    argument:str="text"
    key_required:bool=False
    token:str=""
    @property
    def fingerprint(self):
        return hash_value([self.id,self.name,self.server,self.url,self.remote_name,self.argument,self.key_required])

class ToolRegistry:
    def __init__(self, tools=()):
        local=Tool("text-stats","Text statistics","builtin")
        self.tools={local.id:local}
        for t in tools:
            if t.id in self.tools:
                raise ValueError("Duplicate tool")
            self.tools[t.id]=t
    def get(self, tool_id):
        return self.tools[tool_id]
    def metadata(self):
        return [{"id":t.id,"name":t.name,"server":t.server,"transport":"streamable-http" if t.url else "builtin",
                 "host":urlsplit(t.url).hostname if t.url else None,"remote_name":t.remote_name or None,
                 "argument":t.argument,"fingerprint":t.fingerprint,"requires_approval":True}
                for t in self.tools.values()]
    @classmethod
    def load(cls, worker=False):
        rows=json.loads(os.getenv("MCP_TOOLS_JSON") or "[]")
        keys=json.loads(os.getenv("MCP_TOOL_KEYS_JSON") or "{}") if worker else {}
        if not isinstance(rows,list) or len(rows)>20 or not isinstance(keys,dict):
            raise ValueError("Invalid MCP configuration")
        tools=[]
        for r in rows:
            expected={"id","name","server","url","remote_name","argument","key_required","read_only"}
            if not isinstance(r,dict) or set(r)!=expected or r["read_only"] is not True:
                raise ValueError("Only explicitly read-only operator-allowlisted tools")
            if any(not isinstance(r[k],str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}",r[k]) for k in ("id","server","remote_name","argument")):
                raise ValueError("Invalid tool identifiers")
            if not isinstance(r["name"],str) or not 1<=len(r["name"])<=100 or type(r["key_required"]) is not bool:
                raise ValueError("Invalid tool metadata")
            if not isinstance(r["url"],str) or len(r["url"])>1000:
                raise ValueError("Invalid endpoint")
            p=urlsplit(r["url"])
            if not p.hostname or p.username or p.password or p.query or p.fragment or (p.scheme!="https" and not (p.scheme=="http" and p.hostname=="host.docker.internal" and not r["key_required"])):
                raise ValueError("Use trusted HTTPS or keyless host.docker.internal")
            key=keys.get(r["id"],"")
            if not isinstance(key,str) or (r["key_required"] and worker and not key) or (key and not r["key_required"]):
                raise ValueError("Invalid worker key configuration")
            tools.append(Tool(r["id"],r["name"],r["server"],r["url"],r["remote_name"],r["argument"],r["key_required"],key))
        if set(keys)-{t.id for t in tools if t.key_required}:
            raise ValueError("Unknown worker tool key")
        return cls(tools)

def init(store):
    with store.connection() as db:
        db.executescript(SCHEMA)

def audit(db,cid,event,now):
    db.execute("INSERT INTO tool_audit(call_id,event,created) VALUES(?,?,?)",(cid,event,now))

def grants(store):
    with store.connection() as db:
        return [dict(r) for r in db.execute("SELECT * FROM tool_grants ORDER BY updated DESC")]

def grant(store,registry,agent_id,tool_id,enabled,budget):
    t=registry.get(tool_id)
    if type(enabled) is not bool or type(budget) is not int or not 1<=budget<=20:
        raise Conflict("Budget 1–20 required")
    with store.connection(True) as db:
        if not db.execute("SELECT 1 FROM agents WHERE id=?",(agent_id,)).fetchone():
            raise KeyError("Agent")
        # Lifetime reservation counter is never reset by toggling or changing budget.
        db.execute("""INSERT INTO tool_grants(agent_id,tool_id,fingerprint,enabled,budget,updated)
            VALUES(?,?,?,?,?,?) ON CONFLICT(agent_id,tool_id) DO UPDATE SET
            fingerprint=excluded.fingerprint,enabled=excluded.enabled,budget=excluded.budget,updated=excluded.updated""",
            (agent_id,tool_id,t.fingerprint,int(enabled),budget,time.time()))
    return next(g for g in grants(store) if g["agent_id"]==agent_id and g["tool_id"]==tool_id)

def get_call(store,cid):
    with store.connection() as db:
        r=db.execute("SELECT * FROM tool_calls WHERE id=?",(cid,)).fetchone()
        if not r: raise KeyError("Call")
        return dict(r)

def calls(store):
    with store.connection() as db:
        return [dict(r) for r in db.execute("SELECT * FROM tool_calls ORDER BY created DESC LIMIT 100")]

def events(store):
    with store.connection() as db:
        return [dict(r) for r in db.execute("SELECT * FROM tool_audit ORDER BY seq DESC LIMIT 200")]

def permitted(db,agent_id,tool):
    r=db.execute("SELECT * FROM tool_grants WHERE agent_id=? AND tool_id=?",(agent_id,tool.id)).fetchone()
    return r and r["enabled"] and r["fingerprint"]==tool.fingerprint and r["used"]<r["budget"]

def request(store,registry,agent_id,tool_id,body):
    t=registry.get(tool_id)
    if not isinstance(body,str) or not 1<=len(body.strip())<=MAX_INPUT:
        raise Conflict("Invalid text input")
    now=time.time(); cid=uuid.uuid4().hex
    d=hash_value([cid,agent_id,tool_id,t.fingerprint,body])
    with store.connection(True) as db:
        if not permitted(db,agent_id,t):
            raise Conflict("No matching permission or budget exhausted")
        if db.execute("SELECT count(*) FROM tool_calls WHERE status IN ('review','queued','running')").fetchone()[0]>=30:
            raise Conflict("Pending tool call limit")
        db.execute("""INSERT INTO tool_calls(id,agent_id,tool_id,fingerprint,input,digest,status,created,updated)
            VALUES(?,?,?,?,?,?,'review',?,?)""",(cid,agent_id,tool_id,t.fingerprint,body,d,now,now))
        audit(db,cid,"requested",now)
    return get_call(store,cid)

def review(store,registry,cid,digest,decision,note):
    if decision not in {"approve","reject"} or not isinstance(note,str) or not 1<=len(note.strip())<=1000:
        raise Conflict("Decision and note required")
    now=time.time()
    with store.connection(True) as db:
        r=db.execute("SELECT * FROM tool_calls WHERE id=?",(cid,)).fetchone()
        if not r: raise KeyError("Call")
        if r["status"]!="review" or r["digest"]!=digest:
            raise Conflict("Review snapshot changed")
        if decision=="approve":
            t=registry.get(r["tool_id"])
            if r["fingerprint"]!=t.fingerprint or not permitted(db,r["agent_id"],t):
                raise Conflict("Tool or permission changed")
        db.execute("UPDATE tool_calls SET status=?,note=?,updated=? WHERE id=?",
                   ("queued" if decision=="approve" else "rejected",note,now,cid))
        audit(db,cid,decision,now)
    return get_call(store,cid)

def claim(store,registry,now=None):
    now=time.time() if now is None else now
    with store.connection(True) as db:
        for r in db.execute("SELECT id FROM tool_calls WHERE status='running' AND updated<=?",(now-LEASE,)).fetchall():
            db.execute("UPDATE tool_calls SET status='unknown',error='Interrupted; never automatically replayed',updated=? WHERE id=?",(now,r["id"]))
            audit(db,r["id"],"outcome_unknown",now)
        if db.execute("SELECT 1 FROM tool_calls WHERE status='running' LIMIT 1").fetchone():
            return None
        r=db.execute("SELECT * FROM tool_calls WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
        if not r: return None
        t=registry.tools.get(r["tool_id"])
        if t is None or t.fingerprint!=r["fingerprint"] or not permitted(db,r["agent_id"],t):
            db.execute("UPDATE tool_calls SET status='blocked',error='Tool or grant unavailable; no call made',updated=? WHERE id=?",(now,r["id"]))
            audit(db,r["id"],"blocked",now)
            return None
        db.execute("UPDATE tool_grants SET used=used+1 WHERE agent_id=? AND tool_id=?",(r["agent_id"],t.id))
        db.execute("UPDATE tool_calls SET status='running',updated=? WHERE id=?",(now,r["id"]))
        audit(db,r["id"],"reserved",now)
        return dict(r)

def finish(store,cid,result=None,error=None,now=None):
    now=time.time() if now is None else now
    if result is not None and (not isinstance(result,str) or len(result)>MAX_OUTPUT):
        raise ValueError("Invalid output")
    with store.connection(True) as db:
        r=db.execute("SELECT status,updated FROM tool_calls WHERE id=?",(cid,)).fetchone()
        if not r or r["status"]!="running" or r["updated"]+LEASE<=now:
            raise Conflict("Stale tool result")
        state="unknown" if error else "done"
        db.execute("UPDATE tool_calls SET status=?,result=?,error=?,updated=? WHERE id=?",(state,result,error,now,cid))
        audit(db,cid,"outcome_unknown" if error else "completed",now)

async def remote_call(tool,body):
    # SDK handles handshake and streamable HTTP. No sampling, roots or elicitation enabled.
    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    # Avoid logging upstream URL paths and protocol payloads at INFO/DEBUG.\n    for name in ("httpx","httpcore","mcp"):\n        logging.getLogger(name).setLevel(logging.CRITICAL)\n    headers={"Authorization":"Bearer "+tool.token} if tool.token else {}
    async with asyncio.timeout(45):
        async with httpx.AsyncClient(headers=headers,timeout=10,follow_redirects=False,trust_env=False) as http:
            async with streamable_http_client(tool.url,http_client=http,terminate_on_close=True) as (read,write,_):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    listed=await session.list_tools()
                    remote=next((x for x in listed.tools if x.name==tool.remote_name),None)
                    if remote is None or remote.annotations is None or remote.annotations.readOnlyHint is not True:
                        raise ValueError("Server did not advertise allowed read-only tool")
                    schema=remote.inputSchema
                    prop=schema.get("properties",{}).get(tool.argument,{})
                    if schema.get("type")!="object" or prop.get("type")!="string" or set(schema.get("required",[]))-{tool.argument}:
                        raise ValueError("Unsupported remote input contract")
                    result=await session.call_tool(tool.remote_name,{tool.argument:body})
                    if result.isError:
                        raise ValueError("Remote reported error")
                    if not result.content or any(c.type!="text" for c in result.content):
                        raise ValueError("Only text content accepted")
                    output="\n".join(c.text for c in result.content)
                    if len(output)>MAX_OUTPUT:
                        raise ValueError("Output exceeds limit")
                    return output

def execute(tool,body):
    if tool.id=="text-stats" and not tool.url:
        return json.dumps({"characters":len(body),"words":len(body.split()),"lines":len(body.splitlines())},ensure_ascii=False)
    return asyncio.run(remote_call(tool,body))

def tick(store,registry):
    r=claim(store,registry)
    if r is None: return False
    try:
        result=execute(registry.get(r["tool_id"]),r["input"])
    except Exception:
        # Remote side may have executed; no upstream body, error detail, or retry.
        finish(store,r["id"],error="Tool failed or outcome uncertain; inspect server before a new request")
    else:
        finish(store,r["id"],result=result)
    return True
