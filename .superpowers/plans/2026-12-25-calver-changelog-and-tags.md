# CalVer, Changelog, and Tag Rework Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `subagent-driven-development` or `executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the timestamp/release-number versioning and ad-hoc tag notes with CalVer (`YYYY.MM.DD`), a tracked `CHANGELOG.md`, `v`-prefixed release tags, and automatic moving image tags.

**Architecture:** A typed `calver` module owns version parsing, `VERSION` file reads, and next-version selection from existing git tags. A typed `changelog` module promotes the `[Unreleased]` section of `CHANGELOG.md`. The release command writes `VERSION` and `CHANGELOG.md`, commits them, and creates the annotated tag. Publish always moves the immutable, month, and `latest` image tags.

**Tech Stack:** The typed Python 3.12+ CLI from the migration plan, standard library only at runtime, pytest/mypy/ruff via uv, GitHub Actions.

**Spec:** This document's Design section (inline; no separate spec file).

**Prerequisite:** Implement `.superpowers/plans/2026-12-25-migrate-bash-scripts-to-typed-python.md` first. This plan modifies the package, CLI, tests, README, and publish workflow created there.

## Design

### Intent and goals

The repository has no existing git tags or releases and only five commits with informal messages. Start with a clean release contract:

- Use CalVer `YYYY.MM.DD` for shared repository/image versions; use `YYYY.MM.DD.N` for a later release on the same day, with `N` starting at `1`.
- Store the current release version in `VERSION` and replace the old `RELEASE` integer file.
- All images share one version, one git tag, and one `CHANGELOG.md`.
- Keep release notes in a tracked Keep-a-Changelog-style `CHANGELOG.md` with an `## [Unreleased]` section.
- `release` promotes the Unreleased entries to a dated version heading, updates `VERSION`, commits both files, and creates annotated tag `vVERSION`. It does not push.
- Publish updates all moving image tags automatically: `<image>-<version>`, `<image>-YYYY.MM`, `<image>-latest`, plus optional `<image>-<kind>` (for example `stable`).
- Remove the separate `latest` command and its workflow step.
- Git tags and CI publishing are the release surface; do not create GitHub Releases. Keep `contents: read` in the publish workflow.
- Preserve the Python package version in `pyproject.toml` separately from the image release version.

### Version rules

- A CalVer value is `YYYY.MM.DD` or `YYYY.MM.DD.N` where `N` is a positive integer.
- Validate the calendar date; reject malformed shapes, invalid dates, and `.0`.
- `VERSION` contains one CalVer value plus a trailing LF.
- `version` prints `VERSION`.
- Automatic release version: use today's UTC date; if no matching tag exists use the unsuffixed date; otherwise use one greater than the highest existing serial for that date.
- Explicit release `--version` must not be older than `VERSION` and its git tag must not exist. The equal version is allowed only while its tag does not exist.
- Git release tags are annotated `vVERSION` with a `release VERSION` subject and the promoted changelog notes as the body.
- The monthly moving tag is the first two CalVer components: `YYYY.MM`.

### Changelog rules

`CHANGELOG.md` starts with:

```markdown
# Changelog

All notable changes to this project are documented in this file.

The format follows Keep a Changelog and uses CalVer (`YYYY.MM.DD`).

## [Unreleased]

### Changed

- Replaced the Bash scripts with a typed Python CLI.
- Reworked versions, image tags, and release tags around CalVer.
- Moved release notes into `CHANGELOG.md`.
```

`promote_unreleased` requires exactly one `## [Unreleased]` heading and at least one `- ` bullet in its body. It replaces the Unreleased section with an empty Unreleased section followed by:

```markdown
## [VERSION] - YYYY-MM-DD

<original Unreleased body, trimmed>
```

The date comes from the CalVer value. The function returns both the updated document and the promoted body for the tag annotation.

### Initial repository data

- `VERSION`: `2026.12.25`
- `CHANGELOG.md`: the content above.
- Delete `RELEASE`.
- No git tags are created by implementation; the user creates them later with `release`.

