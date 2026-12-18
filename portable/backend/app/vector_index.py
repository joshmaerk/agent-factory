"""Private Qdrant REST index. SQLite remains the source of truth for access and text."""
import hashlib
import math
import os
import re
import json
import urllib.request
import urllib.error
from urllib.parse import urlsplit
from .provider import NoRedirect

def request(url,method="GET",body=None,headers=None,timeout=20):
    req=urllib.request.Request(url,method=method,data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type":"application/json",**(headers or {})})
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(req,timeout=timeout) as r:
        raw=r.read(8*1024*1024+1)
    if len(raw)>8*1024*1024: raise ValueError("Oversized index response")
    return json.loads(raw)

def ollama_url():
    host=os.getenv("FACTORY_LOCAL_MODEL_HOST","host.docker.internal")
    if host not in {"host.docker.internal","127.0.0.1","localhost"}:raise ValueError("Invalid local model host")
    return "http://"+host+":11434"

class Embedder:
    def __init__(self,config=None):
        config=config if config is not None else {"mode":os.getenv("RAG_EMBEDDING_MODE","lexical"),
            "model":os.getenv("RAG_EMBEDDING_MODEL",""),"base_url":os.getenv("RAG_EMBEDDING_BASE_URL",""),
            "key":os.getenv("RAG_EMBEDDING_API_KEY","")}
        self.mode=config["mode"]
        self.model=config.get("model","")
        self.base=config.get("base_url","").rstrip("/")
        self.key=config.get("key","")
        if self.mode not in {"lexical","ollama","openai-compatible"} or self.mode!="lexical" and not self.model:
            raise ValueError("Invalid embedding mode/model")
        if self.mode=="lexical":
            self.identity="lexical-hash-v1-384"
        elif self.mode=="ollama":
            if self.base or self.key: raise ValueError("Ollama uses fixed local host endpoint")
            self.identity="ollama:"+self.model
        else:
            p=urlsplit(self.base)
            if not p.hostname or p.username or p.password or p.query or p.fragment or (p.scheme!="https" and not (p.scheme=="http" and p.hostname in {"host.docker.internal","127.0.0.1","localhost"} and not self.key)):
                raise ValueError("Trusted HTTPS embedding endpoint required")
            self.identity="compatible:"+self.model+":"+hashlib.sha256(self.base.encode()).hexdigest()[:16]
    def vectors(self,texts):
        if self.mode=="lexical":
            result=[]
            for text in texts:
                v=[0.0]*384
                for token in re.findall(r"\w+",text.casefold()):
                    v[int.from_bytes(hashlib.sha256(token.encode()).digest()[:4],"big")%384]+=1
                norm=math.sqrt(sum(x*x for x in v))
                result.append([x/(norm or 1) for x in v])
            return result
        if self.mode=="ollama":
            data=request(ollama_url()+"/api/embed","POST",{"model":self.model,"input":texts,"truncate":False})
            vs=data["embeddings"]
        else:
            data=request(self.base+"/embeddings","POST",{"model":self.model,"input":texts},
                         {"Authorization":"Bearer "+self.key} if self.key else {})
            rows=data["data"]
            if sorted(r["index"] for r in rows)!=list(range(len(texts))): raise ValueError("Invalid embedding indices")
            vs=[r["embedding"] for r in sorted(rows,key=lambda r:r["index"])]
        if not isinstance(vs,list) or len(vs)!=len(texts) or not vs or not 1<=len(vs[0])<=4096:
            raise ValueError("Invalid embeddings")
        if any(len(v)!=len(vs[0]) or any(type(x) not in {int,float} or not math.isfinite(x) for x in v) for v in vs):
            raise ValueError("Invalid vectors")
        return vs

class Qdrant:
    def __init__(self,embedder=None):
        self.embedder=embedder or Embedder()
        self.identity=self.embedder.identity
        self.url="http://qdrant:6333/collections/af_"+hashlib.sha256(self.identity.encode()).hexdigest()[:20]
    def ensure(self,dim):
        try: existing=request(self.url)
        except urllib.error.HTTPError as e:
            if e.code!=404: raise
            try: request(self.url,"PUT",{"vectors":{"size":dim,"distance":"Cosine"}})
            except urllib.error.HTTPError as exc:
                if exc.code!=409: raise
            existing=request(self.url)
        cfg=existing["result"]["config"]["params"]["vectors"]
        if cfg["size"]!=dim or cfg["distance"]!="Cosine": raise ValueError("Index dimension mismatch")
    def add(self,doc_id,chunks):
        for i in range(0,len(chunks),16):
            batch=chunks[i:i+16]
            vectors=self.embedder.vectors([x["text"] for x in batch])
            self.ensure(len(vectors[0]))
            request(self.url+"/points?wait=true","PUT",{"points":[{"id":x["id"],"vector":v,"payload":{"document_id":doc_id}} for x,v in zip(batch,vectors)]})
    def query(self,text,doc_ids,limit):
        if not doc_ids: return []
        v=self.embedder.vectors([text])[0]
        self.ensure(len(v))
        r=request(self.url+"/points/query","POST",{"query":v,"filter":{"must":[{"key":"document_id","match":{"any":doc_ids}}]},"limit":limit,"with_payload":False,"with_vector":False})
        return [(p["id"],float(p["score"])) for p in r["result"]["points"] if float(p["score"])>0]
