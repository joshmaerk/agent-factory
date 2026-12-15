# Portable Agent Factory — MVP 1.0 RC8

Self-hosted, single-operator Agent Factory: Python/FastAPI, SQLite, background worker, React/TypeScript, Docker Compose. Separate from the Power Platform edition.

## Native Windows/macOS (without Docker)
Install Python 3.12 and Node.js 22. In portable/:
- Windows: .\start-windows.ps1 (or start-windows.cmd), or py -3.12 scripts/native.py run.
- macOS: bash start-macos.command, or python3.12 scripts/native.py run.
First run creates private .native.env and .native-venv, installs dependencies and builds React. Later use start instead of run to skip install/build. Open http://127.0.0.1:8080, token in .native.env. Ctrl+C stops the foreground supervisor. Local DB .native-data/factory.sqlite3; separate from Compose volumes. No Docker/Qdrant needed. SQL vectors with bounded exact cosine retrieval. Existing Qdrant index requires explicit document reimport; do not switch backend in-place and expect old sources to work. Use native Ollama http://127.0.0.1:11434/v1 and an installed model when enabled. Default mock/lexical/offline. Windows file access relies on the user's private directory ACL; do not place secrets in a shared folder. For native backup stop both processes and copy .native-data directory and private configuration to protected storage; no native restore automation yet.

## Azure App Service (without custom Docker image)
See azure/README.md for Bicep, code-only ZIP build, provisioning what-if and deployment script. Existing private PostgreSQL, VNet and Key Vault prerequisites; Blob originals and Table metadata with Managed Identity; no separate vector server. One instance only, no production deployment validated. Unresolved Key Vault references in FACTORY_TOKEN stop API startup; check secret resolution before retrying. Native SearXNG may use a configured keyless localhost or 127.0.0.1 HTTP endpoint; redirects remain disabled.

## Start locally
Requirements: Docker with Compose v2 and Python for token generation.
1. Open a terminal in this directory.
2. Copy .env.example to .env (PowerShell: Copy-Item .env.example .env; macOS/Linux: cp .env.example .env).
3. Generate a random token with `python -c "import secrets; print(secrets.token_hex(32))"`. Put it in FACTORY_TOKEN in .env. Do not commit .env.
4. Run `docker compose up -d --build`.
5. Open http://localhost:8080 and enter the token. Default is MOCK: no model calls, no AI-generated output.
6. Submit a synthetic request, inspect six checkpoints, approve the result, then run the registered demo agent.

Logs: `docker compose logs -f worker api`. Stop: `docker compose down` (data retained). Never run down -v unless deleting all data is intended.

## Enable a real model (optional)
Set FACTORY_PROVIDER=openai-compatible, MODEL_BASE_URL ending in /v1, MODEL_NAME, and for a cloud provider MODEL_API_KEY. HTTPS is required when a key is set. Use only a trusted endpoint. For a host Ollama server with its OpenAI-compatible API, use http://host.docker.internal:11434/v1 and an installed model name; leave MODEL_API_KEY empty. The host service must be reachable from Docker; do not expose Ollama to untrusted networks. Alternatively attach a trusted local model container in a private Docker network. Restart both API and worker with `docker compose up -d --force-recreate`. Existing queued jobs with changed provider config fail closed; create new ones. Demo agents cannot run against a live provider.

The model adapter calls chat/completions once per attempt and accepts strict JSON. Some providers/models require different parameters or structured output options; test your model before relying on it. No arbitrary tools, browser, shell, GitHub writes or code execution; the separate manually approved MCP playground is described below. LLM outputs are untrusted drafts.

## Operations and boundaries
- API and worker share a local named volume; SQLite WAL, atomic leases, one active run, at most three attempts per phase. Recovery may repeat an uncertain model request; no external actions are executed. Run ledger shows reserved requests and optionally reported token counts, not billing.
- Six factory phases, versioned built-in skills, checkpoint content, manual approval with snapshot SHA-256, registry of approved text-agent candidates and agent task execution. Approved versions are immutable; revisions use the latest approved parent, run through all six phases, and require manual approval. Existing versions remain runnable. Review identity is a shared local token, not per-user audit. Model quality checks are proposals, not executed tests.
- Only localhost web port published; API is behind same-origin proxy. Do not expose publicly or put sensitive data into prompts. The PUBLIC/SYNTHETIC selector is self-declared, not automatic classification. No multiuser RBAC/TLS, encryption at rest, backup automation or retention yet.
- Keep Docker volume on local disk, not a network filesystem. Back up with stack stopped and a verified volume backup; test restore before deleting anything. Never publish local DB, .env, model credentials or actual private task content.
- Direct package versions pinned for initial build except type package ranges; lockfiles, dependency hashes, image digests, SBOM, scanner integration and upgrade policy are release work, not claimed complete.

