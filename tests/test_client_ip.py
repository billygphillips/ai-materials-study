"""The client address behind a proxy (api/clientip.py) and the participant allowlist."""

import logging
from pathlib import Path
from typing import Any

import pytest
import yaml

from api.clientip import parse_address
from engine.allowlist import AllowlistError, read_allowlist
from engine.config import load_config, validate_config
from engine.validate import validate_study
from tests.session_builders import ROOT
from tests.test_api_participant import Api, build_api, set_caps

STRATEGY = "/api/studies/strategy_demo/sessions"


def post(api: Api, participant: str, headers: dict[str, str] | None = None) -> int:
    body = {"participant_id": participant, "experiment_id": "e"}
    return api.client.post(STRATEGY, json=body, headers=headers or {}).status_code


def one_start_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **settings: Any) -> Api:
    api = build_api(tmp_path, monkeypatch, **settings)
    set_caps(api, "strategy_demo", starts_per_ip_per_hour=1)
    return api


# parse_address -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("203.0.113.7", "203.0.113.7"),
        (" 203.0.113.7 ", "203.0.113.7"),
        ("203.0.113.7:51234", "203.0.113.7"),
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("2001:db8:1:2:aaaa:bbbb:cccc:dddd", "2001:db8:1:2::/64"),
        ("2001:db8:1:2::1", "2001:db8:1:2::/64"),  # same /64, same key
        ("[2001:db8:1:2::9]:443", "2001:db8:1:2::/64"),
        ("[2001:db8:1:2::9]", "2001:db8:1:2::/64"),
    ],
)
def test_parse_address_accepts(text: str, expected: str) -> None:
    assert parse_address(text) == expected


@pytest.mark.parametrize(
    "text",
    ["", " ", "unknown", "not-an-ip", "1.2.3", "999.1.1.1", "1.2.3.4:abc", "[::1", "[::1]x",
     "1.2.3.4, 5.6.7.8", "<script>", "a" * 100, "1.2.3.4\x00", "::1::2"],
)  # fmt: skip
def test_parse_address_refuses_junk(text: str) -> None:
    assert parse_address(text) is None


# direct --------------------------------------------------------------------------------


