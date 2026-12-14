---
name: dataverse
description: "Engineering-Standard f\u00fcr dataverse"
applyTo: "**/scripts/provision_dataverse.py,**/config/dataverse-schema.json,AgentFactory/src/**"
---
# dataverse

Environment-first; bestätigte DEV-URL, lokal bestätigter Publisher/Prefix (Beispiele: example_publisher/afdemo), Solution AgentFactory. Keine fremden Komponenten, keine Default Solution, keine Löschungen. Prüfe Kollisionen und Ownership, Lookup-Targets, aktive Alternate Keys, ETags, Cascade und Exportmitgliedschaft. Read-before-retry; SDK/CLI-Version lokal verifizieren. Keine Auth-/Rollenänderung ohne separate Freigabe.