## V0.2 lifecycle
- In Agent Registry choose **Neue Version entwickeln** to revise an approved agent. Concurrent drafts from the same parent cannot both be approved. Export approved text packages as JSON; no generated code is executed.
- Import simple text SKILL.md in Skill Library (frontmatter name and description only). Each distinct revision is immutable; choose up to five exact revisions per job. Skills are text context, not executable tools.
- Set an optional per-job call budget (1–18; defaults 18 for design, 3 for runs). The worker reserves before each live model attempt, including uncertain retries. Mock reserves zero. This is a conservative request count, not measured token usage or money.
- Agent executions accept up to ten API literal contains/not_contains checks (one in the current UI). A failed check blocks approval. Mock checks are marked mock; no semantic or real-model quality claim.
- Cancel queued, blocked or review jobs; active inference cannot be interrupted. Upgrade adds SQLite columns/tables without removing existing data; back up the stopped volume and update API and worker together.
- Text package export contains the approved design and requirement: store locally, never push private content to a public repo.

## V0.3 fleet increment
- Tailwind/Vite dashboard with overview, jobs, registry, skills, schedules, monitoring and read-only model settings. Responsive navigation.
- Schedules pin an approved agent revision and model fingerprint; create paused, then explicitly enable. Minimum interval 15 minutes, maximum 100 generated jobs per schedule, maximum 20 enabled, no backlog replay. A prior queued/running/review/blocked job suppresses the next occurrence. Pause does not interrupt already-created jobs. Provider or skill version change disables the schedule on its next due tick.
- Worker queues due jobs transactionally in SQLite. This is a relative elapsed-time interval (not calendar/time-zone recurrence). No background external actions or automatic approval.
- Token telemetry stores only valid provider-reported input/output values; unknown values remain null. Usage table includes retries and distinguishes demo. Cost scenario uses operator-entered uniform prices, not real provider bills. Per-model price history and native provider adapters remain future work.
- Additive schema changes require stopped-volume backup and coordinated API/worker upgrade. No live model or host validation claimed.
- See [UI design](docs/UI-DESIGN.md).

## V0.4 model profiles
The legacy FACTORY_PROVIDER / MODEL_NAME / MODEL_BASE_URL default remains unchanged. Add named profiles through local .env; never commit actual credentials or endpoints. Example (replace model IDs and host with your trusted deployment):

    MODEL_PROFILES_JSON='[{"id":"local","mode":"openai-compatible","model":"YOUR_INSTALLED_MODEL","base_url":"http://host.docker.internal:11434/v1"},{"id":"demo","mode":"mock"}]'
    MODEL_PROFILE_KEYS_JSON='{}'

For a trusted HTTPS OpenAI-compatible provider, add a profile with key_required:true and place the key in MODEL_PROFILE_KEYS_JSON as a mapping from profile ID to secret. The worker receives this mapping; API does not. No secrets or full URLs are returned by the models endpoint. The registry does not test endpoint reachability. Native Anthropic and other non-compatible APIs are not implemented. Profile changes require restarting both containers; queued jobs and schedules with unavailable fingerprints fail closed. No automatic fallback across providers. Existing default fingerprints are retained.
 
## V0.5 controlled tool gateway
Tools & MCP page: choose an approved agent version, grant a lifetime reservation budget (1–20), submit a public/synthetic text argument, then explicitly approve or reject the exact request. No grant by default. Revocation blocks queued calls; an already-started call cannot be recalled. Interrupted or failed calls are marked unknown and never automatically retried. The built-in text statistics tool is deterministic and offline. Audit events record state transitions, not secrets; the local database does contain input and output text. The user token is shared, so this is not per-user nonrepudiation.

