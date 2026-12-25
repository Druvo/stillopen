"""What an employer's reply seems to say, so the person can be *offered* the matching status. Fixed phrase rules, no AI, no network.

It reads only the short snippet already saved from a job's own conversation (`MailMessage`); nothing new is read from the mailbox and
nothing moves without the person's tap. A reply that is not plainly one of these says nothing: a wrong offer to mark a job Rejected is
worse than none."""
import re

from tracker.models import MailMessage, SiteConfig
from tracker.services import board

# Checked in this order: a rejection often thanks the person for interviewing, or mentions an offer that went to someone else.
RULES = [
    ("Rejected", (
        r"(not|n't) (be )?(moving|proceeding|progressing) (forward|ahead|further)?\b.{0,20}(with )?(your|you)\b",
        r"(will|are|have decided) not (be )?(moving|proceed|progress)(ing)? (forward|ahead|with your)",
        r"(move|moving|proceed|proceeding) (forward )?with other (candidates|applicants)",
        r"(you|your application) (were|was|has) not (been )?(selected|successful|shortlisted)",
        r"(position|role) has (now )?been filled",
        r"unfortunately.{0,80}(application|candidacy|not (be )?(moving|proceeding|offering))",
    )),
    ("Offer", (
        r"(pleased|happy|delighted|excited) to (offer you|extend (you )?an offer)",
        r"offer you the (position|role|job)\b",
        r"(attached|enclosed) is your offer( letter)?\b",
    )),
    ("Interview", (
        r"(invite|inviting) you (to|for) (an? )?([a-z]+ )?(interview|call|chat|conversation)\b",
        r"(like|love) to (schedule|arrange|set up|book) (an? )?([a-z]+ )?(interview|call|chat|conversation)\b",
        r"(like|love) to interview you\b",
        r"(share|send|let (us|me) know) your availability\b",
    )),
]
REASONS = {
    "Rejected": "The latest reply reads like a no.",
    "Offer": "The latest reply reads like an offer.",
    "Interview": "The latest reply reads like an invitation to talk.",
}


def classify(snippet: str) -> str | None:
    """"Rejected", "Offer", "Interview" or None."""
    text = " ".join((snippet or "").replace("’", "'").lower().split())
    for name, patterns in RULES:
        if any(re.search(p, text) for p in patterns):
            return name
    return None


def suggest_for_replies(app) -> dict | None:
    """The status to offer (never to apply) from the newest reply that plainly says something, or None."""
    if not SiteConfig.load().reply_suggestions_enabled:
        return None
    for snippet in MailMessage.objects.filter(application=app, from_me=False).order_by("-sent_at", "-id").values_list("snippet", flat=True):
        name = classify(snippet)
        if name:
            status = board.suggest_for(app, name)
            return {**status, "reason": REASONS[name]} if status else None
    return None
