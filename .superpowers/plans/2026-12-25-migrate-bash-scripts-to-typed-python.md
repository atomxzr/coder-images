# Migrate Bash Scripts to a Typed Python CLI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `subagent-driven-development` or `executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the six Bash scripts with a typed Python 3.12+ CLI that preserves the current image build, publish, latest-tag, version, and release behavior on Windows, Linux, and macOS.

**Architecture:** A standard-library-only `coder_images` package at the repository root exposes one argparse CLI with `version`, `build`, `publish`, `latest`, and `release` subcommands. A small `Runner` abstraction centralizes external `docker`/`git` calls, dry-run output, and failure handling so the operations are unit-testable. `uv` manages development-only checks: pytest, mypy, and ruff.

**Tech Stack:** Python 3.12+, argparse, pathlib, subprocess, dataclasses, typing, pytest, mypy, ruff, uv, GitHub Actions.

**Spec:** This document's Design section (inline; no separate spec file, per the repository plan convention in `AGENTS.md`).

## Design

### Intent and goals

The current scripts require Bash and are harder to test and debug. Replace them with one typed Python CLI that runs on the Python versions available on Windows, Linux, and macOS while keeping existing behavior.

- Preserve the command flags, environment variables, defaults, dry-run semantics, tag formats, labels, and stdout/stderr split of the Bash scripts.
- Keep runtime dependencies to the Python standard library.
- Remove the six `.sh` files and update every documented or automated invocation.
- Use `pytest`, `mypy --strict`, and `ruff` as development checks managed by `uv`.
- Support Python 3.12 and newer; CI tests 3.12 and 3.15.

### Non-goals

- Do not change image definitions, Dockerfiles, image discovery rules, tag formats, or registry behavior.
- Do not add publishing features, configuration files, or runtime packages.
- Do not commit, merge, push, or create a worktree during implementation.
- Do not run a real Docker build as part of this task. Dry-run CLI checks and mocked command tests cover command construction.

### Approaches considered

1. **Typed package with standard-library runtime and uv-managed checks (chosen).** Keeps runtime portable, gives clear module boundaries, and enforces tests and static types.
2. **Single typed Python file with stdlib `unittest`.** Fewer files, but one large file and no enforced type-check gate.
3. **Typed package with Typer/Rich runtime dependencies.** Nicer help output, but adds install steps and runtime dependencies.

The user chose approach 1, a single subcommand CLI, and Python 3.12+ with CI coverage for 3.12 and 3.15.

### Command mapping

| Current script | New invocation |
| --- | --- |
| `bash scripts/version.sh` | `python -m coder_images version` |
| `bash scripts/build.sh` | `python -m coder_images build` |
| `bash scripts/publish.sh` | `python -m coder_images publish` |
| `bash scripts/latest.sh` | `python -m coder_images latest` |
| `bash scripts/release.sh` | `python -m coder_images release` |

The package also exposes the console script `coder-images` through `pyproject.toml`.

### Behavior details

- `repo_root()` returns the directory containing the `coder_images` package. The CLI accepts an optional root override internally for tests.
- All logging goes to stderr; `version` writes only the version string to stdout.
- `CommandRunner` centralizes `require`, visible command execution, dry-run printing, quiet queries, and nonzero exit handling. `query` runs read-only lookups even during dry-run, matching the Bash scripts' git lookups.
- `release` checks the git repository and tag before writing `RELEASE`. It writes LF line endings, skips the commit when the cached diff is empty, and still stages/commits/tags only outside dry-run. The tag command prints under dry-run and is not executed.
- Image selection preserves the given order and duplicates. Explicit image paths must resolve inside the repository and contain a `Dockerfile`.
- `publish` never logs or prints the registry token. It uses `GHCR_TOKEN`, then `GITHUB_TOKEN`; an empty value falls back to the existing Docker login. User selection is `GHCR_USER`, then `GITHUB_ACTOR`, then `token`.
- Errors print `error: <message>` to stderr and return nonzero without a traceback. A failed external command returns its exit code when available.

## Global Constraints

