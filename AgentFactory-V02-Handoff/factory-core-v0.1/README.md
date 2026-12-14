# Agent Factory V0.1 | DEV starter
Portable Agent Engineering Factory for sales management. German operating instructions, English file and API identifiers. One Copilot Studio Microsoft Copilot Harness agent, six engineering skills, local offline CLI, GitHub validation, evaluation plan, draft registry and release governance.

## Quickstart
Python 3.10+ (standard library only). In repository root:
```sh
python factory.py check
python -m unittest discover -s tests -v
python factory.py skills --out dist/skills
python factory.py validate examples/demo-report-agent
python factory.py package examples/demo-report-agent --out dist/demo-report-agent.zip
```
To generate a blank draft from a request (not AI generation):
```sh
python factory.py new templates/request.json --out generated
python factory.py validate generated/demo-report-agent
```
The new scaffold intentionally fails validation until placeholder TODOs and tests are completed. The CLI does not invoke an LLM, authenticate, deploy, publish, or call any service. Actual generative engineering happens in the Copilot Studio Factory agent (after manual setup) or through an approved coding assistant. The example is a hand-authored complete structural reference, not a measured runtime result.

## Deploy the Factory manually
Start with [docs/SETUP-DE.md](docs/SETUP-DE.md). Import six skills individually, not the whole repository. Agent instructions: `agents/f00-factory/INSTRUCTIONS.md`. `dist/skills/` is generated locally. No native agent/Solution file is shipped; native export must come from the actual DEV environment. `msagent` is optional preview, not required. Copilot Studio runtime/evaluations can incur credits.

## Repository map
- `agents/`: F00 instructions and portable configuration
- `skills/`: six directly uploadable engineering methods
- `templates/`, `examples/`: request contract, checklist, worked example
- `registry/`, `governance/`: portable inventory and proposed controls
- `evaluations/`: human/tenant acceptance test design
- `factory.py`, `tests/`: offline scaffolding, validation, packaging
- `.github/`: PR validation and GitHub Copilot instructions
- `docs/`: deployment, fleet control, sources

## Scope and status
V0.1 is draft-only and local checks are not a security guarantee. No external credentials, bank systems, Dataverse writes, automatic deployment, agent-to-agent calls, background queue or production access. Real data and production release are outside scope. Native runtime behavior, tenant settings and business approvals must be validated by the organization. The repository does not contain proprietary third-party skills.
