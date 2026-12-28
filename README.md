# PSI • Generative AI in software engineering

[![Lines of code](https://raw.githubusercontent.com/MatejBendik/diploma-project/badges/loc.svg)](https://github.com/MatejBendik/diploma-project/actions/workflows/lines-of-code.yml)

How do students use generative AI while building software, and what happens when someone else tries to run the submitted application? This repository investigates both questions in the PSI course at the Technical University of Košice (TUKE).

The **course portal** analyzes a specific GitLab commit on an isolated Docker runner. It records which requirements the application met, what failed, and what the runner could not verify. The **historical study** combines anonymized conversations, weekly reflections, Git history, surveys, and application measurements from a cohort of 159 students.

[Try the sample](#try-the-sample) · [Lines of code](#lines-of-code) · [Cloud architecture](#cloud-architecture) · [Dynamic analysis](#dynamic-analysis) · [Interpreting results](#interpreting-results) · [Historical study](#historical-study) · [Published reports](results/README.md)

## Try the sample

The repository includes a small synthetic student information system with two accounts, five courses, and a separate database service. You can inspect the report format without a GitLab account, the private dataset, or Docker.

Run these commands from the repository root on Linux or macOS with Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[performance,cloud-runner]'

python -m analysis.run_semester_analysis \
  --manifest examples/semester/manifest.fixture.json \
  --validate-only --output outputs/semester_preview
```

Open `outputs/semester_preview/REPORT_SEMESTER_SK.md`. This preview validates the input and creates unmeasured project cards. The portal and many generated reports use Slovak. The [English cross-case report](results/process/en/cross_case_report.md) is available directly in the repository.

For an actual short run, start Docker with Compose v2 and use a separate output directory. The first run may download images.

```bash
docker compose version
python -m analysis.run_semester_analysis \
  --manifest examples/semester/manifest.fixture.json \
  --quick --output outputs/semester_fixture
```

Open `outputs/semester_fixture/cards/synthetic-ais--submitted.md` to see the checks and their evidence. The sample uses a [reviewed adapter](examples/semester/adapter.example.json) that describes the services, authentication method, read operation, and expected data. The short run tests the measurement setup. It does not evaluate a student submission.

## Lines of code

The [line count workflow](.github/workflows/lines-of-code.yml) runs after each push to `main` using `cloc --vcs=git --skip-uniqueness`. It counts tracked source and test code, excluding `CSV`, `JSON`, `Markdown`, `SVG`, `Text`, `TOML`, and `YAML`, and updates the badge and breakdown below automatically.

<!-- cloc-table:start -->
| Language | Files | Blank | Comment | Code |
| --- | ---: | ---: | ---: | ---: |
| Python | 72 | 2,148 | 518 | 18,163 |
| TypeScript | 38 | 313 | 14 | 4,089 |
| SQL | 10 | 73 | 90 | 862 |
| JavaScript | 11 | 2 | 4 | 357 |
| CSS | 1 | 14 | 0 | 123 |
| Bourne Shell | 1 | 1 | 0 | 12 |
| Dockerfile | 2 | 0 | 0 | 6 |
| **Total** | **135** | **2,551** | **626** | **23,612** |

<details>
<summary>Excluded languages (162 files, 193,797 lines)</summary>

| Language | Files | Blank | Comment | Code |
| --- | ---: | ---: | ---: | ---: |
| CSV | 64 | 1,212 | 0 | 171,607 |
| JSON | 57 | 0 | 0 | 14,414 |
| Markdown | 31 | 1,264 | 6 | 6,964 |
| Text | 3 | 0 | 0 | 333 |
| SVG | 4 | 0 | 1 | 312 |
| YAML | 2 | 16 | 0 | 145 |
| TOML | 1 | 5 | 0 | 22 |
| **Total** | **162** | **2,497** | **7** | **193,797** |

</details>
<!-- cloc-table:end -->

## Cloud architecture

The TUKE deployment splits the web application and project execution across two virtual machines. The portal handles identity, source access, and results. The runner executes submitted code and initiates all communication with the portal over HTTPS.

![A browser and TUKE GitLab communicate with the portal VM. The runner polls the API, downloads a pinned Git bundle, and returns measurements from isolated Docker services.](docs/diagrams/cloud-architecture.svg)

[Open the full-size deployment diagram](docs/diagrams/cloud-architecture.svg) · [OWASP Threat Dragon model](docs/threat-model/mais-stride.json)

The diagram combines the two STRIDE views. **B1** and **B2** mark the VM boundaries. **B3** encloses the per-run Docker network. Each **F01–F18** label matches a data flow in the Threat Dragon file. Open the JSON in OWASP Threat Dragon to inspect the protocols, assumptions, and threats associated with each flow.

- **F01–F06 · User and repository access.** Nginx forwards web traffic to Next.js and API requests to FastAPI. The browser handles GitLab consent, FastAPI checks identity and membership, and the preparation worker fetches the pinned revision.
- **F07–F10 · State and source.** The API and preparation worker share PostgreSQL over a local Unix socket. The worker writes a Git bundle to private storage. The API reads it for the authorized runner.
- **F11 · VM communication.** The runner calls the portal through Nginx over HTTPS. The API returns the job, adapter, and source. The runner sends progress, diagnostics, and the result over the same API.
- **F12–F18 · Execution and measurement.** The Python worker controls Docker through the CLI and local socket. Build downloads pass through Squid. Inside the run network, k6 calls the student backend over HTTP and writes metrics to a mounted directory that the worker reads.

| Component | Responsibility |
| --- | --- |
| [Next.js portal](portal/) | Displays course groups, projects, live progress, evidence cards, and run history. |
| [FastAPI service](cloud/api.py) | Checks permissions, accepts requests, leases queued jobs to the runner, and validates returned results. Nginx routes browser and runner traffic. |
| [Preparation worker](cloud/preparer.py) | Fetches the requested revision, checks the source tree, creates a Git bundle, and identifies a launch configuration. |
| [PostgreSQL](cloud/db.py) and private storage | Store project and run records, queue state, and results in PostgreSQL. Source bundles live on the portal filesystem. |
| [Runner service](cloud/runner.py) | Claims one job at a time, verifies the downloaded commit, sends progress heartbeats, and returns a structured result with the analyzer version. |
| [Compose executor](performance/semester_compose.py) and [measurement code](performance/semester_measure.py) | Start services in a disposable workspace, run probes and k6, sample resources, and clean up resources owned by the run. |

### Following a submission through the portal

1. A teacher signs in through GitLab and selects an Artifacts project or a course group. Reading course metadata and cloning private repositories require separate permissions. The portal requests repository access when needed.
2. The portal pins the Git commit. The preparation worker inspects the submitted files and constructs an **adapter**, a description of how to start and test that revision. If it cannot identify a safe configuration, it records the reason for manual review.
3. The runner polls for work and downloads the bundle and adapter. GitLab credentials stay on the portal VM. A lease and periodic heartbeats let the API track the active run and detect an interrupted worker.
4. The portal stores the returned evidence against the project and revision. A fresh analysis creates another history entry. Group exports retain the last completed result while a newer run is active. Use `gitlab_id` to join exports because names can repeat.

Real submissions run under a dedicated account with rootless Docker, resource limits, restricted build access through an allowlisted proxy, and internal runtime networks. The [Compose policy](cloud/compose_policy.py) can reject configurations that would break isolation. A policy rejection says what the runner supports. It does not establish whether the application works on its author's machine.

For installation, OAuth setup, local fixture mode, backups, and service updates, see the [TUKE deployment guide](docs/CLOUD_PORTAL_SK.md) and [deployment templates](deploy/cloud/). The portal uses the `cloud-portal` Python extra and the runner uses `cloud-runner`. The `mais-analyza` CLI also supports a single-VM workflow.

## Dynamic analysis

The automatic course workflow starts from the submitted Compose files. It can measure an application without a custom test script. Application-specific claims, such as whether an authenticated student sees the correct courses, require a reviewed test contract.

![Seven stages of automatic analysis, from revision selection and isolated startup through readiness, data checks, load, recovery, and reporting. Missing evidence limits which later checks can run.](docs/diagrams/dynamic-analysis.svg)

### Startup and readiness

[Automatic preparation](cloud/auto_prepare.py) looks for a local Compose configuration, identifies the backend and its dependencies, and maps supplied `.env.example` files to local configuration files. The runner builds in a temporary copy and checks that required services remain running, declared health checks pass, and one-time initialization jobs exit successfully.

The analyzer first looks for a recognized local HTTP probe in Compose. When Compose supplies no check, it can inspect the final Dockerfile stage. A documented route in a README can also serve as a candidate when the internal port and path are unambiguous. For that fallback, a successful HTTP status must include a recognizable positive response. An HTML login page returning HTTP 200 is insufficient.

Without a confirmed route, the runner can still report startup and idle resource usage. It skips HTTP load and database disruption. A declared probe that fails its checks produces different evidence from a missing probe.

### Load and functional checks

The standard automatic run measures **15 seconds at idle**, then targets **1, 5, and 10 requests per second** for **20 seconds each**, followed by **15 seconds of recovery**. [k6](performance/semester_load.js) exercises the readiness route. The runner records response times, errors, CPU usage, memory, network traffic, and service health. These measurements describe the cost of serving that route. A course search or other business operation may behave very differently.

A reviewed contract binds synthetic accounts and expected records to an exact project path and commit. When one matches, the runner checks login and read results before load and repeats them after a valid load run. A new commit needs a matching review. Keep the private contract registry outside Git.

When a separate database service is identifiable, the runner stops it inside the disposable stack, checks for HTTP 503, restarts it, and waits for HTTP 200. An embedded database in the backend process cannot be stopped independently. A timeout or a crashed backend cannot establish correct outage handling.

### Interpreting results

A completed measurement can contain unverified criteria. The [reporting code](performance/semester_report.py) separates five minimum requirements from four supplementary checks.

| Minimum criterion | Evidence required |
| --- | --- |
| Clean Docker startup | Required services build and start from the tracked revision using the submitted configuration. |
| Local configuration | Startup succeeds with the supplied example configuration. |
| Usable test data | Reviewed accounts can log in and retrieve expected data from a fresh stack without manual seeding. |
| HTTP readiness | The selected endpoint returns the expected response. |
| Database outage handling | The endpoint reports unavailability during the outage and readiness after restoration. |

The four supplementary checks cover **login**, **read correctness**, **stability under load**, and **functional recovery**. They help explain the outcome without changing the denominator of the minimum requirements.

| Portal label | Meaning |
| --- | --- |
| `splnené` · passed | The check produced the required evidence. |
| `nesplnené` · failed | The observed behavior contradicted the requirement. |
| `neoverené` · unverified | The check lacked a prerequisite or enough evidence to decide. |
| `neplatné meranie` · invalid | A measurement problem prevents a reliable conclusion. |

For example, if two minimum checks pass, one fails, and two remain unverified, the card shows **40% confirmed** and **60% verification coverage**. At most **80%** could pass given the known failure. These percentages summarize evidence for a reviewer. They do not assign a grade or rank students.

### Running a reviewed project locally

Copy the [example manifest](examples/semester/manifest.example.json) and [adapter](examples/semester/adapter.example.json) into a private workspace. Manifest paths resolve relative to the manifest. Use an isolated environment for real submissions.

- Use `--validate-only` to check the configuration without Docker.
- Run with `--prepare-only` to check startup, authentication, expected data, and database readiness. Remove that flag to continue with the full reviewed workload, including staged and sustained traffic against the read operation.
- Use `--report-only --output <run-directory>` to rebuild reports from saved checkpoints.

The local output includes Markdown and JSON cards in `cards/`, CSV summaries and measurements in `raw/`, and protocol and environment details in `semester_metadata.json`. Keep detailed logs and checkpoints private. See the [semester protocol](docs/SEMESTER_PILOT_SK.md) and [submission documentation guide](docs/SEMESTER_STUDENT_README_SK.md).

## Historical study

The original research pipeline connects development behavior with technical evidence. It can run independently of the course portal. The published sample contains **159 students**, **237 detected project units**, and **13 applications with completed performance measurements**. A repository can contain several buildable units. Only selected applications had a verified scenario suitable for load testing.

![Historical research data flow from conversations, reflections, Git history, surveys, and software artifacts to case profiles, technical validation, and performance reports.](docs/diagrams/cohort-analysis.svg)

| Stage | What the analysis does | Published evidence |
| --- | --- | --- |
| Process analysis | Groups conversations into episodes, summarizes weekly reflections, estimates Git churn, and joins self-reports and peer evaluations by anonymized ID. | [English case comparison](results/process/en/cross_case_report.md) |
| Technical inventory | Detects stacks and project units, then checks available build, test, lint, and runtime commands in Docker environments. | [Docker matrix](results/technical/technical_findings_sk.md) |
| Tool-assisted validation | Attempts production builds, starts containers, checks HTTP reachability, and records ZAP results for reachable applications. | [Validation findings](results/tool_assisted/tool_validation_findings_sk.md) |
| Performance analysis | Verifies an authenticated data operation before running staged and sustained workloads. The final sample produced 52 completed runs. | [Performance report](results/performance/REPORT_DYNAMICKA_ANALYZA_SK.md) |
| Follow-up study | Examines the technology context and how client IP configuration affects rate limiting across 48 controlled runs. | [Follow-up report](results/performance_followup/REPORT_FOLLOWUP_SK.md) |

Conversation labels and prompt-to-code links are heuristic estimates. A nearby Git change cannot prove that a particular prompt caused it. The performance sample was selected for reachability and testability, so its measurements cannot represent the entire cohort.

### Reproducing the study

The [published snapshot](results/README.md) is available with the checkout. Reproduction requires the external anonymized repositories, their Git history, and both survey files. The default data root is the parent of the checkout.

```text
workspace/
├── anonymized_repos/
│   └── <student_id>/
│       ├── artifacts/
│       └── genai/
├── GenAI SE Data Anonymized.csv
├── GenAI in SE Data Testing.csv
└── analysis/                         # this checkout
```

The main runners accept `--data-root` and `--output`. Explicit relative paths resolve from your working directory. Start with static analysis to generate English and Slovak reports without executing submitted code.

```bash
PSI_TECH_EXECUTION=0 python -m analysis.run_pipeline --output outputs
```

For the execution stages, use an isolated machine with Docker, the `pack` CLI, and the relevant .NET SDK for .NET projects. Each stage consumes the preceding inventory.

```bash
python -m analysis.run_technical_docker_batch --all \
  --output outputs/docker_full_cohort

python -m analysis.run_tool_assisted_validation --all \
  --inventory outputs/docker_full_cohort/raw/technical_project_units.csv \
  --output outputs/tool_assisted_full_cohort

python -m analysis.run_performance_analysis \
  --inventory outputs/tool_assisted_full_cohort/raw/tool_validation_units.csv \
  --output outputs/performance_new_run
```

For a short performance pilot, append `--quick --students hmdbd` to the last command. The [published validation inventory](results/tool_assisted/raw/tool_validation_units.csv) can replace the local inventory if the external sources are available. Performance checkpoints fingerprint the source, protocol, environment, and measurement code. Use a fresh output directory when changing these inputs.

The follow-up analysis keeps its own checkpoints and reports. The second command starts the background experiment.

```bash
python -m analysis.run_performance_followup --report-only
python -m analysis.run_performance_followup --run-rate-limit-experiments --background
python -m analysis.run_performance_followup --status
```

See the [runbook](docs/RUNBOOK_SK.md) for splitting and merging batches. Detailed methods cover [process analysis](docs/README_ANALYSIS.md), [technical analysis](docs/TECHNICAL_ANALYSIS_NOTES_SK.md), [validation](docs/TOOL_ASSISTED_VALIDATION_SK.md), [performance](docs/PERFORMANCE_ANALYSIS_SK.md), and the [follow-up experiment](docs/PERFORMANCE_FOLLOWUP_SK.md).

## Data and publication

Ordinary runs write to `outputs/` and use `.work/` for temporary copies. The versioned [results directory](results/) contains a curated snapshot. Its [manifest](results/manifest.json) records source paths and SHA-256 checksums. Raw time series, logs, caches, private notes, credentials, and source submissions stay outside the published snapshot.

To preview an export from complete final outputs, including the merged Docker and validation batches, use a separate destination.

```bash
python -m analysis.export_results --input-dir outputs --output .local/results-preview
```

Running the exporter without `--output` replaces the managed `results/` snapshot. Review the selected files before publishing. The [exporter](export_results.py) checks completeness and rewrites Markdown links while preserving measurement files.

## Development and verification

Install the API dependencies in the virtual environment from the sample setup. The default test suite uses fixtures and selected published data. The frontend uses Node.js and npm.

```bash
python -m pip install -e '.[cloud-portal]'
python -m unittest discover -s tests -t .
npm ci --prefix portal
npm run typecheck --prefix portal
```

Set `CLOUD_TEST_DATABASE_URL` to a dedicated PostgreSQL test database to exercise persistent portal workflows. Set `PSI_SEMESTER_DOCKER=1` to enable real Docker integration tests. See the [cloud guide](docs/CLOUD_PORTAL_SK.md) for the local web, API, preparation worker, and runner setup.
