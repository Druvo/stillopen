"""A person's own public candidate page (see services/people.py). Reads and writes only the signed-in person's row; the public pages
themselves are plain Django views that read only published, unblocked rows."""
from typing import Any

from django.urls import reverse
from ninja import Body, Router

from ..forms import PublicProfileForm
from ..models import PublicProfile, SiteConfig
from ..services import people
from .common import validate_form

router = Router()

Raw = Body[dict[str, Any]]
FIELDS = list(PublicProfileForm.Meta.fields)


def _own(user):
    return PublicProfile.objects.filter(owner=user).first()


def _item(request, row) -> dict:
    config = SiteConfig.load()
    values = {f: (getattr(row, f) if row else PublicProfileForm.base_fields[f].initial) for f in FIELDS}
    for key in ("slug", "display_name", "headline", "summary", "location", "skills", "open_to_roles", "work_mode", "availability",
                "contact_email", "website_url", "linkedin_url", "github_url", "facebook_url", "instagram_url"):
        values[key] = values[key] or ""
    values["published"] = bool(values["published"])
    values["indexable"] = bool(values["indexable"])
    values["open_to_work"] = bool(values["open_to_work"])
    live = bool(row and row.visible and config.public_profiles_enabled)
    return {
        **values, "site_enabled": config.public_profiles_enabled, "blocked": bool(row and row.blocked), "live": live,
        "path": reverse("person_detail", args=[row.slug]) if row and row.slug else "",
        "directory_path": reverse("people"),
        "modes": [{"value": k, "label": v} for k, v in PublicProfile.MODES],
    }


@router.get("/public-profile", summary="This person's public candidate page (blank when none yet)")
def get_public_profile(request):
    return _item(request, _own(request.user))


@router.put("/public-profile", summary="Save this person's public candidate page")
def put_public_profile(request, payload: Raw):
    row = _own(request.user)
    current = {f: getattr(row, f) for f in FIELDS} if row else {}
    form = PublicProfileForm({**current, **payload}, instance=row)
    validate_form(form)
    saved = form.save(commit=False)
    saved.owner = request.user
    if not saved.slug:
        saved.slug = people.make_slug(saved.display_name or request.user.username)
    saved.save()
    return _item(request, saved)


@router.delete("/public-profile", summary="Take the page down and delete what was typed into it")
def delete_public_profile(request):
    row = _own(request.user)
    if row is None:
        return {"ok": True}
    if not row.blocked:
        row.delete()
        return {"ok": True}
    # A page the site owner hid keeps that mark, or deleting and saving again would put it straight back. Everything typed into it still goes.
    for name in FIELDS:
        if name != "slug":
            setattr(row, name, PublicProfile._meta.get_field(name).get_default())
    row.save()
    return {"ok": True}
