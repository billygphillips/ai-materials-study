"""The production start-up check refuses placeholders and weak values (#72)."""

import pytest

from api import production_check
from api.production_check import problems

GOOD = {
    "POSTGRES_PASSWORD": "a" * 24,
    "RESEARCHER_TOKEN": "r" * 32,
    "COMPLETION_SECRET": "c" * 32,
    "SITE_ADDRESS": "study.university.test",
    "PUBLIC_URL": "https://study.university.test",
}


def test_good_values_pass() -> None:
    assert problems(GOOD) == []


def test_the_example_file_is_refused() -> None:
    env = {k: "change-me-" + "x" * 20 for k in GOOD}
    found = problems(env)
    assert len(found) == len(GOOD)
    assert all("placeholder" in line for line in found)


@pytest.mark.parametrize("name", ["POSTGRES_PASSWORD", "RESEARCHER_TOKEN", "COMPLETION_SECRET"])
def test_missing_or_blank_secret_is_refused(name: str) -> None:
    assert problems({**GOOD, name: "  "}) == [f"{name} is not set"]
    without = {k: v for k, v in GOOD.items() if k != name}
    assert problems(without) == [f"{name} is not set"]


def test_short_secret_is_refused() -> None:
    assert "too short" in problems({**GOOD, "RESEARCHER_TOKEN": "short"})[0]


def test_agent_token_is_optional_but_checked_when_set() -> None:
    assert problems({**GOOD, "AGENT_TOKEN": ""}) == []
    assert "AGENT_TOKEN" in problems({**GOOD, "AGENT_TOKEN": "change-me-agent-token-xx"})[0]


def test_password_with_url_characters_is_refused() -> None:
    assert "letters, digits" in problems({**GOOD, "POSTGRES_PASSWORD": "p@ss/word" * 3})[0]


def test_messages_never_contain_the_value(capsys: pytest.CaptureFixture[str]) -> None:
    secret = "change-me-super-secret-value"
    env = {**GOOD, "RESEARCHER_TOKEN": secret}
    assert all(secret not in line for line in problems(env))


def test_main_exit_codes(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in GOOD.items():
        monkeypatch.setenv(name, value)
    assert production_check.main() == 0
    monkeypatch.setenv("COMPLETION_SECRET", "change-me")
    assert production_check.main() == 1