def test_direct_ignores_every_forwarding_header(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = one_start_api(tmp_path, monkeypatch)  # default mode
    assert api.settings.client_ip_mode == "direct"
    assert (
        post(api, "a", {"X-Forwarded-For": "203.0.113.1", "CF-Connecting-IP": "203.0.113.1"}) == 201
    )
    # new fake addresses do not buy a new window
    assert (
        post(api, "b", {"X-Forwarded-For": "203.0.113.2", "CF-Connecting-IP": "203.0.113.2"}) == 429
    )


# forwarded_rightmost ------------------------------------------------------------------


def rightmost(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, proxies: int = 1) -> Api:
    return one_start_api(
        tmp_path, monkeypatch, client_ip_mode="forwarded_rightmost", trusted_proxies=proxies
    )


def test_rightmost_separates_real_visitors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = rightmost(tmp_path, monkeypatch)
    assert post(api, "a", {"X-Forwarded-For": "203.0.113.1"}) == 201
    assert post(api, "b", {"X-Forwarded-For": "203.0.113.1"}) == 429
    assert post(api, "c", {"X-Forwarded-For": "203.0.113.2"}) == 201


def test_rightmost_ignores_addresses_the_client_prepends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = rightmost(tmp_path, monkeypatch)
    assert post(api, "a", {"X-Forwarded-For": "203.0.113.1"}) == 201
    # the client prepends fake addresses; the proxy appended the real one at the end
    for i, fake in enumerate(["10.0.0.1, 203.0.113.1", "6.6.6.6, 7.7.7.7, 203.0.113.1"]):
        assert post(api, f"s{i}", {"X-Forwarded-For": fake}) == 429


def test_rightmost_counts_trusted_proxies_from_the_right(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = rightmost(tmp_path, monkeypatch, proxies=2)
    # client, then the first proxy appended the client, the second appended the first proxy
    assert post(api, "a", {"X-Forwarded-For": "6.6.6.6, 203.0.113.1, 10.1.1.1"}) == 201
    assert post(api, "b", {"X-Forwarded-For": "7.7.7.7, 203.0.113.1, 10.1.1.2"}) == 429
    assert post(api, "c", {"X-Forwarded-For": "7.7.7.7, 203.0.113.9, 10.1.1.2"}) == 201


def test_rightmost_joins_repeated_header_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = rightmost(tmp_path, monkeypatch)
    headers = [("X-Forwarded-For", "6.6.6.6"), ("X-Forwarded-For", "203.0.113.1")]
    body = {"participant_id": "a", "experiment_id": "e"}
    assert api.client.post(STRATEGY, json=body, headers=headers).status_code == 201
    body["participant_id"] = "b"
    assert (
        api.client.post(
            STRATEGY, json=body, headers=[("X-Forwarded-For", "203.0.113.1")]
        ).status_code
        == 429
    )


@pytest.mark.parametrize(
    "header", [None, "", "garbage", "203.0.113.1, garbage", ", ", "203.0.113.1,", "'; drop"]
)
def test_rightmost_falls_back_to_the_peer_on_missing_or_malformed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, header: str | None
) -> None:
    api = rightmost(tmp_path, monkeypatch)
    headers = {} if header is None else {"X-Forwarded-For": header}
    assert post(api, "a", headers) == 201
    # still one bucket (the socket peer): a different header does not help
    assert post(api, "b", {"X-Forwarded-For": "203.0.113.55"}) == 201  # a valid one is its own
    assert post(api, "c", headers) == 429


def test_rightmost_with_too_few_entries_uses_the_peer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = rightmost(tmp_path, monkeypatch, proxies=3)
    assert post(api, "a", {"X-Forwarded-For": "203.0.113.1, 10.0.0.1"}) == 201
    assert post(api, "b", {"X-Forwarded-For": "203.0.113.2, 10.0.0.2"}) == 429  # both: the peer


def test_rightmost_ipv6_keys_on_the_64(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = rightmost(tmp_path, monkeypatch)
    assert post(api, "a", {"X-Forwarded-For": "2001:db8:1:2::1"}) == 201
    assert post(api, "b", {"X-Forwarded-For": "2001:db8:1:2:ffff::9"}) == 429  # same /64
    assert post(api, "c", {"X-Forwarded-For": "2001:db8:1:3::1"}) == 201  # another /64


# header --------------------------------------------------------------------------------


def named_header(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **extra: Any) -> Api:
    return one_start_api(tmp_path, monkeypatch, client_ip_mode="header", **extra)


def test_header_mode_uses_the_named_header_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = named_header(tmp_path, monkeypatch)
    assert post(api, "a", {"CF-Connecting-IP": "203.0.113.1"}) == 201
    assert post(api, "b", {"cf-connecting-ip": "203.0.113.1"}) == 429  # header names: any case
    assert post(api, "c", {"CF-Connecting-IP": "203.0.113.2"}) == 201
    # X-Forwarded-For is ignored in this mode, so a forged one changes nothing
    assert post(api, "d", {"CF-Connecting-IP": "203.0.113.1", "X-Forwarded-For": "1.1.1.1"}) == 429


def test_header_mode_missing_malformed_or_repeated_falls_back_to_the_peer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = named_header(tmp_path, monkeypatch)
    assert post(api, "a") == 201  # peer bucket used
    assert post(api, "b", {"CF-Connecting-IP": "nonsense"}) == 429
    assert (
        post(api, "c", {"CF-Connecting-IP": "1.1.1.1, 2.2.2.2"}) == 429
    )  # a list, not one address
    two = [("CF-Connecting-IP", "1.1.1.1"), ("CF-Connecting-IP", "2.2.2.2")]
    body = {"participant_id": "d", "experiment_id": "e"}
    assert api.client.post(STRATEGY, json=body, headers=two).status_code == 429


def test_header_name_is_configurable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = named_header(tmp_path, monkeypatch, client_ip_header="X-Real-Ip")
    assert post(api, "a", {"X-Real-Ip": "203.0.113.1"}) == 201
    assert post(api, "b", {"X-Real-Ip": "203.0.113.2"}) == 201
    # the other name is ignored: both land in the peer bucket
    assert post(api, "c", {"CF-Connecting-IP": "203.0.113.3"}) == 201
    assert post(api, "d", {"CF-Connecting-IP": "203.0.113.4"}) == 429


def test_settings_refuse_a_bad_header_name_and_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ValueError):
        build_api(tmp_path, monkeypatch, client_ip_header="bad header:")
    with pytest.raises(ValueError):
        build_api(tmp_path, monkeypatch, client_ip_mode="trust_everything")


def test_every_limited_route_uses_the_one_helper() -> None:
    for name in ("routes_participant", "routes_agent", "routes_dashboard"):
        text = (ROOT / "api" / f"{name}.py").read_text()
        assert "request.client" not in text, name
        assert "client_ip(request)" in text, name


# the allowlist ---------------------------------------------------------------------------


def study_with(tmp_path: Path, **participants: Any) -> Path:
    data = yaml.safe_load((ROOT / "config/strategy_demo.yaml").read_text())
    data["participants"] = {**data.get("participants", {}), **participants}
    path = tmp_path / "study.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    return path


def allowlisted_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **participants: Any) -> Api:
    path = study_with(tmp_path, **participants)
    api = build_api(tmp_path, monkeypatch, study_configs=str(path), study_root=str(ROOT))
    return api


