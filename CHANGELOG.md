# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/) once it has a release.

## [Unreleased]

### Added
- Phase A (foundations): a Python and React project with continuous integration, a health
  check, a database connection and a live demo site.
- Phase B (the study engine): a validated study config (demo and live modes, with a JSON
  Schema), invented demo puzzles, aids and worked examples, balanced assignment to
  conditions, a session state machine with server-side scoring, comprehension check,
  practice items and an attention item, quality flags and exclusions, provenance for every
  session, and the `validate` and `schema` command-line tools.
- Phase C (participant API), in progress: database tables and a repository for studies,
  sessions and responses (migration `0002`).
- The participant API: start a session (token returned once), resume it, and advance it step
  by step, with caps, a per-IP start rate limit, a request size limit and a `git_commit`
  recorded for every session (migration `0003`). The API loads the studies named in
  `STUDY_CONFIGS` at startup and refuses to start if one is invalid.

### Changed
- The aid library folder is `aids/` (it was `strategies/`), and `materials.aid_library` is
  required in every study config.
- The attention item's response no longer carries a task type (it is `null`: the item belongs
  to no task type).
