"""Fixtures for the public-profile route (see `_world_modules` in tests_api.py): one page per person."""
from .models import PublicProfile


def world(owner, ids):
    page = PublicProfile.objects.create(owner=owner, slug=f"{owner.username}-page", display_name=owner.username, headline="Engineer")
    return {"public_profile_id": page.pk}
