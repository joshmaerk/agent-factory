---
name: github-actions
description: "Engineering-Standard f\u00fcr github-actions"
applyTo: ".github/workflows/*.yml,.github/workflows/*.yaml,**/.github/workflows/*.yml,**/.github/workflows/*.yaml"
---
# github-actions

Minimale permissions, keine secrets im PR-Kontext, keine untrusted expressions direkt in Shell, keine pull_request_target mit fremdem Code. Actions auf verifizierte Full-SHA/Lockfile pinnen; persist-credentials false. Runner freigeben, isoliert, keine privilegierten self-hosted Runner für PRs. Timeouts, concurrency, Statuschecks; keine auto-Deploys, keine auto-Merges.
