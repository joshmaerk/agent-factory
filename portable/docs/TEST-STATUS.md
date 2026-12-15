# Test status
V0.1: original 9 unit tests and Docker mock smoke passed in run 49346431995.
V0.2: 15 unit tests and expanded mock smoke passed in run 49348689853.
V0.3: six fleet tests plus browser smoke/captures added. Current commit requires CI evidence. Real provider behavior, live database migration, host deployment, accessibility and independent security review remain unverified.

First V0.3 CI run 49350034337 failed during npm dependency resolution: Tailwind 4.1 did not support Vite 8. Updated both Tailwind packages to 4.3.5; rerun required.

Run 49350279873: Docker build, unit tests and API smoke passed. Browser setup failed because Playwright 1.51.1 was not available. Pin updated to 1.66.0, listed by the runner package index. Browser rerun required.

V0.3 final run 49350671441: Docker build, 21 tests, API smoke, browser navigation and mobile width succeeded. Five actual screenshots published as artifact 16789791185.
V0.4 adds five model registry tests. New CI run required; no real-provider claims.

V0.4 final CI 49351925169 passed build, 26 unit tests, named profile API smoke and browser screenshots.
V0.5 adds six deterministic gateway tests and built-in tool API smoke; remote MCP compatibility and security review require further evidence.

Added two controlled loopback MCP SDK protocol tests: successful read-only call and rejection before tools/call for non-read-only annotation. No third-party server tested.

First gateway CI 49353114812 succeeded. Additional protocol test CI 49353259442 exposed a header initialization bug in the logging-hardening edit; corrected and strengthened negative test to require actual tool-list negotiation. Rerun required.

V0.5 final run 49353617685: all 34 unit/protocol tests, Docker/API/browser smoke and screenshot upload passed.
V0.6 adds nine workflow unit tests and API/browser end-to-end approval handoff checks. New CI evidence required; real models and host migration not verified.

V0.6 final run 49354959351 passed 43 tests, API/browser workflow checks and screenshots.
V0.7 adds ten parser and ACL tests, actual Qdrant API smoke and Knowledge browser view. Await current CI; Ollama and live LLM unverified.

Added dedicated Office API smoke in the running Compose API service: generates genuine XLSX/PPTX fixtures, uploads, indexes, grants, retrieves cell/slide references, runs mock RAG; browser verifies the actual imported Office files. Await CI evidence.

V0.7 final run 49356756666 succeeded including Office RAG and browser. V0.8 adds seven role/search/embedding/quality tests and mock API/browser checks. Live external search, embedding and judge not verified.

Added native OpenAI web search adapter fixture test (tool required, URL citations required, bounded tool count). No real OpenAI requests made. Eight new tests total.

Run 49359294232: build, unit tests, API smoke, Office RAG passed; new browser check failed due to ambiguous heading selector (two matching headings). Fixed by selecting level 1. Native search model snapshot metadata added; new CI required.

V0.8 final run 49359797986 passed all 61 tests, API/Office/browser smoke. V0.9 adds six release tests, integrated export and local staging smoke, and browser download. Await final CI. No live model or GitHub publication by runtime tested.

Release review displays full skill text and deterministic evidence, not just revision identifiers. Browser/API verification pending latest commit.

V0.9 final run 49362625401 passed all 67 tests and browser export. V1.0 RC1 adds six provider selection tests and API/browser checks; latest CI required. Live providers still untested.

RC1 adds three backup tests and an actual Compose cold backup/restore smoke into a separate ephemeral project; restored SQLite release records and Qdrant retrieval checked. New CI required. Archive encryption and live host migration not validated.

RC1 run 49366653785: build, provider unit/API and Office smoke passed; browser selector timed out finding the exact implicit label. Added explicit accessible names and role selectors; recovery smoke now also runs if Office integration passed but browser fails. Rerun required.

RC1 backup run 49366990447: 75/76 tests passed; backup roundtrip rejected original TarInfo mode including file-type bits. Normalize to ordinary rwx bits before writing manifest, intentionally stripping special bits. Rerun required.

RC1 final run 49367459720 completed successfully, including cold backup/recovery. RC2 adds shared-source workflow API/browser coverage, downstream ACL rejection and separate security audit. Pending current CI evidence; no live provider/host or PostgreSQL validation.

Added local operations smoke: no configuration overwrite, private token file, quiet Compose validation and read-only migration inventory. Container scanner writes reports through host stdout, not a writable host directory inside scanner.

