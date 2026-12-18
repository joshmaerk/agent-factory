---
name: Portable engineering
description: Portable Agent Factory engineering standards
applyTo: "portable/**"
---
Follow portable/AGENTS.md and portable/HANDOVER.md. This module has no Power Platform dependency. Python transactional state machine and typed API; React TypeScript strict; no generated code execution. Preserve local-only network, token gate, bounded retries, lease and snapshot validation. Test migrations, provider failures and authorization. Keep docs and test evidence current. Only public/synthetic examples, no secrets. Do not claim Docker/CI/runtime success without evidence.
