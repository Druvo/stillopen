"""Jobs from LinkedIn job-alert emails read from the person's own connected Gmail, with Google's HTTP faked: no real network anywhere.

The rules under test: only the button reads the mailbox; only LinkedIn's alert addresses are asked for and trusted; only read (GET) calls are
made; nothing from the mailbox is kept except the jobs the person ticks; everything is owner-only."""
import base64
import json
from email.message import EmailMessage
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse

from django.core.cache import cache

from tracker.models import Application, Event, GoogleConnection, MailMessage
from tracker.services import emailimport, gmailalerts
from tracker.services.googleconnect import SCOPE_SEND
from tracker.tests_emailimport import LINKEDIN_HTML
from tracker.tests_google import BASE, Base, FakeGoogle, Resp, connect

SECOND_HTML = """<html><body><table>
<tr><td><a href="https://www.linkedin.com/comm/jobs/view/3812345678/?trackingId=other">Senior Software Engineer</a><p>Acme Robotics</p><p>Berlin, Germany</p></td></tr>
<tr><td><a href="https://www.linkedin.com/comm/jobs/view/3877777777/?trackingId=new">Platform Engineer</a><p>Initech</p><p>Munich, Germany</p></td></tr>
</table></body></html>"""


def raw_email(html: str, sender: str = "jobalerts-noreply@linkedin.com", subject: str = "Your job alert") -> str:
    message = EmailMessage()
    message["From"] = f"LinkedIn Job Alerts <{sender}>"
    message["To"] = "me@gmail.example"
    message["Subject"] = subject
    message.set_content("Your job alert. Open it in an email app that shows HTML.")
    message.add_alternative(html, subtype="html")
    return base64.urlsafe_b64encode(message.as_bytes()).decode().rstrip("=")


class FakeMailbox(FakeGoogle):
    """A mailbox of messages {id: {"from": ..., "html": ..., "size": ...}} answering Gmail's list and get."""

    def __init__(self):
        super().__init__()
        self.mailbox: dict[str, dict] = {}
        self.queries: list[str] = []

    def __call__(self, method, url, headers=None, timeout=None, allow_redirects=None, **kw):
        path = urlparse(url).path
        if "gmail.googleapis.com" in url and path.endswith("/messages") and method == "GET":
            self.calls.append((method, url, kw))
            self.queries.append(kw["params"]["q"])
            return Resp(200, {"messages": [{"id": gid, "threadId": gid} for gid in self.mailbox]})
        if "gmail.googleapis.com" in url and "/messages/" in path and method == "GET" and not path.endswith("/send"):
            self.calls.append((method, url, kw))
            item = self.mailbox.get(path.rsplit("/", 1)[1])
            if item is None:
                return Resp(404, {})
            params = dict(kw["params"]) if isinstance(kw["params"], list) else kw["params"]
            if params.get("format") == "raw":
                return Resp(200, {"id": path.rsplit("/", 1)[1], "raw": raw_email(item["html"], item["from"])})
            return Resp(200, {"id": path.rsplit("/", 1)[1], "sizeEstimate": item.get("size", 5000), "payload": {"headers": [{"name": "From", "value": f"LinkedIn <{item['from']}>"}]}})
        return super().__call__(method, url, headers=headers, timeout=timeout, allow_redirects=allow_redirects, **kw)

    def gmail_calls(self):
        return [c for c in self.calls if "gmail.googleapis.com" in c[1]]

    def raw_reads(self):
        return [c for c in self.gmail_calls() if "/messages/" in c[1] and dict(c[2]["params"] if isinstance(c[2]["params"], list) else c[2]["params"]).get("format") == "raw"]


class AlertBase(Base):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.fake = FakeMailbox()
        patcher = mock.patch("tracker.services.googleconnect.requests.request", self.fake)  # over the base class's own fake; undone in reverse order
        patcher.start()
        self.addCleanup(patcher.stop)
        connect(self.a)
        self.fake.mailbox = {"m1": {"from": "jobalerts-noreply@linkedin.com", "html": LINKEDIN_HTML}}

    def preview(self, client=None):
        return self.post("/google/job-alerts/preview", client=client)

    def do_import(self, selected, client=None):
        return self.post("/google/job-alerts/import", {"selected": selected}, client=client)


