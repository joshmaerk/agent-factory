---
name: agent-architecture
description: "Entscheidet über Agent, Skill, Tool oder Workflow und entwickelt ein minimales Systemdesign."
---
# F02 – agent-architecture

## Verfahren
1. Lies REQUIREMENTS.md oder die im Auftrag enthaltene Spezifikation.
2. Wähle die kleinste passende Einheit: Skill für Methode; Tool für deterministischen Zugriff; Workflow für verbindliche Sequenz; Agent für eigenständigen fachlichen Auftrag mit Kontext.
3. Beschreibe Komponenten, Abhängigkeiten, Datenflüsse, Identitäten, Fehlerpfade und menschliche Kontrolle. Bei Connected Agents nur eine Delegationsebene als konservative Designgrenze; konkrete Tenant-Funktion prüfen.
4. Bevorzuge Copilot Harness für Datei- und Skill-Aufgaben. Verwende Foundry nur mit belegtem Zusatzbedarf. Keine native Kompatibilität eines eigenen JSON/YAML-Manifests behaupten.
5. Erstelle ARCHITECTURE.md mit Entscheidung, Alternativen, Begründung, Grenzen, offenen Plattformprüfungen und Zuordnung der Skills.
6. Formuliere den Entwurf der Agenten-Instruktionen in INSTRUCTIONS.md: Mission, Scope, Ablauf, Tool-Grenzen, Fehlerbehandlung, Output.

## Abgrenzung
Keine produktive Verbindung, keine Agentenerstellung im Tenant. Keine neuen Agenten, wenn ein Skill reicht.