- Python `>=3.12`, tested locally on 3.15.2 and in CI on 3.12 and 3.15.
- Runtime dependencies: none outside the standard library.
- Development dependencies: `pytest`, `mypy`, and `ruff` in the `dev` dependency group; `uv.lock` is committed.
- Run all commands from the repository root. Stay inside the repository; temporary test files must remain inside it (`pytest` basetemp `.pytest-tmp/`).
- Remove all Bash scripts and Bash invocations of them.
- Do not edit `.agents/skills/` or `skills-lock.json`.
- Do not commit, merge, or push at any task boundary. Each task ends with its tests and checks passing.
- Preserve all existing CLI flags, short flags, environment variables, default values, and dry-run behavior.

## Review Focus

- Paths containing spaces or Windows separators must survive command construction and file checks unchanged.
- Registry tokens must never appear in logs, dry-run output, or errors; empty token variables must fall back correctly.
- Missing `docker`/`git` and failing subprocesses must produce a clear stderr error and nonzero exit, not a traceback.
- Image selection must ignore hidden and non-image directories, reject names resolving outside the repository, preserve order/duplicates, and reject missing `Dockerfile`s before running Docker.
- `release --dry-run` must not modify `RELEASE`, the git index, or tags; an existing tag must fail before writing; unchanged `RELEASE` must skip the commit.

---

### Task 1: Project scaffold and versioning core

**Files:**
- Create: `pyproject.toml`
- Create: `coder_images/__init__.py`
- Create: `coder_images/errors.py`
- Create: `coder_images/versioning.py`
- Create: `tests/__init__.py`
- Create: `tests/test_versioning.py`
- Modify: `.gitignore`
- Generate: `uv.lock`

**Interfaces:**
- Produces `CoderImagesError(Exception)` and `CommandFailedError(CoderImagesError)` with `command: Sequence[str]` and `returncode: int`.
- Produces `parse_release_number(value: str) -> int`, `read_release_number(root: Path, override: str | None = None) -> int`, `current_version(release: int, now: datetime | None = None) -> str`, `validate_version(version: str) -> None`, and `month_of(version: str) -> str`.
- `pyproject.toml` defines distribution `coder-images`, package `coder_images`, console entry point `coder-images = "coder_images.cli:main"`, dependency group `dev = ["mypy>=1.15", "pytest>=8.4", "ruff>=0.11"]`, editable setuptools build, pytest `addopts = "--basetemp=.pytest-tmp"` and `testpaths = ["tests"]`, mypy `strict = true` with `python_version = "3.12"`, and ruff `target-version = "py312"` with `line-length = 100`.

- [ ] **Step 1: Extend `.gitignore`**

