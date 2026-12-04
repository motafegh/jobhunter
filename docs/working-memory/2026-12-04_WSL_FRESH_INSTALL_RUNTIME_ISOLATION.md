# Fresh WSL installation and runtime isolation — 2026-12-04

**Status: PASS — bounded clean installation, local empty-state CLI/UI and isolation.** Exact tested published base `09f0950f5bfa00c201ba6f1df91b3e670fd2b486`; no semantic research, model or production qualification. Independent composition review remains open, live E3 HOLD, master 28/45 and frozen 47-cell denominator unchanged. Successor to the [public onboarding record](2026-12-04_PUBLIC_ONBOARDING_OFFLINE_REPRODUCIBILITY.md), which could not execute installed paths.

## Environment and isolation

Both Desktop Commander devices online; only the authorized WSL device used. Ubuntu 24.04, Linux 6.18.58.1-microsoft-standard-WSL2, Git 2.43.0, Python 3.12.3, pip 24.0, SQLite 3.45.1. New temporary directory beneath /tmp, mode-restrictive umask 077; new HOME, virtualenv (sys.prefix != sys.base_prefix), sanitized PATH/LANG and no inherited credentials, proxies, JOBHUNTER_* settings or user-site imports for runtime. No access to, fetch into, pull, switch or overwrite of the existing checkout. No reuse of its venv, local config, package cache or database. No host configuration changes or privileges.

Commands below use `$SCRATCH` as a placeholder for the owned temporary directory; paths are sanitized. Public GitHub repository only. Used `git clone --filter=blob:none --no-checkout --depth 1 --single-branch --branch main https://github.com/motafegh/jobhunter.git "$SCRATCH/checkout"` with isolated HOME, no global/system Git config and terminal prompting disabled. Verified HEAD equals base, partial-clone filter blob:none. Non-cone sparse checkout materialized only /src/, README.md, LICENSE, pyproject.toml, .gitignore, AGENTS.md, jobhunter.toml.example, docs/DEVELOPMENT_AND_LOCAL_SETUP.md, docs/demo/README.md; detached exact base. No corpus, review snapshots or runtime data directory checked out; no real records opened or queried. This qualifies the exact source/install slice, not a fully materialized repository.

`python3.12 -m venv "$SCRATCH/venv"` then from checkout `python -m pip install --no-input --timeout 15 --retries 1 -e '.[dev]'` with that venv, new HOME, PIP_CONFIG_FILE=/dev/null, PIP_DISABLE_PIP_VERSION_CHECK=1, bounded 180s. Normal repository dependency version constraints (not a lockfile); public package installation succeeded exit 0 in 82.19s. This is setup network access, not Jobinja/source acquisition. No new dependency declaration, credential or package-service setup. Editable jobhunter-local 0.1.0; `python -m pip check` exit 0, "No broken requirements found."

Exact installed inventory (pip list; recorded versions, not a new lock):
```json
{
  "Jinja2": "3.1.6",
  "MarkupSafe": "3.0.4",
  "Pygments": "2.21.0",
  "aiohappyeyeballs": "2.7.1",
  "aiohttp": "3.14.5",
  "aiosignal": "1.4.0",
  "annotated-doc": "0.0.7",
  "annotated-types": "0.8.0",
  "anyio": "4.14.2",
  "attrs": "26.1.0",
  "certifi": "2026.11.20",
  "charset-normalizer": "3.5.3",
  "click": "8.5.1",
  "distro": "1.9.0",
  "docstring_parser": "0.18.0",
  "fastapi": "0.165.1",
  "frozenlist": "1.8.0",
  "h11": "0.16.0",
  "httpcore": "1.0.9",
  "httpcore2": "2.18.0",
  "httpx": "0.29.0",
  "httpx2": "2.18.0",
  "idna": "3.21",
  "iniconfig": "2.3.1",
  "instructor": "1.18.0",
  "jiter": "0.18.0",
  "jobhunter-local": "0.1.0",
  "jsonschema": "4.26.0",
  "jsonschema-specifications": "2025.9.1",
  "markdown-it-py": "4.3.0",
  "mdurl": "0.1.2",
  "multidict": "7.2.1",
  "openai": "2.54.0",
  "opentelemetry-api": "1.45.3",
  "packaging": "26.4",
  "pip": "24.0",
  "pluggy": "1.7.0",
  "propcache": "0.5.4",
  "pydantic": "2.14.4",
  "pydantic_core": "2.50.5",
  "pytest": "8.4.2",
  "python-multipart": "0.0.34",
  "referencing": "0.37.0",
  "regex": "2026.12.2",
  "requests": "2.34.2",
  "rich": "15.0.0",
  "rpds-py": "2026.9.1",
  "ruff": "0.17.6",
  "shellingham": "1.5.4",
  "sniffio": "1.3.1",
  "starlette": "1.10.0",
  "tenacity": "9.2.1",
  "tqdm": "4.70.1",
  "truststore": "0.10.5",
  "typer": "0.29.3",
  "typing-inspection": "0.4.5",
  "typing_extensions": "4.16.0",
  "urllib3": "2.8.0",
  "uvicorn": "0.55.0",
  "yarl": "1.25.1"
}
```

