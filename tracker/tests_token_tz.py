"""A request signed in with a token runs on the person's own clock, the same as one signed in with a session."""
import datetime as dt
import json
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings

from allauth.account.models import EmailAddress

from tracker.models import ApiToken, Event, Interview, Notification, SiteConfig
from tracker.services import calendarfeed, pipeline
from tracker.tests_apply import job, person
from tracker.tests_mcp_http import call, text_of
from tracker.tests_tz import set_zone

User = get_user_model()

# 2026-10-25 20:00 UTC: already the 26th in the site's zone (Dhaka) and in Auckland, still the 25th in New York.
INSTANT = dt.datetime(2026, 10, 25, 20, 0, tzinfo=dt.timezone.utc)
# What 14:30 on 3 November means in each zone ("" = no zone set, so the site's). New York left summer time on 1 November.
AT_1430 = {
    "America/New_York": dt.datetime(2026, 11, 3, 19, 30, tzinfo=dt.timezone.utc),
    "Pacific/Auckland": dt.datetime(2026, 11, 3, 1, 30, tzinfo=dt.timezone.utc),
    "": dt.datetime(2026, 11, 3, 8, 30, tzinfo=dt.timezone.utc),
}


def people():
    """(zone name, user) for every zone above."""
    for zone in AT_1430:
        user = person(f"p{User.objects.count()}")
        yield zone, set_zone(user, zone) if zone else user


@override_settings(TIME_ZONE="Asia/Dhaka")
class BearerApi(TestCase):
    def setUp(self):
        cache.clear()

    def test_an_interview_time_means_the_persons_own_clock(self):
        for zone, user in people():
            with self.subTest(zone=zone):
                auth = {"HTTP_AUTHORIZATION": f"Bearer {ApiToken.issue(user, 'phone', can_write=True)[1]}"}
                app = job(user)
                r = self.client.post("/api/v1/interviews", {"application": app.pk, "scheduled_at": "2026-11-03T14:30", "kind": "video"},
                                     content_type="application/json", **auth)
                self.assertEqual(r.status_code, 200, r.content)
                self.assertEqual(Interview.objects.get(owner=user).scheduled_at, AT_1430[zone])
                listed = self.client.get("/api/v1/interviews", **auth).content.decode()
                self.assertIn('"2026-11-03T14:30"', listed)

    def test_a_file_download_is_dated_on_the_persons_day(self):
        user = set_zone(person(), "America/New_York")
        raw = ApiToken.issue(user, "phone", can_write=False)[1]
        with mock.patch("django.utils.timezone.now", return_value=INSTANT):
            r = self.client.get("/jobs/export.csv", HTTP_AUTHORIZATION=f"Bearer {raw}")
        self.assertIn("2026-10-25", r["Content-Disposition"])


@override_settings(TIME_ZONE="Asia/Dhaka")
class CalendarFeedLink(TestCase):
    def test_follow_ups_and_deadlines_start_from_the_persons_today(self):
        # at INSTANT New York is a day behind the site; five hours earlier Auckland is a day ahead of it
        for now, today in (
            (INSTANT, {"America/New_York": 25, "Pacific/Auckland": 26, "": 26}),
            (INSTANT - dt.timedelta(hours=5), {"America/New_York": 25, "Pacific/Auckland": 26, "": 25}),
        ):
            for zone, user in people():
                with self.subTest(zone=zone, now=now):
                    day = dt.date(2026, 10, today[zone])
                    job(user, company="Today", follow_up_date=day, deadline=day)
                    job(user, company="Yesterday", follow_up_date=day - dt.timedelta(days=1), deadline=day - dt.timedelta(days=1))
                    text = calendarfeed.build(user, now)
                    self.assertIn("Follow up: Today", text)
                    self.assertIn("Apply by: Today", text)
                    self.assertNotIn("Yesterday", text)


@override_settings(TIME_ZONE="Asia/Dhaka")
class McpEndpoint(TestCase):
    def setUp(self):
        cache.clear()
        SiteConfig.objects.filter(pk=SiteConfig.load().pk).update(mcp_remote_enabled=True)

    def tool(self, user, name, **arguments):
        return json.loads(text_of(call(self.client, ApiToken.issue(user, "ai", can_write=True)[1], name, arguments)))

    def test_an_interview_time_means_the_persons_own_clock(self):
        for zone, user in people():
            with self.subTest(zone=zone):
                row = self.tool(user, "add_interview", app_id=job(user).pk, when="2026-11-03T14:30")
                self.assertEqual(Interview.objects.get(owner=user).scheduled_at, AT_1430[zone])
                self.assertTrue(row["when"].startswith("2026-11-03T14:30"), row["when"])
                self.assertIn("03 Nov 2026 14:30", Event.objects.get(application__owner=user).text)

    def test_the_timeline_is_dated_on_the_persons_day(self):
        user = set_zone(person(), "America/New_York")
        app = job(user)
        # 22:00 on the 25th in New York, already the 26th in UTC
        Event.objects.create(application=app, kind="note", text="Called them", happened_at=INSTANT + dt.timedelta(hours=6))
        self.assertIn("2026-10-25 ", self.tool(user, "get_application", app_id=app.pk)["timeline"][0])


@override_settings(TIME_ZONE="Asia/Dhaka")
class ReminderEmail(TestCase):
    def test_it_gives_the_time_on_the_persons_own_clock(self):
        for zone, user in people():
            with self.subTest(zone=zone):
                EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
                item = Interview.objects.create(owner=user, application=job(user), scheduled_at=AT_1430[zone])
                self.assertTrue(pipeline.send_interview_reminders(user, [item]))
                self.assertIn("Tue 03 Nov, 14:30", mail.outbox[-1].body)
                self.assertIn("at 14:30", Notification.objects.get(owner=user).text)
