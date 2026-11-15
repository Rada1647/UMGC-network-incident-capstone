# Verification and handoff

## Guided setup and simpler handoff (2026-11-15)

The README now starts with the agreed firewall-log enrichment workflow. A new root-level `start.py` creates a computer-local Python 3.12 environment, installs the unchanged `requirements.txt`, validates the complete input, asks for an explicit model and confirmation, reads the API key privately, and prints the exact enriched file to upload to Splunk. Each run chooses a fresh output folder. The old CSV/dashboard setup is preserved separately in [dashboard reference](dashboard.md).

Confirmed locally before opening the pull request:

- **33 tests passed**, no skips, 1.456 seconds, including four guided-start tests. They verify that check-only mode needs no prompt/key/request, invalid later input stops before model/key prompts, declining analysis makes no request, and two successful mocked runs preserve original fields/source bytes while publishing separate complete outputs.
- **84% measured coverage**, 871 statements, 140 missed, now including `start.py` in the coverage source list. The previous 88% total excluded this new launcher; these percentages have different denominators. The dashboard remains absent from the unit report. Fresh-process setup below is also outside unit coverage.
- **Fresh installation passed** in a temporary folder whose name contains spaces, starting with no `.venv`: `start.py --check` installed the project's requirements and validated the one-event sample, with no API key or AI requests and no enriched file. The setup works when invoked from outside the project directory as well.
- **Real-process smoke passed**: all 30 synthetic CSV flows scored, and the complete saved review reopened after an actual FastAPI restart.