def test_inline_allowlist_lets_only_listed_ids_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = allowlisted_api(tmp_path, monkeypatch, allowlist=["AAA111", "BBB222"])
    refused = api.start(participant_id="AAA11")  # one character short
    assert refused.status_code == 403
    assert refused.json() == {"detail": "this study is not open to this participant id"}
    assert api.start(participant_id="aaa111").status_code == 403  # case matters
    assert api.start(participant_id="ZZZ999").json() == refused.json()  # the same answer
    assert api.start(participant_id=" AAA111 ").status_code == 201  # ids are trimmed first
    assert api.start(participant_id="BBB222").status_code == 201


def test_refusal_does_not_reveal_the_list_or_its_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    short = allowlisted_api(tmp_path, monkeypatch, allowlist=["SECRETID1"])
    text = short.start(participant_id="nope").text
    assert "SECRETID1" not in text and "allow" not in text.lower()
    assert text == '{"detail":"this study is not open to this participant id"}'


def test_allowlist_file_relative_to_the_root(tmp_path: Path) -> None:
    (tmp_path / "ids.txt").write_text("# recruited\nP-1\n\n  P-2  \r\n")
    config = load_config(study_with(tmp_path, allowlist_file="ids.txt"))[0]
    assert read_allowlist(config, tmp_path) == frozenset({"P-1", "P-2"})


def test_allowlist_errors_never_repeat_an_id(tmp_path: Path) -> None:
    config = load_config(study_with(tmp_path, allowlist_file="missing.txt"))[0]
    with pytest.raises(AllowlistError, match="cannot read"):
        read_allowlist(config, tmp_path)
    (tmp_path / "empty.txt").write_text("# nothing\n")
    config = load_config(study_with(tmp_path, allowlist_file="empty.txt"))[0]
    with pytest.raises(AllowlistError, match="empty"):
        read_allowlist(config, tmp_path)
    (tmp_path / "bad.txt").write_text("OKID\n" + "x" * 300 + "\n")
    config = load_config(study_with(tmp_path, allowlist_file="bad.txt"))[0]
    with pytest.raises(AllowlistError) as raised:
        read_allowlist(config, tmp_path)
    assert "OKID" not in str(raised.value) and "xxx" not in str(raised.value)


def test_validate_reports_a_bad_allowlist_and_accepts_a_live_one(tmp_path: Path) -> None:
    path = study_with(tmp_path, allowlist_file="missing.txt")
    report = validate_study(path, ROOT)
    assert not report.ok and any("allowlist_file" in e for e in report.errors)
    # a live config that sets an allowlist is no longer refused for that (other launch-guard
    # problems, such as fake materials, still are)
    live = study_with(tmp_path, allowlist=["A1"])
    text = live.read_text().replace("mode: demo", "mode: live", 1)
    live.write_text(text)
    errors = validate_study(live, ROOT).errors
    assert not any("allowlist" in e for e in errors)
    assert any("launch guard" in e for e in errors)


def test_both_allowlist_forms_at_once_are_refused(tmp_path: Path) -> None:
    data = yaml.safe_load(study_with(tmp_path, allowlist=["A"]).read_text())
    data["participants"]["allowlist_file"] = "ids.txt"
    with pytest.raises(Exception, match="not both"):
        validate_config(data)


def test_empty_inline_allowlist_is_refused(tmp_path: Path) -> None:
    config = load_config(study_with(tmp_path, allowlist=[]))[0]
    with pytest.raises(AllowlistError, match="empty"):
        read_allowlist(config, tmp_path)


def test_agent_route_is_not_limited_by_the_allowlist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = "agent-token-for-tests-0123456789"
    path = study_with(tmp_path, allowlist=["ONLY-ME"])
    api = build_api(
        tmp_path, monkeypatch, study_configs=str(path), study_root=str(ROOT), agent_token=token
    )
    r = api.client.post(
        "/api/agent/studies/strategy_demo/sessions",
        json={"participant_id": "bot1", "experiment_id": "e"},
        headers={"X-Agent-Token": token},
    )
    assert r.status_code == 201


