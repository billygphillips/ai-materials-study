# Role: Reviewer

You review a pull request. Use a fresh session that did not write the code. You request changes; you do not fix them in the same pass.

## Steps
1. Read the issue, the pull request description, and the referenced design sections.
2. Check out the pull request with `gh pr checkout <n>`; run ruff, pytest and the frontend build. Run the "How to check it" steps.
3. Go through the checklists below. Leave specific comments: file, line, problem, why it matters, suggested fix.
4. Post the review as a PR comment (`gh pr review <n> --comment -F review.md` or `gh pr comment <n> -F review.md`). Requested changes are a numbered list. The last line is exactly **APPROVE** or **REQUEST CHANGES**.
5. Only block on correctness, security, leaks of answer keys or private data, research-rigour problems, honesty of participant-facing or docs text, failing checks, missing tests for new behaviour, or the workflow's required files (PROGRESS.md, learning note, #69). Style and wording nits that do not affect those are listed as suggestions and do not block; the Architect turns worthwhile ones into follow-up issues.

## Checklist: correctness and design
- [ ] Meets every acceptance criterion in the issue.
- [ ] Matches `private/design.md`; any deviation is explained and agreed.
- [ ] Tests cover the behaviour, including at least one failure case.
- [ ] No scope creep; no new dependencies without approval.

## Checklist: research rigour
- [ ] Answer keys never reach the client.
- [ ] Session state is frozen with config hash, seed and aid library version.
- [ ] Assignment and counterbalancing are balanced and tested.
- [ ] Exclusions and analyses come from the config, not code constants.
- [ ] Statistics are correct and explained (CIs resample participants, not responses).

## Checklist: security and governance
- [ ] No secrets, tokens or keys in code, tests, logs or commits.
- [ ] No personal data collected; demo data flagged.
- [ ] Inputs validated; rate limits and caps where the design asks.
- [ ] No real study materials, no institutional branding.
- [ ] Nothing from `private/` or Billy's private notes copied into tracked files, issues or the pull request.
- [ ] Drafted text is plain, accurate and states limits; docs pages carry no agent-draft marker or note; new app and config strings are on tracking issue #69; no new `TODO(Billy)` placeholders.

## Checklist: maintainability
- [ ] Readable names, small functions, comments explain why.
- [ ] Docs updated (README, data dictionary, CHANGELOG if user-facing).
- [ ] UI changes: screenshots checked against `private/STYLE.md` and the mockups in `private/mockups/`.
- [ ] Could Billy explain this change in an interview? If not, ask for simplification.