class Preview(AlertBase):
    def test_lists_the_jobs_in_the_alert_without_adding_anything(self):
        r = self.preview()
        self.assertEqual(r.status_code, 200, r.content)
        data = r.json()
        self.assertEqual([x["title"] for x in data["rows"]], ["Senior Software Engineer", "Backend Developer"])
        self.assertEqual(data["emails"], 1)
        self.assertTrue(all(x["ref"] and x["importable"] for x in data["rows"]))
        self.assertEqual(data["will_add"], 2)
        self.assertEqual(Application.objects.filter(owner=self.a).count(), 0)

    def test_asks_gmail_only_for_linkedins_alert_addresses_recently(self):
        self.preview()
        (query,) = self.fake.queries
        self.assertIn("jobalerts-noreply@linkedin.com", query)
        self.assertIn("newer_than:14d", query)
        for sender in gmailalerts.ALERT_SENDERS:
            self.assertIn(sender, query)

    def test_only_reads_nothing_is_changed_in_gmail(self):
        self.preview()
        self.do_import([x["ref"] for x in self.preview().json()["rows"]])
        verbs = {c[0] for c in self.fake.gmail_calls()}
        self.assertEqual(verbs, {"GET"})
        self.assertEqual(self.fake.sent(), [])
        self.assertFalse([c for c in self.fake.gmail_calls() if any(w in urlparse(c[1]).path for w in ("modify", "trash", "delete", "send", "labels"))])

    def test_a_message_from_anyone_else_is_never_read(self):
        self.fake.mailbox["m2"] = {"from": "recruiter@evil.example", "html": SECOND_HTML}
        data = self.preview().json()
        self.assertNotIn("Platform Engineer", [x["title"] for x in data["rows"]])
        self.assertEqual(len(self.fake.raw_reads()), 1)  # the stranger's message body was not even downloaded
        self.assertEqual(data["emails"], 1)

    def test_a_lookalike_address_is_not_trusted(self):
        self.fake.mailbox = {"m1": {"from": "jobalerts-noreply@linkedin.com.evil.example", "html": LINKEDIN_HTML}}
        data = self.preview().json()
        self.assertEqual(data["rows"], [])
        self.assertIn("No LinkedIn job-alert emails", data["problems"][0])
        self.assertEqual(self.fake.raw_reads(), [])

    def test_the_same_job_in_two_emails_is_listed_once(self):
        self.fake.mailbox["m2"] = {"from": "jobs-listings@linkedin.com", "html": SECOND_HTML}
        titles = [x["title"] for x in self.preview().json()["rows"]]
        self.assertEqual(sorted(titles), ["Backend Developer", "Platform Engineer", "Senior Software Engineer"])

    def test_a_job_already_tracked_is_marked_and_not_importable(self):
        Application.objects.create(owner=self.a, company="Acme Robotics", role="Senior Software Engineer", url="https://www.linkedin.com/jobs/view/3812345678/", status=emailimport.tracking.starting_status())
        data = self.preview().json()
        by_title = {x["title"]: x for x in data["rows"]}
        self.assertFalse(by_title["Senior Software Engineer"]["importable"])
        self.assertTrue(by_title["Backend Developer"]["importable"])
        self.assertEqual(data["will_add"], 1)

    def test_an_oversized_email_is_skipped_without_downloading_it(self):
        self.fake.mailbox["m1"]["size"] = emailimport.MAX_BYTES + 1
        data = self.preview().json()
        self.assertEqual(data["rows"], [])
        self.assertEqual(self.fake.raw_reads(), [])
        self.assertTrue(any("could not be read" in p for p in data["problems"]))

    def test_an_empty_mailbox_says_what_to_do(self):
        self.fake.mailbox = {}
        data = self.preview().json()
        self.assertEqual(data["rows"], [])
        self.assertIn("Set alert", data["problems"][0])


