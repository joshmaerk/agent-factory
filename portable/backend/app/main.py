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
from . import workflows,knowledge,routing,websearch,quality,engineering,provider_profiles,workflow_scheduler,costs
from .vector_index import Qdrant,Embedder
import base64
import binascii
import os
from pathlib import Path
from fastapi.staticfiles import StaticFiles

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
    auto_checks: list[Criterion]=Field(default_factory=list,max_length=10)
    depends_on: list[Annotated[int,Field(strict=True,ge=0,le=5)]] | None=Field(default=None,max_length=5)
    rag_query: str | None=Field(default=None,min_length=1,max_length=500)
    web_query: str | None=Field(default=None,min_length=1,max_length=500)
    delegate_agents: list[AssetId]=Field(default_factory=list,max_length=3)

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
    document_ids: list[Annotated[str,Field(pattern=r"^[a-f0-9-]{36}$")]]=Field(default_factory=list,max_length=10)
    search_query: str | None=Field(default=None,min_length=1,max_length=500)

class CalendarRuleBody(BaseModel):
    model_config=ConfigDict(extra="forbid")
    timezone: str=Field(min_length=1,max_length=64)
    time: str=Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    weekdays: list[Annotated[int,Field(strict=True,ge=0,le=6)]]=Field(min_length=1,max_length=7)

class WorkflowScheduleBody(WorkflowStartBody):
    calendar_rule: CalendarRuleBody | None=None
    interval_minutes: int=Field(ge=15,le=10080,strict=True)
    max_runs: int=Field(ge=1,le=100,strict=True)

DocId = Annotated[str, Field(pattern=r"^[a-f0-9-]{36}$")]

