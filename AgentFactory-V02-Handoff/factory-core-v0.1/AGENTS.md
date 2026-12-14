# Agent Factory – Repository rules
- Read README.md and governance/POLICY.md before editing.
- Work only on drafts, in a branch; never publish, merge, approve, or connect external systems automatically.
- No confidential bank data, real customer records, secrets, or tenant exports containing credentials. Use synthetic/public test fixtures.
- Keep portable specs separate from actual Microsoft-generated definitions. Do not invent native schemas or fake evaluation evidence.
- Run `python factory.py check`, `python -m unittest discover -s tests -v`, and `python factory.py validate examples/demo-report-agent` before proposing a PR.
- Every skill lives in skills/<slug>/SKILL.md; use simple quoted YAML description.
- Use minimal permissions and document assumptions; require human review. Draft archives are not deployable solutions.
