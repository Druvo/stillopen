"""The public candidate directory: opt-in, nothing private leaks, a page disappears the moment it is taken down, and the API only touches its owner's page."""
import json

from django.core.cache import cache
from django.test import TestCase

from tracker.models import PublicProfile, SiteConfig
from tracker.services import people
from tracker.tests_apply import person
from tracker.tests_cv import PW


def put(client, payload):
    return client.put("/api/v1/public-profile", data=json.dumps(payload), content_type="application/json")


GOOD = {"display_name": "Ada Lovelace", "headline": "Senior .NET engineer", "published": True, "skills": "C#\n.NET\nSQL Server"}


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.ada, self.bob = person("ada"), person("bob")
        self.client.login(username="ada", password=PW)


class Editing(Base):
    def test_a_new_person_has_a_blank_private_page(self):
        data = self.client.get("/api/v1/public-profile").json()
        self.assertFalse(data["published"])
        self.assertFalse(data["live"])
        self.assertFalse(PublicProfile.objects.exists())

    def test_saving_makes_an_address_and_publishes(self):
        data = put(self.client, GOOD).json()
        self.assertTrue(data["live"])
        self.assertRegex(data["slug"], r"^ada-lovelace-[0-9a-f]{4}$")
        self.assertEqual(self.client.get(data["path"]).status_code, 200)

    def test_cannot_publish_without_a_name_and_headline(self):
        r = put(self.client, {"published": True})
        self.assertNotEqual(r.status_code, 200)
        self.assertFalse(PublicProfile.objects.filter(published=True).exists())

    def test_links_must_be_https_and_on_the_right_site(self):
        for field, bad in (("linkedin_url", "https://evil.example.com/in/ada"), ("github_url", "http://github.com/ada"),
                           ("website_url", "javascript:alert(1)"), ("facebook_url", "https://notfacebook.com/ada")):
            r = put(self.client, {**GOOD, field: bad})
            self.assertNotEqual(r.status_code, 200, field)
        ok = put(self.client, {**GOOD, "linkedin_url": "https://www.linkedin.com/in/ada", "github_url": "github.com/ada"})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["github_url"], "https://github.com/ada")

    def test_the_slug_is_unique_and_checked(self):
        put(self.client, {**GOOD, "slug": "ada-l"})
        self.client.login(username="bob", password=PW)
        self.assertNotEqual(put(self.client, {**GOOD, "slug": "ada-l"}).status_code, 200)
        self.assertNotEqual(put(self.client, {**GOOD, "slug": "new"}).status_code, 200)
        self.assertNotEqual(put(self.client, {**GOOD, "slug": "Bad Slug!"}).status_code, 200)

    def test_skill_and_role_lists_are_limited(self):
        self.assertNotEqual(put(self.client, {**GOOD, "skills": "\n".join(f"s{i}" for i in range(21))}).status_code, 200)
        self.assertNotEqual(put(self.client, {**GOOD, "open_to_roles": "\n".join(f"r{i}" for i in range(9))}).status_code, 200)

    def test_an_edit_that_sends_one_field_keeps_the_rest(self):
        put(self.client, GOOD)
        data = put(self.client, {"location": "Dhaka"}).json()
        self.assertEqual(data["display_name"], "Ada Lovelace")
        self.assertEqual(data["location"], "Dhaka")

    def test_deleting_removes_the_page(self):
        slug = put(self.client, GOOD).json()["slug"]
        self.client.delete("/api/v1/public-profile")
        self.assertEqual(self.client.get(f"/people/{slug}/").status_code, 404)

    def test_the_account_email_is_never_filled_in(self):
        data = put(self.client, GOOD).json()
        self.assertEqual(data["contact_email"], "")
        page = self.client.get(f"/people/{data['slug']}/").content.decode()
        self.assertNotIn("ada@example.com", page)

    def test_signed_out_cannot_use_the_api(self):
        self.client.logout()
        self.assertIn(self.client.get("/api/v1/public-profile").status_code, (401, 403))

    def test_one_person_cannot_change_another_persons_page(self):
        slug = put(self.client, GOOD).json()["slug"]
        self.client.login(username="bob", password=PW)
        put(self.client, {**GOOD, "display_name": "Bob", "headline": "Other"})
        self.assertEqual(PublicProfile.objects.get(slug=slug).display_name, "Ada Lovelace")
        self.assertEqual(PublicProfile.objects.filter(owner=self.bob).count(), 1)