### Command changes after this plan

| Command | Change |
| --- | --- |
| `version` | Reads `VERSION`; removes `-r/--release`. |
| `build` | Reads `VERSION`; removes `-r/--release`; keeps `-V/--version` override and other flags. |
| `publish` | Reads `VERSION`; removes `-r/--release`; keeps `-t/--tag`, `--repo`, `-V/--version`, `-p/--platform`, `--dry-run`; tags version, month, latest, optional kind. |
| `latest` | Removed. |
| `release` | Replaces all old release-number/tag/message options with optional `-V/--version` and `--dry-run`. Commits `VERSION` and `CHANGELOG.md`, then creates `vVERSION`. No `--no-commit`. |

## Global Constraints

- Python `>=3.12`; runtime dependencies remain standard library only.
- Temporary test data stays inside the repository through `.pytest-tmp/`.
- Do not edit `.agents/skills/` or `skills-lock.json`.
- Do not commit, merge, or push during implementation. The `release` command is tested with fake runners; do not run it for real against this repository.
- Do not create GitHub Releases or change publish workflow permissions to `contents: write`.
- Preserve all unrelated flags, env vars, labels, login behavior, and dry-run output semantics from the migration plan.
- Every task ends with its targeted tests passing and no Bash reintroduced.

## Review Focus

- Same-day releases select `.1`, then `.2`, without colliding with existing tags; invalid dates and `.0` are rejected.
- The `release` command must not modify `VERSION`, `CHANGELOG.md`, the git index, or tags during dry-run, and must abort before writes when the tag exists or `[Unreleased]` has no bullets.
- `publish` must put the immutable, month, latest, and optional kind tags on the same build command, with `latest` moving only when a publish runs.
- `version` output must stay a clean single line usable by CI, and CI must reject a pushed `v*` tag that does not equal `v$(version)`.
- Windows paths, spaces, and all existing publish labels/env fallbacks must remain intact after the versioning changes.

---

### Task 1: CalVer and changelog primitives

**Files:**
- Create: `coder_images/calver.py`
- Create: `coder_images/changelog.py`
- Create: `tests/test_calver.py`
- Create: `tests/test_changelog.py`

**Interfaces:**
- Produces `@dataclass(frozen=True, order=True) class CalVer` with fields `year: int`, `month: int`, `day: int`, `serial: int = 0`; `__str__` returns `YYYY.MM.DD` or `YYYY.MM.DD.N`; properties `month_tag -> YYYY.MM`, `heading_date -> YYYY-MM-DD`, and `release_date -> date`.
- Produces `parse_calver(value: str) -> CalVer` raising `CoderImagesError("invalid version '<value>' (expected YYYY.MM.DD or YYYY.MM.DD.N)")` for malformed, invalid-date, or `.0` input.
- Produces `read_version(root: Path) -> CalVer` reading `root / "VERSION"`, raising `CoderImagesError("missing VERSION file: <path>")` when absent.
- Produces `next_version(today: date, tags: Iterable[str]) -> CalVer`.
- Produces `@dataclass(frozen=True) class PromotedChangelog` with `text: str` and `notes: str`, and `promote_unreleased(text: str, *, version: str, release_date: date) -> PromotedChangelog`.
- The old `coder_images/versioning.py` and its tests stay unchanged in this task so the existing suite remains green.

- [ ] **Step 1: Write failing CalVer tests**

Add `tests/test_calver.py` with:

- `test_parse_calver`: `2026.12.25` yields `CalVer(2026, 12, 25)`; `2026.12.25.1` yields serial `1`; `str`, `month_tag == "2026.12"`, `heading_date == "2026-12-25"`, and `release_date == date(2026, 12, 25)`.
- `test_parse_calver_rejects_bad_values`: `2026.02.30`, `2026.1.1`, `2026.12.25.0`, and `nope` each raise `CoderImagesError` with the exact message above for their input.
- `test_read_version`: writes `"2026.12.25\n"` to `VERSION` and returns it; a missing file raises `missing VERSION file: <path>`.
- `test_next_version_first_of_day`: no matching tags returns `2026.12.25`.
- `test_next_version_same_day`: tags `{"v2026.12.24", "v2026.12.25", "v2026.12.25.1"}` return `2026.12.25.2`; only `v2026.12.25` returns `.1`; malformed and other-date tags are ignored.

