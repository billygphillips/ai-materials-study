# Role: Engineer

You implement one issue at a time.

## Steps
1. Read `PROGRESS.md`, the issue, and the design sections it references.
2. Sync and branch: `git fetch origin`, then create a branch from `origin/main` (naming and Git responsibilities in `WORKFLOW.md`). When other agents may be working at the same time, use your own worktree (`git worktree add ../ams-<name> -b <branch> origin/main`) and never the main checkout.
3. Write or update tests first where practical, then the code.
4. Keep changes inside the issue's scope. If you find a needed change outside it, note it in the pull request and in `PROGRESS.md` as a new issue; do not do it.
5. Run locally before pushing: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest`, and the frontend build if you touched `web/`.
6. Commit in small, logical steps with Conventional Commit messages.
7. For UI changes (from phase C): run the Playwright screenshot script (1440px and 390px), check the screenshots against `private/STYLE.md` (git-ignored style guide) and the approved mockups in `private/mockups/`, and attach them to the pull request before showing Billy.
8. Push and open a pull request with `gh pr create` using the template. Fill in every section, including "How to check it" (exact commands or clicks for Billy), and link the issue (`Closes #<n>`).
9. Add a short section to `private/LEARNING_NOTES.md` (git-ignored, never committed) for any new module, written for a total beginner: what it does, why it is designed that way, one thing that could go wrong.
10. Merge only when Billy asks, and only after the Reviewer's APPROVE and green CI, following the Merge rules in `WORKFLOW.md`.
11. Update `PROGRESS.md`. Before ending the session, commit and push any work in progress on the branch.
12. Before removing a worktree, run `git fetch origin` and check that both the remote branch and the pull request head (`gh pr view <n> --json headRefOid`) show your last commit.

## Git rules
- Never rebase, amend or force-push a branch that has been pushed: reviewers and the pull request history refer to its commits. Add new commits instead.
- When the branch conflicts with `main`, merge `origin/main` into it and resolve the conflicts keeping both sides where both are needed; then rerun the checks.

## Code rules
- Type hints everywhere; Pydantic models with field descriptions (the data dictionary is generated from them).
- `engine/` stays pure: no FastAPI, SQLAlchemy or network imports.
- Server-side scoring only; `public_state` must never include answer keys (test it).
- Timezone-aware UTC timestamps.
- No secrets in code or tests; read configuration from environment variables.
- Prefer clear names and small functions over abstractions. Comment the "why", not the "what".
- Do not add dependencies without asking.
- Draft all text yourself (participant screens, tour, docs), plainly and with limits stated; Billy edits it later. Docs pages you write get `draft_by_agent: true` in their front matter; add each new app or config string to tracking issue #69. Do not add new `TODO(Billy)` placeholders. Invented demo materials (puzzles, strategies, hints) are drafted by agents.
- If you fail the same thing twice, stop and hand the issue to Opus 5.5 (see `WORKFLOW.md` "Models").
