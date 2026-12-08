# Workflow: Git, pull requests and the development cycle

## The cycle for each phase
1. **Plan** (Architect): issues with acceptance criteria.
2. **Build** (Engineer): one issue per branch, tests included, pull request.
3. **Review** (Reviewer, fresh session): checklists, verdict posted on the pull request.
4. **Merge** after the Reviewer's APPROVE, green CI and Billy's go-ahead (see "Git responsibilities").
5. **Record**: update `PROGRESS.md`; check the issue closed; update `CHANGELOG.md` for user-facing changes.
6. **End of phase** (Architect): write the private phase explainer `private/explainers/phase-<X>.md` (see "Learning material").

## Models
Switch with `/model` at the start of each session, before any work.

| Work | Model |
|---|---|
| Engineer | Sonnet 5.5 by default |
| Architect and Reviewer | Opus 5.5 |
| Statistics and analysis modules (`analysis/`, power, bootstrap, regression) | Written, or at least reviewed, with Opus 5.5 |
| Tutor sessions | Opus 5.5 (Sonnet 5.5 if limits are tight) |
| Mechanical chores (renames, formatting, regenerating files) | Haiku 5.5 only for these |

If an Engineer session fails the same thing twice, stop and hand the issue to Opus 5.5: note what was tried in `PROGRESS.md` and on the issue.

## Git responsibilities

### Engineer
1. Sync: `git fetch origin`.
2. Create the branch from `origin/main` (naming below). When other agents may be working at the same time, create it in your own worktree (`git worktree add ../ams-<name> -b <branch> origin/main`) and leave the main checkout alone.
3. Commit with Conventional Commits.
4. Push the branch.
5. Open the pull request with `gh pr create`, filling in `.github/pull_request_template.md`, and link the issue (`Closes #<n>`).

### Reviewer
1. Check out the pull request with `gh pr checkout <n>`.
2. Run the checks (ruff, pytest, frontend build) and the "How to check it" steps.
3. Post the review as a PR comment (`gh pr review <n> --comment -F review.md` or `gh pr comment <n> -F review.md`). The last line is exactly **APPROVE** or **REQUEST CHANGES**.

### Merge
Only when all three hold: the Reviewer's APPROVE, green CI, and Billy's go-ahead to merge. Until the CI workflow exists (issue #3, A2), the Reviewer's local checks stand in for green CI.

For phase A issues #2 to #6 and all of phase B, Billy has given a standing go-ahead (see `docs/architecture.md`, "Subagent orchestration (phases A and B)").

Then the agent Billy asks to merge (usually the Architect or the Engineer who opened the pull request, never in the same session as the review):

1. `gh pr merge <n> --squash --delete-branch`
2. Update the main checkout: `git pull` there (in a worktree, `git fetch origin` is enough).
3. Closes the issue (`Closes #<n>` usually does this; check it and close it by hand if not).
4. Records the merge in `PROGRESS.md` in the next pull request.

### Never, without Billy's explicit OK
- Push to `main`.
- Force-push.
- Rewrite history (rebase of pushed commits, amend of pushed commits, reset of shared branches).

### Before ending any session
Commit and push work in progress on its branch (`wip:` commits are fine), and update `PROGRESS.md`.

## Branches
- `main` is always deployable. No direct commits to `main`: the "protect main" ruleset requires a pull request. Passing CI becomes a required status check once issue #8 (A7) is done.
- Branch names: `feat/<short-name>`, `fix/<short-name>`, `docs/<short-name>`, `chore/<short-name>`, `test/<short-name>`.
- Branch from `origin/main` (after `git fetch origin`), not from a local `main` that may be behind; keep branches short-lived (merge within a day).
- Merge from the main checkout, or remove the branch's worktree first. `gh pr merge --delete-branch` run inside a worktree tries to switch to `main` and delete the branch that is checked out there, which fails or leaves the branch behind.

## Commits
Conventional Commits, imperative mood, one logical change each:
```
feat(engine): build counterbalancing cells from config
fix(api): reject advance with stale revision
test(analysis): add parameter-recovery test
docs: add data governance page
chore(ci): run frontend build in CI
```
Commits made by Claude Code end with the attribution lines the tool adds.

## Pull requests
- Use `.github/pull_request_template.md`.
- Link the issue (`Closes #12`).
- Small: ideally under about 400 changed lines excluding generated files.
- Squash-merge, so `main` has one commit per pull request with a clean message.

## UI changes
After any change to `web/` that affects what is shown, the Engineer runs the Playwright screenshot script (from phase C), takes screenshots at 1440px and 390px width, checks them against `private/STYLE.md` and the approved mockups in `private/mockups/`, fixes differences, and attaches them to the pull request before showing Billy.

Agents write all text, including participant-facing screens (consent, instructions, practice feedback, explain mode, debrief), the guided tour and every docs page; Billy edits it later. A docs page an agent wrote says `draft_by_agent: true` in its front matter until Billy has edited it. Each new string in the app or a config goes on tracking issue #69. Do not add new `TODO(Billy)` placeholders; replace existing ones with drafts. Invented study materials (puzzles, strategies, hints) are synthetic demo content and are drafted by agents.

## Learning material (private)
All learning material for Billy is private and lives only in git-ignored `private/`:
- `private/LEARNING_NOTES.md`: short notes per module (what it does, why it is built that way, one thing that could go wrong). Engineers add to it; it is never committed.
- `private/STYLE.md` (UI style guide) and `private/mockups/` (static HTML mockups): build aids for agents and Billy, kept private.
- `private/explainers/phase-<X>.md`: at the end of each phase, the Architect writes a detailed explainer for a total layman of what was built and why: the architecture decisions, each library and what it does, the infrastructure and why it exists, how the pieces fit, the code (walked through with small examples), the experiment-design reasoning behind it, and the technology choices with their alternatives. It replaces explain-back questions, which are not used.

Never put learning material in tracked files, issues or pull requests.

## Releases
- Semantic versioning. First release `v0.1.0`.
- Before tagging: CHANGELOG updated, README current, all tests green, deployed site checked in a private window and on a phone.
- `git tag -a v0.1.0 -m "v0.1.0" && git push origin v0.1.0`

## Secrets
- Only in `.env` (git-ignored) locally, and in the hosting provider's and GitHub's secret settings.
- If a secret is ever committed: rotate it immediately, then remove it from history.

## Continuity across sessions and accounts
Agent sessions can end at any time (rate limits, context limits, switching accounts). Nothing important may live only in a chat:
- `PROGRESS.md` is updated at the end of every session and before any likely interruption.
- Work in progress is committed (and pushed) on its branch, even if unfinished ("wip:" commits are fine on a branch; squash on merge).
- Any decision goes into `docs/architecture.md` under "Decisions".
A fresh session should be able to start with: "Read AGENTS.md and PROGRESS.md, then continue."