Optional MCP tools are operator-allowlisted through local .env, not dynamically added by users/models. Example (placeholder endpoint and tool name):

    MCP_TOOLS_JSON='[{"id":"lookup","name":"Read-only lookup","server":"local","url":"http://host.docker.internal:8001/mcp","remote_name":"lookup","argument":"text","key_required":false,"read_only":true}]'
    MCP_TOOL_KEYS_JSON='{}'

Only trusted HTTPS endpoints or keyless host.docker.internal HTTP endpoints are allowed. For HTTPS bearer credentials use key_required:true and map the tool ID to its secret in MCP_TOOL_KEYS_JSON (worker only). Restart both containers after changes. Server must advertise the exact allowed tool with readOnlyHint:true and one supported string argument; annotations are not proof of actual safety. Test the server and use least privilege. Python MCP SDK streamable HTTP, no stdio/shell, no arbitrary URL, no server discovery via UI, no OAuth or tool chaining. Model outputs cannot invoke tools or consume results automatically. Remote text is untrusted. External MCP calls may fail or have unknown outcomes; test on your own trusted server before use. Budget counts reservations, not protocol HTTP requests. All tests are mock/builtin unless otherwise documented.

## V0.6 sequential multi-agent workflows
The Workflows workspace provides a visual ordered builder, immutable versioned templates and a run execution graph. Choose 2–6 approved agent versions, a pinned model profile and a 1–3 call budget per stage. The same provider mode is required for all stages; different explicitly selected profiles in that mode may receive data. No automatic provider fallback. Create a template, choose its exact version, supply a public/synthetic objective and explicitly start a run. At most 20 active runs; the existing single model worker executes child jobs.

Every stage is a standard agent job with a human review gate. On approval only, a transactional worker tick links the next job, carrying the original objective, step instruction and the immediate predecessor's full approved summary/content as separate untrusted context, with source job ID and review digest. Final approval completes the workflow. No automatic semantic evaluation, tools, dynamic delegation, loops, branching, parallel execution or scheduling of workflows. A rejected/failed/blocked child or missing pinned profile stops the chain. Restart does not duplicate steps. Cancel pending/review jobs and remaining stages; in-flight calls cannot be interrupted. Templates can be revised from the latest version; older versions remain runnable when their model configuration is still available. SQLite tables and job context column are additive; back up the local volume before upgrading. No private information in prompts or exported artifacts.

## V0.7 knowledge base and RAG
Private Qdrant service and named vector volume; no host port. Upload public/synthetic PDF, DOCX, TXT, Markdown, XLSX and PPTX via Knowledge Base. Source locators: PDF pages; Word paragraphs/table rows; text line ranges; Excel worksheet and cell range with cell coordinates; PowerPoint slide number and text/table/notes. No OCR, images/charts interpretation, hidden metadata completeness, macros, formula calculation or external-link retrieval. Excel uses saved cached values; formulas without a cached value are absent. Import max 4 MiB, 160 text chunks per file (split large files); bounded Office archive expansion, 200 pages/slides, 30 worksheets and 5000 rows/100 columns per sheet. Only extracted text, content hash and metadata are retained, not original file bytes. Repeated import of identical file/name/collection/embedding is idempotent; changed documents have separate IDs.

Default RAG_EMBEDDING_MODE=lexical uses deterministic hashed word counts, not semantic embeddings. To enable actual local semantic vectors set RAG_EMBEDDING_MODE=ollama and RAG_EMBEDDING_MODEL to an installed embedding model on the host's Ollama at port 11434. Restart API; reimport documents into the new index; old index remains. Do not expose Ollama publicly. Cloud-compatible embeddings available via V0.8 configuration below. Qdrant stores only vector and document ID; SQLite holds source text and ACL. There is no automatic cloud fallback. Both volumes must be backed up together when stopped. Original-file deletion, index garbage collection, retention and parser sandbox hardening are pending; failed imports may leave inaccessible orphan vectors.

Grant access per exact approved agent version/document ID, explicitly select up to ten sources, search up to five chunks, and optionally start a RAG agent job with a chosen model. This sends selected evidence and the question to the model endpoint; grants are rechecked before queuing and worker claim. Revocation cannot recall in-flight calls or remove historical snapshots. Source IDs are checked for real model responses without blockers; no semantic verification. Mock citations are synthetic. Workflow-stage RAG and scheduled RAG are not yet integrated. All documents and job snapshots must be treated as untrusted text; no model tool authority. Single-operator local application, not multiuser document security.

