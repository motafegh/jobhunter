# JobHunter Development and Local Setup

**Status:** Current developer onboarding / local setup guide  
**Scope:** Fresh-clone setup, repository-safe inspection, local runtime configuration, optional LM Studio, optional Jobinja acquisition, and local-state boundaries.

This guide is for developers or technical reviewers who want to go beyond the repository-only demo and run JobHunter locally.

JobHunter is intentionally local-first. A useful fresh-clone evidence walkthrough does **not** require installing JobHunter, a database, LM Studio or live Jobinja access. Application installation and local runtime inspection are separate. See the [offline demo](demo/README.md); the existing fabricated evidence verifier needs Node.js 18+ only.

## 1. Choose the setup depth you need

| Path | Requirements | State and authority |
| --- | --- | --- |
| Fabricated [evidence walkthrough](demo/README.md) | Repository files, optional Node.js 18+ for verifier | No application installation, database, network acquisition or model; exposed candidate evidence only. |
| Repository public inspection | Repository files; installed CLI only if using corpus status | Committed real public projection; not SQLite, not automatically imported, not every job accepted. |
| New local developer runtime | Git, Python 3.12+, isolated environment | Own config/data paths; expected empty SQLite catalog when initialized. |
| Existing installation | Known config and database paths | Preserve existing history and review/currentness; no bootstrap or demo import. |
| Optional live intelligence workflow | Local LM Studio and/or authorized Jobinja access | Explicit separate operations; not required for setup or offline demo. |

Clone and install can require internet access to GitHub/package indexes unless checkout and dependencies are already available locally. Do not conflate an install/network failure with an inference or source failure. Do not execute live/model commands solely for onboarding.

---

## 2. Clone and create an isolated Python environment

```bash
git clone https://github.com/motafegh/jobhunter.git
cd jobhunter
python -m venv .venv
```

Activate the environment.

Linux/macOS/WSL:

