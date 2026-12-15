# Enterprise Readiness — RC8 review (2026-12-15)
Baseline d56e75d43530e15cea556834d721931c16188fcb. Functional CI 49470119287: compose and PostgreSQL jobs successful, including browser and cold restore. These are mock tests, not enterprise authorization evidence.

## Verified static findings
- All 17 main tabs are declared. Existing browser smoke did not explicitly visit Skills or create a factory candidate through the UI; most other mutations are seeded by API, not clicked. No complete browser action inventory or accessibility audit.
- Agent creation previously hidden under generic jobs; global nav tall on smaller desktops; login accepted arbitrary token locally before server response.
- Existing DAG visualizes dependencies and live states, but not alternative delegated specialists. Supervisor is limited to 2 stages, 1 allowed specialist, no recursion. Model routing selects locally allowlisted profiles; creating/testing provider endpoints is not yet a browser operation.
- One shared bearer token, shared SQL store, global model routing/costs, shared vector/Blob/Table architecture. No authenticated user identity or group/tenant membership. Per-agent document grants are not user or tenant isolation.

## Release gates (fail closed)
1. **Identity/control plane (P0)**: OIDC authorization-code + PKCE, verified issuer/audience/expiry, individual sessions, group mapping by immutable identity, revocation; no legacy-token bypass in enterprise mode. Admin/Builder/Operator/Reviewer/Viewer roles, explicit permissions, default deny; separate reviewer from author where policy requires. Workspace selector must only list authorized workspaces.
2. **Data-plane isolation (P0)**: initial recommended design: one isolated API/worker/database/vector namespace/credential scope per workspace behind a trusted identity-aware gateway. No client-supplied workspace ID alone as authorization. Separate DB credentials and vector collections or dedicated index; Azure Blob containers and Table access boundaries; no shared backups, cache keys, model secrets, schedules, jobs or artifacts. Alternative shared PostgreSQL RLS requires non-owner runtime role, forced policies, composite foreign keys, transaction-bound verified scope, worker propagation, and independent isolation review. Legacy data migrates into explicitly assigned workspace only. Local single-operator mode remains separate.
3. **Runtime/audit (P0)**: bind tenant/workspace/user/service principal at every API, job, lease, scheduler, webhook, RAG, MCP, evaluation and export; prohibit cross-workspace references and privilege escalation; authenticated audit events with actor, scope, decision, resource, trace ID; deny if membership revoked; per-workspace quotas/costs and retention. Never log tokens or prompts by default.
4. **Enterprise UX (P1)**: user/group/workspace admin, scoped registry and runs, group-aware roles, provider setup with server-held credentials, health probe with egress allowlist/SSRF defense, optional advanced settings, templates and accessible interactive flow graph. No UI-only security.
5. **Verification (P0)**: two tenants, two workspaces per tenant, users with different roles and group memberships, revocation, expired tokens; negative test every list/get/write/export/review/run/cancel endpoint and worker/scheduler/RAG/MCP paths using guessed IDs and tampered scope. Verify isolation of storage, vector search, backups, audit and quotas; migration/recovery; independent review and staging. No public deployment until these pass.

## Acceptance matrix
- UI navigation: all 17 desktop and mobile routes; accessible names; no overflow; valid/invalid login; empty/loading/error states.
- Agent lifecycle: create from registry, progress, review/reject, approve, run, cancel, version, skill import/export, validate and persist after reload.
- Configuration: role models, embedding, search, budgets, scheduling, tools, grants; actual provider setup and health checks still missing; preserve job snapshots.
- Flows: create/version static DAG, parallel branch/join, bounded delegation selected vs not selected, final review, stop/cancel/error; evidence and actor link; no claim that unselected agents executed.
- Security: full role/tenant negative tests are absent at baseline; NO-GO for multiuser use.
- CI extensions in this branch are proposed tests until an actual run completes.

## Work allocation
Frontend Engineer: task-led navigation, forms and graph; QA Engineer: browser interaction and regression matrix; Backend Engineer: scope and authorization design; Platform Engineer: isolated deployment and credentials; Security Reviewer: independent threat model, authorization and cross-workspace tests; Engineering Lead: release evidence and gate. These are work packages, not evidence that separate AI agents executed.

## Review remediation candidate
Integrated baseline fixes for unresolved Key Vault tokens and native local SearXNG validation. Added a portable composite activity index (additive SQLite/PostgreSQL schema), full-history/migration/query-plan tests and API smoke on both engines. Mobile browser gate now waits for populated DAG and selected supervisor graph before asserting width. This is a candidate, not passed CI or independent re-review evidence; issues #3–#6 remain open.