class CollectionBody(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    name: str=Field(min_length=1,max_length=100)

class DocumentBody(BaseModel):
    model_config=ConfigDict(extra="forbid")
    collection_id: AssetId
    name: str=Field(min_length=1,max_length=200)
    content_base64: str=Field(min_length=1,max_length=5592408)
    data_class: Literal["PUBLIC","SYNTHETIC"]

class KnowledgeGrantBody(BaseModel):
    model_config=ConfigDict(extra="forbid")
    agent_id: AssetId
    document_id: DocId
    enabled: bool=Field(strict=True)

class KnowledgeQuery(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    agent_id: AssetId
    document_ids: list[DocId]=Field(min_length=1,max_length=10)
    query: str=Field(min_length=1,max_length=4000)

class KnowledgeJob(KnowledgeQuery):
    model_profile: str | None=Field(default=None,pattern=r"^[a-z0-9][a-z0-9-]{0,31}$")
    title: str=Field(min_length=1,max_length=100)
    data_class: Literal["PUBLIC","SYNTHETIC"]

class RoutesBody(BaseModel):
    model_config=ConfigDict(extra="forbid")
    routes: dict[str,str]

class WebSearchBody(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    query: str=Field(min_length=1,max_length=500)
    data_class: Literal["PUBLIC","SYNTHETIC"]

class WebSearchJob(BaseModel):
    model_config=ConfigDict(extra="forbid")
    search_id: AssetId
    agent_id: AssetId
    model_profile: str | None=None

class QualitySuiteBody(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    name: str=Field(min_length=1,max_length=100)
    criteria: list[Criterion]=Field(min_length=1,max_length=10)
    rubric: str=Field(default="",max_length=2000)

class QualityRunBody(BaseModel):
    model_config=ConfigDict(extra="forbid")
    suite_id: AssetId
    job_id: AssetId
    use_judge: bool=Field(default=False,strict=True)
    model_profile: str | None=None

class EngineeringReleaseBody(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    agent_id: AssetId
    evidence_id: AssetId
    skill_ids: list[AssetId]=Field(default_factory=list,max_length=5)
    change_summary: str=Field(min_length=1,max_length=2000)
    data_class: Literal["PUBLIC","SYNTHETIC"]

class ProviderSelectionBody(BaseModel):
    model_config=ConfigDict(extra="forbid")
    selections: dict[str,str]

class CostRateBody(BaseModel):
    model_config=ConfigDict(extra="forbid")
    profile: str=Field(min_length=1,max_length=32)
    reserve_cents: int=Field(ge=1,le=100000000,strict=True)
    input_micros: int=Field(ge=0,le=10000000000,strict=True)
    output_micros: int=Field(ge=0,le=10000000000,strict=True)

class CostPolicyBody(BaseModel):
    model_config=ConfigDict(extra="forbid")
    enabled: bool=Field(strict=True)
    daily_cents: int=Field(ge=0,le=100000000,strict=True)
    rates: list[CostRateBody]=Field(max_length=21)

class ReviewBody(BaseModel):
    model_config=ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Literal["approve","reject"]
    digest: str=Field(pattern=r"^[a-f0-9]{64}$")
    note: str=Field(min_length=1,max_length=1000)

def create_app(settings=None):
    settings = settings or Settings.load()
    registry=ModelRegistry.load(settings)
    tool_registry=gateway.ToolRegistry.load()
    providers=provider_profiles.Profiles()
    store=Store(settings.db)
    @asynccontextmanager
    async def lifespan(app):
        if len(settings.token)<24 or settings.token.strip().casefold().startswith("@microsoft.keyvault("):
            raise RuntimeError("Set a resolved FACTORY_TOKEN (at least 24 characters)")
        store.init()
        gateway.init(store)
        workflows.init(store)
        knowledge.init(store)
        routing.init(store)
        websearch.init(store)
        quality.init(store)
        engineering.init(store)
        provider_profiles.init(store)
        workflow_scheduler.init(store)
        yield
    app=FastAPI(title="Portable Agent Factory",version="1.0.0-rc.8",lifespan=lifespan,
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

    @app.get("/api/deployment",dependencies=protected)
    def deployment():
        from .sql_index import backend
        from .azure_archive import enabled
        return {"mode":os.getenv("FACTORY_DEPLOYMENT","docker"),"database":store.engine,
                "vector_backend":backend(),"static_frontend":bool(os.getenv("FACTORY_UI_DIR")),
                "blob_archive":enabled(),"table_catalog":enabled(),"production_approved":False}

    @app.get("/api/runtime",dependencies=protected)
    def runtime():
        from .settings import model_concurrency
        with store.connection() as db:
            db.execute("BEGIN")
            counts={r["status"]:r["n"] for r in db.execute("SELECT status,count(*) AS n FROM phases GROUP BY status")}
            active=[dict(r) for r in db.execute("SELECT j.id,j.title,j.model_profile,j.model,p.code,p.expires FROM jobs j JOIN phases p ON p.job_id=j.id WHERE p.status='running' ORDER BY j.created")]
        return {"configured_model_slots":model_concurrency(),"active":active,"queued":counts.get("queued",0),"database":store.engine,"vector_backend":__import__("app.sql_index",fromlist=["backend"]).backend(),"azure_archive":bool(os.getenv("FACTORY_AZURE_STORAGE_ACCOUNT")),"worker_scope":"single-process-bounded-threads"}

    @app.get("/api/config",dependencies=protected)
    def config():
        return {"mode":settings.mode,"model":settings.model,"max_attempts":MAX_ATTEMPTS,"external_tools":False,"skill_version":SKILL_VERSION}

    def index_action(fn):
        try: return fn()
        except (Conflict,KeyError,ValueError): raise
        except Exception: raise HTTPException(503,"Knowledge index or embedding provider unavailable")

    @app.get("/api/engineering/releases",dependencies=protected)
    def engineering_releases():
        return engineering.list_releases(store)

    @app.post("/api/engineering/releases",status_code=201,dependencies=protected)
    def engineering_create(body:EngineeringReleaseBody):
        return translate(lambda:engineering.create(store,**body.model_dump()))

    @app.post("/api/engineering/releases/{rid}/review",dependencies=protected)
    def engineering_review(rid:str,body:ReviewBody):
        return translate(lambda:engineering.review(store,rid,body.digest,body.decision,body.note))

    @app.get("/api/engineering/releases/{rid}/package",dependencies=protected)
    def engineering_package(rid:str):
        return translate(lambda:engineering.package(store,rid))

    @app.get("/api/quality/suites",dependencies=protected)
    def quality_suites():
        return quality.suites(store)
    @app.post("/api/quality/suites",status_code=201,dependencies=protected)
    def quality_suite(body:QualitySuiteBody):
        return translate(lambda:quality.add_suite(store,body.name,[c.model_dump() for c in body.criteria],body.rubric))
    @app.get("/api/quality/runs",dependencies=protected)
    def quality_runs():
        return quality.runs(store)
    @app.post("/api/quality/runs",status_code=201,dependencies=protected)
    def quality_run(body:QualityRunBody):
        return translate(lambda:quality.start(store,routing.select(store,registry,"evaluation",body.model_profile),body.suite_id,body.job_id,body.use_judge))

    @app.get("/api/routing",dependencies=protected)
    def model_routes():
        try:
            e=Embedder(providers.resolve(store,"embedding"))
            embedding={"mode":e.mode,"model":e.model,"identity":e.identity}
        except Conflict:
            embedding={"mode":"unavailable","model":"","identity":"unavailable"}
        try: search=websearch.configuration(providers.resolve(store,"search"))
        except Conflict: search={"provider":"unavailable","enabled":False,"model":None}
        return {"routes":routing.routes(store),"embedding":embedding,"search":search}

    @app.get("/api/provider-profiles",dependencies=protected)
    def provider_options():
        return providers.summary(store)

    @app.post("/api/provider-profiles",dependencies=protected)
    def provider_select(body:ProviderSelectionBody):
        return translate(lambda:providers.configure(store,body.selections))

    @app.post("/api/routing",dependencies=protected)
    def set_routes(body:RoutesBody):
        return translate(lambda:routing.configure(store,registry,body.routes))

    @app.post("/api/web-search",dependencies=protected)
    def web_search(body:WebSearchBody):
        return translate(lambda:index_action(lambda:websearch.search(store,body.query,body.data_class,providers.resolve(store,'search'))))

    @app.post("/api/web-search/jobs",status_code=201,dependencies=protected)
    def web_search_job(body:WebSearchJob):
        def create():
            search=websearch.get(store,body.search_id)
            if not search["results"]: raise Conflict("No search results")
            model=routing.select(store,registry,"search",body.model_profile)
            if search["provider"]=="mock" and model.mode!="mock": raise Conflict("Mock search cannot be sent to a live model")
            return store.create("Websuche · "+search["query"][:85],search["query"],model,agent_id=body.agent_id,web_context=search)
        return translate(create)

    @app.get("/api/knowledge",dependencies=protected)
    def knowledge_library():
        return translate(lambda:{**knowledge.library(store),"embedding":providers.index(store).identity})

    @app.post("/api/knowledge/collections",status_code=201,dependencies=protected)
    def knowledge_collection(body:CollectionBody):
        return translate(lambda:knowledge.create_collection(store,body.name))

    @app.post("/api/knowledge/documents",status_code=201,dependencies=protected)
    def knowledge_document(body:DocumentBody):
        def add():
            try: data=base64.b64decode(body.content_base64,validate=True)
            except (ValueError,binascii.Error): raise ValueError("Invalid base64") from None
            return index_action(lambda:knowledge.ingest(store,providers.index(store),body.collection_id,body.name,data,body.data_class))
        return translate(add)

    @app.post("/api/knowledge/grants",dependencies=protected)
    def knowledge_grant(body:KnowledgeGrantBody):
        def update():
            knowledge.grant(store,**body.model_dump())
            return {"ok":True}
        return translate(update)

    @app.post("/api/knowledge/search",dependencies=protected)
    def knowledge_search(body:KnowledgeQuery):
        return translate(lambda:index_action(lambda:knowledge.search(store,providers.index(store),body.agent_id,body.document_ids,body.query)))

    @app.post("/api/knowledge/jobs",status_code=201,dependencies=protected)
    def knowledge_job(body:KnowledgeJob):
        def create():
            model=routing.select(store,registry,"rag",body.model_profile)
            index=providers.index(store)
            sources=index_action(lambda:knowledge.search(store,index,body.agent_id,body.document_ids,body.query))
            if not sources: raise Conflict("No matching source; refine query")
            return store.create(body.title,body.query,model,agent_id=body.agent_id,
                knowledge_context={"document_ids":body.document_ids,"embedding":index.identity,"data_class":body.data_class,"sources":sources})
        return translate(create)

    @app.get("/api/workflow-schedules",dependencies=protected)
    def workflow_schedules():
        return workflow_scheduler.list_schedules(store)

    @app.post("/api/workflow-schedules",status_code=201,dependencies=protected)
    def workflow_schedule_create(body:WorkflowScheduleBody):
        return translate(lambda:workflow_scheduler.create(store,registry,providers,**body.model_dump()))

    @app.post("/api/workflow-schedules/{sid}/enabled",dependencies=protected)
    def workflow_schedule_toggle(sid:str,body:ScheduleToggle):
        return translate(lambda:workflow_scheduler.toggle(store,registry,providers,sid,body.enabled))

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
        return translate(lambda:index_action(lambda:workflows.start(store,registry,**body.model_dump(),providers=providers)))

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

    @app.get("/api/costs",dependencies=protected)
    def cost_report():
        return costs.report(store,registry)

    @app.post("/api/costs",dependencies=protected)
    def cost_configure(body:CostPolicyBody):
        return translate(lambda:costs.configure(store,registry,body.enabled,body.daily_cents,[r.model_dump() for r in body.rates]))

    @app.get("/api/metrics",dependencies=protected)
    def runtime_metrics():
        return metrics(store)

    @app.get("/api/schedules",dependencies=protected)
    def list_schedules():
        return schedules(store)

    @app.post("/api/schedules",status_code=201,dependencies=protected)
    def add_schedule(body:ScheduleBody):
        def add():
            key=create_schedule(store,routing.select(store,registry,"agent",body.model_profile),**body.model_dump(exclude={"model_profile"}))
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

    @app.get("/api/agent-activity",dependencies=protected)
    def agent_activity():
        return store.agent_activity()

    @app.get("/api/agents",dependencies=protected)
    def agents():
        return store.agents()

    @app.get("/api/jobs",dependencies=protected)
    def jobs():
        return store.jobs()

    @app.post("/api/jobs",status_code=201,dependencies=protected)
    def create(body:RequestBody):
        return translate(lambda:store.create(body.title,body.requirement,routing.select(store,registry,"agent" if body.agent_id else "factory",body.model_profile),body.agent_id,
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
    ui=os.getenv("FACTORY_UI_DIR")
    if ui:
        folder=Path(ui).resolve()
        if not (folder/"index.html").is_file():raise RuntimeError("Build frontend before starting")
        @app.middleware("http")
        async def security_headers(request,call_next):
            response=await call_next(request)
            response.headers["X-Content-Type-Options"]="nosniff"
            response.headers["X-Frame-Options"]="DENY"
            response.headers["Referrer-Policy"]="no-referrer"
            response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
            if request.url.path.startswith("/api/"):response.headers["Cache-Control"]="no-store"
            return response
        app.mount("/",StaticFiles(directory=str(folder),html=True),name="frontend")
    return app

app=create_app()
