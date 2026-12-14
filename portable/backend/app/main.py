from contextlib import asynccontextmanager
from hmac import compare_digest
from typing import Literal
from fastapi import FastAPI, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from .settings import Settings
from .store import Store, Conflict
from .catalog import SKILLS, SKILL_VERSION, MAX_ATTEMPTS

class RequestBody(BaseModel):
    model_config=ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1,max_length=100)
    requirement: str = Field(min_length=1,max_length=12000)
    agent_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    data_class: Literal["SYNTHETIC","PUBLIC"]

class ReviewBody(BaseModel):
    model_config=ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Literal["approve","reject"]
    digest: str=Field(pattern=r"^[a-f0-9]{64}$")
    note: str=Field(min_length=1,max_length=1000)

def create_app(settings=None):
    settings = settings or Settings.load()
    store=Store(settings.db)
    @asynccontextmanager
    async def lifespan(app):
        if len(settings.token)<24:
            raise RuntimeError("Set FACTORY_TOKEN (at least 24 characters)")
        store.init()
        yield
    app=FastAPI(title="Portable Agent Factory",version="0.1.0",lifespan=lifespan,
                docs_url=None,redoc_url=None,openapi_url=None)

    def auth(authorization: str | None = Header(default=None)):
        supplied=(authorization or "").encode()
        if not compare_digest(supplied,("Bearer "+settings.token).encode()):
            raise HTTPException(401,"Invalid token")

    protected=[Depends(auth)]
    def translate(action):
        try:
            return action()
        except KeyError:
            raise HTTPException(404,"Not found")
        except Conflict as exc:
            raise HTTPException(409,str(exc))

    @app.get("/api/health")
    def health():
        with store.connection() as db:
            db.execute("SELECT 1 FROM jobs LIMIT 1").fetchone()
        return {"status":"ok"}

    @app.get("/api/config",dependencies=protected)
    def config():
        return {"mode":settings.mode,"model":settings.model,"max_attempts":MAX_ATTEMPTS,"external_tools":False,"skill_version":SKILL_VERSION}

    @app.get("/api/skills",dependencies=protected)
    def skills():
        return [{"id":k,"name":v[0],"method":v[1],"version":SKILL_VERSION} for k,v in SKILLS.items()]

    @app.get("/api/agents",dependencies=protected)
    def agents():
        return store.agents()

    @app.get("/api/jobs",dependencies=protected)
    def jobs():
        return store.jobs()

    @app.post("/api/jobs",status_code=201,dependencies=protected)
    def create(body:RequestBody):
        return translate(lambda:store.create(body.title,body.requirement,settings,body.agent_id))

    @app.get("/api/jobs/{job_id}",dependencies=protected)
    def get(job_id:str):
        return translate(lambda:store.detail(job_id))

    @app.post("/api/jobs/{job_id}/review",dependencies=protected)
    def review(job_id:str,body:ReviewBody):
        return translate(lambda:store.review(job_id,body.digest,body.decision,body.note))
    return app

app=create_app()
