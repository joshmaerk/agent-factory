# Handover — Portable Agent Factory

Role: Engineering Lead (portable). Read AGENTS.md, README.md, docs/ROADMAP.md, backend/app and frontend/src. Confirm target Docker host, CPU/RAM, Docker version and model availability before changing the host. No private credentials in chat or Git. Work on this module, not the native AgentFactory solution.

1. Inspect Git state, Docker/Compose and Python/Node versions. Run the existing tests and smoke on an isolated local volume. Report actual results and failures.
2. Validate real model compatibility, timeouts, JSON failures and privacy. No cloud requests without user-selected provider. Add tests before enabling more capabilities.
3. Build P1 from roadmap, prioritize agent/skill revision and evaluations, then metrics/cost. Keep local-only defaults and a bounded runtime.
4. Use portable Backend Engineer, Frontend Engineer and Platform Engineer profiles. Existing Security Reviewer, QA Engineer, Code Reviewer, Documentation Maintainer and Dependency Auditor may review; use their generic safety guidance, not Dataverse assumptions. If automatic delegation unavailable, hand off manually.
5. Every PR: review tests, security findings, README/CHANGELOG and ADR impact. Keep a persistent backlog and report untested items. No auto-merge or live deployment.

Acceptance: six-phase design with durable checkpoints; manual release; approved text agent runs; unauthorized and stale actions fail; reproducible stack build and mock smoke; model validation separate. Public data only, no org-specific configurations.
