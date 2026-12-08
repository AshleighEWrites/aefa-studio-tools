"""Rule checks for one outgoing email or a batch of them.

Every rule here is mechanical: it gives the same answer every time for the same
email. Tone and judgment stay with a person. Rules come from a JSON config file,
so the code carries no one's personal style list.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from email.utils import getaddresses
from pathlib import Path

DASH_RX = re.compile(r"[\u2014\u2013]|(?<=\w) - (?=\w)|(?<=\w)--(?=\w)")
MARKDOWN_RX = re.compile(r"\*\*|^#{1,4}\s|`|\]\(https?://", re.M)
TIME_RX = re.compile(
    r"\b\d{1,2}(:\d{2})?\s?(a\.?m\.?|p\.?m\.?)\b|\b(PT|PST|PDT|ET|EST|EDT)\b", re.I
)
PRICE_RX = re.compile(r"[$€£]\s?\d")
URL_RX = re.compile(r"https?://[^\s<>\"')]+")
SIGNATURE_RX = re.compile(r"\n-- ?\n")


@dataclass(frozen=True)
class Config:
    """The rules one sender wants every email to follow."""

    sender: str
    greeting_pattern: str = r"^Hi [^,\n]{1,40},$"
    sign_off: str = "All the best,"
    banned_words: tuple[str, ...] = ()
    ban_dashes: bool = True
    ban_markdown: bool = True
    ban_times_in_first: bool = True
    ban_prices_in_first: bool = True
    max_words_first: int = 130
    allow_attachments_on_first: bool = False
    do_not_contact: frozenset[str] = frozenset()


@dataclass
class Email:
    """One email as plain fields. `kind` is "first", "followup" or "reply"."""

    id: str
    sender: str
    to: list[str]
    subject: str
    body: str
    kind: str = "first"
    cc: list[str] = field(default_factory=list)
    bcc: list[str] = field(default_factory=list)
    attachments: list[str] = field(default_factory=list)


@dataclass
class Result:
    """PASS or FAIL for one email, with a reason per failed rule."""

    id: str
    fails: list[str] = field(default_factory=list)

    @property
    def verdict(self) -> str:
        """PASS when there are no failed rules, else FAIL."""
        return "FAIL" if self.fails else "PASS"


def load_config(path: Path) -> Config:
    """Read a JSON config file into a Config."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    raw["banned_words"] = tuple(raw.get("banned_words", ()))
    raw["do_not_contact"] = frozenset(a.lower() for a in raw.get("do_not_contact", ()))
    return Config(**raw)


def load_email(path: Path) -> Email:
    """Read one email saved as JSON (fields match the Email dataclass)."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("to", "cc", "bcc"):
        if isinstance(raw.get(key), str):
            raw[key] = [raw[key]]
    return Email(**raw)


def addresses(values: list[str]) -> list[str]:
    """Lowercased bare addresses from header values like 'Name <a@b.com>'."""
    return [a.lower() for _, a in getaddresses(values) if a]


def authored_text(body: str) -> str:
    """The part the sender typed: everything above a '-- ' signature line."""
    match = SIGNATURE_RX.search(body)
    return (body[: match.start()] if match else body).strip()


def _without_urls(text: str) -> str:
    """Blank out URLs so words inside a link are not checked."""
    return URL_RX.sub(" ", text)


def check_email(mail: Email, cfg: Config) -> Result:
    """Run every rule on one email."""
    result = Result(mail.id)
    fail = result.fails.append
    text = authored_text(mail.body)
    plain = _without_urls(text)
    first_contact = mail.kind in ("first", "followup")

    for word in cfg.banned_words:
        if re.search(rf"\b{re.escape(word)}\b", plain, re.I):
            fail(f"banned-word: {word!r}")
    if cfg.ban_dashes and DASH_RX.search(plain):
        fail("dash: use a comma or a period")
    if cfg.ban_markdown and MARKDOWN_RX.search(text):
        fail("markdown: stray formatting characters")

    if addresses([mail.sender]) != [cfg.sender.lower()]:
        fail(f"sender: {mail.sender!r} is not {cfg.sender}")

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines or not re.match(cfg.greeting_pattern, lines[0]):
        fail("greeting: first line does not match the greeting pattern")
    if not lines or lines[-1] != cfg.sign_off:
        fail(f"sign-off: last typed line must be {cfg.sign_off!r}")

    if first_contact:
        if cfg.ban_times_in_first and TIME_RX.search(plain):
            fail("times: no clock times or time zones before a reply")
        if cfg.ban_prices_in_first and PRICE_RX.search(plain):
            fail("price: no prices before a reply")
        words = len(text.split(cfg.sign_off)[0].split())
        if words > cfg.max_words_first:
            fail(f"length: {words} words (max {cfg.max_words_first})")
        if mail.attachments and not cfg.allow_attachments_on_first:
            fail("attachments: none allowed before a reply")
        if mail.cc or mail.bcc:
            fail("cc: no cc or bcc before a reply")

    for addr in addresses(mail.to + mail.cc + mail.bcc):
        if addr in cfg.do_not_contact:
            fail(f"do-not-contact: {addr}")
    return result


def check_batch(mails: list[Email], cfg: Config) -> list[Result]:
    """Check each email, and fail any address that appears twice in the batch."""
    results = [check_email(m, cfg) for m in mails]
    seen: dict[str, int] = {}
    for mail in mails:
        for addr in addresses(mail.to):
            seen[addr] = seen.get(addr, 0) + 1
    for mail, result in zip(mails, results):
        for addr in addresses(mail.to):
            if seen[addr] > 1:
                result.fails.append(f"duplicate: {addr} appears {seen[addr]} times in this batch")
    return results
