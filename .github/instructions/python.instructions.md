---
name: python
description: "Engineering-Standard f\u00fcr python"
applyTo: "**/*.py"
---
# python

Python 3.12 als lokale Testbaseline, Standardbibliothek zuerst; Type Hints, pathlib, dataclasses, kleine pure Funktionen; explizite UTF-8-Kodierung, validiere JSON und Eingaben. Keine broad except mit Erfolg, keine Secrets in Exceptions. subprocess mit Argumentliste, check=True, kein shell=True; Timeout für externe Prozesse. SDK-Signaturen lokal verifizieren. Tests mit unittest, kein impliziter Live-Zugriff.