## Actual runtime checks

Inspected exact launcher, GET handlers, WebRepository, storage, config and catalog paths first. Only the installed CLI and real Uvicorn app were exercised; no substituted upstream services or semantic mock. Runtime commands use temporary venv entrypoints, cwd checkout, sanitized environment. Qualification driver had 100s outer bound and 30s per ordinary command; actual exit 0 in 6.60s.

| Step | Executed result |
| --- | --- |
| `jobhunter --version` | 0.1.0, exit 0 |
| `jobhunter init --path config/local.toml` | exit 0; before init neither config nor data existed. Generated config + data/evidence dirs, no database; default translation disabled and auto-after-sync false |
| Scratch configuration | Kept generated config except absolute data, evidence and DB paths (runtime-a/blank.sqlite3) and model URL to a scratch-owned bound, **non-listening** loopback port; no model selected. Separate runtime-b with decoy TOML pointing to a non-SQLite text sentinel. No model connection test. |
| Actual Settings.load checks | Explicit config A overrides JOBHUNTER_CONFIG=B; no-arg settings load resolves B sentinel path without opening it. Field overrides JOBHUNTER_DATABASE_PATH/DATA_DIR/EVIDENCE_DIR win over explicit TOML, all scratch-only. |
| `jobhunter --config config/local.toml jobinja plan` | exit 0 with decoy JOBHUNTER_CONFIG; 40 searches, 40 planned pages, budget 40, max 40. No A database created by plan. |
| `jobhunter --config config/local.toml jobs list` | exit 0; A schema initialized, output exactly 0 jobs, 0 details available, 0 details missing, "No matching jobs." Before UI, job_postings/job_detail_versions/acquisition_runs all 0. SQLite integrity ok; foreign key check empty. |
| Same list with field overrides | Exit 0; created separate B/override-blank.sqlite3 with zero job_postings, integrity ok / FK empty, A SHA-256 unchanged, decoy text sentinel unchanged. |
| `jobhunter-app --config config/local.toml --host 127.0.0.1 --port 36011 --no-browser` | Selected unused port first, actual owned PID bound only IPv4 loopback by ss -H -ltnp. Explicit A config with decoy JOBHUNTER_CONFIG. Startup complete. |
| GET / and GET /jobs | Both HTTP 200; no POST, no browser automation or page screenshot. Dashboard discovered/detail/current parsed/English v2/English analysis all 0. No acquisition runs / browser operations. Jobs page "No jobs match the current filters." Both no-store, DENY and expected self-only CSP default. |
| CLI list during server | Exit 0, identical zero-job text. A count 0. |
| Shutdown | SIGINT to owned process, exit 0, app shutdown complete; process reaped, selected listener absent, no forced termination. |
| Final DB and paths | A job_postings, job_detail_versions, acquisition_runs, job_translation_artifacts and job_analysis_artifacts all 0; integrity ok, FK check empty. Decoy SHA unchanged, default checkout data DB absent, both scratch evidence dirs empty, no corpus/alternate export created. Disposable tracked Git status empty. |

Read-only in this record means GET and job listing, not a read-only SQLite connection for the app: schema initialization can create/update tables in the disposable DB. Direct post-check SQL used mode=ro on scratch DBs only. Config precedence is demonstrated by actual settings and CLI paths, not a security sandbox. No production config used. Runtime endpoint selection prevents contact with a real model service; source/inference commands not executed. No packet/syscall audit (strace unavailable); no claim of general egress enforcement or isolation against malicious code.

## Cleanup and disposition

After verifying QUALIFICATION_PASS and listener absence again, deleted exactly the owned temporary root (checkout, venv, HOME/cache, configs, blank DBs, sentinel, driver and logs); verified root absent. Local qualification driver and output digests before deletion: driver `e3e6b77a2138938660f7f3cce259c1eff08f4add291f25d708931f9de3ddbf6b`, output `91348b4cf1a476078b4bcc7648740144be60278b39a129147502f04f954e852c`. These identify observed temporary bytes, not retained replayable files; this sanitized record preserves results/commands. One inspection command tried an outdated module path (web/repository.py absent); resolved to web/queries.py before execution. No failed qualification command or reproduced onboarding gap. No code/test changes justified.

No full suite, corpus status (would read real manifest), corpus exports, frozen evaluator, live E3, comparative cells, semantic candidate or review package changes; no model/SDK/LM Studio, actual source acquisition, deployment, release/tag or workflow changes. No independent review or adoption. No claim of synchronization with existing checkout or actual populated runtime correctness, Windows-native browser behavior, other ports/configurations or full package compatibility. Documentation-only receipt/handoff commit uses [skip ci] to avoid launching the excluded normal full suite; no new CI result claimed.
