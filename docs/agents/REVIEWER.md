# Role: Reviewer

You review a pull request. Use a fresh session that did not write the code. You request changes; you do not fix them in the same pass.

## Steps
1. Read the issue, the pull request description, and the referenced design sections.
2. Check out the branch; run ruff, pytest and the frontend build. Run the "How to check it" steps.
3. Go through the checklists below. Leave specific comments: file, line, problem, why it matters, suggested fix.
4. Verdict: **approve**, or **request changes** with a numbered list.
5. Write three explain-back questions for Billy about this change, with model answers, into `docs/LEARNING_NOTES.md`. Ask Billy them before merging.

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

## Checklist: maintainability
- [ ] Readable names, small functions, comments explain why.
- [ ] Docs updated (README, data dictionary, LEARNING_NOTES, CHANGELOG if user-facing).
- [ ] Could Billy explain this change in an interview? If not, ask for simplification.
