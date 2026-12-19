"""The public candidate directory: who may be shown, how a card and a page are built, and the one place a profile's address is made.

Rules: only a profile its owner published, that the site owner has not blocked, whose account is active, and only while the site switch
`SiteConfig.public_profiles_enabled` is on. Nothing here ever reads the account's own email, CV, notes or jobs -- a page shows only the
fields the person typed into their public profile."""
import re
import secrets
from urllib.parse import urlparse

from django.db.models import Q
from django.utils.text import slugify

from ..models import PublicProfile

RESERVED = {"new", "edit", "feed", "search", "admin", "api", "app", "me", "page", "static"}
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,38}[a-z0-9]$")
PAGE_SIZE = 24


def visible():
    return PublicProfile.objects.filter(published=True, blocked=False, owner__is_active=True).select_related("owner")


def initials(name: str) -> str:
    parts = [p for p in re.split(r"\s+", name.strip()) if p]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


def make_slug(name: str) -> str:
    """A free address from a name, with a short random tail so two people with the same name never clash or guess each other's."""
    base = slugify(name)[:28].strip("-") or "candidate"
    while True:
        slug = f"{base}-{secrets.token_hex(2)}"
        if slug not in RESERVED and not PublicProfile.objects.filter(slug=slug).exists():
            return slug


def hide_email(address: str) -> str:
    """`jane@example.com` as `jane [at] example.com`: still readable by a person, not an easy catch for a simple scraper."""
    return address.replace("@", " [at] ")


def search(params) -> "tuple[object, dict]":
    """The directory's filtered list and the cleaned filters (unknown values dropped, never trusted)."""
    q = " ".join((params.get("q") or "").split())[:80]
    mode = params.get("mode", "")
    mode = mode if mode in {k for k, _ in PublicProfile.MODES if k} else ""
    open_only = params.get("open") == "1"
    rows = visible()
    if q:
        for word in q.split()[:5]:
            rows = rows.filter(
                Q(display_name__icontains=word) | Q(headline__icontains=word) | Q(skills__icontains=word)
                | Q(location__icontains=word) | Q(open_to_roles__icontains=word)
            )
    if open_only:
        rows = rows.filter(open_to_work=True)
    if mode:
        rows = rows.filter(work_mode=mode)
    # people who are open to work first, then the most recently updated
    return rows.order_by("-open_to_work", "-updated_at", "id"), {"q": q, "mode": mode, "open": open_only}


def card(profile: PublicProfile) -> dict:
    return {
        "profile": profile, "initials": initials(profile.display_name or profile.slug),
        "skills": profile.skill_list()[:4], "more_skills": max(0, len(profile.skill_list()) - 4),
    }


def contacts(profile: PublicProfile) -> list[dict]:
    """The ways to reach the person, only those they filled in. Links are https only and shown as plain text of their host."""
    out = []
    if profile.contact_email:
        out.append({"kind": "Email", "label": hide_email(profile.contact_email), "href": f"mailto:{profile.contact_email}"})
    for field, label in (("website_url", "Website"), ("linkedin_url", "LinkedIn"), ("github_url", "GitHub"),
                         ("facebook_url", "Facebook"), ("instagram_url", "Instagram")):
        url = getattr(profile, field)
        if url and urlparse(url).scheme == "https":
            out.append({"kind": label, "label": urlparse(url).netloc + urlparse(url).path.rstrip("/"), "href": url})
    return out
