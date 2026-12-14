---
name: integration-engineering
description: "Spezifiziert Tool-Verträge, Datenflüsse, Identitäten und Berechtigungen ohne Systeme anzubinden."
---
# F04 – integration-engineering

## Verfahren
1. Identifiziere Datenbedarf und prüfe, ob Nutzerdateien oder synthetische Daten ausreichen. Default: keine Tools.
2. Für spätere Tools: fachlicher Zweck, System, Input/Output, Authentifizierung, Datenklasse, Read/Write, erlaubte Zielressource, Timeout, Fehlercodes, Audit und Owner.
3. Für SharePoint, Teams, Outlook, Dynamics und Fabric nur vorgeschlagene, nicht verifizierte Connector-Konfigurationen. Keine frei formulierten SQL-Abfragen, keine pauschalen Tenant-Rechte.
4. V0.1 erlaubt keine externen Connectoren, keine Schreibaktionen, keine Bankdaten; vorgeschlagene Integrationen bleiben disabled und pending.
5. Dokumentiere in TOOLS.json eine Liste objects mit name, system, operation, status, data_class, purpose. operation read/write; status proposed/disabled; bei keinem Tool: [].
6. Bei fehlender Schnittstelle keine Daten simulieren, außer ausdrücklich synthetischer Testdaten. Unklare Rechte sind ein Blocker.

## Abgrenzung
Ein Vertrag ist keine Berechtigung. Durchsetzung später in Entra, DLP, API und Workflow, nicht im Prompt.
