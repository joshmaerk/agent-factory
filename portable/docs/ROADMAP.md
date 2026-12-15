# Development roadmap — portable Agent Factory

## P0 / 0.1: Foundation (initial implementation)
Docker Compose (web/API/worker), SQLite local durable queue, six bounded engineering phases, approval and registry, mock adapter, OpenAI-compatible adapter, React control center, unit/smoke tests. Acceptance: clean compose build; mock pipeline survives restart; unapproved candidate cannot run; invalid token/lease/digest rejected; no public bind. Actual CI and model tests required before release.

## P1 / 0.2: Provider and agent engineering
Provider/model registry with local-only egress controls, strict output schemas and evaluation golden cases; versioned SKILL.md import/export, agent revision history, candidate package export (text, schema, tests), explicit reviewer evidence, cost/token telemetry with budgets, cancel/retry and pagination. Evaluate Ollama on actual host and chosen cloud endpoint. Add deterministic tests for provider errors, timeout, malformed output, injection and resume. Acceptance: observed evaluation cases and usage, no hidden tool calls or self-approval.

### V0.2 increment implemented in source
Agent lineage, bounded SKILL.md text import, pinned revisions, literal tests, call reservations, local package export, cancellation and additive schema migration. Remaining P1: provider registry, full SKILL.md format and export, token/cost telemetry, semantic evaluations, pagination and real model verification. CI and independent review remain release gates.

## P2 / 0.3: Production-grade fleet
PostgreSQL + migrations, durable queue and horizontal workers, idempotency keys, dead-letter and schedules, backup/restore drills, retention, per-user identity and RBAC, TLS reverse proxy, secrets store, metrics/tracing. Tool gateway with typed contracts, independent approval and budgets before enabling read-only MCP. No shell, browser or write tools by default. Acceptance: concurrent claims, restore, permissions, audit and security tests.

### V0.3 increment implemented in source
Tailwind dashboard, persistent bounded interval scheduler, aggregate fleet metrics and reported token counts. Remaining P1/P2: provider registry, real-model evaluation, per-model prices and hard monetary budgets, PostgreSQL, multiuser identity, backups, calendar schedules, secure MCP and parallel worker orchestration.

## P3 / 0.4: Engineering factory and fleet integrations
GitHub PR generation only with explicit scoped permissions and human review; agent/skill package build, isolated test sandbox, evaluation gates, rollback and controlled releases. Optional external integrations after risk review. Add docs/security/dependency maintenance agents and scheduled deterministic checks. Acceptance: reproducible build with lockfiles/image digests, SBOM/scanning, CI and release evidence, integration sandbox; no automatic production deploy.

## Decision record
Start with local SQLite to minimize operations, not for distributed scaling. Worker separates inference from API. Model settings are operator-controlled; no per-task URL, network tools or code execution. Human approval registers an immutable text candidate, not an installed autonomous program. Use a separate directory and branch to preserve the existing edition. All public repository content must remain generic. No Dataverse dependencies.

### Model registry increment
Operator-defined profiles and per-job/schedule fingerprint routing implemented; native provider adapters, live provider evaluation, secret manager, per-model prices and hard monetary budgets remain open.

### V0.5 controlled tool gateway
Operator allowlist and manual playground, grants, bounded reservations, explicit per-call approval, audit and fail-closed worker. Next: validate real MCP interoperability with controlled test server, richer typed schemas, read-only result handoff and bounded multi-agent workflows. No model-driven tool access before security gates.

### V0.6 sequential workflow increment
Versioned linear templates, human-gated structured handoff, durable orchestration and execution graph. Next: secure knowledge retrieval, workflow scheduling, branching/parallel DAGs and bounded autonomous delegation after separate safety/quality gates.

### V0.7 knowledge increment
Six text-extraction formats, private Qdrant, lexical or optional local Ollama vectors, per-agent/document permissions, explicit search and RAG jobs with source snapshots. Remaining: real embedding evaluation, larger-file indexing jobs, parser isolation, OCR/chart extraction, source deletion/reindex, workflow/scheduler retrieval, independent grounding evaluations and backup/restore.

### V0.8 increment
Role-specific chat model routing, configurable embedding and web search backends, manual web research, reusable quality suites, comparative results and advisory judge. Native OpenAI web search with selectable SEARCH_MODEL added. Remaining: other native search-model APIs, query rewrite/rerank, per-factory-phase routing, semantic RAG evaluation, golden task execution, mandatory release gates, global cost accounting and real provider validation.

### V0.9 increment
Evidence-bound release gate for agent/skill packages, exact regression evidence, immutable review snapshot, local staging and GitHub Copilot handoff. Remaining: scoped GitHub App draft-PR integration, isolated executable-code sandbox, automated benchmarks, signed releases, runtime promotion/rollback, production hardening and real model validation.

### V1.0 RC1 operations increment
UI selection of allowlisted search/embedding profiles, offline dual-volume backup/restore and integrity checks. Remaining: PostgreSQL migration, encrypted/remote backups, dependency and image security scanning, lockfiles, real provider and host validation, workflow-integrated research/RAG, multiuser identity and deployment review.

### RC2
Shared research on workflow start, local deployment helper, separate dependency and image audit, SQLite migration inventory. Remaining: PostgreSQL runtime/cutover, lockfiles, digest pinning, independent security review, workflow schedules and real provider/host validation.

### RC3
Recurring interval workflows with optional shared research and explicit deterministic intermediate gates. Remaining: calendar schedules, monetary budgets, PostgreSQL runtime, per-stage research, parallel DAGs, independent security review and container remediation.

RC3 adds optional conservative daily EUR reservations for chat/evaluator requests and manual per-model cost rates. Provider invoices, search/embedding budgets, and actual-spend caps remain open.

RC4: static DAG, shared-source fan-out/join and IANA weekday schedules. Remaining true parallel inference, per-stage research, conditional routing, PostgreSQL and container remediation.

RC5: stage-specific fixed research at workflow start; RC6: bounded concurrent model execution and graphical DAG/runtime views. Remaining adaptive per-stage research, conditional routing, drag/drop, supervisor, PostgreSQL, container remediation, real-provider concurrency and host validation.

### Enterprise release gate
Siehe [Enterprise Readiness](ENTERPRISE-READINESS.md). Multiuser identity, RBAC, per-workspace isolation across all stores and execution paths, authenticated audit and negative security tests are mandatory before shared use. UX work does not remove that gate.
