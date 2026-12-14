from contextlib import asynccontextmanager
from hmac import compare_digest
from typing import Literal
from fastapi import FastAPI, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from typing import Annotated
from .settings import Settings
from .models import ModelRegistry
from .store import Store, Conflict
from .fleet import schedules, create_schedule, set_enabled, metrics
from .catalog import SKILLS, SKILL_VERSION, MAX_ATTEMPTS
from . import tools_gateway as gateway
from . import workflows

AssetId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]

class Criterion(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    operator: Literal["contains","not_contains"]
    text: str=Field(min_length=1,max_length=200)

class SkillImport(BaseModel):
    model_config=ConfigDict(extra="forbid")
    markdown: str=Field(min_length=1,max_length=12000)

class RequestBody(BaseModel):
    model_config=ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1,max_length=100)
    requirement: str = Field(min_length=1,max_length=12000)
    agent_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    data_class: Literal["SYNTHETIC","PUBLIC"]
    source_agent_id: AssetId | None = None
    skill_ids: list[AssetId] = Field(default_factory=list,max_length=5)
    criteria: list[Criterion] = Field(default_factory=list,max_length=10)
    call_budget: int | None = Field(default=None,ge=1,le=18,strict=True)
    model_profile: str | None = Field(default=None,pattern=r"^[a-z0-9][a-z0-9-]{0,31}$")