## V0.8 model routing, search and quality
In Modellkonfiguration assign named existing model profiles separately to Factory, Agent (including scheduler and initial workflow stage defaults), RAG response, Web Search synthesis and Evaluation. Saved defaults apply only to new requests; explicit per-job/stage/schedule selections override. Existing fingerprints remain unchanged. Missing profile fails closed. Factory still uses one model for its six phases. Configure underlying profiles and credentials locally in .env; no secret input in the UI.

Embedding mode can be lexical, ollama, or openai-compatible. For the latter set RAG_EMBEDDING_MODEL, RAG_EMBEDDING_BASE_URL (trusted HTTPS ending in /v1, or keyless host.docker.internal HTTP) and optional RAG_EMBEDDING_API_KEY. The dedicated embedding key is available to the API service, not the browser; this differs from worker-only chat credentials. Embedding mode/model/endpoint determine index identity. Reimport to change embedding configuration. Explicitly choosing a cloud embedding provider sends document text and queries to it; only public/synthetic data.

Web Search is disabled by default. SEARCH_PROVIDER=brave uses SEARCH_API_KEY; SEARCH_PROVIDER=searxng uses SEARCH_BASE_URL (trusted HTTPS or host.docker.internal HTTP; JSON format enabled); SEARCH_PROVIDER=mock is synthetic only. One explicit user query yields up to five normalized snippets/URLs, persisted locally. No page fetching, search model autonomous calls or external tool permission bypass. An approved agent can synthesize the snapshot using the separately assigned Search model (or an explicit override); real model source IDs are checked, snippets are unverified, not full-page evidence. Search calls and embedding requests are separate from model budgets and not included in token/cost monitoring. No automatic fallback. Search provider credentials are API-side only. For native model-powered web search set SEARCH_PROVIDER=openai-web, SEARCH_MODEL to a supported OpenAI Responses model and SEARCH_API_KEY. Uses fixed OpenAI endpoint, one Responses request with max_tool_calls=2, web_search only, store=false; requires actual search and URL annotations. Stored snippets in this mode are explicitly labeled model-generated cited context, not original quotes. Source links are clickable. No live credentials tested. Perplexity and other native search adapters and automatic workflow search remain future work.

Quality Center creates immutable-by-ID reusable literal test suites and optional rubrics; evaluate completed agent jobs, compare results across versions/models, and check citation ID validity on RAG/web outputs. Optional independent advisory LLM judge uses Evaluation model, one reserved attempt, no automatic retry. Mock judges return no numeric score. Real judges cannot evaluate mock or source-bearing jobs in this increment. Scores are advisory, not ground-truth, semantic RAG evaluation or enforced release gates. No automatic agent promotion, benchmark execution orchestration or true golden dataset expected-answer comparisons yet. All tests are public/synthetic fixtures.

## V0.9 engineering release gate
Engineering workspace packages existing approved agent revisions and their exact tested skill revisions. Run a standalone agent job with the desired skills, review/approve it, evaluate it with a reusable quality suite, then create a release candidate. The server requires matching agent identity, approved test job, all deterministic checks passed, matching output digest and identical skill IDs. Source-bearing jobs are excluded. Review the instruction diff and package snapshot, then separately approve or reject the release. Approval permits text export only; it does not change runtime permissions or deploy code. Mock packages must be synthetic and never establish real-model quality. Older approved revisions can be packaged for manual rollback; no runtime rollback is performed.

Download the approved JSON. Locally, in the Git checkout:

    python portable/scripts/stage-engineering-package.py release.json --check-only
    python portable/scripts/stage-engineering-package.py release.json --repo-root .

The script validates structure, snapshot digest and skill hashes, creates a new portable/engineering-assets/<release-id>/ directory, and never executes package content, calls Git or uploads files. The digest is an integrity check, not a cryptographic signature or proof of human identity. Review the files for secrets and private information before committing, especially in public repos. Open a separate branch and draft PR manually; use the generated HANDOFF.md with GitHub Copilot and repo instructions. No automatic code generation/execution, GitHub token storage, PR creation or production deployment in the app. Repository CI remains the code test sandbox; no untrusted shell execution inside the runtime.

