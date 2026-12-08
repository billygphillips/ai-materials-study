"""The language-model commands: `llm-run`, `llm-import` and `llm-compare`.

`llm-run` is the only command that can call a model provider, and only when it is not a dry
run. It is a local tool: the API never calls a provider. Spending is bounded by the caps; a
real run needs a key in the environment or `.env`, and a person who has decided to pay for it.
"""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

import httpx

from agents.llm_participant import (
    CONTEXTS,
    DEFAULT_MAX_TOKENS_PER_CALL,
    DEFAULT_MAX_TOTAL_TOKENS,
    HARD_MAX_SESSIONS,
    LlmRunError,
    RecordError,
    RunReport,
    RunSettings,
    import_run,
    load_record,
    run_sessions,
    write_record,
)
from agents.llm_providers import ProviderError, clean_base_url, is_local, make_provider, read_key
from agents.llm_providers.factory import DEFAULT_MODELS, PROVIDERS
from agents.scripted_bots import BotError, RealClock
from analysis.compare import (
    BANNER,
    compare_people_and_models,
    comparison_frame,
    model_session_counts,
)
from engine.config import ConfigError, load_config
from engine.state import StateError

DEFAULT_API_URL = "http://localhost:8000"


def find_config(study_id: str, root: Path) -> str:
    """The config file (relative to `root`) of a study id, found in `config/`."""
    for path in sorted((root / "config").glob("*.yaml")):
        try:
            if load_config(path)[0].study_id == study_id:
                return str(path.relative_to(root))
        except (ConfigError, OSError):
            continue
    raise LlmRunError(f"no study with id {study_id!r} in {root / 'config'}")


def _print_report(report: RunReport, dry_run: bool) -> None:
    b = report.budget
    print(f"sessions started: {len(report.results)}")
    for r in report.results:
        print(f"  {r.participant_id}: {r.status}" + (f" ({r.stopped})" if r.stopped else ""))
    print(f"model calls: {b.calls}")
    if dry_run:
        print(f"prompt tokens (rough estimate): {report.planned_input_tokens}")
        print(
            f"most output tokens it could use: {b.calls} calls x the per-call cap "
            "(check the provider's price page for what that costs)"
        )
    else:
        note = f" ({b.estimated_calls} calls estimated, the server gave no counts)"
        print(
            f"tokens used: {b.input_tokens} in, {b.output_tokens} out, "
            f"{b.total} of {b.max_total} allowed" + (note if b.estimated_calls else "")
        )
    for participant_id, reason in report.stopped_sessions:
        print(f"stopped session {participant_id}: {reason}")
    if report.unparseable:
        print(f"unparseable answers (recorded as such, never guessed): {report.unparseable}")
    if report.stopped:
        print(f"STOPPED: {report.stopped}")


def _llm_run(args: argparse.Namespace) -> int:
    root = Path(args.root or ".")
    settings = RunSettings(
        context=args.context,
        temperature=args.temperature,
        max_tokens_per_call=args.max_tokens_per_call,
        max_total_tokens=args.max_total_tokens,
        max_sessions=args.sessions,
    )
    try:
        settings.check()
        model = args.model or DEFAULT_MODELS.get(args.provider)
        if not model:
            raise LlmRunError("--model is required for this provider")
        if args.dry_run:
            # Same prompts, a private throwaway API, no model call, no key.
            from agents.harness import make_app

            config = find_config(args.study, root)
            loaded, _ = load_config(root / config)
            check = loaded.flow.comprehension_check
            known = {q.id: q.answer for q in check.questions} if check else None
            with tempfile.TemporaryDirectory() as folder:
                api = make_app(
                    f"sqlite:///{folder}/dry.db",
                    configs=[config],
                    study_root=root,
                    unlimited_starts=True,
                )
                report = run_sessions(
                    api.client,
                    args.study,
                    None,
                    settings,
                    agent_token=api.agent_token,
                    clock=api.clock,
                    dry_run=True,
                    echo=print if args.show_prompts else None,
                    dry_answers=known,
                )
                api.app.state.engine.dispose()  # type: ignore[attr-defined]
            print(f"DRY RUN: no model was called, no key was read, nothing was stored. {model}")
            _print_report(report, True)
            return 0
        provider = make_provider(
            args.provider,
            model,
            base_url=args.base_url,
            api_key_env=args.api_key_env,
        )
        _, api_host = clean_base_url(args.api_url)
        if not is_local(api_host) and not args.allow_remote:
            raise LlmRunError(
                "the API address is not on this machine; sessions would go to a shared server. "
                "Use --allow-remote only for your own deployment"
            )
        token = read_key("AGENT_TOKEN")
        if not token:
            raise LlmRunError(
                "AGENT_TOKEN is not set (environment or .env): the agent route needs it"
            )
        with httpx.Client(base_url=args.api_url.rstrip("/"), timeout=60.0) as client:
            report = run_sessions(
                client,
                args.study,
                provider,
                settings,
                agent_token=token,
                clock=RealClock(),
                label=args.label,
            )
        if args.record:
            write_record(
                args.record,
                report,
                provider,
                settings,
                study_id=args.study,
                label=args.label or "language-model run",
                is_fake=False,
            )
    except (LlmRunError, ProviderError, BotError, ConfigError, StateError, OSError) as exc:
        print(f"ERROR  {exc}")
        return 1
    print(f"RAN {provider.name}/{provider.model} on {provider.endpoint_host}")
    _print_report(report, False)
    if args.record:
        print(f"record -> {args.record}")
    return 0


