# Übergabe V0.3 – GitHub Copilot Engineering Fleet

**Auftrag für den VS-Code-Agenten:** Lies zuerst AGENTS.md, docs/engineering/ACTIVATION.md, docs/engineering/OPERATING-MODEL.md, danach AgentFactory-V02-Handoff/HANDOVER.md. V0.2 bleibt unverändert; die V0.3 ergänzt die Engineering-Fleet im Root. Native Solution-Parameter: AgentFactory; Publisher und Prefix lokal bestätigen (Platzhalter example_publisher, afdemo), bestätigtes DEV. Kein PROD.

## Reihenfolge
1. Root-Integration per Diff, vorhandene Dateien erhalten. Prüfe Custom Agents, Instructions, Skills und tatsächliche Tools im Copilot-Harness. Prüfe Git-Status, lokale Toolchain und alle Offline-Tests.
2. Engineering Lead erstellt Plan und offene Entscheidungen. Solution Architect prüft ADR. Read-only Discovery durch Dataverse Engineer (pac auth list, pac org who, pac solution list); bestätige Ziel und Publisher mit Benutzer. Kein Cloud-Write vor expliziter Freigabe.
3. Implementiere P0/P1 aus V0.2-Handover. Native Metadaten über unterstützte APIs/Designer, exportieren und Diff-Review. Trenne tatsächliche Live-Evidenz und Offline-Tests. Kein erfundenes SDK-/Flow-/Solution-Format.
4. QA, Code Reviewer, Security Reviewer prüfen unabhängig. Dokumentation und Dependency Audit ergänzen. HIGH/CRITICAL oder fehlende Release-Evidenz = NO-GO. Release Manager bereitet menschliche Freigabe vor.
5. DevOps prüft Actions-Runner, SHA-/Lockfile-Policy und Enterprise-Lizenzen. Root-Workflow erst nach kontrollierter Integration/Commit aktiv; echte Teamhandles für CODEOWNERS und Rulesets konfigurieren. Optional Dependabot und Scanner nach Freigabe. Keine auto-Deploys, keine Secrets, keine autonomen KI-Schedules.

## Abnahme dieser Erweiterung
- 13 Profile im Agent-Dropdown sichtbar; Reviewer ohne edit/execute in tatsächlicher Tool-Konfiguration; Model geerbt. 14 scoped Instruction-Dateien erkannt, 7 Skills sichtbar. Bei Harness-Abweichung anpassen, dokumentieren, keine Schutzbehauptung.
- Offline-Checks und beide Baseline-Test-Suites bestanden; GitHub-Workflow nach Aktivierung tatsächlich ausgeführt und Job Summary geprüft. Kein Live-Dataverse-Zugriff durch CI.
- Bestehendes lokales Solution-Projekt unverändert, V0.2-Baseline vollständig; keine Live-Provisionierung durch dieses Paket.

## Übergabe-Prompt
Agiere als Engineering Lead für Agent Factory. Lies die oben genannten Dateien, prüfe die Root-Integration sowie die lokale Toolchain. Erstelle einen priorisierten Plan und leite die Aufgaben manuell an die spezialisierten Custom Agents weiter. Beginne read-only. Nutze die vorhandene V0.2 und das lokale Solution-Projekt; ändere nichts in Dataverse, bevor die exakte DEV-URL, Solution, Publisher und Plan freigegeben sind. Verwende reale Tests, unabhängige Reviews, Dokumentation und Security-Gates. Stoppe bei unbekannter Runtime-/API-Funktion. Berichte den tatsächlichen Stand und offene Punkte.
