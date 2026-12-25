# coder-images

Workspace images for Coder, built from this repository and published to GitHub
Container Registry.

## Images

| Image  | Base                               | Adds                                                        |
| ------ | ---------------------------------- | ----------------------------------------------------------- |
| `base` | `codercom/enterprise-base:ubuntu`  | curl, wget, ripgrep, jq, fzf, nano, vim, tmux               |

Each image is a top-level directory with a `Dockerfile`. The CLI finds images
by that file, so a new directory needs no extra configuration.

## Versions

Versions use CalVer `YYYY.MM.DD`, for example `2026.12.25`. A second release on
the same day is `2026.12.25.1`, the next `2026.12.25.2`. The `VERSION` file is
the source of truth, and all images share it.

| Tag                        | Example           | Meaning                                |
| -------------------------- | ----------------- | -------------------------------------- |
| `<image>-YYYY.MM.DD[.N]`   | `base-2026.12.25` | one release, immutable by convention   |
| `<image>-YYYY.MM`          | `base-2026.12`    | last publish of that month's versions  |
| `<image>-latest`           | `base-latest`     | moved by every publish                 |
| `<image>-<kind>`           | `base-stable`     | optional channel tag                   |

All tags live in one repository: `ghcr.io/atomxzr/coder-images`.

> [!IMPORTANT]
> Nothing stops a second publish of the same version, which overwrites its tag.
> Release a new version before publishing changed images.

## Requirements

- Docker with buildx
- Git
- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/), only for development

The CLI uses the standard library only, so there is nothing to install. Run it
from the repository root on Windows, Linux, or macOS. Use `python3` if your
system has no `python` command.

## Quick start

```bash
python -m coder_images build base
python -m coder_images publish base -t stable
```

Pull the result:

```bash
docker pull ghcr.io/atomxzr/coder-images:base-latest
```

## Commands

| Command   | Purpose                                          |
| --------- | ------------------------------------------------ |
| `version` | Print the version in `VERSION`.                  |
| `build`   | Build images locally.                            |
| `publish` | Build and push images, move the moving tags.     |
| `release` | Update `VERSION` and `CHANGELOG.md`, tag the commit. |

Run a command as `python -m coder_images <command>`. Every command takes `-h`.
Common flags:

| Flag               | Commands                | Meaning                                 |
| ------------------ | ----------------------- | --------------------------------------- |
| `-V, --version V`  | build, publish, release | Use `V` instead of the default version. |
| `--dry-run`        | all except version      | Print the commands, change nothing.     |
| `-t, --tag KIND`   | publish                 | Also move the channel tag.              |
| `--repo REPO`      | publish                 | Registry repository.                    |
| `-p, --platform P` | build, publish          | Target platform, default `linux/amd64`. |

`build` and `publish` default to the version in `VERSION`. `release` defaults to
today's UTC date, with a suffix one past today's highest local tag if there is
one. For `release`, `--dry-run` shows the planned writes and the tag command,
not the `git add` and `git commit` commands.

An option given an empty value, such as `-V ""`, is an error rather than being
ignored. A command line that cannot be parsed exits with status 2. Other errors
exit with status 1, or with the status of the failed command.

## Configuration

The repository defaults to `ghcr.io/<owner>/<repo>` from the origin remote. Set
`IMAGE_REPO` or pass `--repo` to use another registry.

Publishing logs in only when a token is present:

| Variable                        | Purpose                                  |
| ------------------------------- | ---------------------------------------- |
| `GHCR_TOKEN` or `GITHUB_TOKEN`  | Registry password.                       |
| `GHCR_USER`                     | Registry user, defaults to `GITHUB_ACTOR`.|

Without a token the CLI reuses the existing `docker login`.

## Adding an image

1. Create `rust/Dockerfile`.
2. Run `python -m coder_images build rust`.
3. Run `python -m coder_images publish rust`.

The CLI picks the directory up automatically. Pass
`-p linux/amd64,linux/arm64` when an image supports more platforms.

## Releases

1. Commit your changes. The release commit holds only `VERSION` and
   `CHANGELOG.md`.
2. Add `- ` entries under `## [Unreleased]` in `CHANGELOG.md`.
3. Run `python -m coder_images release`, or pass `-V VERSION` to choose the
   version. It cannot be older than `VERSION`, and its tag must not exist.
4. Push the commit and the tag:

   ```bash
   git push --atomic origin main vVERSION
   ```

`release` moves the Unreleased entries under a `## [VERSION] - YYYY-MM-DD`
heading, writes `VERSION`, commits both files, and creates the annotated tag
`vVERSION` with the subject `release VERSION` and those entries as its notes. It
pushes nothing. `--dry-run` shows the plan without changing anything.

CI checks the pushed tag against `VERSION`, publishes the images, and moves the
`latest`, month, and channel tags it was given. A tag push gives no channel tag.
No GitHub Release is created.

### If a release stops halfway

If `git commit` or `git tag` fails after `VERSION` and `CHANGELOG.md` were
written, running `release` again reports that `[Unreleased]` has no entries.
Fix the cause, then finish by hand. With an editor, create
`.git/release-notes.txt`, which is never committed. Write `release <version>`,
a blank line, and the entries now under that version's heading in
`CHANGELOG.md`. Then run:

```bash
git add VERSION CHANGELOG.md
git commit -m "release <version>" -- VERSION CHANGELOG.md
git tag -a v<version> --cleanup=whitespace -F .git/release-notes.txt
```

Replace `<version>` with the number, and skip the commit if it already
succeeded. `--cleanup=whitespace` keeps the `###` headings in the notes. Delete
`.git/release-notes.txt` afterwards.

> [!WARNING]
> Do not restore the two files from `HEAD` if your changelog entries were not
> committed. You would lose them.

## Continuous integration

`.github/workflows/publish.yml` publishes on `v*` tags and on manual runs. A
tag push fails unless the tag equals `v` followed by the content of `VERSION`.
A manual run takes a kind, default `stable`, and a list of images, default all.
It publishes the `VERSION` of the chosen ref and moves `latest` to it.

The workflow logs in with `GITHUB_TOKEN` and needs `packages: write`.

`.github/workflows/ci.yml` runs the development checks on Python 3.12 and 3.15
for pushes to `main`, pull requests, and manual runs.

## Development

Run the checks from the repository root:

```bash
uv run pytest
uv run mypy coder_images tests
uv run ruff check .
uv run ruff format --check .
```