Confirmed on [GitHub Actions run 43669941483](https://github.com/Rada1647/UMGC-network-incident-capstone/actions/runs/43669941483), commit `ae7159c`: guided setup passed on **Ubuntu 24.04, macOS 15, and Windows Server 2022**, each creating a fresh Python 3.12 environment and running `python start.py --check` with the project requirements. The Ubuntu verification job also passed. The matching pull-request [verification job](https://github.com/Rada1647/UMGC-network-incident-capstone/actions/runs/43669944788/job/132677557825) reports 33 passing tests in 1.472 seconds, 84% coverage, and successful 30-flow/FastAPI-restart smoke verification. These platform jobs verify setup/sample validation, not a live paid API request, Splunk ingestion, or the full dashboard on Mac/Windows. The first attempt selected the retired macOS 14 runner; it was corrected to the supported macOS 15 runner before these confirmed results.

Local evidence is retained in ignored `evidence/tests-guided-setup.txt`, `coverage-guided-setup.txt`, `guided-setup-clean-install.txt`, `smoke-guided-setup.txt`, and `guided-setup-smoke/`. The guided live branch was verified with mocked responses only. Separately, Luis reported a successful live sample run on November 15; the supplied generated file was inspected and confirmed to retain all original fields and add exactly the two nonempty AI fields. This does not establish model accuracy or a completed Splunk import. The enriched-firewall export connection to the older dashboard remains unimplemented.

## Output preparation refinement — review finding R1 (2026-11-14)

Implemented on `fix/enrichment-output-preflight` for teammate review. The planner rejects regular files anywhere in the output path. Before calling the assessor, a live run now creates the output directory, writes and syncs a temporary file, and probes hard-link publication without creating the final output. Preparation failures report that no model requests were made. Temporary files are cleaned up on both setup and assessment failures; complete-file publication and no-overwrite protection remain in place. Disk space, permissions, and filesystem conditions can still change after preparation.

Confirmed under the pinned Python 3.12.14 environment:

- **29 tests passed**, no skips, 1.482 seconds, including 15 enrichment tests. New regressions cover a file in the output ancestors, a path changed after planning, denied temporary-file creation, disk-sync failure, and unavailable hard links. Every preparation-failure case asserts zero assessor calls.
- **88% coverage**, 771 statements, 89 missed; enrichment module 99%. The dashboard remains absent from this unit-coverage total, and the API client remains 0% in this report.
- **Real-process smoke passed**: all 30 synthetic CSV flows scored, and the entire saved analysis reopened unchanged after restarting FastAPI, including review fields and timestamp.
- `git diff --check` passed. No billable model calls were needed to verify this filesystem fix.

Local evidence is in ignored `evidence/tests-output-preflight.txt`, `coverage-output-preflight.txt`, `smoke-output-preflight.txt`, and `output-preflight-smoke/`. Review findings R2 (Unicode record splitting) and R3 (interrupted HTTP response handling), along with live AI/Splunk verification, remain open. The existing prototype release tag still identifies the earlier reviewed baseline.

## Pre-Splunk AI enrichment addition (2026-11-07)

Added `capstone/log_enrichment.py`, `scripts/enrich_logs.py`, a one-event synthetic NDJSON example, and [cross-platform enrichment instructions](log-enrichment.md). The command preserves the source file and all original event fields, including `message`, and adds the exact `Ai Detection` and `Ai statement` fields to a new `*_Ai.ndjson` file. It uses a configurable OpenAI Responses API model and project key, with strict structured output. No dependency pins or existing workflow configuration changed. The original CSV/Isolation Forest dashboard remains a separate supported route.

Confirmed locally under the pinned Python 3.12.14 environment:

| Check | Result |
| --- | --- |
| Full requested coverage/unittest command | **26 tests passed**, no skips, 1.364 seconds; includes 12 enrichment tests. |
| Coverage report | **88%**, 759 statements, 89 missed; enrichment module **99%**. Dashboard still not imported and absent from the total; API client still 0% unit coverage. |
| New enrichment tests | Original file bytes and field values preserved; exactly two fields added; invalid later input rejected before calls; no overwrite, including a publication race; provider errors/refusals/incomplete output publish no partial file; request schema and safe error handling verified using mocked API responses. |
| Sample command with `--dry-run` | **Passed**, one synthetic event; no credentials, model calls, or enriched output. Source SHA-256: `2d42dee8b83cf32e29aa386c350d506e4f6795132af5f3dbc203ab7726c6feec`. |
| Real-process regression smoke | **Passed**, all 30 CSV flows scored: 2 high, 3 medium, 25 low. FastAPI PID 1132139 exited before replacement PID 1132175. Entire saved analysis matched after restart, including all inputs/scores, review status `reviewed`, and timestamp `2026-11-07T04:40:03.005173Z`. |

New local evidence is in ignored `evidence/tests-enrichment.txt`, `coverage-enrichment.txt`, `smoke-enrichment.txt`, and `enrichment-regression/` (including exact expected/reopened snapshots and restart summary). The default sandbox stalled the FastAPI test; the completed run used permitted local socket access. macOS/Windows commands are documented but have not been executed on those systems.

**GitHub Actions passed for the enrichment code:** [run 42339505098](https://github.com/Rada1647/UMGC-network-incident-capstone/actions/runs/42339505098), commit `85d1c767a412872057229b03f13b88ca7e725bb0`. Every job step succeeded, and the logs were inspected. Ubuntu/Python 3.12.16 passed **26 tests in 1.949 seconds**, reported the same **88% coverage** (759 statements, 89 missed), and passed the clean-source real-process smoke test. The downloaded artifact confirmed 30 scored flows (2 high, 3 medium, 25 low), FastAPI PID 2295 exited before PID 2302 started, and the entire analysis reopened unchanged, including review status `reviewed` and timestamp `2026-11-07T04:41:48.799401Z`.

The [capstone-evidence artifact](https://github.com/Rada1647/UMGC-network-incident-capstone/actions/runs/42339505098/artifacts/13560599372) was downloaded and SHA-256 verified: `442be73aa709034914aa4bdebb8c721720f52f268715ef5c5fd9e9cd5133fa67`. Local evidence is `evidence/capstone-evidence-42339505098.zip`, `github-run-42339505098/`, and `github-enrichment-42339505098.log`. This CI run uses mocked OpenAI responses and requires no API secret or credits.

**Live enrichment remains unverified.** No OpenAI key or account credits have been configured or confirmed, no billable model calls have been made, and the actual 40-event NDJSON file was not supplied. The one-event example and mocked tests establish file handling and API request/response contracts, not detection accuracy. Live assessment quality, the full-file run, and enriched JSON ingestion into Splunk remain pending. The API-key route with eligible Pro API credits was selected; account eligibility and balance still require confirmation in the user's account.

## Confirmed verification (2026-11-07, Asia/Tokyo)

These results supersede the environment blockers recorded below. The original project was left intact because its `.git` directory was empty. A clean writable copy preserves the source and prior ignored evidence. No application or dependency requirements needed to change.

Installed `requirements-dev.txt` under Python **3.12.14**, retaining the exact model-library pins: NumPy **2.3.5**, SciPy **1.17.0**, scikit-learn **1.8.0**, and joblib **1.5.3**. Other resolved dependencies include FastAPI 0.162.0, Streamlit 1.67.0, Pydantic 2.14.3, Uvicorn 0.54.0, httpx 0.28.1, and coverage 7.17.2. Requirements with version ranges remain unchanged. The complete resolved environment is recorded in `evidence/environment-pinned.json`.

| Check | Confirmed result |
| --- | --- |
| `coverage run --source=capstone,dashboard -m unittest discover -s tests -v` | **14 tests passed**, no skips, 1.412 seconds. Includes all three FastAPI tests and all eleven core tests. |
| `coverage report -m` | **86%**, 614 statements, 87 missed. `capstone.api` 93%, analysis and contracts 100%, storage 97%. The dashboard is never imported by this suite and is absent from the total; the API client has 0% unit coverage. This is not full-stack coverage. |
| `python -m scripts.smoke_test` | **Passed**: Streamlit and FastAPI started on loopback, all 30 synthetic CSV flows scored, a review saved, FastAPI stopped, and the saved analysis reopened through HTTP after a new FastAPI process started. |
| Strengthened smoke verification | **Passed** again with exact equality of the entire saved analysis: all 30 original records, all scores and priorities, metadata, review status, and review timestamp. The smoke script now retains expected and reopened JSON snapshots and a process/review summary in its log directory. |
| Synthetic priorities | **2 high, 3 medium, 25 low**. |
| Actual restart evidence | First FastAPI PID **621839** exited before replacement PID **621882** started. Analysis `99c14347-6fcf-485f-a501-bfb2a9ddbf68` reopened with status `reviewed` and exact review timestamp `2026-11-06T15:34:04.950120Z` (2026-11-07 in Japan). |
| Clean source snapshot | **Passed** the smoke test from `git archive HEAD`, matching the workflow's source-only deployment method. |
| Dashboard form integration | **Passed** using Streamlit AppTest against real FastAPI: Save review updated the stored decision, FastAPI restarted with a different PID, and a fresh dashboard session reopened the exact complete analysis through its Reopen analysis form, displaying the saved status and timestamp. This is an automated framework check, not a manual browser walkthrough. |

Current local evidence: `install-pinned.txt`, `tests-pinned.txt`, `coverage-pinned.txt`, `environment-pinned.json`, `smoke-pinned.txt`, `smoke-restart-verified.txt`, `smoke-clean-snapshot.txt`, `dashboard-apptest.txt`, `dashboard-apptest/`, and `restart-verified/` under the ignored `evidence/` directory. The latter includes service logs, `expected-analysis.json`, `reopened-analysis.json`, and `restart-summary.json`.

The suite emits a Starlette/httpx deprecation warning and coverage's dashboard-not-imported warning. Neither prevented successful verification. The missing-model error logged by the API test is expected: that test deliberately removes the model and verifies saved analyses remain readable.

### GitHub status

The user supplied the destination [Rada1647/UMGC-network-incident-capstone](https://github.com/Rada1647/UMGC-network-incident-capstone), replacing the initially requested repository name. The authenticated GitHub connector confirmed that it is **private** and grants push/admin access. The user approved adding this repository to the existing app's selected-repository access. The project was uploaded honoring `.gitignore`, and the repository's pre-existing Apache license was retained. The writable Git copy tracks `origin/main`; the original local source remains unchanged.

**GitHub Actions passed:** [Capstone tests and local deployment smoke, run 42245352259](https://github.com/Rada1647/UMGC-network-incident-capstone/actions/runs/42245352259), commit `1370dd1d1e90c8e24e364ad0ac0031d25f09556d`. The existing `.github/workflows/ci.yml` ran on push without changes. The `verify` job and every step completed successfully; its logs were inspected. The runner used Ubuntu 24.04 and Python **3.12.16**, installed the exact four model-library pins, passed **14 tests in 1.874 seconds**, reported **86% coverage** (614 statements, 87 missed), and passed the clean-source smoke test.

The CI artifact records 30 scored flows (**2 high, 3 medium, 25 low**). First API PID **2333** exited before replacement PID **2339** started. The entire reopened analysis matched its expected snapshot, including review status `reviewed` and timestamp `2026-11-06T15:42:00.005392Z`.

The [capstone-evidence artifact](https://github.com/Rada1647/UMGC-network-incident-capstone/actions/runs/42245352259/artifacts/13516424780) was downloaded and its SHA-256 verified: `6ecb2172e0ec4b6e2030851e991c73964af59475e0d6de9a12e4b51a4885e251`. It contains test/coverage reports, smoke and service logs, expected/reopened snapshots, and the restart summary. Local copies are `evidence/capstone-evidence-42245352259.zip`, `evidence/github-run-42245352259/`, and `evidence/github-actions-run-42245352259.log`. GitHub artifact retention expires on 2027-02-05 in Japan; the local bundle preserves the downloaded evidence.

No application or CI failure required a fix. The smoke verification was strengthened to compare the entire saved analysis and retain restart evidence. The CI pip-cache save reported contention with another run after all checks passed; this was nonfatal. There are **no remaining blockers to synthetic workflow verification or repository upload**.

### Remaining project evidence

Real CICIDS2017 normalization, the Splunk export round trip, held-out detection evaluation, a manual dashboard browser walkthrough, and a teammate's PR review remain unverified. The synthetic HTTP restart check above is complete. Presentation and paper claims should continue to distinguish synthetic workflow verification from real-data evaluation.

## Archived sandbox attempt (2026-11-07)

Created `.venv` with Python 3.12.14 and attempted to install `requirements-dev.txt`. Installation is blocked: this execution environment cannot resolve `pypi.org` or `files.pythonhosted.org`. The full unittest discovery command and `python -m scripts.smoke_test` were both attempted in `.venv`; both fail at import time because dependencies could not be installed. The documented coverage run is also pending. Dependency requirements and application code were left unchanged.

For supplemental checks, a separate temporary environment was assembled from existing package caches. It used Python 3.12.14, NumPy 2.3.5, SciPy 1.18.1, scikit-learn 1.9.1, joblib 1.6.0, FastAPI 0.141.1, Starlette 1.10.0, Pydantic 2.14.2, Uvicorn 0.54.0, and httpx 0.28.1. SciPy, scikit-learn, and joblib differ from the project pins; these results do not verify the required environment. Streamlit and the pinned model-library versions were unavailable in the cache.

| Check | Observed result |
| --- | --- |
| Core suite in cached environment | All 11 tests passed, including validation, scoring, rollback, and stored review persistence. |
| Synthetic CSV in cached environment | All 30 rows scored successfully: two high, three medium, and 25 low priorities. |
| SQLite persistence in a fresh Python process | The saved analysis reopened with all original rows and results intact, including the `reviewed` status and exact review timestamp. |
| Full suite in cached environment | Blocked in the first FastAPI test during TestClient startup; the diagnostic run timed out after 25 seconds. Socket-pair sends used for event-loop wakeups fail with `PermissionError: [Errno 1] Operation not permitted` in this sandbox. |
| Smoke command in cached environment | Failed while allocating loopback ports with the same permission error, before either service could start. |

**At the time of this archived attempt, an actual FastAPI restart was unverified.** The separate-process SQLite check above did not establish HTTP or dashboard behavior. The confirmed verification section now records successful HTTP and dashboard form checks after actual process restarts. No application failure was established in the archived attempt.

Local evidence is saved under `evidence/`, which is ignored by Git: `install.txt`, `tests.txt`, `smoke.txt`, `core-tests-offline.txt`, `api-diagnostic.txt`, `smoke-offline.txt`, `environment-blockers.txt`, `asyncio-blocker.txt`, `scoring-offline.json`, and `persistence-offline.txt`. The expected and reopened analysis snapshots are also retained there. These are local attempt logs, not successful CI or full-stack evidence.

## Historical starter results

Eleven core tests passed. They checked CSV and JSON validation, the 1,000-record boundary, threshold selection, repeated activity at the five-minute boundary, model integrity, atomic rollback, and review persistence. The three FastAPI tests and full-stack smoke test were pending in that historical environment; they have since passed as recorded above.

The generated 30-flow example produced two high, three medium, and 25 low review priorities. One high priority was due to repeated flagged activity and the other to the synthetic critical asset. The reopened review retained its saved status and timestamp along with its original inputs and model result.

### Local processing benchmark

Command `python -m scripts.benchmark`. Each measured run processed 1,000 synthetic records after one excluded warmup. The environment was Linux x86_64 on an Intel Xeon Platinum 8573C with 9 visible logical CPUs. Versions were Python 3.12.14, SQLite 3.53.1, scikit-learn 1.8.0, NumPy 2.3.5, SciPy 1.17.0, and joblib 1.5.3. The model used one scoring worker.

| Run | Validation, scoring, and ranking (ms) | In-process total including SQLite (ms) |
| ---: | ---: | ---: |
| 1 | 36.6 | 61.0 |
| 2 | 26.8 | 46.2 |
| 3 | 25.9 | 46.1 |
| 4 | 25.0 | 45.2 |
| 5 | 32.3 | 51.8 |

All five runs completed processing within the design target of 10 seconds. These measurements cover the local Python path. Use `python -m scripts.benchmark --http` with the API running to measure HTTP request time. Capture hardware and package versions again for the final demo environment.

## Remaining Unit 8 evidence

| Item | Evidence to collect |
| --- | --- |
| Splunk integration | Edgar verifies an actual CICIDS2017 export by comparing IDs, values, and row count with normalized input. Record the source hashes, chosen columns, time zone, units, and Splunk search. |
| Live demo | Pinned local and GitHub tests/smoke checks passed, including actual API restart persistence. Complete the manual Mint/browser walkthrough with the verified real Splunk export. |
| AI evaluation | Use earlier benign training data, a separate labeled validation window, and a frozen test window. Report precision, recall, false-positive rate, and the confusion matrix for Isolation Forest and a packet-rate baseline tuned on the same validation data. Report test class counts and attack coverage. |
| CI and collaboration | Actions run, coverage/smoke logs, and evidence artifact are confirmed above. Capture any required presentation screenshots and obtain a teammate's PR review. Record actual contributions for Edgar and Luis. |
| Presentation and position paper | Use the confirmed workflow, measured results, review evidence, and known limitations in the 10–15 minute video and Luis's 1,300-word paper. |
