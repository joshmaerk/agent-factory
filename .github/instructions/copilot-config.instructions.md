---
name: copilot-config
description: "Engineering-Standard f\u00fcr copilot-config"
applyTo: ".github/agents/*.agent.md,.github/instructions/*.instructions.md,.github/skills/**/SKILL.md,**/agents/**,**/skills/**/SKILL.md"
---
# copilot-config

GitHub Copilot Custom Agents und Copilot Studio Runtime strikt trennen. YAML-Frontmatter: Name, Beschreibung, target und kleinste Toolliste; kein Modell erzwingen ohne Tenant-Kompatibilität. Skills mit Name/Description. Keine Local-Harness-Handoffs oder Prompt-Dateien als Copilot-Harness-Automation voraussetzen. Toolgrenzen live prüfen; Security in Plattform erzwingen.