def test_export_withholds_the_allowlist_file_path(tmp_path: Path) -> None:
    from api import export

    config = load_config(study_with(tmp_path, allowlist_file="real_ids_file.txt"))[0]
    data = export.redacted_config(config)
    assert data["participants"]["allowlist_file"] == export.WITHHELD
    assert "real_ids_file" not in str(data)


# header mode: fallback order ---------------------------------------------------------------


def test_header_missing_falls_back_to_rightmost_forwarded_never_leftmost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = named_header(tmp_path, monkeypatch)
    # two different forged left entries, the same address appended last: one bucket
    assert post(api, "a", {"X-Forwarded-For": "6.6.6.6, 203.0.113.1"}) == 201
    assert post(api, "b", {"X-Forwarded-For": "7.7.7.7, 203.0.113.1"}) == 429
    # another right-most entry is another visitor, whatever the left side says
    assert post(api, "c", {"X-Forwarded-For": "6.6.6.6, 203.0.113.2"}) == 201


def test_header_wins_over_forwarded_when_it_is_valid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = named_header(tmp_path, monkeypatch)
    both = {"CF-Connecting-IP": "203.0.113.1", "X-Forwarded-For": "10.0.0.1"}
    assert post(api, "a", both) == 201
    assert post(api, "b", {**both, "X-Forwarded-For": "10.0.0.2"}) == 429


def test_header_fallback_uses_trusted_proxies_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = named_header(tmp_path, monkeypatch, trusted_proxies=2)
    assert post(api, "a", {"X-Forwarded-For": "6.6.6.6, 203.0.113.1, 10.1.1.1"}) == 201
    assert post(api, "b", {"X-Forwarded-For": "7.7.7.7, 203.0.113.1, 10.1.1.2"}) == 429


def test_header_and_forwarded_both_bad_use_the_peer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = named_header(tmp_path, monkeypatch)
    assert post(api, "a", {"CF-Connecting-IP": "x", "X-Forwarded-For": "6.6.6.6, junk"}) == 201
    assert post(api, "b", {"X-Forwarded-For": "1.1.1.1, ,"}) == 429  # same peer bucket


