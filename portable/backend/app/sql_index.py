"""Small-library exact cosine index, stored transactionally with the document.
No external vector service required. Only ACL-selected documents are scanned.
"""
import base64
import math
import struct
from .vector_index import Embedder

def init(store):
    with store.connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS knowledge_vectors (
          chunk_id TEXT PRIMARY KEY REFERENCES knowledge_chunks(id),
          document_id TEXT NOT NULL REFERENCES knowledge_documents(id),
          embedding TEXT NOT NULL,dimensions INTEGER NOT NULL,vector TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS knowledge_vector_doc ON knowledge_vectors(document_id,embedding);
        """)

def normalize(v):
    scale=max(abs(x) for x in v)
    if not scale: return [0.0]*len(v)
    scaled=[x/scale for x in v]
    norm=math.sqrt(sum(x*x for x in scaled))
    return [x/norm for x in scaled]

class SQLIndex:
    def __init__(self,store,embedder):
        self.store=store;self.embedder=embedder
        # Distinguish Qdrant collections; old documents require explicit reimport.
        self.identity="sql-v1:"+embedder.identity
    def prepare(self,chunks):
        rows=[]
        for i in range(0,len(chunks),16):
            batch=chunks[i:i+16]
            vectors=self.embedder.vectors([x["text"] for x in batch])
            for c,v in zip(batch,vectors):
                vec=normalize(v)
                rows.append((c["id"],len(vec),base64.b64encode(struct.pack("<"+"f"*len(vec),*vec)).decode("ascii")))
        if len(rows)!=len(chunks) or len({r[1] for r in rows})!=1: raise ValueError("Invalid vector dimensions")
        return rows
    def commit(self,db,doc_id,rows):
        db.executemany("INSERT INTO knowledge_vectors VALUES(?,?,?,?,?)",
                       [(cid,doc_id,self.identity,dim,v) for cid,dim,v in rows])
    def query(self,text,doc_ids,limit):
        if not doc_ids:return []
        query=normalize(self.embedder.vectors([text])[0])
        placeholders=",".join("?" for _ in doc_ids)
        with self.store.connection() as db:
            rows=db.execute("SELECT chunk_id,dimensions,vector FROM knowledge_vectors WHERE embedding=? AND document_id IN ("+placeholders+")",
                            (self.identity,*doc_ids)).fetchall()
        hits=[]
        for row in rows:
            dim=row["dimensions"]
            if dim!=len(query):raise ValueError("Index dimension mismatch")
            vector=struct.unpack("<"+"f"*dim,base64.b64decode(row["vector"],validate=True))
            score=sum(a*b for a,b in zip(query,vector))
            if score>0:hits.append((row["chunk_id"],score))
        return sorted(hits,key=lambda x:(-x[1],x[0]))[:limit]

def backend():
    import os
    value=os.getenv("FACTORY_VECTOR_BACKEND","qdrant")
    if value not in {"qdrant","sql"}:raise ValueError("Invalid vector backend")
    return value

def make_index(store,embedder):
    if backend()=="sql":return SQLIndex(store,embedder)
    from .vector_index import Qdrant
    return Qdrant(embedder)