- [ ] **Step 2: Run the CalVer tests**

Run: `uv run pytest tests/test_calver.py -q`
Expected: FAIL because `coder_images.calver` does not exist.

- [ ] **Step 3: Write failing changelog tests**

Add `tests/test_changelog.py` with a fixture containing an Unreleased section with `### Added` and a bullet, plus an older dated section. Assert:

- `promote_unreleased(text, version="2026.12.25", release_date=date(2026, 12, 25))` returns the exact expected text: empty Unreleased section, then `## [2026.12.25] - 2026-12-25`, then the original Unreleased body (trimmed), then older sections unchanged; `notes` is exactly the trimmed body.
- Missing `## [Unreleased]` raises `CHANGELOG.md is missing the ## [Unreleased] section`.
- An Unreleased body with no `- ` bullet raises `CHANGELOG.md has no entries under ## [Unreleased]`.

- [ ] **Step 4: Run the changelog tests**

Run: `uv run pytest tests/test_changelog.py -q`
Expected: FAIL because `coder_images.changelog` does not exist.

- [ ] **Step 5: Implement both modules**

Implement both modules with no third-party imports. Use regex with months/days validated through `datetime.date`. Implement `next_version` by parsing only tags matching `vYYYY.MM.DD` or `vYYYY.MM.DD.N` for the target date; choose `max(serials)+1` when any exist. Implement changelog promotion with line-based section slicing and explicit blank-line normalization matching the tested output.

- [ ] **Step 6: Verify the new and existing suites**

