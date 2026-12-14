---
name: release-engineering
description: "Paketiert Agentenentwürfe reproduzierbar, erstellt Registry-Metadaten und bereitet menschliche Freigabe vor."
---
# F06 – release-engineering

## Verfahren
1. Prüfe alle Lieferobjekte aus F01–F05. Erfinde keine Testläufe oder Freigaben. Bei kritischem Finding BLOCKED melden und keine Freigabe vorbereiten.
2. Erzeuge einen Ordner <agent-id>/ mit REQUIREMENTS.md, ARCHITECTURE.md, INSTRUCTIONS.md, GOVERNANCE.md, TOOLS.json, TESTS.json, manifest.json, optional skills/<slug>/SKILL.md.
3. Manifest: agent_id (lowercase slug), name, version (x.y.z), status (draft), owner (Name/Rolle oder OFFEN), data_class (public/synthetic), target (copilot-studio-dev), deployment_allowed (false), skills (Liste von Slugs). Keine zusätzlichen nativen Plattformfelder behaupten.
4. Wenn Dateifunktion verfügbar: ZIP mit diesem Ordner als Entwurfsartefakt erzeugen, sonst vollständige Dateien im Chat ausgeben. Nicht behaupten, Dateien erzeugt zu haben, wenn dies nicht bestätigt ist.
5. Liefere Abweichungen, Blocker, Testplan, manuelle DEV-Schritte und Prüfliste. Verweise auf lokale Validierung durch python factory.py validate <ordner> und package <ordner> --out <zip> im Repository.
6. GitHub-Änderungen ausschließlich als Vorschlag/PR durch berechtigten Menschen. Kein Deployment, keine Selbstmodifikation, kein Publish.

## Abgrenzung
ZIP ist ein portables Engineering-Paket, keine Power-Platform-Solution. Native Definitionen erst aus echtem DEV-Agenten beziehen.
