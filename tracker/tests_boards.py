"""Teamtailor, Personio, Rippling and Workday company boards."""
from unittest import mock

from django.test import SimpleTestCase

from tracker.forms import board_token_from
from tracker.models import JobSource
from tracker.services import scan
from tracker.services.netguard import FetchError


def reply(json=None, content=b"", status=200):
    return mock.Mock(status_code=status, content=content, json=mock.Mock(return_value=json))


TEAMTAILOR = b"""<rss xmlns:tt="https://teamtailor.com/locations"><channel><item><title>Backend Engineer</title>
<link>https://acme.teamtailor.com/jobs/1</link><description>&lt;p&gt;Python&lt;/p&gt;</description>
<tt:locations><tt:location><tt:city>Paris</tt:city><tt:country>France</tt:country></tt:location></tt:locations></item></channel></rss>"""
PERSONIO = b"""<workzag-jobs><position><id>7</id><office>Munich</office><additionalOffices><office>Berlin</office></additionalOffices>
<name>Backend Engineer</name><jobDescriptions><jobDescription><value>&lt;b&gt;Django&lt;/b&gt;</value></jobDescription></jobDescriptions></position></workzag-jobs>"""


class Boards(SimpleTestCase):
    @mock.patch("tracker.services.scan.safe_get")
    def test_teamtailor_and_personio_feeds(self, get):
        get.return_value = reply(content=TEAMTAILOR)
        [row] = scan.fetch_teamtailor("acme")
        self.assertEqual((row["title"], row["location"], row["url"]), ("Backend Engineer", "Paris, France", "https://acme.teamtailor.com/jobs/1"))
        self.assertNotIn("<p>", row["description"])
        get.return_value = reply(content=PERSONIO)
        [row] = scan.fetch_personio("acme")
        self.assertEqual((row["location"], row["url"]), ("Munich; Berlin", "https://acme.jobs.personio.de/job/7"))
        self.assertIn("Django", row["description"])

    @mock.patch("tracker.services.scan.safe_get")
    def test_broken_feed_and_error_status(self, get):
        for answer in (reply(content=b"<nope"), reply(status=404)):
            get.return_value = answer
            with self.assertRaises(FetchError):
                scan.fetch_teamtailor("acme")

    @mock.patch("tracker.services.scan.safe_get")
    def test_rippling_joins_the_places_of_one_job(self, get):
        job = {"name": "Engineer", "url": "https://ats.rippling.com/acme/jobs/1"}
        get.return_value = reply([{**job, "workLocation": {"label": "Berlin"}}, {**job, "workLocation": {"label": "Paris"}}])
        [row] = scan.fetch_rippling("acme")
        self.assertIn("Paris", row["location"])

    @mock.patch("tracker.services.scan.requests.post")
    def test_workday_pages_and_builds_links_on_its_own_host(self, post):
        page = lambda n, total: reply({"total": total, "jobPostings": [{"title": "Engineer", "externalPath": f"/job/{n}", "locationsText": "Pune"}]})
        post.side_effect = [page(1, 2), page(2, 0)]
        rows = scan.fetch_workday("acme_wd5_Careers")
        self.assertEqual([r["url"] for r in rows], ["https://acme.wd5.myworkdayjobs.com/Careers/job/1", "https://acme.wd5.myworkdayjobs.com/Careers/job/2"])
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        with self.assertRaises(FetchError):
            scan.fetch_workday("evil.example.com")

    def test_pasted_careers_addresses(self):
        for connector, address, token in (
            ("teamtailor", "https://acme.teamtailor.com/jobs", "acme"),
            ("personio", "https://acme.jobs.personio.com/", "acme"),
            ("rippling", "https://ats.rippling.com/en-GB/acme/jobs", "acme"),
            ("workday", "https://acme.wd5.myworkdayjobs.com/en-US/Careers/job/x", "acme_wd5_Careers"),
            ("workday", "https://example.com/Careers", ""),
        ):
            self.assertEqual(board_token_from(connector, address), token)
            self.assertIn(connector, JobSource.OWN_CONNECTORS)