## V1.0 RC1 selectable provider profiles
The Model Routing screen now independently selects the five chat roles, an embedding profile and a web search profile. Existing .env values remain the default profile; built-in offline profiles use lexical embeddings or disable web search. Additional locally allowlisted profiles:

    EMBEDDING_PROFILES_JSON='[{"id":"local","mode":"ollama","model":"YOUR_EMBEDDING_MODEL"},{"id":"cloud","mode":"openai-compatible","model":"YOUR_EMBEDDING_MODEL","base_url":"https://example.com/v1","key_required":true}]'
    EMBEDDING_PROFILE_KEYS_JSON='{"cloud":"REPLACE_LOCALLY"}'
    SEARCH_PROFILES_JSON='[{"id":"native","provider":"openai-web","model":"YOUR_SEARCH_MODEL","key_required":true},{"id":"local-search","provider":"searxng","base_url":"http://host.docker.internal:8081"}]'
    SEARCH_PROFILE_KEYS_JSON='{"native":"REPLACE_LOCALLY"}'

Never commit actual credentials. Endpoint and secret creation is still a local administrator operation, not a browser action. API receives search/embedding keys; chat keys remain worker-side. Save selections in the UI; no container restart for switching existing profiles. Explicit selections are pinned to metadata fingerprints and fail closed if the profile changes or disappears. Re-select explicitly after administrator changes. New searches store provider profile and fingerprint; RAG uses a single selected index for each operation. Existing document vectors remain in their original embedding collection; switch back or reimport to use another model. A compatible endpoint/model identifier is not proof of actual model identity; no automatic semantic migration or live-provider verification.

## V1.0 RC1 offline backup and restore
Back up both persistent volumes together before upgrades. Single operator only: ensure no other process writes to these volumes; stop the stack first. No automatic deletion or restart.

    cd portable
    docker compose stop web worker api qdrant
    python scripts/backup-restore.py backup backups/factory-2026.tar.gz
    python scripts/backup-restore.py verify backups/factory-2026.tar.gz
    docker compose up -d

To recover, stop the original project and restore into a NEW empty Compose project:

    docker compose stop web worker api qdrant
    python scripts/backup-restore.py restore backups/factory-2026.tar.gz --project factory-recovery
    docker compose -p factory-recovery up -d --build web worker api qdrant

The wrapper refuses running projects; restore refuses nonempty volumes and the default project. Offline helper has no network and no provider credentials. Archives include SQLite and Qdrant storage, file hashes, ownership and ordinary rwx permissions (no setuid/setgid); SQLite quick_check is run. Existing archive names are never overwritten. The archive is not encrypted or authenticated; keep backups outside public Git, protect them at rest, and back up local .env separately using secure storage. Restore requires compatible application/Qdrant versions and matching local provider configuration. Do not start the old and recovered stack on the same host port. No automatic deletion of failed partial restore volumes; inspect and remove only the explicitly created recovery project if necessary. Maximum 10 GiB of expanded file data, 100000 entries. The offline maintenance container runs as root only to preserve volume file ownership. PostgreSQL migration, remote backups, encryption and scheduled backups remain separate work.

## V1.0 RC2 local deployment and workflow research
Run from portable: python scripts/deploy.py init (new installation only), then python scripts/deploy.py check, then python scripts/deploy.py start. Use status or stop for operations. Existing .env is never overwritten; stop preserves volumes. Back up before upgrading. No live provider connection or remote deployment is performed by this assistant.

At explicit workflow start optionally select documents granted to every stage and a web query. A single RAG retrieval (up to five chunks) and a single configured search request are stored as shared evidence, reused by all stages. Source IDs remain stable. Document grants are checked before retrieval, again before run creation, before each child job and at worker claim. Mock web results cannot enter live workflows. No background research, dynamic tool execution, per-stage research or scheduled workflows yet. External provider requests are outside chat call budgets. Evidence snapshots remain in history even after grant revocation.

Separate Portable Security Audit CI checks Python dependencies (pip-audit), npm dependencies (npm audit), and high/critical container vulnerabilities (Trivy image archives). Security findings or scanner errors fail the scan job; reports are downloadable in Actions, not a proof of safety. Dependencies are resolved at scan/build time until committed lockfiles are introduced. No production credentials are used. Image tags are not yet immutable digest pins. PostgreSQL remains design-only: see docs/POSTGRESQL-MIGRATION.md and scripts/migration-assessment.py for the read-only inventory.

