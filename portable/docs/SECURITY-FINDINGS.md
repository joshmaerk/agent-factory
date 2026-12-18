# Security findings — RC2 / RC3
Source: GitHub Actions run 49369801715, container-audit artifact 16798283271 (14 Dec 2026).
Counts are scanner finding rows, not distinct CVEs or an exploitability assessment.
| Image | High | Critical | Total |
|---|---:|---:|---:|
| Backend | 56 | 0 | 56 |
| Frontend | 28 | 5 | 33 |
| Qdrant | 160 | 7 | 167 |

The Python and npm dependency scans passed following the MCP SDK upgrade to 1.30.0. That does not clear these container findings.

Backend: available Debian runtime updates (including SSL and libc packages) will be applied at image build. Frontend: available Alpine runtime package updates are applied, with runtime user set back to 101. Neither change is a confirmed fix until the rebuilt image passes functional and security testing. Some findings have no vendor fix in the scan report. Qdrant's upstream image remains unchanged; do not assume replacing a few OS packages fixes upstream bundled application dependencies. Review upstream supported image updates, compatibility, and residual findings before approving a release.

Release gate: no production release while critical/high scan findings remain unresolved or without a documented, independently reviewed risk acceptance. Do not ignore all unfixed findings. No security bypass, credentials, or live data in scans.

Additional hardening still required: lock dependencies and pin image digests, restrict runtime network egress, isolate document parsing, multiuser authentication, independent threat modeling, and provider/host validation.

## RC7 intermediate scan 49467414243 (15 Dec 2026)
| Image | High | Critical | Fix available |
|---|---:|---:|---:|
| Backend | 47 | 0 | 0 |
| Frontend | 0 | 0 | 0 |
| Qdrant 1.19.2 | 97 | 3 | 54 |
| PostgreSQL 18.7 | 28 | 1 | 29 |
Nginx remediation confirmed at this commit. Latest patch Qdrant 1.20.3, Alpine backend and nonroot PostgreSQL image without unused gosu added; full rescan required. Preserve strict severity gate. No production clearance.

## Hardened-image audit 49467813551
Backend, web and PostgreSQL: zero HIGH or CRITICAL rows. Qdrant 1.20.3: 80 HIGH, zero CRITICAL, 34 with fix indications (9 OS, 25 Node package rows). Audit summary commit eb8af1f123fa1f6ac2d74e53fb8d55c182a4034d is the checked-out CI merge commit; head 6860b49dacd1bacdd3e5bc51562cd85afb03b93b. Apply Qdrant Debian updates in local derived image without deleting vendor SBOM. Remaining npm fixes require upstream component review and are not waived. Latest driver and Qdrant rebuild must be rescanned; no production clearance.

## RC8 audit follow-up
Run 49468269377 (container artifact 16846850892): backend, frontend and PostgreSQL zero HIGH/CRITICAL rows; Qdrant 71 HIGH (46 OS, 25 Node/dashboard), zero CRITICAL. Checked-out merge SHA differs from branch head as expected for pull_request workflows. The REST-only Qdrant runtime is rebuilt from the same vendor engine and config on distroless Debian 13, without unused dashboard or unrelated OS utilities; vendor Cargo SBOM and copied-library package metadata remain in the image. Existing root-owned volume compatibility retained with capabilities dropped. Build-time binary version check plus full functional and strict container rescans required; no scan exclusions or risk waiver. Azure-specific Python requirements now also audited. No production clearance until results are verified.
