# Fleet Control – nächster Ausbau (Design, nicht provisioniert)
GitHub bleibt Source of Truth für Inhalte und Releases. Dataverse für operativen Status, Agent 365 für verfügbare technische Inventar-/Governance-Funktionen; keine automatische Synchronisierung behaupten.

## Tabellenentwurf
| Tabelle | Schlüssel | Felder |
|---|---|---|
| FactoryRequest | request_id | owner, purpose, data_class, priority, status, created_at |
| AgentRegistry | agent_id + environment | native_id, version, owner, risk, release_commit, status |
| SkillRegistry | skill_id + version | repo_path, owner, status, dependencies |
| EvaluationRun | run_id | agent_id, version, commit, test_count, passed, critical_failed, evidence_ref |
| ReleaseApproval | approval_id | agent_id, commit, reviewer, decision, time, evidence_ref |
| AgentTask | task_id | agent_id, request_id, status, attempt, correlation_id, created_at, finished_at |
| AgentUsage | usage_id | agent_id, date, runs, credits, cost_if_known, accepted_outputs |

## Status
REQUESTED -> DESIGNING -> DRAFT -> IN_REVIEW -> DEV_TESTED -> APPROVED -> DEPLOYED. BLOCKED/REJECTED possible. Only authorized human sets APPROVED; workflow validates exact commit and actual evaluation evidence. New commits invalidate approval. Disable agent on incident; log and investigate. Do not store raw prompt/PII in registry.

## Implementation order
1. Dataverse tables + least privilege roles (maker/reviewer/operator/read-only); unique keys and audit.
2. Power Apps work queue + review screen; Power Automate status transitions, approvals, retries and correlation IDs. Do not allow arbitrary agent-directed writes; validate server-side.
3. Register native agent IDs and reconcile with Agent 365 inventory if APIs/permissions permit.
4. Fabric/Power BI read-only report: accepted outputs, critical failures, cost per accepted task, cycle time, realized net time saved; separate model metrics from business outcomes. No fake baseline.
5. Optional Connected Agents / Foundry for independent evaluation only after isolation and runtime testing.

V0.1 creates no Dataverse tables, flows, dashboards or Agent 365 resources. No runtime job queue or autonomous fleet exists yet.
