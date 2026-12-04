# Workflow: Git, pull requests and the development cycle

## The cycle for each phase
1. **Plan** (Architect): issues with acceptance criteria.
2. **Build** (Engineer): one issue per branch, tests included, pull request.
3. **Review** (Reviewer, fresh session): checklists, verdict, explain-back questions.
4. **Explain-back** (Billy): answer the questions; anything unclear gets simplified or documented.
5. **Merge** when CI is green and the review approves.
6. **Record**: update `PROGRESS.md`; tick the issue; update `CHANGELOG.md` for user-facing changes.

## Branches
- `main` is always deployable. No direct commits to `main` (enable branch protection on GitHub: require pull request and passing CI).
- Branch names: `feat/<short-name>`, `fix/<short-name>`, `docs/<short-name>`, `chore/<short-name>`, `test/<short-name>`.
- Branch from an up-to-date `main`; keep branches short-lived (merge within a day).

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