Add `.venv/`, `.pytest-tmp/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `__pycache__/`, and `*.egg-info/`.

- [ ] **Step 2: Create the minimal package and project files**

Create `pyproject.toml`, `coder_images/__init__.py`, and `tests/__init__.py`. `__init__.py` stays empty. The package must import so `uv` can install the editable project.

- [ ] **Step 3: Create and activate the development environment**

Run: `uv lock && uv sync --group dev`
Expected: `uv.lock` is created and `.venv` contains pytest, mypy, ruff, and the editable package.

- [ ] **Step 4: Write failing versioning tests**

Create `tests/test_versioning.py` with these cases:

- `test_read_release_number_reads_trimmed_file`: `RELEASE` contains `" 4 \n"`; result is `4`.
- `test_read_release_number_override_wins`: `RELEASE` contains `"4\n"` and override `"7"`; result is `7`.
- `test_read_release_number_empty_or_missing_is_zero`: missing `RELEASE` and empty `RELEASE` both return `0`.
- `test_read_release_number_rejects_non_numeric`: override `"x"` raises `CoderImagesError` with message `release must be a number, got 'x'`.
- `test_current_version_formats_utc`: release `0` with `datetime(2026, 11, 19, 22, 41, tzinfo=timezone.utc)` returns `0.26.11.19.2241`.
- `test_validate_version_accepts_and_rejects`: `0.26.11.19.2241` passes; `0.26.11.2241` raises `invalid version '0.26.11.2241' (expected R.YY.MM.DD.HHMM)`.
- `test_month_of`: `0.26.11.19.2241` returns `0.26.11`; `0.26` raises `invalid version '0.26'`.

Run: `uv run pytest tests/test_versioning.py -q`
Expected: FAIL because the versioning module and functions do not exist yet.

- [ ] **Step 5: Implement errors and versioning**

Implement `errors.py` and `versioning.py` against the tests. Use ASCII digit validation (`[0-9]+`) to match the Bash regex. Treat `None` or `""` as no release override. Strip all whitespace from `RELEASE`; default a missing or empty file to `0`. Reject fewer than three dot-separated version components in `month_of`.

Run: `uv run pytest tests/test_versioning.py -q`
Expected: PASS.

- [ ] **Step 6: Run checks and format**

Run: `uv run ruff format .`, then `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy coder_images tests`.
Expected: all pass.

---

### Task 2: Command runner and project/image helpers

**Files:**
- Create: `coder_images/runner.py`
- Create: `coder_images/project.py`
- Create: `tests/fakes.py`
- Create: `tests/test_runner.py`
- Create: `tests/test_project.py`

**Interfaces:**
- Produces `Runner` Protocol with `dry_run: bool`, `info(message: str) -> None`, `require(executable: str) -> None`, `run(args: Sequence[str], *, stdin: str | None = None) -> None`, and `query(args: Sequence[str]) -> subprocess.CompletedProcess[str]`.
- Produces `CommandRunner(*, dry_run: bool = False, stderr: TextIO | None = None)`.
- Produces `repo_root() -> Path`, `origin_url(root: Path, *, runner: Runner) -> str | None`, `image_repo(root: Path, *, runner: Runner, env: Mapping[str, str], repo: str | None = None) -> str`, `list_images(root: Path) -> list[str]`, and `collect_images(root: Path, wanted: Sequence[str] = ()) -> list[str]`.
- `FakeRunner` in `tests/fakes.py` records `dry_run`, `info_messages`, `required`, `run_calls` as `(args, stdin)`, and `query_calls`; supports `missing: set[str]` and `set_query(args_sequence, *, returncode=0, stdout="", stderr="")`.

- [ ] **Step 1: Write failing runner and project tests**

`tests/test_runner.py` must cover:

- `test_dry_run_prints_and_does_not_execute`: a dry-run `run(["docker", "build", "hello world"])` writes a line starting with `+` containing the command to the injected stderr and does not launch it.
- `test_run_raises_with_exit_code`: running `[sys.executable, "-c", "import sys; sys.exit(3)"]` raises `CommandFailedError` with `returncode == 3`.
- `test_require_missing_executable`: `require("definitely-not-a-real-binary")` raises `CoderImagesError("missing command: definitely-not-a-real-binary")`.
- `test_query_captures_stdout`: querying `[sys.executable, "-c", "print('ok')"]` returns code `0` and stdout `"ok\n"`.

`tests/test_project.py` must cover:

- `origin_url` for remotes `git@github.com:Owner/Repo.git`, `https://github.com/Owner/Repo.git`, and `ssh://git@github.com/Owner/Repo.git` all return `https://github.com/Owner/Repo`; a failed remote query returns `None`.
- `image_repo` returns an explicit `repo` argument unchanged, then nonempty `IMAGE_REPO` unchanged, and otherwise returns lowercase `ghcr.io/...` derived from origin; missing origin raises `no origin remote; set IMAGE_REPO=ghcr.io/<owner>/<repo>`.
- `list_images` finds only immediate non-hidden directories containing a `Dockerfile`, sorted by name; ignore files, hidden dirs, and dirs without a Dockerfile.
- `collect_images` returns all images for empty input, preserves explicit order and duplicates, accepts a directory name with spaces, raises `no Dockerfile in missing/`, raises `no images found`, and rejects `../escape` with `image path must stay inside the repository: ../escape` before checking for a Dockerfile.

Run: `uv run pytest tests/test_runner.py tests/test_project.py -q`
Expected: FAIL because the modules and fake do not exist.

- [ ] **Step 2: Implement `runner.py`, `project.py`, and `tests/fakes.py`**

`CommandRunner.run` uses `subprocess.run(list(args), stdin input via input=stdin, text=True, check=False)` without a shell and raises `CommandFailedError` on nonzero exit. `query` captures output and turns `FileNotFoundError` into `CoderImagesError("missing command: <name>")`. `origin_url` mirrors the Bash prefix/suffix stripping order. Resolve explicit and discovered image directories with `Path.resolve()` and require them to remain inside the resolved repository root.

Run: `uv run pytest tests/test_runner.py tests/test_project.py -q`
Expected: PASS.

- [ ] **Step 3: Run checks and format**