```bash
source .venv/bin/activate
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install the project and development dependencies:

```bash
python -m pip install -e ".[dev]"
```

`.venv/` is ignored by Git.

The repository's normal CI uses the same editable development install on Python 3.12 and version constraints (not a fully locked dependency set), then dependency consistency, entrypoint smoke, linting and tests. The onboarding audit did not reinstall or rerun that workflow. See [verification record](working-memory/2026-12-04_PUBLIC_ONBOARDING_OFFLINE_REPRODUCIBILITY.md).

---

## 3. Create your own local configuration

Do not depend on another machine's LM Studio model identifiers or runtime choices.

In a fresh checkout, from the repository root, create an ignored developer configuration (do not use this as a reset command for an existing runtime):

```bash
jobhunter init --path config/local.toml
```

`config/local.*` is intentionally ignored by Git. The generated configuration starts with conservative defaults, including translation disabled; it writes the config and creates data/evidence directories, not populated SQLite. If the file exists, init refuses replacement unless explicitly forced: do not use `--force` in normal onboarding. Relative paths such as `data/jobhunter.sqlite3` are interpreted from the process working directory, not the config file's directory. Keep the repository root as the working directory. Check `JOBHUNTER_*` environment overrides first: they can override TOML data/model settings even when you pass an explicit config. For an existing installation, use the actual known config/data paths and skip initialization.

Use it explicitly:

```bash
jobhunter --config config/local.toml jobinja plan
jobhunter-app --config config/local.toml --no-browser
```

Or set the configuration path in your shell for the current session.

Linux/macOS/WSL:

```bash
export JOBHUNTER_CONFIG=config/local.toml
```

Windows PowerShell:

```powershell
$env:JOBHUNTER_CONFIG = "config/local.toml"
```

After that, commands that load normal settings may omit `--config`.

### About the root configuration files

- `jobhunter.toml.example` is the portable documented reference and may be copied to `config/local.toml`;
- the tracked root `jobhunter.toml` is explicitly a maintainer/runtime reference containing current machine/model selections for reproducibility;
- the tracked root config must not contain secrets and is **not** the recommended fresh-clone configuration;
- new developers should use their own ignored `config/local.toml` rather than inheriting machine-specific model selections.

### About `.env.example`

`.env.example` documents supported environment-variable names. JobHunter does not silently require a dotenv file for normal operation. If you use environment overrides, export them through your shell/process environment and keep real secrets in ignored local state.

---

## 4. Verify the deterministic baseline

After installation, run from the repository root against **your own new or explicitly selected local state**:

```bash
jobhunter --version
python -m pip check
jobhunter --config config/local.toml jobinja plan
jobhunter --config config/local.toml jobs list
```

The plan prints "Effective Jobinja search plan" and bounded request counts; it does not acquire sources. `jobs list` initializes local SQLite schema if necessary and reads local jobs. For an empty newly initialized database, the expected shape is:

```text
Local jobs shown: 0
Details available: 0
Details missing: 0
No matching jobs.
```

The original onboarding audit statically traced this output. A later [disposable WSL qualification](working-memory/2026-12-04_WSL_FRESH_INSTALL_RUNTIME_ISOLATION.md) executed the installed CLI and loopback app at exact published source with scratch-only blank state and verified this output. In an existing installation, counts depend on the selected database and list filters; do not assume zero. These commands do not call Jobinja or LM Studio. `doctor` is a model-aware preflight, not part of this baseline.

Separately, `jobhunter-corpus status` reads the repository manifest without loading runtime settings or querying SQLite; use its current counts instead of dated README counts. Corpus export/verify use SQLite and are not necessary for this path. The [fabricated walkthrough](demo/README.md) is the recommended first check when you have no application installation or local state.

For an already installed checkout, the ordinary developer quality gates are `python -m pip check`, `ruff check .`, `pytest` and `pytest -W error`. The latter treats warnings as failures. Full-suite runs cover more than the fabricated onboarding example; do not run them just to inspect the package or on a task with narrower evidence permissions. See section 12 for development changes.

---

## 5. Launch the browser without LM Studio

```bash
jobhunter-app --config config/local.toml
```

Default address:

```text
http://127.0.0.1:8765/
```

The launcher binds to loopback by default and refuses non-loopback binding unless `--allow-network` is explicitly supplied.

A new local database may be empty (or initially absent until a local read/startup initializes it). That is valid. Browser startup selects the configured runtime; it does not seed it with the committed `corpus/` or the development fixtures. For an existing installation, use its own known config and data paths. No browser startup or screenshot was executed in the original onboarding audit. The later [WSL qualification](working-memory/2026-12-04_WSL_FRESH_INSTALL_RUNTIME_ISOLATION.md) verified actual loopback startup, GET empty-state pages and clean shutdown; it did not capture screenshots or use a populated runtime.

Useful launcher options:

```bash
jobhunter-app --help
jobhunter-app --config config/local.toml --no-browser
```

Linux desktop integration is optional:

```bash
jobhunter-app --config config/local.toml --install-desktop
```

See [`LOCAL_WEB_APP.md`](LOCAL_WEB_APP.md) for the browser architecture, security boundary, and screen behavior.

---

## 6. Local runtime files and Git boundaries

Normal local operation creates machine-local state under the configured data paths, typically:

```text
data/
├── jobhunter.sqlite3
├── jobhunter.sqlite3-wal / -shm   # SQLite may create these
└── evidence/
```

The repository ignores:

- `data/`;
- SQLite/database files and WAL/SHM companions;
- `.env` and local environment files;
- `config/local.*`;
- virtual environments;
- logs, exports, backups, local models, and common temporary/editor files.

Do not commit private/personal runtime data, credentials, raw model protocol history, or machine-local evidence paths. See [`../SECURITY.md`](../SECURITY.md) for the repository security/reporting boundary.

### Important: public-corpus synchronization

The installed `jobhunter` command refreshes a public projection after supported durable mutations. Browser mutations use the same post-success projection boundary. When the resolved database path is the canonical `data/jobhunter.sqlite3` relative to the working directory, the automatic destination is tracked `corpus/`. Alternate databases export to their resolved database parent's `public-corpus/`; databases sharing a parent share that destination. Use distinct parents for isolated state if you later authorize mutations. An explicit `jobhunter-corpus export --output-dir ...` selects its own destination; it is not read-only and can prune or replace output. Never export to tracked `corpus/` from an empty or unrelated database just to try the application.

Therefore, after live/local mutating work, check:

```bash
git status --short
```

A changed `corpus/` is not automatically an error. It means your durable repository-safe public JobHunter state produced a different repository-safe projection. Commit those changes only when publishing that public project state is intentional.

The runtime SQLite database remains the operational authority; `corpus/` remains a deterministic public projection.

For fabricated populated developer checks, the public-corpus storage fixtures are export-focused, not a fully validated UI seed. At the [populated lifecycle qualification](working-memory/2026-12-04_WSL_FABRICATED_POPULATED_LIFECYCLE.md), the legacy fixture provider identifier did not match the current configured translation read path and its sparse analysis omitted the responsibilities array used by the job page. Scratch-only adaptations resolved these for lineage testing; do not treat fixture acceptance as model validation or silently use the fixtures as a production seed. Compare all isolated runtime files, including SQLite WAL/SHM, when claiming byte isolation.

The successor [artifact compatibility qualification](working-memory/2026-12-04_WSL_OFFLINE_ARTIFACT_COMPATIBILITY.md) aligns the existing export fixture with deterministic v2 projection integrity and validated qualification-only P1.6 root arrays. Bare provider and sparse analysis remain explicit negative controls, not supported producer output. A stored source-current v2 artifact can differ from configured-current readiness after a model selection change; dashboard and corpus counts are not proof that the configured review path is ready. Preserve the exact provider/model/dependency gate.

The [read-surface currentness qualification](working-memory/2026-12-04_WSL_READ_SURFACE_CURRENTNESS.md) makes these separate scopes explicit: dashboard/catalog inventory and `translations status/show` describe stored latest-source artifacts; `jobhunter report` and `/report` expose configured dependency readiness and action queues. A stored v2 artifact can become unavailable under a model-only change and recover under restoration without a rewrite; public export selection stays source/schema/dependency-based. A source revision instead makes the old derivatives non-current and requires an explicit refreshed public export. Neither aggregate inventory nor manifest verification certifies configured processing readiness.

### Rehearsing an existing populated installation upgrade

The [offline upgrade and recovery qualification](working-memory/2026-12-04_WSL_POPULATED_UPGRADE_RECOVERY.md) tested exact prior 3c48515 and reporting target 9b5d437 using disposable fabricated state. An ordinary local read can initialize missing schema objects; it is not guaranteed to be a byte-preserving file operation. For a separately authorized upgrade rehearsal, stop writers and confirm shutdown, preserve prior code revision/dependency environment/config and evidence, and create a consistent SQLite backup to a new path using the SQLite backup API. Do not copy only the main file of a running WAL database, delete WAL/SHM, or use `immutable=1` to bypass a live database's sidecars. Verify backup integrity, foreign keys, schema/row identities and file inventory; a backup can change the destination schema cookie without changing schema definitions. Keep the prior snapshot untouched, open a separate copy with an explicitly rebased scratch config under the new version, and compare configured reads and an explicit scratch export. Recovery means opening another copy of that prior snapshot with the prior code/dependencies, not downgrading an upgraded database in place. Never use `init --force` to open an existing runtime. The rehearsal did not establish arbitrary older-schema, crash/concurrent-WAL, or real raw-evidence relocation compatibility and is not permission to change a live checkout or database.

---

## 7. Optional LM Studio setup

LM Studio is needed only for local model-backed workflows such as translation and semantic/reasoning generation.

1. Start LM Studio's OpenAI-compatible local server.
2. Load the model(s) you intend to use.
3. Edit `config/local.toml` with the actual local URL/model identifiers.
4. Keep the URL on loopback for normal local use.

Typical local endpoint:

```text
http://127.0.0.1:1234/v1
```

Inspect exact visible model identifiers:

```bash
jobhunter --config config/local.toml translations models
```

Run environment/model health checks:

```bash
jobhunter --config config/local.toml doctor
```

When you deliberately want a small structured-inference check:

```bash
jobhunter --config config/local.toml doctor --smoke
```

`doctor` is an LM Studio-aware preflight, so an unavailable LM Studio server is expected to fail that check. It is **not** required for the deterministic developer baseline.

For translation, set appropriate model configuration and enable it intentionally:

```toml
translation_enabled = true
translation_provider = "lm-studio"
```

Do not enable automatic translation-after-sync merely to make setup look complete. Validate a small real translation sample first.

See [`TRANSLATION_AND_ENGLISH_CORPUS.md`](TRANSLATION_AND_ENGLISH_CORPUS.md) for model selection, translation authority, integrity checks, and recovery behavior.

---

## 8. Optional live Jobinja acquisition

Search planning is offline:

```bash
jobhunter --config config/local.toml jobinja catalog
jobhunter --config config/local.toml jobinja plan
```

Live acquisition begins only when you run acquisition commands such as:

```bash
jobhunter --config config/local.toml jobinja discover
jobhunter --config config/local.toml jobinja sync
jobhunter --config config/local.toml jobinja fetch <job-id>
```

For a first live experiment, keep bounds small and inspect the plan before acquisition. The configured request/page/batch limits exist to prevent unbounded source access.

Source acquisition remains useful independently of LM Studio. A network/model failure must not be interpreted as a package-installation failure.

See [`ACQUISITION_OPERATIONS.md`](ACQUISITION_OPERATIONS.md) for the full bounded operational workflow and failure semantics.

---

## 9. Useful command map

Repository/public inspection (separate commands: corpus manifest and fabricated evidence; the second does not require JobHunter installation):

```bash
jobhunter-corpus status
node docs/review/2026-12-04-semantic-composition/dry-run/verify.mjs
```

Local source/job inspection:

```bash
jobhunter --config config/local.toml jobs list
jobhunter --config config/local.toml jobs show <job-id>
jobhunter --config config/local.toml jobs audit
```

Model/translation inspection:

```bash
jobhunter --config config/local.toml translations status
jobhunter --config config/local.toml translations models
```

Semantic/reasoning work is intentionally explicit:

```bash
jobhunter --config config/local.toml jobs analyze <job-id>
jobhunter --config config/local.toml jobs review-analysis <job-id> status
jobhunter --config config/local.toml jobs capability <job-id>
jobhunter-work --help
jobhunter-registry --help
```

Use `--help` on an entrypoint/subcommand before assuming options from older project history.

---

## 10. What a fresh clone does not contain

A clone does not contain the maintainer's operational state:

- local SQLite history;
- raw local evidence files;
- LM Studio model files;
- private/personal career evidence;
- local secrets or tokens;
- uncommitted review notes/logs.

It **does** contain:

- application source and tests;
- current public documentation;
- deterministic public corpus projection;
- selected repository-safe review snapshots;
- portable configuration examples;
- the tracked maintainer/runtime config reference (model identifiers/URL choices, no secrets);
- CI definition and engineering history.

This distinction is intentional. Reproducibility does not mean publishing private runtime state.

---

## 11. Troubleshooting by layer

### Install/import failure

Check:

```bash
python --version
python -m pip install -e ".[dev]"
python -m pip check
```

JobHunter requires Python 3.12+. A clone/install needs available dependencies; the separate fabricated Node verifier does not.

### Configuration failure

Use an explicit known local config:

```bash
jobhunter --config config/local.toml jobinja plan
```

Do not diagnose model/network services until settings load cleanly.

### Empty browser/catalog

A fresh local SQLite database is expected to be empty until deliberately populated. Verify the selected config and data path if an existing installation unexpectedly appears empty. Use the [fabricated demo](demo/README.md) for the safe first-reader walkthrough or the [public corpus](../corpus/README.md) for separate read-only inspection; neither is an import.

### LM Studio failure

Verify the server and exact model IDs:

```bash
jobhunter --config config/local.toml translations models
jobhunter --config config/local.toml doctor
```

### Jobinja failure

First confirm that offline planning works, then use the bounded acquisition
runbook. Keep access/challenge/network failures distinct from legitimate
vacancy state.

**Proxy-routing diagnostic (November 2026):** JobHunter's Jobinja client
previously inherited HTTP_PROXY / HTTPS_PROXY from WSL, which silently routed
the source through the Windows-side VeePN listener at 127.0.0.1:8080. That
proxy route returned ArvanCloud HTTP 403, while a standard direct request with
the same JobHunter user agent returned HTTP 200 and valid search HTML.

Current source configuration defaults to **direct HTTPS**:
jobinja_use_env_proxy = false. Explicitly set it to true only when you
intentionally need and are authorized to use the environment proxy. You can
also set JOBHUNTER_JOBINJA_USE_ENV_PROXY=true (or false) to override local
configuration for a specific session. This applies only to the Jobinja source
client; do not disable the machine's VPN or change proxy routing for other
apps to troubleshoot this integration. Continue respecting source denials and
stop on CAPTCHA/challenge pages. The diagnosis and real acquisition test are
recorded in the dated Jobinja proxy-routing repair record.

---

## 12. Development quality gate

Before sharing a code change:

```bash
python -m pip check
ruff check .
pytest
pytest -W error
```

For changes that affect installed CLI/browser onboarding, also exercise the relevant installed entrypoint or rely on the equivalent CI smoke when it covers the exact path.

Do not add a task runner, container stack, frontend build system, or service orchestration layer merely to wrap these already-short commands. Add infrastructure only when the project has a demonstrated need for it.
