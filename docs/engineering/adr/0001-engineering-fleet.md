# ADR 0001 – Engineering Fleet getrennt von Business Runtime
Status: vorgeschlagen; lokale Implementierung als Starterpaket, Tenant-Abnahme offen.
Context: V0.2 hat sechs Runtime-Phasen, persistente Dataverse-Steuerung und ein unbestätigtes Toollimit. Entwicklung braucht eigene Rollen und unabhängige Prüfungen.
Decision: 13 GitHub Custom Agents, file-scoped Instructions, 7 Skills, deterministische CI ohne Dataverse-Secrets. Manuelle Rollenübergaben, geerbtes Modell, read-only Review. Native Solution bleibt environment-first.
Alternativen: ein Agent für alles (schwächere Funktionstrennung); autonome Multi-Agent-Orchestrierung (mehr Plattformabhängigkeit und unklare Toolkontrolle).
Consequences: klare Verantwortlichkeiten; zusätzlicher Review-Aufwand; Toolrestriktionen und Agent Discovery müssen lokal geprüft werden. KI-Wartung nicht automatisch geplant, Offline-Schedule nach GitHub-Aktivierung.
