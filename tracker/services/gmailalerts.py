"""Jobs from a person's OWN LinkedIn job-alert emails, read from the Gmail account they connected.

The same job as pasting an alert into "Import from an email" (`emailimport`), without the copy and paste. It is deliberately narrow:

- it runs only when the signed-in person presses the button (never from the scheduler, a command, the MCP server or an AI client);
- it asks Gmail for LinkedIn's own alert addresses only (`ALERT_SENDERS`), recent mail only, a few emails only, and checks the From address
  of every message again before reading it;
- each email is read into memory, handed to `emailimport.read` and thrown away: the app keeps nothing from the mailbox except the jobs the
  person ticks afterwards (company, title, place, pay, link), saved the same way a pasted alert is saved;
- no link in an email is ever opened; nothing is sent, labelled, archived or deleted in Gmail (the connection's read permission is read-only).
"""
from __future__ import annotations

import base64
import binascii
import hashlib
from email.utils import parseaddr

from django.conf import settings

from tracker.services import emailimport, googleconnect, tracking
from tracker.services.gmail import API
from tracker.services.googleconnect import SCOPE_READ

# LinkedIn's job-alert and job-recommendation senders. Nothing else is ever asked for, and every message's From is checked again.
ALERT_SENDERS = ("jobalerts-noreply@linkedin.com", "jobs-listings@linkedin.com")
NOTE = "Imported from a LinkedIn job alert in your Gmail"


def days() -> int:
    return max(1, min(60, int(getattr(settings, "STILLOPEN_GMAIL_ALERT_DAYS", 14))))


def email_limit() -> int:
    return max(1, min(25, int(getattr(settings, "STILLOPEN_GMAIL_ALERT_MAX", 10))))


def ref_of(row: dict) -> str:
    """A short, stable name for a job in the list. The preview and the import each read Gmail afresh, so rows are picked by this, never by position."""
    key = tracking.norm_key(row["company"] or "", row["title"])
    return hashlib.sha256(f"{key}|{row['url']}".encode()).hexdigest()[:16]


def _sender(message: dict) -> str:
    for header in (message.get("payload") or {}).get("headers", []) or []:
        if str(header.get("name", "")).lower() == "from":
            return parseaddr(str(header.get("value", "")))[1].lower()
    return ""


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def fetch(owner) -> dict:
    """The jobs in the person's recent LinkedIn alert emails, in the shape `emailimport.check` and `emailimport.add` take (plus `ref` on each row).

    Raises GoogleError when the account is not connected, the read permission was not given, or Google refuses."""
    connection = googleconnect.require(owner, SCOPE_READ)
    window = days()
    query = f"from:({' OR '.join(ALERT_SENDERS)}) newer_than:{window}d"
    listing = googleconnect.api(connection, "GET", f"{API}/messages", params={"q": query, "maxResults": email_limit()})
    ids = [str(m.get("id", ""))[:64] for m in (listing.get("messages") or []) if m.get("id")][: email_limit()]

    rows: list[dict] = []
    seen: set[str] = set()
    read = unreadable = 0
    for gid in ids:
        meta = googleconnect.api(connection, "GET", f"{API}/messages/{gid}", params=[("format", "metadata"), ("metadataHeaders", "From")])
        if _sender(meta) not in ALERT_SENDERS:  # the search matched it, but only LinkedIn's own addresses are ever read
            continue
        if int(meta.get("sizeEstimate") or 0) > emailimport.MAX_BYTES:
            unreadable += 1
            continue
        message = googleconnect.api(connection, "GET", f"{API}/messages/{gid}", params={"format": "raw"})
        try:
            raw = base64.urlsafe_b64decode(str(message.get("raw", "")) + "=" * (-len(str(message.get("raw", ""))) % 4))
            found = emailimport.read(eml=raw)
        except (binascii.Error, ValueError, emailimport.EmailProblem):
            unreadable += 1
            continue
        read += 1
        for row in found["rows"]:
            ref = ref_of(row)
            if ref in seen:
                continue
            seen.add(ref)
            rows.append(row)

    problems: list[str] = []
    if not read and not unreadable:
        problems.append(
            f"No LinkedIn job-alert emails from the last {_plural(window, 'day')} were found in your Gmail. On LinkedIn, search for jobs and switch on Set alert; "
            "the next alert email will show up here."
        )
    else:
        problems.append(f"Read {_plural(read, 'LinkedIn alert email')} from the last {_plural(window, 'day')}.")
        if unreadable:
            problems.append(f"{_plural(unreadable, 'email')} could not be read (too large or not a job list), so {'it was' if unreadable == 1 else 'they were'} skipped.")
        if read and not rows:
            problems.append("None of those emails had a job we could read.")
    if len(rows) > emailimport.MAX_JOBS:
        problems.append(f"More than {emailimport.MAX_JOBS} jobs were found, so only the first {emailimport.MAX_JOBS} are shown.")
        rows = rows[: emailimport.MAX_JOBS]
    for number, row in enumerate(rows):
        row["index"] = number
        row["ref"] = ref_of(row)
    return {"rows": rows, "problems": problems, "subject": "", "emails": read}