class ScheduleBody(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    title: str=Field(min_length=1,max_length=100)
    requirement: str=Field(min_length=1,max_length=12000)
    agent_id: AssetId
    interval_minutes: int=Field(ge=15,le=10080,strict=True)
    max_runs: int=Field(ge=1,le=100,strict=True)
    call_budget: int=Field(default=3,ge=1,le=3,strict=True)
    model_profile: str | None = Field(default=None,pattern=r"^[a-z0-9][a-z0-9-]{0,31}$")
    data_class: Literal["SYNTHETIC","PUBLIC"]

class ScheduleToggle(BaseModel):
    model_config=ConfigDict(extra="forbid")
    enabled: bool=Field(strict=True)

class ToolGrantBody(BaseModel):
    model_config=ConfigDict(extra="forbid")
    agent_id: AssetId
    tool_id: str=Field(min_length=1,max_length=64)
    enabled: bool=Field(strict=True)
    budget: int=Field(ge=1,le=20,strict=True)

class ToolCallBody(BaseModel):
    model_config=ConfigDict(extra="forbid")
    agent_id: AssetId
    tool_id: str=Field(min_length=1,max_length=64)
    text: str=Field(min_length=1,max_length=2000)
    data_class: Literal["SYNTHETIC","PUBLIC"]

class WorkflowStage(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    agent_id: AssetId
    model_profile: str=Field(pattern=r"^[a-z0-9][a-z0-9-]{0,31}$")
    instruction: str=Field(min_length=1,max_length=2000)
    call_budget: int=Field(default=2,ge=1,le=3,strict=True)

class WorkflowTemplateBody(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    name: str=Field(min_length=1,max_length=100)
    stages: list[WorkflowStage]=Field(min_length=2,max_length=6)
    parent_id: AssetId | None=None

class WorkflowStartBody(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    template_id: AssetId
    objective: str=Field(min_length=1,max_length=4000)
    data_class: Literal["SYNTHETIC","PUBLIC"]

class ReviewBody(BaseModel):
    model_config=ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Literal["approve","reject"]
    digest: str=Field(pattern=r"^[a-f0-9]{64}$")
    note: str=Field(min_length=1,max_length=1000)

def create_app(settings=None):
    settings = settings or Settings.load()
    registry=ModelRegistry.load(settings)
    tool_registry=gateway.ToolRegistry.load()
    store=Store(settings.db)
    @asynccontextmanager
    async def lifespan(app):
        if len(settings.token)<24:
            raise RuntimeError("Set FACTORY_TOKEN (at least 24 characters)")
        store.init()
        gateway.init(store)
        workflows.init(store)
        yield
    app=FastAPI(title="Portable Agent Factory",version="0.6.0",lifespan=lifespan,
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
        except ValueError as exc:
            raise HTTPException(422,str(exc))

    @app.get("/api/health")
    def health():
        with store.connection() as db:
            db.execute("SELECT 1 FROM jobs LIMIT 1").fetchone()
        return {"status":"ok"}

    @app.get("/api/config",dependencies=protected)
    def config():
        return {"mode":settings.mode,"model":settings.model,"max_attempts":MAX_ATTEMPTS,"external_tools":False,"skill_version":SKILL_VERSION}

    @app.get("/api/workflow-templates",dependencies=protected)
    def workflow_templates():
        return workflows.templates(store)

    @app.post("/api/workflow-templates",status_code=201,dependencies=protected)
    def create_workflow_template(body:WorkflowTemplateBody):
        return translate(lambda:workflows.create_template(store,registry,body.name,[s.model_dump() for s in body.stages],body.parent_id))

    @app.get("/api/workflow-runs",dependencies=protected)
    def workflow_runs():
        return workflows.runs(store)

    @app.post("/api/workflow-runs",status_code=201,dependencies=protected)
    def start_workflow(body:WorkflowStartBody):
        return translate(lambda:workflows.start(store,registry,**body.model_dump()))

    @app.get("/api/workflow-runs/{rid}",dependencies=protected)
    def workflow_detail(rid:str):
        return translate(lambda:workflows.detail(store,rid))

    @app.post("/api/workflow-runs/{rid}/cancel",dependencies=protected)
    def workflow_cancel(rid:str):
        return translate(lambda:workflows.cancel(store,rid))

    @app.get("/api/tools",dependencies=protected)
    def tools():
        return tool_registry.metadata()

    @app.get("/api/tool-grants",dependencies=protected)
    def tool_grants():
        return gateway.grants(store)

    @app.post("/api/tool-grants",dependencies=protected)
    def tool_grant(body:ToolGrantBody):
        return translate(lambda:gateway.grant(store,tool_registry,**body.model_dump()))

    @app.get("/api/tool-calls",dependencies=protected)
    def tool_calls():
        return gateway.calls(store)

    @app.post("/api/tool-calls",status_code=201,dependencies=protected)
    def tool_request(body:ToolCallBody):
        return translate(lambda:gateway.request(store,tool_registry,body.agent_id,body.tool_id,body.text))

    @app.post("/api/tool-calls/{cid}/review",dependencies=protected)
    def tool_review(cid:str,body:ReviewBody):
        return translate(lambda:gateway.review(store,tool_registry,cid,body.digest,body.decision,body.note))

    @app.get("/api/tool-audit",dependencies=protected)
    def tool_audit():
        return gateway.events(store)

    @app.get("/api/models",dependencies=protected)
    def models():
        return registry.metadata()

    @app.get("/api/metrics",dependencies=protected)
    def runtime_metrics():
        return metrics(store)

    @app.get("/api/schedules",dependencies=protected)
    def list_schedules():
        return schedules(store)

    @app.post("/api/schedules",status_code=201,dependencies=protected)
    def add_schedule(body:ScheduleBody):
        def add():
            key=create_schedule(store,registry.get(body.model_profile),**body.model_dump(exclude={"model_profile"}))
            return next(s for s in schedules(store) if s["id"]==key)
        return translate(add)

    @app.post("/api/schedules/{schedule_id}/enabled",dependencies=protected)
    def toggle_schedule(schedule_id:str,body:ScheduleToggle):
        def toggle():
            set_enabled(store,registry,schedule_id,body.enabled)
            return next(s for s in schedules(store) if s["id"]==schedule_id)
        return translate(toggle)

    @app.get("/api/skills",dependencies=protected)
    def skills():
        return [{"id":k,"name":v[0],"method":v[1],"version":SKILL_VERSION} for k,v in SKILLS.items()]

    @app.get("/api/custom-skills",dependencies=protected)
    def custom_skills():
        return store.custom_skills()

    @app.post("/api/custom-skills",status_code=201,dependencies=protected)
    def import_skill(body:SkillImport):
        return translate(lambda:store.import_skill(body.markdown))

    @app.get("/api/agents",dependencies=protected)
    def agents():
        return store.agents()

    @app.get("/api/jobs",dependencies=protected)
    def jobs():
        return store.jobs()

    @app.post("/api/jobs",status_code=201,dependencies=protected)
    def create(body:RequestBody):
        return translate(lambda:store.create(body.title,body.requirement,registry.get(body.model_profile),body.agent_id,
            body.source_agent_id,body.skill_ids,[c.model_dump() for c in body.criteria],body.call_budget))

    @app.get("/api/jobs/{job_id}",dependencies=protected)
    def get(job_id:str):
        return translate(lambda:store.detail(job_id))

    @app.post("/api/jobs/{job_id}/cancel",dependencies=protected)
    def cancel(job_id:str):
        return translate(lambda:store.cancel(job_id))

    @app.get("/api/jobs/{job_id}/package",dependencies=protected)
    def package(job_id:str):
        def build():
            job=store.detail(job_id)
            if job["status"]!="approved" or job["kind"]!="factory":
                raise Conflict("Only approved factory designs can be exported")
            agent=next(a for a in store.agents() if a["job_id"]==job_id)
            return {"format":"portable-agent-package-v1","agent":agent,"design":job,
                    "external_tools":False,"note":"Text only; not executable code or proof of model quality"}
        return translate(build)

    @app.post("/api/jobs/{job_id}/review",dependencies=protected)
    def review(job_id:str,body:ReviewBody):
        return translate(lambda:store.review(job_id,body.digest,body.decision,body.note))
    return app

app=create_app()
