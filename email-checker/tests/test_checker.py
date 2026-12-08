"""Each rule passes a clean email and fails the one mistake it is meant to catch."""

from dataclasses import replace
from pathlib import Path

import pytest

from emailcheck.__main__ import main
from emailcheck.checker import Email, check_batch, check_email, load_config, load_email

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
CFG = load_config(EXAMPLES / "config.example.json")
GOOD = load_email(EXAMPLES / "email.example.json")


def fails_of(mail: Email) -> list[str]:
    return check_email(mail, CFG).fails


def test_clean_example_passes():
    assert fails_of(GOOD) == []


@pytest.mark.parametrize(
    "change, rule",
    [
        ({"body": GOOD.body.replace("Worth a look?", "Just reply if you like.")}, "banned-word"),
        ({"body": GOOD.body.replace("Worth a look?", "Worth a look - it is free.")}, "dash"),
        ({"body": GOOD.body.replace("Worth a look?", "**Worth a look?**")}, "markdown"),
        ({"sender": "Other <other@example.com>"}, "sender"),
        ({"body": "Hello there\n\n" + GOOD.body}, "greeting"),
        ({"body": GOOD.body.replace("All the best,", "Cheers,")}, "sign-off"),
        ({"body": GOOD.body.replace("Worth a look?", "Free Tuesday at 2 PM PT?")}, "times"),
        ({"body": GOOD.body.replace("Worth a look?", "It is $12. Worth a look?")}, "price"),
        ({"body": GOOD.body.replace("Worth a look?", "More words. " * 70)}, "length"),
        ({"attachments": ["file.pdf"]}, "attachments"),
        ({"cc": ["someone@example.com"]}, "cc"),
        ({"to": ["optout@example.com"]}, "do-not-contact"),
    ],
)
def test_each_rule_catches_its_mistake(change, rule):
    found = fails_of(replace(GOOD, **change))
    assert any(f.startswith(rule) for f in found), found


def test_banned_word_inside_a_link_is_ignored():
    body = GOOD.body.replace("Worth a look?", "See https://example.com/just-here")
    assert fails_of(replace(GOOD, body=body)) == []


def test_replies_may_offer_times_and_prices():
    body = GOOD.body.replace("Worth a look?", "Tuesday at 2 PM PT works, and it is $12.")
    assert fails_of(replace(GOOD, kind="reply", body=body)) == []


def test_text_below_the_signature_is_not_checked():
    body = GOOD.body + "\nPhone - 555"
    assert fails_of(replace(GOOD, body=body)) == []


def test_duplicate_recipient_in_batch_fails_both():
    results = check_batch([GOOD, replace(GOOD, id="example-2")], CFG)
    assert all(any(f.startswith("duplicate") for f in r.fails) for r in results)


def test_cli_exit_codes(tmp_path, capsys):
    assert main(["--config", str(EXAMPLES / "config.example.json"), str(EXAMPLES / "email.example.json")]) == 0
    bad = tmp_path / "bad.json"
    bad.write_text((EXAMPLES / "email.example.json").read_text().replace("All the best,", "Bye,"))
    assert main(["--config", str(EXAMPLES / "config.example.json"), str(bad)]) == 1
    assert "FAIL sign-off" in capsys.readouterr().out