Run: `uv run ruff format .`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy coder_images tests`.
Expected: all pass.

---

### Task 3: Build and latest image operations

**Files:**
- Create: `coder_images/build.py`
- Create: `coder_images/latest.py`
- Create: `tests/test_build.py`
- Create: `tests/test_latest.py`

**Interfaces:**
- Produces `build_images(root: Path, *, images: Sequence[str], version: str, runner: Runner, platform: str = "linux/amd64", pull: bool = False, no_cache: bool = False) -> None`.
- Produces `point_latest(root: Path, *, images: Sequence[str], version: str, env: Mapping[str, str], runner: Runner, repo: str | None = None) -> None`.

- [ ] **Step 1: Write failing build and latest tests**

`tests/test_build.py` must cover:

- Default `build_images` for `base` with version `0.26.11.19.2241` records `require("docker")`, info `build base:0.26.11.19.2241 (linux/amd64)`, and exactly:
  `["docker", "buildx", "build", "--load", "--platform", "linux/amd64", "--file", str(root / "base" / "Dockerfile"), "--tag", "base:0.26.11.19.2241", str(root / "base")]`.
- `pull=True`, `no_cache=True`, and `platform="linux/amd64,linux/arm64"` produce `--pull` then `--no-cache` before the build context.
- Explicit images preserve order and emit one build call per image; an image directory named `my image` works with the path kept as one argument.
- Invalid version raises `CoderImagesError`; missing image raises before any run call; missing `docker` aborts; `../outside` aborts.

`tests/test_latest.py` must cover:

- `point_latest` with repo `ghcr.io/atomxzr/coder-images` and version `0.26.11.19.2241` records info `latest ghcr.io/atomxzr/coder-images:base-latest -> base-0.26.11` and exactly:
  `["docker", "buildx", "imagetools", "create", "--tag", "ghcr.io/atomxzr/coder-images:base-latest", "ghcr.io/atomxzr/coder-images:base-0.26.11"]`.
- `IMAGE_REPO` is used when `repo` is `None`; invalid version raises; missing Docker aborts.

Run: `uv run pytest tests/test_build.py tests/test_latest.py -q`
Expected: FAIL because the modules do not exist.

- [ ] **Step 2: Implement `build.py` and `latest.py`**

Both call `runner.require("docker")`, validate the version, resolve image names, and issue commands in the shell's original order. `build` calls `runner.info` before each run; `latest` uses the current month tag. Do not add shell execution.

Run: `uv run pytest tests/test_build.py tests/test_latest.py -q`
Expected: PASS.

- [ ] **Step 3: Run checks and format**

Run: `uv run ruff format .`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy coder_images tests`.
Expected: all pass.

---

### Task 4: Publish operation

**Files:**
- Create: `coder_images/publish.py`
- Create: `tests/test_publish.py`

**Interfaces:**
- Produces `publish_images(root: Path, *, images: Sequence[str], version: str, env: Mapping[str, str], runner: Runner, platform: str = "linux/amd64", kind: str | None = None, repo: str | None = None, now: datetime | None = None) -> None`.
- Consumes `image_repo`, `origin_url`, `collect_images`, `CommandRunner`/`FakeRunner`, `validate_version`, and `month_of`.

- [ ] **Step 1: Write failing publish tests**

Cover these cases with `now=datetime(2026, 11, 19, 22, 41, tzinfo=timezone.utc)` and query results keyed by command:

- With `GHCR_TOKEN="secret"` and `GHCR_USER="alice"`: first `run` call is `docker login ghcr.io -u alice --password-stdin` with stdin exactly `"secret"`; `"secret"` appears in no info message; build-push labels include version, short revision, UTC creation time, and source URL; tags include immutable version, month, and requested kind.
- With only `GITHUB_TOKEN` and `GITHUB_ACTOR`: login uses that token and actor; missing `GHCR_USER`/`GITHUB_ACTOR` falls back to user `token`.
- With no token: no login run call and info `no GHCR_TOKEN or GITHUB_TOKEN set; using the existing docker login`.
- `kind=""` adds no kind tag; missing origin omits the `org.opencontainers.image.source` label; failing revision lookup uses `unknown`.
- Invalid version and missing Docker/image fail with `CoderImagesError`; tag order is version, month, optional kind; build command order is `--push`, `--platform`, `--file`, version/revision/created labels, optional source label, then `--tag` entries, then context.

Run: `uv run pytest tests/test_publish.py -q`
Expected: FAIL because the module does not exist.

- [ ] **Step 2: Implement `publish.py`**

