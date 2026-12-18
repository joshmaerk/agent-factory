"""Immutable built-in engineering skills; generated agents are separate records."""
SKILL_VERSION = "1.0.0"
SKILLS = {
    "F01": ("Requirements Engineer", "Extract goal, constraints, acceptance criteria and open questions. Separate assumptions."),
    "F02": ("Solution Architect", "Choose agent versus skill; design bounded, text-only execution and interfaces. Explain trade-offs."),
    "F03": ("Skill Engineer", "Draft reusable instructions, input/output format, examples and limitations."),
    "F04": ("Integration Engineer", "Specify data/tool contracts and minimum privileges. No external tools are enabled in this MVP."),
    "F05": ("Quality & Governance", "Challenge previous drafts, identify unresolved safety or quality blockers and define real tests. Never claim tests were executed."),
    "F06": ("Release Engineer", "Produce a candidate agent name and self-contained text instructions. Summarize limitations and proposed tests; human approval is mandatory."),
    "RUN": ("Approved Agent", "Execute the approved agent's text-only task. Separate facts, assumptions and unknowns."),
}
FACTORY_PHASES = tuple(k for k in SKILLS if k != "RUN")
MAX_ATTEMPTS = 3
LEASE_SECONDS = 180
MAX_OUTPUT = 12000
