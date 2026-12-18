"""Document ACLs, bounded retrieval and auditable source snapshots."""
import hashlib
import json
import time
import uuid
from .store import Conflict
from .documents import extract
from .vector_index import Qdrant

SCHEMA="""
CREATE TABLE IF NOT EXISTS knowledge_collections (
 id TEXT PRIMARY KEY,name TEXT NOT NULL UNIQUE,created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS knowledge_documents (
 id TEXT PRIMARY KEY,collection_id TEXT NOT NULL REFERENCES knowledge_collections(id),
 name TEXT NOT NULL,sha256 TEXT NOT NULL,data_class TEXT NOT NULL,
 embedding TEXT NOT NULL,created REAL NOT NULL,UNIQUE(collection_id,name,sha256,embedding)
);
CREATE TABLE IF NOT EXISTS knowledge_chunks (
 id TEXT PRIMARY KEY,document_id TEXT NOT NULL REFERENCES knowledge_documents(id),
 locator TEXT NOT NULL,text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS knowledge_grants (
 agent_id TEXT NOT NULL REFERENCES agents(id),document_id TEXT NOT NULL REFERENCES knowledge_documents(id),
 enabled INTEGER NOT NULL,updated REAL NOT NULL,PRIMARY KEY(agent_id,document_id)
);
"""
def init(store):
    with store.connection() as db: db.executescript(SCHEMA)
    from .sql_index import init as vector_init
    vector_init(store)

def create_collection(store,name):
    name=name.strip()
    if not 1<=len(name)<=100: raise Conflict("Invalid collection")
    with store.connection(True) as db:
        if db.execute("SELECT count(*) FROM knowledge_collections").fetchone()[0]>=50: raise Conflict("Collection limit")
        old=db.execute("SELECT * FROM knowledge_collections WHERE name=?",(name,)).fetchone()
        if old: return dict(old)
        row={"id":uuid.uuid4().hex,"name":name,"created":time.time()}
        db.execute("INSERT INTO knowledge_collections VALUES(?,?,?)",tuple(row.values()))
        return row

def library(store):
    with store.connection() as db:
        return {"collections":[dict(r) for r in db.execute("SELECT * FROM knowledge_collections ORDER BY name")],
                "documents":[dict(r) for r in db.execute("""SELECT d.*,count(c.id) AS chunks FROM knowledge_documents d
                    JOIN knowledge_chunks c ON c.document_id=d.id GROUP BY d.id ORDER BY d.created DESC""")],
                "grants":[dict(r) for r in db.execute("SELECT * FROM knowledge_grants")]}

def ingest(store,index,collection_id,name,data,data_class):
    if data_class not in {"PUBLIC","SYNTHETIC"}: raise Conflict("Unsupported data class")
    with store.connection() as db:
        if not db.execute("SELECT 1 FROM knowledge_collections WHERE id=?",(collection_id,)).fetchone(): raise KeyError("Collection")
    try: parts=extract(name,data)
    except Exception as exc: raise ValueError("Document extraction failed: "+str(exc)[:160]) from None
    sha=hashlib.sha256(data).hexdigest()
    did=str(uuid.uuid4())
    chunks=[{**p,"id":str(uuid.uuid4())} for p in parts]
    # Only IDs and vectors are indexed. An interrupted index write cannot grant access.
    # Single-operator import is bounded; do not hold a SQLite write lock across HTTP.
    with store.connection() as db:
        old=db.execute("SELECT * FROM knowledge_documents WHERE collection_id=? AND name=? AND sha256=? AND embedding=?",(collection_id,name,sha,index.identity)).fetchone()
        if old: return dict(old)
        if db.execute("SELECT count(*) FROM knowledge_documents").fetchone()[0]>=200: raise Conflict("Document limit")
    from .sql_index import SQLIndex
    prepared=index.prepare(chunks) if isinstance(index,SQLIndex) else None
    if prepared is None: index.add(did,chunks)
    from .azure_archive import archive_document
    archive_document(did,collection_id,name,sha,data,data_class)
    with store.connection(True) as db:
        old=db.execute("SELECT * FROM knowledge_documents WHERE collection_id=? AND name=? AND sha256=? AND embedding=?",(collection_id,name,sha,index.identity)).fetchone()
        if old: return dict(old)
        if db.execute("SELECT count(*) FROM knowledge_documents").fetchone()[0]>=200: raise Conflict("Document limit")
        db.execute("INSERT INTO knowledge_documents VALUES(?,?,?,?,?,?,?)",(did,collection_id,name,sha,data_class,index.identity,time.time()))
        db.executemany("INSERT INTO knowledge_chunks VALUES(?,?,?,?)",[(c["id"],did,c["locator"],c["text"]) for c in chunks])
        if prepared is not None: index.commit(db,did,prepared)
        return dict(db.execute("SELECT * FROM knowledge_documents WHERE id=?",(did,)).fetchone())

def grant(store,agent_id,document_id,enabled):
    with store.connection(True) as db:
        if not db.execute("SELECT 1 FROM agents WHERE id=?",(agent_id,)).fetchone() or not db.execute("SELECT 1 FROM knowledge_documents WHERE id=?",(document_id,)).fetchone(): raise KeyError("Agent or document")
        db.execute("""INSERT INTO knowledge_grants VALUES(?,?,?,?) ON CONFLICT(agent_id,document_id)
            DO UPDATE SET enabled=excluded.enabled,updated=excluded.updated""",(agent_id,document_id,int(enabled),time.time()))

def allowed(db,agent_id,ids):
    return all(db.execute("SELECT 1 FROM knowledge_grants WHERE agent_id=? AND document_id=? AND enabled=1",(agent_id,did)).fetchone() for did in ids)

def search(store,index,agent_id,doc_ids,query,limit=5):
    if not 1<=len(doc_ids)<=10 or len(set(doc_ids))!=len(doc_ids) or not 1<=limit<=5 or not 1<=len(query.strip())<=4000:
        raise Conflict("Choose 1–10 unique documents and a bounded query")
    with store.connection() as db:
        if not allowed(db,agent_id,doc_ids): raise Conflict("Missing knowledge grant")
        for did in doc_ids:
            doc=db.execute("SELECT embedding FROM knowledge_documents WHERE id=?",(did,)).fetchone()
            if not doc or doc["embedding"]!=index.identity: raise Conflict("Embedding changed; import with current configuration")
    hits=index.query(query,doc_ids,limit)
    with store.connection() as db:
        db.execute("BEGIN")
        if not allowed(db,agent_id,doc_ids): raise Conflict("Knowledge grant revoked")
        out=[]
        for cid,score in hits:
            r=db.execute("""SELECT c.*,d.name,d.sha256,d.data_class FROM knowledge_chunks c
                JOIN knowledge_documents d ON d.id=c.document_id WHERE c.id=?""",(cid,)).fetchone()
            if not r or r["document_id"] not in doc_ids: continue
            out.append({**dict(r),"score":score,"source":"S"+str(len(out)+1)})
        return out