Follow the Bash flow: require Docker, validate version, compute month, resolve repo, collect images, log in, resolve revision and source, then emit info and run one buildx command per image. Pass the token only through `Runner.run(..., stdin=token)`. Format the timestamp as `%Y-%m-%dT%H:%M:%SZ`.

Run: `uv run pytest tests/test_publish.py -q`
Expected: PASS.

- [ ] **Step 3: Run checks and format**

Run: `uv run ruff format .`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy coder_images tests`.
Expected: all pass.

---

### Task 5: Release operation

**Files:**
- Create: `coder_images/release.py`
- Create: `tests/test_release.py`

**Interfaces:**
- Produces `release(root: Path, *, release_number: int, runner: Runner, kind: str = "release", image: str = "all", message: str | None = None, changelog: Path | None = None, no_commit: bool = False, version: str | None = None) -> None`.
- Consumes `Runner.query`, `Runner.run`, `Runner.dry_run`, `Runner.info`, and `current_version`.

- [ ] **Step 1: Write failing release tests**

Cover with query responses for `rev-parse --git-dir` (success), tag verify (exit `1` unless testing existing tag), and cached diff (exit `1` when changed, `0` when unchanged):

- Default release writes `1\n` to `RELEASE` with LF newline, logs `release 1 -> 0.26.11.19.2241`, then runs git add, git commit `-m "release 1" -- RELEASE`, and annotated tag `release/1` with subject `release-tag(release, all, 0.26.11.19.2241)`.
- `message="CHANGELOG:\n\n- add tmux"` adds a second `-m` with the exact body; a changelog file's trailing CR/LF is stripped; both `message` and `changelog` raise.
- `no_commit=True` skips only add/commit and still creates the tag.
- Unchanged cached diff skips commit; existing tag raises `tag release/1 already exists` before writing; non-git directory raises `not a git repository`.
- `runner.dry_run=True` leaves `RELEASE` untouched, emits `would write 1 to <root>/RELEASE`, records the tag command for dry-run output, and performs no add/commit.

Run: `uv run pytest tests/test_release.py -q`
Expected: FAIL because the module does not exist.

- [ ] **Step 2: Implement `release.py`**

Check the repository and existing tag first. Resolve the version with `current_version(release_number)` when `version` is `None` or empty. Write `RELEASE` using `newline="\n"` and UTF-8 only outside dry-run. Stage and commit only when the repository is real, not dry-run, and `no_commit` is false. Use the annotated two-`-m` form for a body and one `-m` without one. Run the git arguments as lists.

Run: `uv run pytest tests/test_release.py -q`
Expected: PASS.

- [ ] **Step 3: Run checks and format**

Run: `uv run ruff format .`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy coder_images tests`.
Expected: all pass.

---

### Task 6: CLI entry point

**Files:**
- Create: `coder_images/cli.py`
- Create: `coder_images/__main__.py`
- Create: `tests/test_cli.py`

**Interfaces:**
- Produces `build_parser() -> argparse.ArgumentParser` and `main(argv: Sequence[str] | None = None, *, root: Path | None = None, env: Mapping[str, str] | None = None) -> int`.
- `__main__.py` executes `raise SystemExit(main())`.
- Conflict errors raise `CoderImagesError`; `main` catches `CommandFailedError` and `CoderImagesError` and prints `error: ...` to stderr.

- [ ] **Step 1: Write failing CLI tests**

Cover:

- Parser maps each subcommand's short/long flags and defaults: build/publish platform `linux/amd64`, release kind `release` and image `all`, `-V` to version, `-r` to release, `-t` to kind, positional image lists including after `--`.
- `main(["version", "-r", "7"], root=root, env={})` prints the version through a monkeypatched `current_version` and returns `0`; stdout contains only the version.
- Each build/publish/latest/release dispatch passes parsed values to the operation functions; monkeypatch those functions and assert the captured kwargs.
- An operation raising `CoderImagesError("boom")` prints `error: boom\n` to stderr and returns `1`; `CommandFailedError` returns the command exit code (`7` in the test) and prints the error.
- Invalid `release -r abc` returns `1` with the release-number error.
- Calling `main(["--help"])` raises `SystemExit(0)`.

Run: `uv run pytest tests/test_cli.py -q`
Expected: FAIL because the CLI module does not exist.

- [ ] **Step 2: Implement `cli.py` and `__main__.py`**

