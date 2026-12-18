# Changelog

## 1.0.0-rc.8 — multi-platform deployment
- Review fixes: reject unresolved Key Vault authentication references; align native SearXNG validation; index full-history activity; assert populated mobile DAG/delegation views.
- Native Windows/macOS start scripts, shared process supervisor, SQL vector backend, same-origin React static hosting.
- Azure code-only package, App Service/Storage Bicep and Blob/Table document archive using managed identity. Existing Docker and PostgreSQL overlay retained.

## 1.0.0-rc.7 — bounded delegation, experimental PostgreSQL, security remediation
- Optional PostgreSQL runtime and transactional offline migration; separate full integration CI.
- Supervisor selects one approved specialist from a fixed allowlist, actual chosen revision recorded; final manual review.
- Qdrant and nginx upgrades, additional PostgreSQL image scan. Production security remains gated.

## 1.0.0-rc.6 — bounded parallel model execution
- Opt-in 1–3 model slots, atomic claims and cost reservations, discard stopped workflow results, live runtime dashboard and SVG DAG preview.

## 1.0.0-rc.5 — stage research
- Fixed per-stage RAG and web queries, distinct citations, bounded start preparation, schedule provider pinning and React controls.

## 1.0.0-rc.4 — DAG and calendar
- Explicit static workflow dependencies, atomic ready-node scheduling, multi-parent approved evidence, fail-closed sibling cancellation.
- Local weekly calendar rules with timezone/DST policy, UI and regression tests; legacy interval and sequential behavior preserved.

## 1.0.0-rc.3 — recurring workflows
- Disabled-by-default interval plans, pinned provider selections, reserved research attempts, overlap prevention and no retry after interrupted preparation.
- Optional intermediate literal handoff checks, final human approval, schedule UI and regression tests.

## 1.0.0-rc.2 — workflow research and operations
- Shared permissioned RAG and web research snapshot at explicit workflow start, stable evidence across stages.
- Local deployment helper, separate dependency/container audit CI and read-only SQLite migration inventory. PostgreSQL runtime not implemented.

## 1.0.0-rc.1 — operator provider selection
- Select independent embedding and search profiles in the UI from locally allowlisted configurations.
- Persistent fingerprint-bound selection, search provenance and offline profiles; no secrets or arbitrary endpoints in browser.
- Offline SQLite/Qdrant backup and restore into empty recovery volumes; manifest checksums and restore smoke.

## 0.9.0 — evidence-bound engineering releases
- Exact agent and skill revision evidence, human-approved regression job, deterministic quality gate, immutable release snapshot and separate human release approval.
- Instruction diff, Engineering workspace, JSON export and local hash-checked staging for GitHub Copilot handoff. No automatic commits or executable package content.

## 0.8.0 — model routing and quality center
- Persisted role defaults for factory, agent, RAG, search synthesis and evaluator; explicit override and model fingerprint binding.
- Configurable compatible embedding API, Brave/SearXNG and native OpenAI web search, source snapshots and manual synthesis.
- Reusable literal quality suites, result scorecards, citation checks and optional one-shot advisory LLM judge.

## 0.7.0 — Knowledge Base and RAG
- Qdrant container, collection/document registry, six document formats including XLSX and PPTX with source locators.
- Local lexical vectors by default, optional Ollama embeddings, document grants and explicit per-job retrieval snapshots.
- Tailwind Knowledge Base, source preview and source-aware agent jobs; parser, ACL and integration tests.

## 0.6.0 — sequential workflow orchestration
- Ordered workflow builder, versioned templates, exact agent/model selection and bounded per-stage budgets.
- Transactional child-job linking, verified approved-result handoff, restart-safe progression and manual review at every stage.
- Execution graph, status monitoring, cancellation and API/browser tests. No autonomous delegation or parallel execution yet.

## 0.5.0 — controlled tool gateway
- Operator allowlisted MCP tools and built-in text statistics, immutable per-call approval, version-specific grants and reservation budgets.
- Persistent tool call queue, audit log and uncertain-outcome handling; no automatic replay or LLM tool execution.
- Tailwind Tools & MCP page and API/browser tests.

## 0.4.0 — model registry increment
- Named mock/OpenAI-compatible profiles selected per job and schedule.
- Immutable fingerprint routing, worker-only additional credentials, read-only model metadata and profile-aware monitoring.
- Additive migration and compatibility with legacy default profile.

## 0.3.0 — fleet control increment
- Tailwind CSS control center with responsive sidebar, overview, schedule management and usage monitoring.
- Persistent paused-by-default bounded interval schedules; transactionally queued runs and duplicate suppression.
- Provider-reported token usage and illustrative cost scenario. No automatic external actions or model registry yet.

## 0.2.0 — lifecycle increment
- Immutable agent lineage and revision approval; additive database migration.
- Versioned text skill imports and per-job skill revision pinning.
- Literal evaluation criteria, approval blocking on failures, conservative call budgets and cancellation.
- Local JSON package export and corresponding React controls.
- Real model evaluation, token/cost telemetry, provider registry and full skill format remain pending.

## 0.1.0 — initial development baseline
- Separate portable Python/React stack, SQLite state machine and background worker.
- Mock and OpenAI-compatible text adapters; six factory skills and human-approved text agent registry.
- Localhost-only Docker deployment, token authentication, test suite and smoke test.
- Roadmap for provider evaluations, registry versions, secure tool gateway, multiuser control and hardened release engineering.
- No claim of production readiness or real model verification.

## RC8 Enterprise UX follow-up (pending CI)
- Authentifizierungsfehler vor Öffnen der App, direkter Einstieg in die Agentenanlage, Prozesshilfe und klarere Eingabefelder.
- Serverseitige Auftragsstatus je Agentenversion und begrenzte Supervisor-Aufrufpfade im Frontend.
- Erweiterter Browser-Smoke und Store-Regression; keine neue Enterprise-Freigabe.
