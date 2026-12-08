# Releasing

For maintainers. A release is a tag on `main` plus a GitHub release whose notes come from `CHANGELOG.md`. Researchers start from the latest release (see "Get your own copy" in the docs quick start), so cut one only from a `main` where CI is green. Nothing here is automated.

## Before you start

- `main` is green in CI and the live demo shows the commit you mean to release (`/health`).
- The `[Unreleased]` section of `CHANGELOG.md` says what changed for users, and anything that needs action when updating (a config change, a database migration, a new `.env` setting) is stated plainly.
- No open pull request that belongs in this release.

## Steps

Work on a branch from `origin/main` and open a pull request, as for any change (`docs/agents/WORKFLOW.md`).

1. **Choose the version** (`X.Y.Z`, Semantic Versioning). Before 1.0, a minor step (0.2.0) may change configs or the database; say so in the notes.
2. **Bump the version** where it is written:
   - `pyproject.toml`, `version = "X.Y.Z"` (then run `uv lock` so `uv.lock` follows; it records the project's version).
   - `CITATION.cff`, `version: X.Y.Z` (and `date-released` if you add one).
   - `web/package.json` and `docs-site/package.json` hold `0.0.0` and are not published or used for anything. Leave them, or set them to match; either is fine, but do it the same way each time.
3. **Date the changelog.** In `CHANGELOG.md`, rename `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD` and add a fresh empty `## [Unreleased]` above it.
4. Run the checks (`uv run pytest`, `uv run ruff check .`, the docs build), merge the pull request, then update your checkout with `git fetch origin`.
5. **Tag the merge commit** and push the tag (do this from the checkout that has the merged `main`):

   ```
   git tag -a vX.Y.Z -m "StudyRig X.Y.Z" origin/main
   git push origin vX.Y.Z
   ```

6. **Create the GitHub release** as a draft first, with the notes copied from the CHANGELOG section into a file outside the repository (so it is never committed). Read the draft on GitHub, then publish it there:

   ```
   gh release create vX.Y.Z --draft --title "StudyRig X.Y.Z" --notes-file ~/notes-X.Y.Z.md
   ```

   Mark a first or unstable version `--prerelease` only if you mean it: "latest release" ignores prereleases, and the docs link to `releases/latest`.
7. **Once only: turn on the template setting.** Repository Settings, General, tick "Template repository". "Use this template" then creates a new repository without this one's history. Check by opening the repository page logged out or from another account.
8. Check the links. `https://github.com/billygphillips/ai-materials-study/releases/latest` opens the new release, the docs "Get your own copy" section is accurate, and the README no longer says that `main` is the only version to start from (remove that sentence after the first release).
9. Close the release issue and record the release in `PROGRESS.md`.

## Rules

- A tag is never moved or deleted after it is public. If a release is wrong, fix forward with the next patch version and say so in its notes.
- Do not put anything from private notes in the release notes. Describe the template, not any study run with it.
- Release notes say what a researcher must do when updating (see "Updating a copy to a newer release" on the self-hosting page).