class PublicPages(Base):
    def setUp(self):
        super().setUp()
        self.slug = put(self.client, {**GOOD, "open_to_work": True, "open_to_roles": "Tech lead", "availability": "In 30 days",
                                      "contact_email": "ada@work.example", "linkedin_url": "https://www.linkedin.com/in/ada", "location": "Dhaka"}).json()["slug"]
        self.client.logout()

    def test_directory_and_page_need_no_sign_in(self):
        r = self.client.get("/people/")
        self.assertContains(r, "Ada Lovelace")
        self.assertContains(r, "Open to work")
        page = self.client.get(f"/people/{self.slug}/")
        self.assertContains(page, "Senior .NET engineer")
        self.assertContains(page, "Tech lead")
        self.assertContains(page, "ada [at] work.example")
        self.assertContains(page, "https://www.linkedin.com/in/ada")

    def test_nothing_private_is_on_the_page(self):
        body = self.client.get(f"/people/{self.slug}/").content.decode()
        for secret in ("ada@example.com", "salary", "notice"):
            self.assertNotIn(secret, body)

    def test_unpublished_blocked_and_inactive_are_hidden(self):
        row = PublicProfile.objects.get(slug=self.slug)
        for change in ({"published": False}, {"blocked": True}):
            PublicProfile.objects.filter(pk=row.pk).update(**change)
            self.assertEqual(self.client.get(f"/people/{self.slug}/").status_code, 404, change)
            self.assertNotContains(self.client.get("/people/"), "Ada Lovelace")
            PublicProfile.objects.filter(pk=row.pk).update(published=True, blocked=False)
        self.ada.is_active = False
        self.ada.save()
        self.assertEqual(self.client.get(f"/people/{self.slug}/").status_code, 404)

    def test_the_site_switch_hides_everything(self):
        SiteConfig.objects.filter(pk=1).update(public_profiles_enabled=False)
        self.assertEqual(self.client.get("/people/").status_code, 404)
        self.assertEqual(self.client.get(f"/people/{self.slug}/").status_code, 404)

    def test_search_engines_are_told_to_skip_unless_the_person_agreed(self):
        self.assertContains(self.client.get(f"/people/{self.slug}/"), 'content="noindex,nofollow"')
        self.assertNotIn(self.slug, self.client.get("/sitemap.xml").content.decode())
        PublicProfile.objects.filter(slug=self.slug).update(indexable=True)
        self.assertContains(self.client.get(f"/people/{self.slug}/"), 'content="index,follow"')
        self.assertIn(self.slug, self.client.get("/sitemap.xml").content.decode())

    def test_the_noindex_directory_is_not_in_the_sitemap(self):
        self.assertNotIn("/people/<", self.client.get("/sitemap.xml").content.decode())

    def test_deleting_a_hidden_page_does_not_bring_it_back(self):
        PublicProfile.objects.filter(slug=self.slug).update(blocked=True)
        self.client.login(username="ada", password=PW)
        self.client.delete("/api/v1/public-profile")
        row = PublicProfile.objects.get(owner=self.ada)
        self.assertEqual((row.display_name, row.contact_email, row.published), ("", "", False))
        data = put(self.client, GOOD).json()
        self.assertTrue(data["blocked"])
        self.assertFalse(data["live"])
        self.assertEqual(self.client.get(f"/people/{data['slug']}/").status_code, 404)

    def test_filters(self):
        self.client.login(username="bob", password=PW)
        put(self.client, {"display_name": "Bob Builder", "headline": "Designer", "published": True, "skills": "Figma", "work_mode": "remote"})
        self.client.logout()
        self.assertContains(self.client.get("/people/?q=figma"), "Bob Builder")
        self.assertNotContains(self.client.get("/people/?q=figma"), "Ada Lovelace")
        self.assertContains(self.client.get("/people/?open=1"), "Ada Lovelace")
        self.assertNotContains(self.client.get("/people/?open=1"), "Bob Builder")
        self.assertContains(self.client.get("/people/?mode=remote"), "Bob Builder")
        self.assertEqual(self.client.get("/people/?mode=<script>&q=%27%3E").status_code, 200)

    def test_text_is_escaped(self):
        PublicProfile.objects.filter(slug=self.slug).update(display_name="<script>alert(1)</script>", summary="<img src=x onerror=alert(1)>")
        body = self.client.get(f"/people/{self.slug}/").content.decode() + self.client.get("/people/").content.decode()
        self.assertNotIn("<script>alert(1)", body)
        self.assertNotIn("<img src=x", body)

    def test_open_to_work_people_are_listed_first(self):
        self.client.login(username="bob", password=PW)
        put(self.client, {"display_name": "Zed", "headline": "Later", "published": True})
        rows = list(people.search({})[0])
        self.assertEqual(rows[0].slug, self.slug)

    def test_only_the_person_agreed_to_show_is_in_the_export(self):
        self.client.login(username="ada", password=PW)
        data = self.client.get("/profile/export/").json()
        self.assertEqual(data["public_profile"]["slug"], self.slug)
