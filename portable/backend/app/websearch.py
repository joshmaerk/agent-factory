"""Explicit operator web search; only configured endpoints, no page fetching."""
import os
import time
import uuid
import json
from urllib.parse import urlencode,urlsplit
from .vector_index import request
from .store import Conflict,canonical

def configuration():
    mode=os.getenv("SEARCH_PROVIDER","disabled")
    if mode not in {"disabled","mock","brave","searxng"}: raise ValueError("Invalid search provider")
    return {"provider":mode,"enabled":mode!="disabled"}
def init(store):
    with store.connection() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS web_searches(id TEXT PRIMARY KEY,query TEXT NOT NULL,
            provider TEXT NOT NULL,results TEXT NOT NULL,created REAL NOT NULL)""")
def search(store,query):
    query=query.strip()
    if not 1<=len(query)<=500: raise Conflict("Search query 1–500 characters")
    mode=configuration()["provider"]
    if mode=="disabled": raise Conflict("Web search disabled")
    if mode=="mock":
        rows=[{"title":"Synthetic search result","url":"https://example.com/","description":"Mock fixture, not a live web result."}]
    elif mode=="brave":
        key=os.getenv("SEARCH_API_KEY","")
        if not key: raise Conflict("Configure Brave search key")
        data=request("https://api.search.brave.com/res/v1/web/search?"+urlencode({"q":query,"count":5}),headers={"X-Subscription-Token":key,"Accept":"application/json"})
        rows=data.get("web",{}).get("results",[])
    else:
        base=os.getenv("SEARCH_BASE_URL","").rstrip("/")
        p=urlsplit(base)
        if not p.hostname or p.username or p.password or p.query or p.fragment or (p.scheme!="https" and not (p.scheme=="http" and p.hostname=="host.docker.internal")): raise Conflict("Configure trusted SearXNG URL")
        rows=request(base+"/search?"+urlencode({"q":query,"format":"json"})).get("results",[])
    results=[]
    for r in rows[:10]:
        if not isinstance(r,dict): continue
        url=r.get("url","")
        if not isinstance(url,str) or len(url)>1000: continue
        p=urlsplit(url)
        if p.scheme not in {"http","https"} or not p.hostname or p.username or p.password: continue
        results.append({"source":"W"+str(len(results)+1),"url":url,"title":str(r.get("title",""))[:300],
                        "snippet":str(r.get("description",r.get("content","")))[:1000]})
        if len(results)==5: break
    row={"id":uuid.uuid4().hex,"query":query,"provider":mode,"results":results,"created":time.time()}
    with store.connection(True) as db:
        if db.execute("SELECT count(*) FROM web_searches").fetchone()[0]>=500: raise Conflict("Search history limit")
        db.execute("INSERT INTO web_searches VALUES(?,?,?,?,?)",(row["id"],query,mode,canonical(results),row["created"]))
    return row
def get(store,key):
    with store.connection() as db:
        r=db.execute("SELECT * FROM web_searches WHERE id=?",(key,)).fetchone()
        if not r: raise KeyError("Search")
        return {**dict(r),"results":json.loads(r["results"])}