RC2 initial workflow CI 49368803797 passed 76 tests, shared-source workflow, browser and cold recovery. First dependency audit 49369191235 reported 11 advisory records (including duplicates) for mcp 1.26.0; npm reported 0 vulnerabilities. Upgrade MCP to 1.30.0, listed as fixed for all reported advisory records, and rerun full SDK protocol and vulnerability scans. Not a security clearance.

Container audit 49369327857 could not read docker-save archives (permission denied under cap-drop ALL). Grant read permissions on ephemeral synthetic archives only; no Docker socket or added capabilities. Actual container vulnerability results pending.

RC2 final functional CI 49369801844 passed; dependency audit passed after MCP upgrade. Container audit 49369801715 reported 56 high backend findings, 33 frontend findings (5 critical), 167 Qdrant findings (7 critical); counts include duplicates and are not unique CVEs. RC3 adds eight workflow/scheduler unit tests, API/browser tests; current CI pending. Production release remains blocked by container findings.

Added five cost ledger tests for atomic reservation, unknown attempts, rate snapshots and claim blocking. Current CI pending. No real paid model calls made.

RC3 workflow increment 49371222614: all 84 tests, API/browser and recovery passed. Added available Debian and Alpine image package updates; latest full CI and container re-scan required. Qdrant vendor findings remain open.

RC3 final CI 49372026524 passed. RC4 initial backend CI 49373842006 passed existing tests; security audit 49373842327 failed container scan (dependency scan passed). Added nine DAG/calendar unit tests and API/browser coverage; current CI pending. No production release.

RC4 final functional CI 49392739472 passed; security audit 49392739358 failed. RC5 adds stage-specific research API/browser coverage and two schedule/research tests; pending CI.

RC6 adds four parallel execution tests (including actual overlapping stub calls), two-slot Compose configuration, runtime API/browser view and DAG rendering. Pending final CI. No live paid model calls or production deployment.

RC6 final functional CI 49398116923 passed. RC6 audit 49398116906: backend 47 high, frontend 2 high/4 critical, Qdrant 160 high/7 critical (finding rows). RC7 adds PostgreSQL experimental runtime/CI, bounded supervisor and image updates. Final tests and scans pending.

Initial RC7 49467075432 failed at frontend image build: vendor GeoIP module pins older nginx. Replace with standard Alpine nginx package, unprivileged user and read-only web container, no vendor modules. Add separate actual PostgreSQL migration smoke and non-superuser role verification. New CI required.

RC7 49467414199: PostgreSQL started; migration fixture rejected default policy due row sequence type comparison. Normalize row values to tuple. RC7 audit 49467414243 confirmed web 0 HIGH/CRITICAL, backend 47 HIGH, Qdrant 97 HIGH/3 CRITICAL, PostgreSQL 28 HIGH/1 CRITICAL. Next increment upgrades Qdrant to 1.20.3, switches backend to Alpine, patches postgres and removes unused gosu while running as postgres, adds isolated storage network and Security Center. Fresh CI required.

RC7 49467414199 SQLite: 104 unit tests and previous API features passed; delegation smoke had only two seeded agent revisions, not three. Seed an additional specialist and add three unit tests for allowed choice, invalid route and self-delegation rejection. Rerun required.

RC7 49467813905: PostgreSQL service healthy, API did not reach health. Original CI did not capture application startup logs; suspected pure ctypes libpq lookup on Alpine, not confirmed. Select musllinux-supported psycopg binary distribution and build-time import test; capture diagnostic logs on failure. New CI needed.

RC7 49468036375: PostgreSQL start and transactional migration smoke passed (separate empty database, preserved digests, non-superuser role). API regression in progress at verification. SQLite prior run 49467891660 passed unit, full API including delegation and Office integration. Hardened image audit 49467813551 confirmed zero critical, 80 high only in Qdrant. Apply Qdrant OS updates, retain vendor SBOM and rerun. No claim that Qdrant high findings or latest build are cleared.

RC7 final functional CI 49468269291 passed; dependency audit passed; Qdrant container remained failing. RC8 adds native deployment, SQL vectors, Azure archive and code deployment. Live Azure and desktop validation pending.

RC8 deployment additions: platform-native launcher tests on Windows/macOS/Linux, actual SQL vector and XLSX/PPTX integration, code-only Azure package and Bicep build, new Deployment screen/browser screenshot, native PostgreSQL host lock. Results pending latest CI; no live Azure resource provisioned. Security changes preserve strict scanner thresholds.
