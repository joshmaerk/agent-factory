# Lokaler Teststand – Engineering V0.3

Ausführung in der lokalen Build-Umgebung am 14.12.2026 (Python 3.13; Python 3.12 ist die empfohlene Zielbaseline, dort nicht erneut getestet).

| Prüfung | Ergebnis |
|---|---|
| `python engineering/check_repo.py` | PASS: Profilinventar, Root-README-Links, einfache Secret-Heuristik |
| `python -m unittest discover -s engineering/tests -v` | 8/8 PASS |
| V0.2 aus `AgentFactory-V02-Handoff/`: `python -m unittest discover -s tests -v` | 14/14 PASS |
| V0.1 aus `AgentFactory-V02-Handoff/factory-core-v0.1/`: `python -m unittest discover -s tests -v` | 13/13 PASS |
| V0.1 `python factory.py check` und `python factory.py validate examples/demo-report-agent` | PASS (offline) |
| YAML-Parsing (PyYAML) | 34/34 Frontmatter-Dateien und Root-Workflow parsebar |
| Historischer Vergleich Original-ZIP V0.2 (vor öffentlicher Bereinigung) | 49/49 Dateien byte-identisch |

Die erste V0.2-Testausführung aus dem Workspace-Root scheiterte am Modulimport `runtime`; korrigiert durch Ausführung aus dem V0.2-Unterordner in README und CI. Danach alle 14 Tests bestanden. Keine Änderung der Baseline-Dateien erforderlich.

**Nicht getestet:** echter GitHub Actions Runner, VS-Code-Discovery/Toolrechte, Enterprise-Lizenzen, tatsächliche CVEs und vollständige Secret-Scans, Live-Dataverse, SDK/PAC-Integration, Power Automate, Copilot Studio, Solution Checker, Veröffentlichung, native Solution- und App-Implementierung, Agenten-Scheduling. Keine Änderungen an einem GitHub- oder Microsoft-Tenant vorgenommen. Kein Security-Audit-Zertifikat.

Zusätzlich: `python engineering/check_repo.py --tracked` in einem isolierten temporären Git-Repository erfolgreich ausgeführt (keine Verbindung zu GitHub).

## Öffentliche Vorlage
Publisher, Prefix und lokaler Projektpfad wurden neutralisiert. Option Value Prefix ist nicht gesetzt; Live-Provisionierung blockiert bis lokaler Konfiguration. Erneut ausgeführt: Engineering 8/8, V0.2 14/14, V0.1 13/13, Repository-Check und Beispielvalidierung bestanden. Keine Cloud-Tests. Der historische Byte-Vergleich gilt nicht für diese Fassung.