Add subparsers for `version`, `build`, `publish`, `latest`, and `release` with the existing options and defaults. Resolve the version with `args.version or current_version(read_release_number(root, args.release))` for build/publish/latest; pass `version=None` to release when `-V` is absent. Use the package root by default and accept injected `root`/`env` for tests. Create `CommandRunner(dry_run=args.dry_run)` for commands that have a dry-run flag.

Run: `uv run pytest tests/test_cli.py -q`
Expected: PASS.

- [ ] **Step 3: Run the full Python quality gate**

Run: `uv run pytest`, `uv run mypy coder_images tests`, `uv run ruff check .`, and `uv run ruff format --check .`.
Expected: all pass.

---

### Task 7: Switch documentation, workflow, and quality gate; remove Bash

**Files:**
- Create: `.github/workflows/ci.yml`
- Modify: `.github/workflows/publish.yml`
- Modify: `README.md`
- Modify: `AGENTS.md`
- Modify: `.gitattributes`
- Delete: `scripts/lib.sh`, `scripts/version.sh`, `scripts/build.sh`, `scripts/publish.sh`, `scripts/latest.sh`, `scripts/release.sh`

**Interfaces:**
- Workflow commands invoke `python -m coder_images <subcommand>`.
- README documents Python 3.12+, `uv`, the new commands, and the new quality gate.
- `AGENTS.md` quality gate names the Python checks.

- [ ] **Step 1: Add the CI checks workflow**

Create `.github/workflows/ci.yml` triggered on pushes to `main`, pulls requests, and manual dispatch. Use a matrix of Python `3.12` and `3.15`. Install Python with `actions/setup-python@v5`, install `uv` with `python -m pip install uv`, then run `uv sync --locked --group dev --python ${{ matrix.python-version }}` and the four quality-gate commands. Do not install anything outside `uv`'s normal environment handling.

- [ ] **Step 2: Migrate the publish workflow**

Add `actions/setup-python@v5` pinned to `3.12` after checkout. Replace all three `bash scripts/...` invocations with `python -m coder_images version/publish/latest` while preserving environment variables, argument arrays, and `GITHUB_OUTPUT` capture.

- [ ] **Step 3: Update README and AGENTS**

Update `README.md` requirements to Python 3.12+ and optional `uv` for development; replace Bash examples and script table with `python -m coder_images` examples and a `Commands` table; update flags, adding-an-image, release, and CI sections; add the development quality-gate commands.

Replace the quality-gate bullet in `AGENTS.md` with: run from the repository root `uv run pytest`, `uv run mypy coder_images tests`, `uv run ruff check .`, and `uv run ruff format --check .`; for image-definition or command-behavior changes also run `uv run python -m coder_images build --dry-run base`; state that real Docker builds need Docker/network and explicit approval. Keep the documentation-only verification rule.

Remove `*.sh text eol=lf` from `.gitattributes` because no repository-owned shell scripts remain.

- [ ] **Step 4: Remove the Bash scripts**

Delete the six files in `scripts/`. Confirm `scripts/` is gone and no tracked file references `bash scripts/`, `scripts/build.sh`, `scripts/publish.sh`, `scripts/latest.sh`, `scripts/release.sh`, or `scripts/version.sh` except historical context in docs if any.

- [ ] **Step 5: Run the final quality gate and command smoke checks**

Run:
- `uv run pytest`
- `uv run mypy coder_images tests`
- `uv run ruff check .`
- `uv run ruff format --check .`
- `uv run python -m coder_images --help`
- `uv run python -m coder_images version -r 0`
- `uv run python -m coder_images build --dry-run base`
- `uv run python -m coder_images publish --dry-run base`
- `uv run python -m coder_images latest --dry-run -V 0.26.11.19.2241`
- `uv run python -m coder_images release -r 999999 -V 0.26.11.19.2241 --dry-run -m "smoke"`

Expected: all checks pass; smoke commands print their dry-run commands without modifying `RELEASE`, git state, or images. Do not run a real Docker build.

- [ ] **Step 6: Inspect the final diff**

Run: `git status --short` and `git diff --stat`.
Expected: only approved files changed or removed; `.agents/skills/` and `skills-lock.json` untouched; no commits created.

## Final report requirement

After verification, report the exact changed paths, the quality-gate commands and their results, the omitted real Docker build, and the exact commit command to run later. Do not run the commit command.
