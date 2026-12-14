---
name: javascript-typescript
description: "Engineering-Standard f\u00fcr javascript-typescript"
applyTo: "**/*.js,**/*.ts,**/*.tsx"
---
# javascript-typescript

Nur genehmigte PCF/Web Resources; kein neues Frontend ohne ADR. TypeScript strict wo unterstützt, keine any ohne Begründung, sichere DOM-APIs statt HTML-Injection, keine eval, keine Secrets im Client. Unterstützte Xrm/PCF APIs, keine DOM-Hacks in Model-driven Apps. Lockfile und Tests bei Dependency-Änderung.
