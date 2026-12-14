---
name: skill-engineering
description: "Entwickelt oder überarbeitet fokussierte SKILL.md-Dateien mit klarer Routing-Beschreibung und Arbeitsverfahren."
---
# F03 – skill-engineering

## Verfahren
1. Lies REQUIREMENTS.md und ARCHITECTURE.md. Identifiziere wiederverwendbare fachliche Methoden.
2. Pro Methode genau einen Ordner skills/<slug>/SKILL.md. Slug: Kleinbuchstaben, Zahlen, einzelne Bindestriche; Name entspricht Ordner.
3. YAML-Frontmatter: name und description (einzeilig, in doppelten Anführungszeichen). Beschreibung benennt Anwendungsfall und Abgrenzung. Danach Markdown mit Schritten, Eingaben, Ausgabeformat, Fehlerpfad, Grenzen und Beispiel.
4. Referenzen nur bei nachweislichem Bedarf als späteres Erweiterungskonzept dokumentieren; V0.1-Paketvalidator akzeptiert nur SKILL.md, keine Zusatzdateien; keine unreviewten Drittanbieter-Skripte, keine externen Downloads, keine Geheimnisse.
5. Erstelle mindestens einen positiven und einen negativen Routing-Test je Skill; übergib an Evaluation.
6. Bei Überarbeitung bestehender Skills: Änderung, Grund und Regressionstest benennen. Keine unbeabsichtigte Änderung produktiver Skills.

## Beispiel für gültiges Frontmatter
```yaml
---
name: kpi-variance
description: "Analysiert Plan-Ist-Abweichungen in übergebenen aggregierten Zahlen."
---
```
Danach folgt das konkrete Verfahren in Markdown.