class Import(AlertBase):
    def refs(self):
        return {x["title"]: x["ref"] for x in self.preview().json()["rows"]}

    def test_adds_only_the_ticked_jobs_as_saved_with_a_note_about_where_they_came_from(self):
        refs = self.refs()
        r = self.do_import([refs["Backend Developer"]])
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["added"], 1)
        (app,) = Application.objects.filter(owner=self.a)
        self.assertEqual((app.role, app.company, app.status.name), ("Backend Developer", "Globex GmbH", "Saved"))
        self.assertEqual(app.url, "https://www.linkedin.com/jobs/view/3899999999/")
        self.assertEqual(Event.objects.get(application=app).text, gmailalerts.NOTE)

    def test_importing_twice_adds_nothing_the_second_time(self):
        refs = list(self.refs().values())
        self.assertEqual(self.do_import(refs).json()["added"], 2)
        again = self.do_import(refs).json()
        self.assertEqual((again["added"], again["skipped_count"]), (0, 2))
        self.assertEqual(Application.objects.filter(owner=self.a).count(), 2)

    def test_nothing_from_the_mailbox_is_kept_except_the_ticked_jobs(self):
        self.do_import(list(self.refs().values()))
        self.assertEqual(MailMessage.objects.count(), 0)
        blob = " ".join(f"{a.notes} {a.description} {a.company} {a.role}" for a in Application.objects.all())
        for private in ("Preheader", "me@gmail.example", "Open it in an email app", "trackingId"):
            self.assertNotIn(private, blob)

    def test_it_needs_at_least_one_tick_and_a_job_that_is_still_in_the_mailbox(self):
        self.assertEqual(self.do_import([]).status_code, 400)
        r = self.do_import(["0123456789abcdef"])
        self.assertEqual(r.status_code, 400)
        self.assertIn("no longer in your alert emails", r.json()["error"])
        self.assertEqual(Application.objects.count(), 0)

    def test_a_row_picked_in_the_preview_still_imports_if_a_new_email_arrives_before_you_press_add(self):
        refs = self.refs()
        self.fake.mailbox = {"m0": {"from": "jobs-listings@linkedin.com", "html": SECOND_HTML}, **self.fake.mailbox}  # arrives first, shifting every position
        r = self.do_import([refs["Backend Developer"]])
        self.assertEqual(r.json()["added"], 1)
        (app,) = Application.objects.filter(owner=self.a)
        self.assertEqual(app.role, "Backend Developer")


class Access(AlertBase):
    def test_signed_out_is_refused(self):
        from django.test import Client
        anonymous = Client()
        for path, body in (("/google/job-alerts/preview", {}), ("/google/job-alerts/import", {"selected": ["x"]})):
            r = anonymous.post(f"{BASE}{path}", data=json.dumps(body), content_type="application/json")
            self.assertIn(r.status_code, (401, 403), path)
        self.assertEqual(self.fake.gmail_calls(), [])

    def test_a_person_without_a_connection_cannot_use_anyone_elses(self):
        self.client.force_login(self.b)  # alice is connected, bob is not
        r = self.preview()
        self.assertEqual(r.status_code, 400)
        self.assertIn("Connect your Google account", r.json()["error"])
        self.assertEqual(self.do_import(["x"]).status_code, 400)
        self.assertEqual(self.fake.gmail_calls(), [])
        self.assertEqual(Application.objects.count(), 0)

    def test_importing_adds_to_the_signed_in_persons_own_tracker_only(self):
        connect(self.b)
        self.client.force_login(self.b)
        refs = [x["ref"] for x in self.preview().json()["rows"]]
        self.do_import(refs)
        self.assertEqual(Application.objects.filter(owner=self.b).count(), 2)
        self.assertEqual(Application.objects.filter(owner=self.a).count(), 0)

    def test_without_the_read_permission_it_asks_to_reconnect(self):
        GoogleConnection.objects.filter(owner=self.a).update(scopes=[SCOPE_SEND])
        r = self.preview()
        self.assertEqual(r.status_code, 400)
        self.assertIn("Reconnect", r.json()["error"])
        self.assertEqual(self.fake.gmail_calls(), [])

    def test_only_the_button_reaches_the_mailbox(self):
        root = Path(__file__).resolve().parent
        sources = list(root.rglob("*.py")) + [root.parent / "mcp_server.py"]
        callers = [p.relative_to(root).as_posix() for p in sources if "gmailalerts.fetch(" in p.read_text(encoding="utf-8", errors="ignore") and not p.name.startswith("tests_")]
        self.assertEqual(sorted(callers), ["api/google.py"])  # the two routes; no command, scheduler, MCP tool or AI client
        in_routes = (root / "api" / "google.py").read_text(encoding="utf-8")
        self.assertEqual(in_routes.count("gmailalerts.fetch("), 2)