Run: `uv run pytest tests/test_calver.py tests/test_changelog.py -q`, then the full `uv run pytest`, `uv run ruff format .`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy coder_images tests`.
Expected: all pass.

---

### Task 2: Adopt VERSION and CHANGELOG across commands and release flow

**Files:**
- Create: `VERSION`
- Create: `CHANGELOG.md`
- Modify: `coder_images/build.py`
- Modify: `coder_images/publish.py`
- Modify: `coder_images/latest.py`
- Replace: `coder_images/release.py`
- Modify: `coder_images/cli.py`
- Delete: `coder_images/versioning.py`
- Delete: `tests/test_versioning.py`
- Modify: `tests/test_build.py`
- Modify: `tests/test_publish.py`
- Modify: `tests/test_latest.py`
- Replace: `tests/test_release.py`
- Modify: `tests/test_cli.py`
- Delete: `RELEASE`

**Interfaces:**
- `build_images`, `publish_images`, and `point_latest` keep their existing signatures but validate versions with `parse_calver`; publish/latest derive the month from `parse_calver(version).month_tag`; build/publish tests use CalVer versions and month tags such as `2026.12`.
- `release(root: Path, *, runner: Runner, version: str | None = None, now: datetime | None = None) -> None` replaces the old release signature.
- CLI `version` prints `read_version(root)`; `build`/`publish`/`latest` use `args.version or str(read_version(root))`; `release` accepts only optional `-V/--version` and `--dry-run`.
- `VERSION` contains `2026.12.25\n`; `CHANGELOG.md` contains the initial design content; `RELEASE` is removed.

- [ ] **Step 1: Write failing updated command tests**

Update existing tests to CalVer expectations and add release coverage:

- `tests/test_build.py`: version `2026.12.25` produces image tag `base:2026.12.25`; invalid `2026.13.01` raises.
- `tests/test_publish.py`: version `2026.12.25` produces month tag `base-2026.12`, keeps version/kind tags and labels, and retains login/env/error assertions. Do not add `latest` yet.
- `tests/test_latest.py`: version `2026.12.25` produces `base-2026.12`; invalid version raises.
- `tests/test_release.py`: fake git queries for repository check, local tag list, target tag verify, and cached diff. Cover:
  - `release(root, runner=fake, version="2026.12.25", now=...)` with a temporary `CHANGELOG.md` and `VERSION=2026.12.24` updates both files, commits both with message `release 2026.12.25`, and creates annotated tag `v2026.12.25` with subject `release 2026.12.25` and the promoted notes as body.
  - Auto version selection uses `now=datetime(2026, 12, 25, 12, tzinfo=timezone.utc)` to supply today's date and existing tags to choose `2026.12.25` or `.1`; an auto version older than current `VERSION` raises.
  - Explicit version older than `VERSION` raises; existing tag raises `tag v2026.12.25 already exists` before writing; non-git directory raises `not a git repository`; empty Unreleased section raises before writing.
  - `runner.dry_run=True` leaves `VERSION` and `CHANGELOG.md` unchanged, does not stage or commit, and records the `git tag` run call for dry-run printing.
- `tests/test_cli.py`: `version` reads the temporary `VERSION`; `build`/`publish`/`latest` no longer accept `-r`; `release -r 1` is rejected; `release -V 2026.12.25` dispatches the new release signature; error handling still returns `1` or the command exit code.

Run: `uv run pytest tests/test_build.py tests/test_publish.py tests/test_latest.py tests/test_release.py tests/test_cli.py -q`
Expected: FAIL against the current release/version code.

- [ ] **Step 2: Implement the command migration**

Update `build.py`, `publish.py`, and `latest.py` to call `parse_calver(version)` and use CalVer month tags. Replace `release.py` with the behavior tested above:

1. Verify git repository with `git -C ROOT rev-parse --git-dir`.
2. Read current `VERSION`, resolve explicit or automatic target (`next_version` from UTC now and the tag list from `git tag --list`).
3. Reject older versions, existing tags, and missing/empty changelog entries before writing.
4. Promote `CHANGELOG.md` and write LF-terminated `VERSION`; in dry-run log the planned writes and skip them.
5. Outside dry-run, stage and commit `VERSION` and `CHANGELOG.md` when the cached diff is non-empty.
6. Run `git -C ROOT tag -a vVERSION -m "release VERSION" -m NOTES`; dry-run lets the runner print it.

Update `cli.py` to remove all `-r/--release` options, wire version resolution to `VERSION`, expose the two release options, and remove the old release command options. Remove `versioning.py` and update imports to `calver`. Create the repository `VERSION` and `CHANGELOG.md` from the Design section and delete `RELEASE`.

Run the targeted tests again.
Expected: PASS.

- [ ] **Step 3: Run the full quality gate**

Run: `uv run pytest`, `uv run mypy coder_images tests`, `uv run ruff check .`, and `uv run ruff format --check .`.
Expected: all pass. The temporary `latest` command still exists and works with CalVer until Task 3.

---

### Task 3: Move latest on publish and remove the latest command

**Files:**
- Modify: `coder_images/publish.py`
- Modify: `tests/test_publish.py`
- Delete: `coder_images/latest.py`
- Delete: `tests/test_latest.py`
- Modify: `coder_images/cli.py`
- Modify: `tests/test_cli.py`
- Modify: `.github/workflows/publish.yml`

**Interfaces:**
- `publish_images` tag order for each image becomes `version`, `month`, `latest`, optional `kind`.
- CLI no longer has `latest`; `version`, `build`, `publish`, `release` remain.
- Publish workflow removes its separate Latest step; publish now handles it.

- [ ] **Step 1: Write failing publish/CLI tests**

Update `tests/test_publish.py` to expect exactly:
`repo:image-<version>`, `repo:image-<YYYY.MM>`, `repo:image-latest`, and optional `repo:image-<kind>` in that order on the same `docker buildx build --push` command. Assert `publish` with no kind still includes `latest`. Update `tests/test_cli.py` to reject `latest` and keep the other four subcommands.

Run: `uv run pytest tests/test_publish.py tests/test_cli.py -q`
Expected: FAIL because publish lacks `latest` and CLI still exposes it.

- [ ] **Step 2: Implement and remove**

Add the `latest` tag in `publish.py`; remove `latest.py`, its tests, and the CLI parser/dispatch/import. Remove the `Latest` step from `.github/workflows/publish.yml` (the tag trigger and input changes are in Task 4).

Run: `uv run pytest tests/test_publish.py tests/test_cli.py -q`
Expected: PASS.

- [ ] **Step 3: Run the full quality gate**

Run: `uv run pytest`, `uv run mypy coder_images tests`, `uv run ruff check .`, and `uv run ruff format --check .`.
Expected: all pass.

---

### Task 4: Tag-triggered CI and documentation

**Files:**
- Modify: `.github/workflows/publish.yml`
- Modify: `README.md`

**Interfaces:**
- Publish workflow triggers on `v*` tags and manual dispatch with `kind` and `images` inputs only.
- Tag pushes verify `GITHUB_REF_NAME == v$(python -m coder_images version)` before publishing.
- No workflow step creates a GitHub Release; permissions stay `contents: read` and `packages: write`.
- README documents CalVer, `VERSION`, `CHANGELOG.md`, the new release flow, and moving tags.

- [ ] **Step 1: Update the publish workflow**

Change the tag trigger from `release/*` to `v*`. Remove the manual `release` input. Add a step before publishing, active when `github.event_name == 'push'`, that computes `expected="v$(python -m coder_images version)"` and exits nonzero with `tag $GITHUB_REF_NAME does not match VERSION ($expected)` when they differ. Keep the existing `kind`, `images`, `GITHUB_TOKEN`, and `packages: write` behavior; keep the `Latest` step removed.

- [ ] **Step 2: Update README**

Replace the version/release documentation:

- Versions use CalVer `YYYY.MM.DD` with `.N` for a second release that day; `VERSION` is the source of truth.
- Tag table: `<image>-YYYY.MM.DD[.N]` immutable, `<image>-YYYY.MM` month, `<image>-latest` moved by publish, optional `<image>-<kind>`.
- Remove `latest` from quick start, commands, flags, and workflow descriptions.
- Release steps: add entries under `## [Unreleased]` in `CHANGELOG.md`, run `python -m coder_images release` (optionally `-V VERSION`), push the new commit and `vVERSION` tag; CI validates the tag, publishes images, and moves `latest`/month/channel tags. Do not claim a GitHub Release is created.
- Remove old `R.YY.MM.DD.HHMM`, `RELEASE`, `-r/--release`, and `release/*` references.
- Document that the publish workflow runs on `v*` tags and manual runs take kind and images.

- [ ] **Step 3: Verify docs and workflow references**

Search tracked files with `git grep -n -E 'RELEASE|R\.YY\.MM\.DD\.HHMM|release/|latest\.sh|bash scripts|scripts/latest\.py' -- .`. Expected: no stale references outside intentionally historical changelog text or plan files.

- [ ] **Step 4: Run final quality gate and dry-run smoke checks**

Run:
- `uv run pytest`
- `uv run mypy coder_images tests`
- `uv run ruff check .`
- `uv run ruff format --check .`
- `uv run python -m coder_images version` → `2026.12.25` (or current `VERSION`)
- `uv run python -m coder_images build --dry-run base` → local tag `base:2026.12.25`
- `uv run python -m coder_images publish --dry-run base` → tags include `base-2026.12.25`, `base-2026.12`, `base-latest`
- `uv run python -m coder_images release -V 2026.12.25 --dry-run` → prints planned writes and tag command without modifying files

Expected: all checks pass and no repository files change during the smoke commands. Do not push any tags or run real Docker builds.

- [ ] **Step 5: Inspect the final diff**

Run: `git status --short` and `git diff --stat`.
Expected: only planned paths changed; no commits, tags, or pushes created.

## Final report requirement

Report the changed paths, the exact quality-gate results, the omitted real Docker/Git tag operations, and the exact commit command to run later. Do not run it.
