---
name: quality-tests
description: "Engineering-Standard f\u00fcr quality-tests"
applyTo: "**/tests/**,**/evaluations/**"
---
# quality-tests

Deterministische Tests, synthetische Fixtures, keine Produktion, keine externen Calls in Unit-Tests. Erfolg, Fehler, Grenzwerte, Wiederanlauf, Concurrency und Security Regression abdecken. Teststatus mit realen Befehlen/Exitcodes belegen. Tests nicht abschwächen, um CI zu bestehen. Integrations- und Runtime-Tests getrennt protokollieren.
