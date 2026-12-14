# Policy V0.1 – proposed internal baseline
Not an approved bank policy or legal classification. Owner and information security must confirm before real use.

| Control | V0.1 | Enforcement |
|---|---|---|
| Data | public/synthetic only | restricted DEV access, no knowledge sources/connector bindings; human input control |
| Tools | none active | no connector, MCP, connected agent or external write connection configured |
| Identity | named makers, least privilege | environment roles / Entra / DLP as configured by admin |
| Release | draft only, no automatic publish | no deployment credential or workflow; branch protection + manual approval |
| Tests | critical 100%, other >=95% proposed | actual service-side tests + human evidence, not static checks |
| Logs | IDs/status and aggregate metrics only | avoid raw prompts and data; retention per internal policy |
| Rollback | revert repository release, restore previously validated DEV config | actual native export/version, manually verify |

Prompt rules and this policy are not security controls alone. Inspect default capabilities, work context, code sandbox egress, memory and channels in DEV; disable or restrict what is not needed. If unsupported, restrict pilot to an approved isolated environment. Never assume a generated package has been security-tested. Third-party skills require provenance/licence, code review and sandbox validation. No real bank data until policy approval and documented assessment.