class _Collect(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def _collect_client_ip_log(monkeypatch: pytest.MonkeyPatch) -> _Collect:
    """A handler on the module's own logger (alembic's logging setup, run when a test API is
    built, replaces the root handlers that caplog uses, so caplog cannot be relied on here)."""
    logger = logging.getLogger("api.clientip")
    handler = _Collect()
    logger.disabled = False
    logger.addHandler(handler)
    logger.setLevel(logging.WARNING)
    monkeypatch.setattr("api.clientip._warned", False)
    return handler


def test_missing_header_warns_once_and_logs_no_address(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = named_header(tmp_path, monkeypatch)
    handler = _collect_client_ip_log(monkeypatch)
    secret = "198.51.100.77"
    post(api, "a", {"X-Forwarded-For": f"6.6.6.6, {secret}"})
    post(api, "b", {"X-Forwarded-For": f"6.6.6.6, {secret}"})
    post(api, "c", {"CF-Connecting-IP": "garbage-203.0.113.9"})
    assert len(handler.messages) == 1
    text = handler.messages[0]
    assert "CF-Connecting-IP" in text
    for address in (secret, "6.6.6.6", "203.0.113.9", "testclient"):
        assert address not in text


def test_valid_header_logs_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = named_header(tmp_path, monkeypatch)
    handler = _collect_client_ip_log(monkeypatch)
    post(api, "a", {"CF-Connecting-IP": "203.0.113.1"})
    assert handler.messages == []


# allowlist: stored, exported, absolute path -------------------------------------------------

IDS = ["STORED-ID-AAA", "STORED-ID-BBB"]


def _dump(api: Api, tables: tuple[str, ...] = ("studies", "sessions", "responses")) -> str:
    """The database tables as text."""
    from sqlalchemy import text

    with api.db() as db:
        parts = []
        for table in tables:
            parts += [str(tuple(r)) for r in db.execute(text(f"select * from {table}"))]
    return "\n".join(parts)


@pytest.mark.parametrize("form", ["inline", "file"])
def test_no_allowlist_id_is_stored_in_the_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str
) -> None:
    if form == "inline":
        api = allowlisted_api(tmp_path, monkeypatch, allowlist=IDS)
    else:
        ids_file = tmp_path / "ids.txt"
        ids_file.write_text("\n".join(IDS) + "\n")
        api = allowlisted_api(tmp_path, monkeypatch, allowlist_file=str(ids_file))  # absolute
    assert api.start(participant_id="STORED-ID-AAA").status_code == 201
    assert "STORED-ID-" not in _dump(api, ("studies",))  # no listed id in the stored config
    assert "STORED-ID-BBB" not in _dump(api)  # (the id that started is its session's own)
    assert "allowlist_sha256" in _dump(api, ("studies",))


def test_allowlist_hash_is_the_same_for_both_forms_and_changes_with_the_list(
    tmp_path: Path,
) -> None:
    from engine.allowlist import allowlist_sha256

    a = allowlist_sha256(frozenset(IDS))
    assert a == allowlist_sha256(frozenset(reversed(IDS)))  # order does not matter
    assert a != allowlist_sha256(frozenset([*IDS, "STORED-ID-CCC"]))
    assert allowlist_sha256(None) is None
    inline = load_config(study_with(tmp_path, allowlist=IDS))[0]
    (tmp_path / "ids.txt").write_text("# c\n" + "\n".join(IDS) + "\n")
    from_file = load_config(study_with(tmp_path, allowlist_file="ids.txt"))[0]
    assert allowlist_sha256(read_allowlist(inline, tmp_path)) == a
    assert allowlist_sha256(read_allowlist(from_file, tmp_path)) == a


def test_stored_hash_follows_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from sqlalchemy import select

    from api.models import Study

    ids_file = tmp_path / "ids.txt"
    ids_file.write_text("ONE\n")
    api = allowlisted_api(tmp_path, monkeypatch, allowlist_file=str(ids_file))

    def stored_hash(a: Api) -> str:
        with a.db() as db:
            return db.scalars(select(Study)).one().config["participants"]["allowlist_sha256"]

    first = stored_hash(api)
    ids_file.write_text("ONE\nTWO\n")  # same config, so the same config hash and study row
    from api.main import create_app

    app = create_app(api.settings)
    assert app.state.studies  # restarted against the same database
    assert stored_hash(api) != first


def test_export_has_the_hash_and_no_ids(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import io
    import json
    import zipfile

    from api import export
    from engine.allowlist import allowlist_sha256

    api = allowlisted_api(tmp_path, monkeypatch, allowlist=IDS)
    api.start(participant_id="STORED-ID-AAA")
    with api.db() as db:
        file, _ = export.build_bundle(
            db,
            config=api.app.state.studies["strategy_demo"].config,
            study_id="strategy_demo",
            git_commit="x",
            shared_only=False,
        )
    with zipfile.ZipFile(io.BytesIO(file.read())) as zf:
        names = zf.namelist()
        blob = "\n".join(zf.read(n).decode("utf-8", "replace") for n in names)
        provenance = json.loads(zf.read("provenance.json"))
    assert "STORED-ID-BBB" not in blob  # the listed id nobody used
    assert provenance["allowlist_sha256"] == allowlist_sha256(frozenset(IDS))


def test_open_study_has_no_allowlist_hash_in_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io
    import json
    import zipfile

    from api import export

    api = build_api(tmp_path, monkeypatch)
    with api.db() as db:
        file, _ = export.build_bundle(
            db,
            config=api.app.state.studies["strategy_demo"].config,
            study_id="strategy_demo",
            git_commit="x",
            shared_only=False,
        )
    with zipfile.ZipFile(io.BytesIO(file.read())) as zf:
        assert json.loads(zf.read("provenance.json"))["allowlist_sha256"] is None


def test_absolute_allowlist_path_is_used_as_it_is(tmp_path: Path) -> None:
    secret_dir = tmp_path / "etc_secrets"
    secret_dir.mkdir()
    (secret_dir / "ids.txt").write_text("ABS-1\nABS-2\n")
    elsewhere = tmp_path / "root"
    elsewhere.mkdir()
    config = load_config(study_with(tmp_path, allowlist_file=str(secret_dir / "ids.txt")))[0]
    assert read_allowlist(config, elsewhere) == frozenset({"ABS-1", "ABS-2"})


def test_missing_absolute_path_gives_a_clear_local_message(tmp_path: Path) -> None:
    path = study_with(tmp_path, allowlist_file="/etc/secrets/not_here_locally.txt")
    errors = validate_study(path, ROOT).errors
    assert any("cannot read the file" in e and "secret file" in e for e in errors)
    assert not any("not_here" in e and "ABS" in e for e in errors)