def _llm_import(args: argparse.Namespace) -> int:
    try:
        summary = import_run(
            args.database_url, args.record, args.config, study_root=args.root or "."
        )
    except (RecordError, ConfigError, StateError, BotError) as exc:
        print(f"ERROR  {exc}")
        return 1
    print(f"OK  imported a recorded run: {summary['label']}")
    print(
        "    sessions by status: "
        + ", ".join(f"{n} {s}" for s, n in sorted(summary["sessions"].items()))
    )
    return 0


def _stopped_reasons(paths: list[str]) -> dict[str, str]:
    """Reason for each stopped session, from run record files (participant id to reason)."""
    reasons: dict[str, str] = {}
    for path in paths:
        try:
            record = load_record(path)
        except RecordError as exc:
            print(f"WARNING  {path}: {exc}")
            continue
        for session in record["sessions"]:
            if session.get("stopped"):
                reasons[session["participant_id"]] = session["stopped"]
    return reasons


def _llm_compare(args: argparse.Namespace) -> int:
    from sqlalchemy.orm import Session

    from api.db import make_engine
    from api.settings import Settings

    try:
        settings = Settings(database_url=args.database_url) if args.database_url else Settings()
    except ValueError as exc:
        print(f"ERROR  {exc}")
        return 1
    engine = make_engine(settings.database_url)
    with Session(engine) as db:
        frame = comparison_frame(db, args.study)
        counts = model_session_counts(db, args.study)
    print(BANNER)
    if not counts.empty:
        print("\nLanguage-model sessions by group (only 'counted' enter the comparison):")
        print(counts.to_string(index=False))
        reasons = _stopped_reasons(args.record or [])
        for name, why in reasons.items():
            print(f"  stopped {name}: {why}")
        if counts["stopped"].sum() and not reasons:
            print(
                "  Stopped sessions end before the study does (an unreadable answer, the token "
                "cap or an error). Give the run's record file with --record to see why."
            )
    table = compare_people_and_models(frame, n_boot=args.n_boot, seed=args.seed)
    if table.empty:
        print("\nNothing to compare: it needs both people and language-model sessions.")
        return 0
    print()
    print(table.to_string(index=False, float_format=lambda x: f"{x:.1f}"))
    return 0


def add_parsers(sub: argparse._SubParsersAction) -> None:
    run = sub.add_parser(
        "llm-run",
        help="let a language model take a study through the agent route (local; costs money)",
        description="Runs sessions as llm_agent through the agent route of a local API: the "
        "same tasks, aids and server-side scoring as people. The key comes from the environment "
        "or .env only (ANTHROPIC_API_KEY, OPENAI_API_KEY or --api-key-env; a server on this "
        "machine needs none). Use --dry-run first: it prints the prompts and counts, calls "
        "nothing, and needs no key. A real run is paid by the key's owner.",
    )
    run.add_argument("--study", required=True, help="study id")
    run.add_argument("--provider", choices=PROVIDERS, default="anthropic")
    run.add_argument(
        "--model",
        default=None,
        help=f"model name (default for anthropic: {DEFAULT_MODELS['anthropic']})",
    )
    run.add_argument(
        "--base-url",
        default=None,
        help="provider endpoint (openai_compatible default https://api.openai.com/v1; Ollama: "
        "http://localhost:11434/v1)",
    )
    run.add_argument("--api-key-env", default=None, help="name of the variable that holds the key")
    run.add_argument("--api-url", default=DEFAULT_API_URL, help="the study API (default local)")
    run.add_argument("--allow-remote", action="store_true", help="allow an API not on this machine")
    run.add_argument(
        "--sessions", type=int, default=1, help=f"sessions in this run (1 to {HARD_MAX_SESSIONS})"
    )
    run.add_argument("--max-tokens-per-call", type=int, default=DEFAULT_MAX_TOKENS_PER_CALL)
    run.add_argument("--max-total-tokens", type=int, default=DEFAULT_MAX_TOTAL_TOKENS)
    run.add_argument(
        "--temperature",
        type=float,
        default=None,
        help="sent only when given; some models refuse sampling settings (default: the "
        "provider's own)",
    )
    run.add_argument(
        "--context",
        choices=CONTEXTS,
        default="session",
        help="session: one conversation per session (default); item: each step on its own",
    )
    run.add_argument("--dry-run", action="store_true", help="no model call, no key, no storage")
    run.add_argument("--show-prompts", action="store_true", help="with --dry-run: print prompts")
    run.add_argument("--label", default=None, help="a label stored with the sessions")
    run.add_argument("--record", default=None, help="also write the run to this record file")
    run.add_argument("--root", default=None, help="directory the config's paths are relative to")
    run.set_defaults(func=_llm_run)

    imp = sub.add_parser(
        "llm-import",
        help="import a recorded language-model run into a new SQLite file (no model call)",
        description="Replays the answers of a record file through the real API on a private "
        "SQLite database; the server scores them. Sessions are labelled llm_agent and recorded.",
    )
    imp.add_argument("--record", required=True, help="the record file (JSON)")
    imp.add_argument("--config", required=True, help="the study YAML the run was made on")
    imp.add_argument("--database-url", required=True, help="sqlite:///path/to/file.db")
    imp.add_argument("--root", default=None, help="directory the config's paths are relative to")
    imp.set_defaults(func=_llm_import)

    comp = sub.add_parser(
        "llm-compare",
        help="compare people with language-model sessions (labelled, never pooled)",
        description="Prints a clearly labelled comparison of people (human, human_demo) with "
        "each language-model group (provider, model, context, temperature). Read-only.",
    )
    comp.add_argument("--study", required=True, help="study id")
    comp.add_argument("--database-url", default=None, help="default: DATABASE_URL")
    comp.add_argument(
        "--record", action="append", help="a run record file, to show why sessions stopped"
    )
    comp.add_argument("--n-boot", type=int, default=1000)
    comp.add_argument("--seed", type=int, default=0)
    comp.set_defaults(func=_llm_compare)