## V1.0 RC3 workflow scheduling and optional intermediate handoff rules
In Workflows create a recurring plan using an immutable workflow template, objective, optional shared documents and web query. The plan is disabled initially; explicitly activate it. Intervals 15–10080 minutes from activation (not calendar/cron times), 1–100 reserved start attempts, one active run per plan, no catch-up of missed intervals. The worker reserves each occurrence before any research request; an interrupted or failed preparation pauses the plan, never automatically retries. Disabling prevents a new workflow from being committed but cannot recall in-flight provider requests. Search/embedding selections are pinned at schedule creation and must still match active selections at execution; configuration changes pause the plan. All document grants are rechecked. The shared evidence and final approval behavior are unchanged. Existing schedules may resume when the worker restarts; pause them before upgrades if undesired. Research keys are now supplied to the API and worker, not browsers; chat keys still worker-only. Search/embedding requests are not included in LLM call budgets.

Intermediate stages may opt into 1–10 literal contains/not_contains rules in immutable template revisions. All rules must pass and output must have no blockers; otherwise human review remains required. Automatic handoff is labeled AUTO and recorded with the exact output digest. The final stage always requires human review. No automatic release approval, semantic truth test, tool execution, branching or delegation. Engineering release evidence must be standalone human-reviewed regression jobs, not workflow children. Literal checks can be gamed and should not be used as evidence of factual accuracy.

## RC3 cost reservation ledger
Costs & Budget configures optional daily UTC reservation limit, per-pinned chat model reservation EUR/attempt and operator-supplied input/output EUR per million tokens. Server records each non-mock chat and evaluator reservation before the outbound request in the same transaction. Unknown outcomes retain reservations; budget exhaustion or missing rates block new jobs. Unpriced prior attempts recorded that UTC day also block when the limit is enabled. Mock runs do not reserve funds. Token-based estimates use each attempt's snapshotted manual rates; estimates are missing if usage or price is unknown. Default limit disabled. Ledger begins with RC3, not prior history. No provider invoice reconciliation or guarantee that actual spend cannot exceed the reservation; operator must choose conservative amounts and use provider billing controls. Native search, embeddings, MCP and infrastructure are excluded.

## RC3 security status
The container scanner found high/critical vulnerabilities even after the Python/npm dependency audit passed. Available Debian and Alpine package updates are applied at image build time; a new image scan is required, and this does not remediate unfixed packages or the vendor Qdrant image. Keep loopback-only exposure, do not deploy production or confidential data, and do not override the security workflow to obtain a green result. See docs/SECURITY-FINDINGS.md. Image reproducibility still requires immutable base digests and dependency lockfiles.

## V1.0 RC4 static DAG and calendar scheduling
Workflow templates optionally specify zero-based depends_on indices of earlier stages; omitted/null means legacy sequential predecessor. Empty list means independent root. Every nonfinal stage must lead to the final stage; forward/cyclic, duplicate and disconnected dependencies are rejected. Up to six stages, immutable templates, per-stage model and call budget, shared research evidence. Ready nodes are atomically queued together; a join receives each direct predecessor's approved output with its job ID and digest. Single-parent handoff retains the old schema. The model worker still runs one model call at a time; no concurrent inference, conditional branches or autonomous delegation. A failed/rejected branch stops the workflow and cancels queued/review siblings. A running external call cannot be recalled. Final review remains manual.

Calendar schedules optionally specify IANA timezone, local HH:MM and weekdays (Monday=0 through Sunday=6). Interval mode still works. Default UI timezone Europe/Vienna, Monday 08:00; plan stays disabled until explicit activation. Nonexistent local times skipped; ambiguous times run only at the first occurrence. Calendar starts more than five minutes late are skipped, not replayed. Existing interval semantics unchanged. Timezone data installed in backend image. Scheduled research still uses pinned provider/model profiles and bounded attempts. No cron expressions, monthly recurrences or public holidays. PostgreSQL remains unimplemented; security audit still blocks production.

