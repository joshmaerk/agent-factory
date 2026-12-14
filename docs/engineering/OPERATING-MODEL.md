# Engineering Operating Model

## Routing und Definition of Done
Engineering Lead erstellt Arbeitspakete. Solution Architect bewertet Änderungen an Datenmodell, Schnittstellen und Laufzeit; Dataverse, Copilot, Automation, Power Apps oder DevOps Engineer implementiert. QA Engineer erstellt unabhängige Tests. Code Reviewer und Security Reviewer prüfen einen unveränderten Diff. Findings werden vom Implementierer behoben, Prüfer prüfen erneut. Documentation Maintainer aktualisiert README und Changelog. Release Manager fasst Evidenz zusammen. Menschlicher Owner entscheidet. Kein Agent genehmigt eigenen Code; KI-Review ist kein Ersatz für menschliche Freigabe.

Übergabeformat (Text, kein proprietärer Workflow): Auftrag/ID, Scope und Nicht-Ziele, betroffene Dateien, relevante ADRs, Akzeptanzkriterien, Tests mit Befehl/Exitcode, Findings (ID/Severity/Datei:Zeile/Beleg/Fix), offene Fragen, nächste Rolle. Referenziere Commit oder Diff. Bei Änderungen nach Review erneut prüfen.

## Wiederkehrende Aufgaben
| Auslöser | Ausführung | Owner |
|---|---|---|
| Jeder PR | Offline-Checks, Unit-Tests, Struktur, einfache Secret-Heuristik | GitHub Actions |
| Jeder relevante PR | README, Changelog, ADR und Contract-Review | Documentation Maintainer |
| Jeder PR | Code Review und Security Review | Code Reviewer / Security Reviewer |
| Montag 06:17 UTC | Offline-Wartungscheck, Test-Suites, Dateistruktur und einfache Secret-Heuristik | GitHub Actions |
| Wöchentlich nach Job Summary | AI-Review der Doku, Abhängigkeiten, Security, technische Schulden | Weekly Maintenance Skill (manuell auslösen) |
| Wöchentlich (optional, nach Freigabe) | Dependabot-Update-PRs / lizenzierte Scanner | DevOps / Security |
| Vor Release | Solution Checker, native Export-/Importprüfung im bestätigten DEV/Test, Regression, Recovery | QA / Release Manager |

Die geplante GitHub Action läuft erst nach Commit auf dem Default Branch und Freigabe der Actions/Runner. Sie startet keine KI-Agenten. Copilot-Custom-Agents werden in VS Code gewählt; wiederkehrende KI-Aufträge können erst nach Prüfung der Enterprise-Funktionen und separater Einrichtung automatisiert werden. Keine auto-PRs, keine auto-Merges und keine auto-Deploys in diesem Paket.

## Quality Gates
- G0 Scope: DEV-URL, Publisher, Solution, Plan bestätigt vor Mutation.
- G1 Design: ADR/Contract, Datenklasse, Threat Model, Testplan.
- G2 Build: Offline-Tests, strukturelle Prüfungen, Code-Review; keine unbekannten Risiken als bestanden deklarieren.
- G3 Security: unabhängige Prüfung, HIGH/CRITICAL offen = NO-GO; kein Secret, keine unautorisierte Berechtigung. CodeQL/Secret Scanning/Dependency Review nur nach Aktivierung als Evidenz.
- G4 Platform: native Exportmitgliedschaft, Solution Checker (kritische/hohe Findings blockieren), aktive Keys, echte Runtime-/Concurrency-/Retry-Tests, DLP/Rollen und Telemetrie. NOT TESTED blockiert Release, nicht lokale Entwicklungs-PRs.
- G5 Release: Version/Commit/Digest, Recovery-Plan, Dokumentation, menschliche Freigabe. Managed Build-Artefakt nur für freigegebene Zielumgebungen. PROD ist nicht im aktuellen Scope.

## Tooling und Durchsetzung
Custom Agents mit `target: github-copilot` verwenden dokumentierte Tool-Aliase. Auswahl der Rolle im Copilot-Harness; keine Local-Harness-Handoffs. Toollisten/auto-invocation sind je Client/Version zu testen, nicht als Security-Perimeter behandeln. Reviewer ohne edit/execute; Docs/Architect/Release ohne execute. Implementierer mit execute benötigen OS-/Tenant-/GitHub-Genehmigungen. Kein MCP-Wildcard. Standardmodell erben (keine Annahmen zum Enterprise-Modellzugang). File-Scopes werden vom Harness geladen; falls nicht, explizit anhängen. Kein automatischer Tool- oder Modellwechsel.

## Technische Standards
DEV unmanaged; TEST/PROD managed aus CI nach Freigabe. Solution-Komponenten environment-first, native Export in Staging, Diff-Review. Connection References und Environment Variables für portable Konfiguration; Geheimnisse nicht in Git. Branch protection/rulesets: PR, mindestens ein unabhängiger menschlicher Approver (bei Security/Release nach Unternehmensregel), required status check `offline-validation`, stale approvals dismiss, force-push/delete blockieren; keine Admin-Bypasses ohne Governance. CODEOWNERS erst mit echten autorisierten Teams aktivieren. DLP und Zugriffsrollen im Tenant technisch durchsetzen. GitHub-hosted bzw. isolierte, genehmigte Runner ohne Dataverse-Credentials für PR-Tests. Abhängigkeiten und Actions auf verifizierte Versionen/SHAs oder zugelassenes Lockfile pinnen.
