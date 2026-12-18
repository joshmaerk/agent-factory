# Agent Factory – Engineering Workspace V0.3

GitHub Copilot Engineering Fleet für die Entwicklung der eigenständigen Power Platform Solution `AgentFactory` im bestätigten DEV. Öffentliche, tenant-neutrale Vorlage: Publisher `example_publisher`, Prefix `afdemo` und nicht gesetzter Option Value Prefix sind Platzhalter. Vor Live-Zugriff lokal bestätigen und konfigurieren; keine organisationsspezifischen Werte, Daten oder Credentials in öffentliche Commits aufnehmen. V0.3 ist eine Erweiterung der V0.2-Engineering-Baseline, keine fertig deployte Solution. 12 Runtime-Calls unbestätigt, 8 geplant; siehe V0.2-Policy.

## Start
- [Übergabe V0.3](HANDOVER-V03.md)
- [Aktivierung](docs/engineering/ACTIVATION.md)
- [Operating Model](docs/engineering/OPERATING-MODEL.md)
- [V0.2-Handoff](AgentFactory-V02-Handoff/HANDOVER.md)
- [Quellen](docs/engineering/SOURCES.md)
- [Teststand](docs/engineering/TEST-RESULTS.md)

Root `.github/agents/`: 13 Custom Agents, `.github/instructions/`: 14 scoped Standards, `.github/skills/`: 7 wiederkehrende Arbeitsabläufe. Wähle im Copilot-Harness Engineering Lead. Native `AgentFactory/` bleibt bei dir lokal erhalten und ist nicht im ZIP.

## Offline-Tests (vom Workspace-Root, Python 3.12 empfohlen)
```text
python engineering/check_repo.py
python -m unittest discover -s engineering/tests -v
```
V0.2 und V0.1 separat aus ihren jeweiligen Verzeichnissen:
```text
cd AgentFactory-V02-Handoff
python -m unittest discover -s tests -v
```
Dann aus dem Workspace-Root:
```text
cd AgentFactory-V02-Handoff/factory-core-v0.1
python factory.py check
python -m unittest discover -s tests -v
python factory.py validate examples/demo-report-agent
```
Die Root-CI führt diese Offline-Prüfungen aus. Der wöchentliche Schedule enthält **keinen KI-Agentenaufruf**. Native SDK-, PAC-, Cloud- und Tenant-Tests sind nicht Bestandteil der lokalen Baseline. Keine Dataverse-Credentials in GitHub hinterlegen, bis eine separate sichere Pipeline genehmigt ist.

## Portable / Self-hosted Edition
Independent Python, React and Docker Compose implementation: [portable/README.md](portable/README.md) · [Roadmap](portable/docs/ROADMAP.md) · [Handover](portable/HANDOVER.md). The Power Platform edition remains unchanged.