## V1.0 RC5 stage-specific research
Optional fixed RAG/web queries per immutable workflow stage override the corresponding shared source type. All retrieval happens at run start, not after predecessor output. Max six retrieval operations total; selected documents must be granted to every workflow agent (outputs can be forwarded). Shared and per-stage evidence are retained, stage-specific citations use distinct numeric IDs, no live mock mixing. Schedules pin required provider selections including stage-only queries; preparation lease 15 minutes. No autonomous or adaptive search, no stage-specific provider overrides or automatic fallback. Long manual preparation may exceed the reverse proxy timeout; inspect existing runs before retrying. Search/embedding costs remain outside chat budget.

## V1.0 RC6 bounded parallel execution
Set FACTORY_MODEL_CONCURRENCY=1 (default), 2 or 3 in local .env, restart API and worker after draining active jobs. One worker process uses a bounded thread pool. Claims and monetary reservations remain atomic SQLite transactions; one active phase per job, distinct leases. A failed branch cancels queued siblings and discards results from already-running siblings (provider calls cannot be recalled, reservations remain). External scheduler research, MCP and evaluator execute serially when model slots are empty. No worker autoscaling or distributed concurrency guarantees across differently configured workers. Existing retries and lease expiry remain bounded, provider timeout is not a guaranteed wall-clock deadline. Runtime Control shows configured slots and DB leases, not actual provider connection status. DAG previews and live execution graph are rendered in React; edit dependencies via the existing form, no drag-and-drop. No PostgreSQL migration or production clearance.

## RC7 optional PostgreSQL and bounded delegation
See docs/POSTGRESQL-MIGRATION.md for dedicated database, local credentials, optional Compose overlay and one-way offline migration. The existing SQLite backup helper is not valid for PostgreSQL. Separate PostgreSQL full API and Office RAG CI added. PostgreSQL support is experimental until verified.

For delegation, create a two-stage workflow, enable Supervisor-Delegation in the last step and select 2–3 previously approved specialist agent revisions (same mode, selected shared stage model, supervisor excluded). Supervisor chooses one numbered candidate in a structured summary. Only valid allowlisted choice triggers an automatic handoff, invalid choice stops, final result still requires human approval. All candidates must have selected document grants. No recursive delegation, new agents, arbitrary tools, permissions or extra call budgets. Mock mode picks the first candidate. The selected agent ID is visible in the run and its child job.

Qdrant updated to 1.19.2, Nginx package requires at least 1.30.7-r0, PostgreSQL image added to unmodified high/critical scan policy. Back up before Qdrant update; validate compatibility and rescan before deployment. No claim that all findings are resolved.

## RC7 container remediation and upgrade caution
New deployments use a local derived Qdrant 1.20.3 image with available Debian OS updates, retaining the upstream application and SBOM. Existing 1.18.x installations must first back up both volumes, upgrade Qdrant to the latest 1.19.x patch (1.19.2), verify retrieval and cold backup, then upgrade to 1.20.3; never skip minor versions or reuse a modified volume for rollback. See https://qdrant.tech/documentation/upgrades/. Do not start RC7 directly on a 1.18 volume. Backend moves to patched Alpine, PostgreSQL runtime starts as non-root with no unused gosu binary, and Qdrant/PostgreSQL use an internal Docker network. Frontend uses distribution nginx, nonroot, read-only root filesystem. Security Center displays historical CI evidence and supports local import of summary.json from container audit artifacts. All image changes require functional tests and fresh scans; do not assume vulnerability counts are zero.

## Test
`docker compose run --rm --no-deps api python -m unittest discover -s tests -v`
With mock stack running, export the same FACTORY_TOKEN locally and run `python scripts/smoke.py`. CI builds the images, runs unit tests and the mock API smoke test. Do not interpret that as real model evaluation.

## Engineering
See [ROADMAP](docs/ROADMAP.md), [HANDOVER](HANDOVER.md), [AGENTS](AGENTS.md). Use the root GitHub Copilot prompt /start-portable-agent-factory. Keep native Power Platform files outside this module unchanged.

## Enterprise UX / RC8 follow-up (review branch)
Die Registry zeigt offene Aufträge je Agentenversion; Agentenentwicklung ist direkt erreichbar. Die Workflow-Ansicht unterscheidet mögliche und tatsächlich gewählte Supervisor-Pfade. Ein ungültiger Token öffnet nicht das Control Center. Siehe [Enterprise Readiness](docs/ENTERPRISE-READINESS.md) für Release-Blocker. Diese Edition bleibt bis zur serverseitigen Isolationsabnahme ausdrücklich Single-Operator.
