"""The search engine a candidate relies on without any AI: out-of-the-box sources, smarter matching, location
relevance, free scoring, shared caching, automatic searching, and the new free connectors."""
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from tracker import seed
from tracker.models import Application, JobSource, ScanRun, SearchArea, SiteConfig, UserProfile
from tracker.seed_sources import COMPANIES, DEFAULT_SOURCES, FEEDS
from tracker.services import fit, scan
from tracker.services.netguard import FetchError

User = get_user_model()
PW = "correct-horse-battery-staple"
CV = "Backend engineer. C#, SQL Server, REST APIs, Docker, Kubernetes, payment systems."


def person(name="rina", roles="Backend Engineer", cv=CV, **extra):
    u = User.objects.create_user(name, email=f"{name}@example.com", password=PW)
    UserProfile.objects.filter(user=u).update(target_roles=roles, profile_cv=cv, onboarding_done=True, **extra)
    return u


BIG = ("Build REST APIs in C# on SQL Server with Docker and Kubernetes for payment systems, with microservices, "
       "deployment pipelines, monitoring, testing and reliability work across the platform.")
DULL = ("Our office has a kitchen and a view and a lovely rooftop garden where staff share lunches on Fridays, "
        "plus yoga mornings, bicycle parking and quarterly picnics for every colleague.")


def job(title="Backend Engineer", url="https://x.test/1", location="Remote", company="Acme", description=BIG):
    return {"title": title, "url": url, "location": location, "company": company, "description": description}


class TitleMatching(TestCase):
    def test_words_in_any_order_and_synonyms(self):
        roles = ["backend engineer"]
        for title in ["Backend Engineer", "Senior Software Engineer, Back-end", "Backend Developer", "Back End Developer (Remote)", "Staff Backend Engineer"]:
            self.assertTrue(scan._matches(title, roles), title)

    def test_unrelated_titles_do_not_match(self):
        roles = ["backend engineer"]
        for title in ["Marketing Manager", "Frontend Engineer", "Backend Account Executive", "Data Scientist", ""]:
            self.assertFalse(scan._matches(title, roles), title)

    def test_seniority_words_in_the_role_do_not_block_a_match(self):
        self.assertTrue(scan._matches("Backend Engineer II", ["senior backend engineer"]))

    def test_phrase_still_matches(self):
        self.assertTrue(scan._matches("Solutions Architect, Payments", ["solutions architect"]))

    def test_no_roles_matches_nothing(self):
        self.assertFalse(scan._matches("Backend Engineer", []))


class EngineRuns(TestCase):
    def setUp(self):
        cache.clear()
        self.u = person()
        self.src = JobSource.objects.create(name="Acme", connector="greenhouse", board_token="acme")

    def run_scan(self, postings, user=None, **settings_kw):
        with mock.patch("tracker.services.scan.fetch_greenhouse", return_value=postings), override_settings(**settings_kw):
            return scan.start_run(user or self.u, background=False)

    def test_new_jobs_keep_their_description_and_get_a_free_score(self):
        self.run_scan([job()])
        app = Application.objects.get(owner=self.u)
        self.assertIn("REST APIs", app.description)
        self.assertIsNotNone(app.score)
        self.assertEqual(app.ai_method, "keywords")
        self.assertEqual(app.status.name, "Evaluated")  # fit already checked: nothing to press

    def test_location_is_read_from_the_feed_not_only_the_description(self):
        self.run_scan([job(location="Berlin, Germany", description="Backend role.")])
        app = Application.objects.get(owner=self.u)
        self.assertEqual(app.country, "DE")

    def test_clear_location_mismatch_is_left_out_but_still_recorded_publicly(self):
        SearchArea.objects.create(owner=self.u, place="Bangladesh", allow_onsite=True, allow_hybrid=True)
        UserProfile.objects.filter(user=self.u).update(home_country="BD")
        run = self.run_scan([job(location="Berlin, Germany", description="On-site in Berlin."), job(title="Backend Engineer II", url="https://x.test/2", location="Dhaka, Bangladesh", description="On-site in Dhaka.")])
        self.assertEqual(Application.objects.filter(owner=self.u).count(), 1)
        self.assertEqual(Application.objects.get(owner=self.u).country, "BD")
        entry = run.entries.get()
        self.assertEqual((entry.matched, entry.outside, entry.added), (2, 1, 1))
        from tracker.models import Posting
        self.assertEqual(Posting.objects.count(), 2)

    def test_unknown_location_is_never_excluded(self):
        SearchArea.objects.create(owner=self.u, place="Bangladesh", allow_onsite=True)
        self.run_scan([job(location="", description="Backend role, details to follow.")])
        self.assertEqual(Application.objects.filter(owner=self.u).count(), 1)

    def test_worldwide_remote_fits_a_remote_search_anywhere(self):
        SearchArea.objects.create(owner=self.u, place="Anywhere", allow_remote=True)
        self.run_scan([job(location="Worldwide", description="Fully remote, work from anywhere.")])
        self.assertEqual(Application.objects.filter(owner=self.u).count(), 1)

    def test_same_job_on_two_sources_is_added_once(self):
        JobSource.objects.create(name="Remotive", connector="remotive", board_token="all")
        with mock.patch("tracker.services.scan.fetch_greenhouse", return_value=[job(url="https://a.test/1")]), \
                mock.patch("tracker.services.scan.fetch_remotive", return_value=[job(url="https://b.test/1")]):
            run = scan.start_run(self.u, background=False)
        self.assertEqual(Application.objects.filter(owner=self.u).count(), 1)
        self.assertEqual(run.added, 1)

    def test_cap_keeps_the_best_matches_first(self):
        weak = job(title="Backend Engineer", url="https://x.test/weak", description=DULL)
        strong = job(title="Backend Engineer", url="https://x.test/strong", company="Strongco", description=BIG)
        run = self.run_scan([weak, strong], STILLOPEN_SCAN_MAX_NEW=1)
        self.assertEqual(Application.objects.get(owner=self.u).url, "https://x.test/strong")
        self.assertIn("best new matches", run.note)
        self.assertEqual(run.error, "")  # information, not a failure

    def test_role_matches_outrank_skill_only_matches(self):
        titled = job(title="Backend Engineer", url="https://x.test/t", company="T", description=DULL)
        skills = job(title="Platform Developer", url="https://x.test/s", company="S", description=BIG)
        self.run_scan([skills, titled], STILLOPEN_SCAN_MAX_NEW=1, STILLOPEN_SKILL_MATCH_MIN_OVERLAP=3)
        self.assertEqual(Application.objects.get(owner=self.u).url, "https://x.test/t")

    def test_one_broken_source_does_not_stop_the_others(self):
        JobSource.objects.create(name="Lever Co", connector="lever", board_token="levco")
        with mock.patch("tracker.services.scan.fetch_greenhouse", side_effect=FetchError("HTTP 500")), \
                mock.patch("tracker.services.scan.fetch_lever", return_value=[job(url="https://l.test/1")]):
            run = scan.start_run(self.u, background=False)
        self.assertEqual(run.added, 1)
        self.assertEqual(run.entries.get(source_name="Acme").error, "HTTP 500")

    @override_settings(STILLOPEN_SCAN_CACHE_SECONDS=600)
    def test_sources_are_read_once_for_everyone_searching(self):
        other = person("sam")
        with mock.patch("tracker.services.scan.fetch_greenhouse", return_value=[job()]) as fetch:
            scan.start_run(self.u, background=False)
            scan.start_run(other, background=False)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(Application.objects.filter(owner=other).count(), 1)

    def test_second_persons_search_makes_no_duplicate_sighting_writes(self):
        from tracker.models import Posting, PostingSighting
        other = person("sam")
        self.run_scan([job()])
        self.run_scan([job()], user=other)
        self.assertEqual(Posting.objects.count(), 1)
        self.assertEqual(PostingSighting.objects.count(), 1)

    def test_old_sightings_are_pruned(self):
        from tracker.models import Posting, PostingSighting
        self.run_scan([job()])
        posting = Posting.objects.get()
        PostingSighting.objects.create(posting=posting, seen_date=timezone.localdate() - timedelta(days=400))
        self.run_scan([job(url="https://x.test/other")])
        self.assertFalse(PostingSighting.objects.filter(seen_date__lt=timezone.localdate() - timedelta(days=180)).exists())

    def test_a_candidate_with_no_cv_still_gets_title_matches(self):
        bare = person("bare", cv="")
        self.run_scan([job()], user=bare)
        app = Application.objects.get(owner=bare)
        self.assertIsNone(app.score)

    def test_nothing_is_ever_sent_to_an_ai(self):
        UserProfile.objects.filter(user=self.u).update(ai_provider="openai")
        with mock.patch("tracker.services.ai._openai") as paid:
            self.run_scan([job()])
        paid.assert_not_called()


class ClearlyOutside(TestCase):
    def setUp(self):
        self.u = person()
        self.area = SearchArea.objects.create(owner=self.u, place="Malaysia", allow_onsite=True)

    def test_only_when_every_area_says_no(self):
        berlin = Application(owner=self.u, company="x", role="y", country="DE", arrangement="onsite", location_text="Berlin")
        kl = Application(owner=self.u, company="x", role="y", country="MY", arrangement="onsite", location_text="Kuala Lumpur")
        self.assertTrue(fit.clearly_outside(berlin, [self.area]))
        self.assertFalse(fit.clearly_outside(kl, [self.area]))

    def test_unknown_and_no_areas_are_never_excluded(self):
        blank = Application(owner=self.u, company="x", role="y")
        self.assertFalse(fit.clearly_outside(blank, [self.area]))
        self.assertFalse(fit.clearly_outside(Application(owner=self.u, company="x", role="y", country="DE"), []))


@override_settings(STILLOPEN_AUTO_SCAN=True)
class AutoSearch(TestCase):
    def setUp(self):
        cache.clear()
        self.u = person()
        JobSource.objects.create(name="Acme", connector="greenhouse", board_token="acme")
        self.client.login(username="rina", password=PW)

    def start(self):
        with mock.patch("tracker.services.scan.start_run") as start:
            self.client.get("/api/v1/dashboard")
        return start

    def test_opening_the_app_starts_a_search_for_a_new_candidate(self):
        self.assertEqual(self.start().call_count, 1)

    def test_not_again_within_the_interval_even_if_it_found_nothing(self):
        ScanRun.objects.create(owner=self.u, running=False)
        self.assertEqual(self.start().call_count, 0)

    def test_again_once_the_interval_has_passed(self):
        run = ScanRun.objects.create(owner=self.u, running=False)
        ScanRun.objects.filter(pk=run.pk).update(started_at=timezone.now() - timedelta(hours=13))
        self.assertEqual(self.start().call_count, 1)

    def test_not_while_one_is_running(self):
        ScanRun.objects.create(owner=self.u, running=True)
        self.assertEqual(self.start().call_count, 0)

    def test_off_when_hours_is_zero(self):
        SiteConfig.objects.filter(pk=1).update(auto_scan_hours=0)
        self.assertEqual(self.start().call_count, 0)

    def test_needs_to_know_what_the_person_wants(self):
        UserProfile.objects.filter(user=self.u).update(target_roles="", profile_cv="")
        self.assertEqual(self.start().call_count, 0)

    def test_needs_at_least_one_source(self):
        JobSource.objects.all().delete()
        self.assertEqual(self.start().call_count, 0)

    def test_each_person_has_their_own_clock(self):
        other = person("sam")
        ScanRun.objects.create(owner=other, running=False)
        self.assertEqual(self.start().call_count, 1)

    def test_the_search_really_runs_end_to_end(self):
        real = scan.start_run
        with mock.patch("tracker.services.scan.fetch_greenhouse", return_value=[job()]),                 mock.patch("tracker.services.scan.start_run", side_effect=lambda owner: real(owner, background=False)):
            run = scan.maybe_auto_start(self.u)
        self.assertEqual(run.added, 1)
        self.assertEqual(Application.objects.filter(owner=self.u).count(), 1)


class SeededSources(TestCase):
    def test_every_default_is_well_formed_and_unique(self):
        keys = [(c, t) for _, c, t in DEFAULT_SOURCES]
        self.assertEqual(len(keys), len(set(keys)))
        valid = dict(JobSource.CONNECTORS)
        for name, connector, token in DEFAULT_SOURCES:
            self.assertIn(connector, valid)
            self.assertTrue(name.strip())
            self.assertRegex(token, r"^[A-Za-z0-9._-]+$")
        self.assertGreaterEqual(len(FEEDS), 8)
        self.assertGreaterEqual(len(COMPANIES), 80)

    def test_seeding_adds_all_and_is_idempotent_and_leaves_changes_alone(self):
        self.assertEqual(JobSource.objects.count(), 0)  # tests do not get the migration's seed
        first = seed.ensure_default_sources(JobSource)
        self.assertEqual(first, len(DEFAULT_SOURCES))
        JobSource.objects.filter(connector="remotive").update(name="Mine", enabled=False)
        self.assertEqual(seed.ensure_default_sources(JobSource), 0)
        s = JobSource.objects.get(connector="remotive")
        self.assertEqual((s.name, s.enabled), ("Mine", False))
        self.assertTrue(all(x.owner is None for x in JobSource.objects.all()))

    def test_command_reports_and_adds(self):
        from io import StringIO
        out = StringIO()
        call_command("seed_sources", stdout=out)
        self.assertIn(f"Added {len(DEFAULT_SOURCES)}", out.getvalue())

    def test_fresh_candidate_with_seeded_sources_can_search(self):
        seed.ensure_default_sources(JobSource)
        u = person()
        self.client.login(username="rina", password=PW)
        self.assertTrue(self.client.get("/api/v1/dashboard").json()["can_scan"])
        self.assertEqual(JobSource.for_user(u, enabled=True).count(), len(DEFAULT_SOURCES))


class NewConnectors(TestCase):
    def resp(self, payload, status=200):
        r = mock.Mock(status_code=status)
        r.json.return_value = payload
        return r

    @mock.patch("tracker.services.scan.safe_get")
    def test_thejobsapi_sample(self, get):
        first = {"title": "Engineer", "url": "https://example.org/1", "organization": "Acme",
                 "locations": [{"label": "Chicago, IL"}, {"label": "Seattle, WA"}],
                 "work_arrangement": "hybrid", "description_text": "Build tools"}
        second = {"title": "Analyst", "url": "https://example.org/2", "locations": None}
        invalid = {"title": "Bad link", "url": "javascript:void(0)"}
        get.side_effect = [self.resp({"jobs": [first, {}, invalid], "next_cursor": "a&b"}),
                           self.resp({"jobs": [first, second], "next_cursor": None})]
        self.assertEqual(scan._fetch("thejobsapi", "all"), [
            {"title": "Engineer", "url": first["url"], "company": "Acme",
             "location": "Chicago, IL; Seattle, WA (hybrid)", "description": "Build tools"},
            {"title": "Analyst", "url": second["url"], "company": "", "location": "US", "description": ""},
        ])
        self.assertEqual(get.call_args_list, [
            mock.call("https://api.thejobsapi.com/v1/demo/jobs?limit=100", timeout=30),
            mock.call("https://api.thejobsapi.com/v1/demo/jobs?limit=100&cursor=a%26b", timeout=30),
        ])
        self.assertIn("thejobsapi", dict(JobSource.CONNECTORS))
        self.assertNotIn("thejobsapi", [connector for _, connector, _ in DEFAULT_SOURCES])

    @mock.patch("tracker.services.scan.safe_get")
    def test_thejobsapi_rejects_partial_or_invalid_pages(self, get):
        page = self.resp({"jobs": [], "next_cursor": "same"})
        for response in (page, self.resp({}, status=429), self.resp({"jobs": None})):
            get.side_effect = [page, response]
            with self.assertRaises(scan.FetchError):
                scan.fetch_thejobsapi("all")

    @mock.patch("tracker.services.scan.safe_get")
    def test_remotive(self, get):
        get.return_value = self.resp({"jobs": [{"title": "Go Dev", "url": "https://remotive.com/1", "company_name": "Acme", "candidate_required_location": "Worldwide", "description": "<p>Build things</p>"}]})
        j = scan.fetch_remotive("all")[0]
        self.assertEqual((j["title"], j["company"], j["location"]), ("Go Dev", "Acme", "Worldwide"))
        self.assertIn("Build things", j["description"])

    @mock.patch("tracker.services.scan.safe_get")
    def test_arbeitnow_unescapes_and_marks_remote(self, get):
        get.return_value = self.resp({"data": [{"title": "Dev", "url": "https://an.test/1", "company_name": "Jet", "location": "Berlin", "remote": True, "description": "&lt;p&gt;Hello team&lt;/p&gt;"}]})
        j = scan.fetch_arbeitnow("all")[0]
        self.assertEqual(j["location"], "Berlin (remote)")
        self.assertIn("Hello team", j["description"])
        self.assertNotIn("<p>", j["description"])

    @mock.patch("tracker.services.scan.safe_get")
    def test_jobicy(self, get):
        get.return_value = self.resp({"jobs": [{"jobTitle": "PM", "url": "https://j.test/1", "companyName": "Eleven", "jobGeo": "USA", "jobDescription": "<b>Lead</b>"}]})
        j = scan.fetch_jobicy("all")[0]
        self.assertEqual((j["title"], j["company"], j["location"]), ("PM", "Eleven", "Remote (USA)"))

    @mock.patch("tracker.services.scan.safe_get")
    def test_workingnomads(self, get):
        get.return_value = self.resp([{"title": "Angular Dev", "url": "https://wn.test/1", "company_name": "Lemon", "location": "Europe", "description": "<p>x</p>"}])
        self.assertEqual(scan.fetch_workingnomads("all")[0]["company"], "Lemon")

    @mock.patch("tracker.services.scan.safe_get")
    def test_themuse_reads_pages_up_to_the_limit(self, get):
        page = lambda n: self.resp({"page_count": 50, "results": [{"name": f"Role {n}", "refs": {"landing_page": f"https://m.test/{n}"}, "company": {"name": "Celonis"}, "locations": [{"name": "Madrid, Spain"}], "contents": "<p>c</p>"}]})
        get.side_effect = [page(i) for i in range(1, 6)]
        out = scan.fetch_themuse("all")
        self.assertEqual(len(out), 5)
        self.assertEqual(get.call_count, 5)
        self.assertEqual(out[0]["location"], "Madrid, Spain")

    @mock.patch("tracker.services.scan.safe_get")
    def test_http_errors_raise_for_every_new_connector(self, get):
        get.return_value = self.resp({}, status=503)
        for fetcher in (scan.fetch_remotive, scan.fetch_arbeitnow, scan.fetch_jobicy, scan.fetch_workingnomads, scan.fetch_themuse):
            with self.assertRaises(FetchError):
                fetcher("all")

    def test_connectors_are_wired_into_the_dispatcher_and_the_model(self):
        for name in ("remotive", "arbeitnow", "jobicy", "workingnomads", "themuse"):
            self.assertIn(name, dict(JobSource.CONNECTORS))
            self.assertTrue(callable(globals().get("scan") and getattr(scan, f"fetch_{name}")))
        self.assertNotIn("remotive", JobSource.OWN_CONNECTORS)  # aggregators stay site-wide


class DuplicateRules(TestCase):
    def setUp(self):
        cache.clear()
        self.u = person()
        self.a = JobSource.objects.create(name="Agoda", connector="greenhouse", board_token="agoda")

    def test_same_role_in_several_cities_on_one_source_is_kept(self):
        rows = [job(url=f"https://x.test/{c}", location=c, company="Agoda") for c in ("Bangkok", "Gurugram", "Singapore")]
        with mock.patch("tracker.services.scan.fetch_greenhouse", return_value=rows):
            scan.start_run(self.u, background=False)
        self.assertEqual(Application.objects.filter(owner=self.u).count(), 3)

    def test_a_job_added_by_hand_is_not_added_again_by_a_search(self):
        Application.objects.create(owner=self.u, company="Acme", role="Backend Engineer", status=__import__("tracker.models", fromlist=["Status"]).Status.objects.first())
        with mock.patch("tracker.services.scan.fetch_greenhouse", return_value=[job(url="https://other.test/9")]):
            run = scan.start_run(self.u, background=False)
        self.assertEqual(run.added, 0)
        self.assertEqual(run.entries.get().duplicates, 1)

    def test_the_cap_ranks_across_every_source_not_just_the_first(self):
        JobSource.objects.create(name="Zed", connector="lever", board_token="zed")
        first = [job(url=f"https://a.test/{i}", company="Agoda", title="Backend Engineer", location=f"City {i}", description=DULL) for i in range(3)]
        best = [job(url="https://z.test/1", company="Zed", title="Backend Engineer", description=BIG)]
        with mock.patch("tracker.services.scan.fetch_greenhouse", return_value=first), \
                mock.patch("tracker.services.scan.fetch_lever", return_value=best), override_settings(STILLOPEN_SCAN_MAX_NEW=1):
            run = scan.start_run(self.u, background=False)
        self.assertEqual(Application.objects.get(owner=self.u).company, "Zed")
        self.assertEqual(run.entries.get(source_name="Zed").added, 1)
        self.assertEqual(run.entries.get(source_name="Agoda").added, 0)
        self.assertEqual(run.done, 2)  # every source was still read


class SlowSources(TestCase):
    def test_one_slow_source_is_skipped_not_waited_for(self):
        import threading
        release = threading.Event()
        JobSource.objects.create(name="Fast", connector="greenhouse", board_token="fast")
        JobSource.objects.create(name="Slow", connector="lever", board_token="slow")

        def slow(token):
            release.wait(10)  # a host that takes forever
            return []

        u = person()
        try:
            with mock.patch("tracker.services.scan.fetch_greenhouse", return_value=[job()]), \
                    mock.patch("tracker.services.scan.fetch_lever", side_effect=slow), \
                    override_settings(STILLOPEN_SCAN_DEADLINE_SECONDS=1):
                run = scan.start_run(u, background=False)
        finally:
            release.set()
        self.assertEqual(run.added, 1)  # the fast one still delivered
        self.assertIn("Took too long", run.entries.get(source_name="Slow").error)
        self.assertEqual(run.done, 2)


class BulkSightingsAndRanking(TestCase):
    def setUp(self):
        cache.clear()
        self.u = person()
        self.src = JobSource.objects.create(name="Acme", connector="greenhouse", board_token="acme")

    def test_bulk_recording_matches_the_one_at_a_time_result(self):
        from tracker.models import Posting, PostingSighting
        rows = [job(url=f"https://x.test/{i}", title=f"Role {i}", company="Acme") for i in range(3)] + [job(url="https://x.test/0", title="Role 0 renamed", company="Acme")]
        scan.record_sightings(self.src, rows)
        self.assertEqual(Posting.objects.count(), 3)
        self.assertEqual(PostingSighting.objects.count(), 3)
        scan.record_sightings(self.src, [job(url="https://x.test/1", title="Role 1 renamed", location="Dhaka")])
        p = Posting.objects.get(url="https://x.test/1")
        self.assertEqual((p.title, p.location), ("Role 1 renamed", "Dhaka"))
        self.assertEqual(PostingSighting.objects.count(), 3)  # same day: no second sighting
        self.assertEqual(p.title_key, scan.title_key("Acme :: Role 1 renamed"))

    def test_first_seen_survives_a_refresh(self):
        from tracker.models import Posting
        scan.record_sightings(self.src, [job(url="https://x.test/1")])
        first = Posting.objects.get().first_seen_at
        scan.record_sightings(self.src, [job(url="https://x.test/1", title="Backend Engineer II")])
        self.assertEqual(Posting.objects.get().first_seen_at, first)

    def test_clear_fits_outrank_unknown_ones_under_the_cap(self):
        SearchArea.objects.create(owner=self.u, place="Malaysia", allow_onsite=True)
        unknown = job(url="https://x.test/u", company="Unknownco", location="", description=BIG)
        clear = job(url="https://x.test/c", company="Clearco", location="Kuala Lumpur, Malaysia", description="On-site in Kuala Lumpur. " + DULL)
        with mock.patch("tracker.services.scan.fetch_greenhouse", return_value=[unknown, clear]), override_settings(STILLOPEN_SCAN_MAX_NEW=1):
            scan.start_run(self.u, background=False)
        self.assertEqual(Application.objects.get(owner=self.u).company, "Clearco")


class JoobleConnector(TestCase):
    KEY = "sekret-key-123"

    def response(self, jobs, status=200):
        r = mock.Mock(status_code=status)
        r.json.return_value = {"totalCount": len(jobs), "jobs": jobs}
        return r

    def j(self, **kw):
        base = {"title": "Senior <b>Backend</b> Engineer", "location": "Dhaka", "snippet": "Build <b>REST</b> APIs", "salary": "", "source": "x.com", "type": "", "link": "https://jooble.org/desc/1", "company": "Pathao", "updated": "2026-10-20", "id": 1}
        base.update(kw)
        return base

    @mock.patch("requests.post")
    def test_asks_jooble_with_the_persons_roles_and_the_country(self, post):
        post.return_value = self.response([self.j()])
        out = scan.fetch_jooble("bd", ["backend engineer", "python developer"], self.KEY)
        urls = [c.args[0] for c in post.call_args_list]
        self.assertEqual(urls, [f"https://jooble.org/api/{self.KEY}"] * 2)
        bodies = [c.kwargs["json"] for c in post.call_args_list]
        self.assertEqual(bodies[0], {"keywords": "backend engineer", "location": "Bangladesh", "page": 1})
        self.assertEqual(bodies[1]["keywords"], "python developer")
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        self.assertEqual(len(out), 1)  # the same link from both roles is one job
        j = out[0]
        self.assertEqual((j["title"], j["company"], j["url"]), ("Senior Backend Engineer", "Pathao", "https://jooble.org/desc/1"))
        self.assertEqual(j["location"], "Dhaka, Bangladesh")
        self.assertNotIn("<b>", j["description"])

    @mock.patch("requests.post")
    def test_at_most_three_roles_per_place(self, post):
        post.return_value = self.response([])
        scan.fetch_jooble("my", ["a", "b", "c", "d", "e"], self.KEY)
        self.assertEqual(post.call_count, 3)

    @mock.patch("requests.post")
    def test_nothing_to_ask_without_a_key_or_roles(self, post):
        self.assertEqual(scan.fetch_jooble("bd", ["x"], ""), [])
        self.assertEqual(scan.fetch_jooble("bd", [], self.KEY), [])
        post.assert_not_called()

    def test_unknown_place_is_an_error(self):
        with self.assertRaises(FetchError):
            scan.fetch_jooble("zz", ["x"], self.KEY)

    @mock.patch("requests.post")
    def test_the_key_never_leaks_into_an_error_message(self, post):
        import requests as rq
        post.side_effect = rq.ConnectionError(f"Max retries exceeded with url: /api/{self.KEY}")
        with self.assertRaises(FetchError) as ctx:
            scan.fetch_jooble("bd", ["x"], self.KEY)
        self.assertNotIn(self.KEY, str(ctx.exception))
        post.side_effect = None
        for status in (401, 403, 404, 500):
            post.return_value = self.response([], status=status)
            with self.assertRaises(FetchError) as ctx:
                scan.fetch_jooble("bd", ["x"], self.KEY)
            self.assertNotIn(self.KEY, str(ctx.exception))

    def test_jooble_is_site_wide_only_and_a_keyed_aggregator(self):
        self.assertIn("jooble", dict(JobSource.CONNECTORS))
        self.assertNotIn("jooble", JobSource.OWN_CONNECTORS)


class JoobleInSearch(TestCase):
    def setUp(self):
        cache.clear()
        self.u = person(roles="Backend Engineer")
        self.src = JobSource.objects.create(name="Jooble Bangladesh", connector="jooble", board_token="bd")

    def test_skipped_without_a_key(self):
        self.assertEqual(scan.searchable_sources(self.u).count(), 0)
        run = scan.start_run(self.u, background=False)
        self.assertEqual((run.total, run.entries.count()), (0, 0))

    def test_skipped_for_someone_with_no_roles(self):
        SiteConfig.objects.filter(pk=1).update(jooble_api_key="k")
        UserProfile.objects.filter(user=self.u).update(target_roles="")
        self.assertEqual(scan.searchable_sources(self.u).count(), 0)

    def test_environment_key_counts(self):
        with mock.patch.dict("os.environ", {"JOOBLE_API_KEY": "envkey"}):
            self.assertEqual(scan.searchable_sources(self.u).count(), 1)
            self.assertEqual(SiteConfig.load().effective_jooble_key, "envkey")

    def test_a_search_adds_bangladesh_jobs_and_asks_with_this_persons_roles(self):
        SiteConfig.objects.filter(pk=1).update(jooble_api_key="k")
        payload = {"jobs": [{"title": "Backend Engineer", "location": "Dhaka", "snippet": "Build C# SQL Server REST APIs", "link": "https://jooble.org/desc/7", "company": "Pathao"}]}
        with mock.patch("requests.post") as post:
            post.return_value = mock.Mock(status_code=200, **{"json.return_value": payload})
            run = scan.start_run(self.u, background=False)
        self.assertEqual(run.added, 1)
        app = Application.objects.get(owner=self.u)
        self.assertEqual((app.company, app.country), ("Pathao", "BD"))
        self.assertEqual(post.call_args.kwargs["json"]["keywords"], "backend engineer")

    def test_two_people_with_different_roles_get_different_answers_not_a_shared_cache_hit(self):
        SiteConfig.objects.filter(pk=1).update(jooble_api_key="k")
        other = person("sam", roles="Data Analyst")
        asked = []

        def fake(url, json=None, **kw):
            asked.append(json["keywords"])
            return mock.Mock(status_code=200, **{"json.return_value": {"jobs": []}})

        with mock.patch("requests.post", side_effect=fake), override_settings(STILLOPEN_SCAN_CACHE_SECONDS=600):
            scan.start_run(self.u, background=False)
            scan.start_run(other, background=False)
            scan.start_run(self.u, background=False)  # same roles again: cached
        self.assertEqual(sorted(asked), ["backend engineer", "data analyst"])

    def test_a_rejected_key_shows_up_in_the_log_without_stopping_the_search(self):
        SiteConfig.objects.filter(pk=1).update(jooble_api_key="badkey")
        with mock.patch("requests.post", return_value=mock.Mock(status_code=401)):
            run = scan.start_run(self.u, background=False)
        self.assertIn("did not accept the key", run.entries.get().error)
        self.assertNotIn("badkey", run.entries.get().error)


class JoobleKeyInAdmin(TestCase):
    def test_blank_keeps_the_saved_key_and_it_is_never_rendered(self):
        from tracker.admin import SiteConfigForm
        config = SiteConfig.load()
        config.jooble_api_key = "saved-key"
        config.save()
        form = SiteConfigForm(instance=config)
        self.assertNotIn("saved-key", str(form["jooble_api_key"]))
        cleaned = SiteConfigForm({"jooble_api_key": "", "site_title": "x", "score_scale": 5, "urgent_days": 7, "apply_followup_days": 7, "auto_scan_hours": 12}, instance=config)
        cleaned.is_valid()
        self.assertEqual(cleaned.clean_jooble_api_key(), "saved-key")


class BdjobsConnector(TestCase):
    def response(self, data, status=200, message="Success"):
        r = mock.Mock(status_code=status)
        r.json.return_value = {"message": message, "statuscode": "1", "data": data}
        return r

    def j(self, **kw):
        base = {
            "Jobid": "1539875", "jobTitle": "Backend Engineer", "companyName": "Pathao", "location": "Dhaka",
            "jobDescription": "", "eduRec": "", "experience": "At least 2 years",
        }
        base.update(kw)
        return base

    @mock.patch("requests.get")
    def test_asks_bdjobs_with_the_persons_roles(self, get):
        get.return_value = self.response([self.j()])
        out = scan.fetch_bdjobs("bd", ["backend engineer", "python developer"])
        keywords = [c.kwargs["params"]["keyword"] for c in get.call_args_list]
        self.assertEqual(keywords, ["backend engineer", "python developer"])
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        self.assertEqual(len(out), 1)  # the same job id from both role searches is one job
        j = out[0]
        self.assertEqual((j["title"], j["company"], j["url"]), ("Backend Engineer", "Pathao", "https://bdjobs.com/h/details/1539875"))
        self.assertEqual(j["location"], "Dhaka")

    @mock.patch("requests.get")
    def test_description_comes_from_whatever_text_fields_are_present(self, get):
        get.return_value = self.response([self.j(jobDescription="Build APIs", eduRec="BSc in CSE", experience="2 to 4 years")])
        out = scan.fetch_bdjobs("bd", ["backend engineer"])
        self.assertIn("Build APIs", out[0]["description"])
        self.assertIn("BSc in CSE", out[0]["description"])

    @mock.patch("requests.get")
    def test_at_most_three_roles_per_search(self, get):
        get.return_value = self.response([])
        scan.fetch_bdjobs("bd", ["a", "b", "c", "d", "e"])
        self.assertEqual(get.call_count, 3)

    @mock.patch("requests.get")
    def test_nothing_to_ask_without_roles(self, get):
        self.assertEqual(scan.fetch_bdjobs("bd", []), [])
        self.assertEqual(scan.fetch_bdjobs("bd", None), [])
        get.assert_not_called()

    @mock.patch("requests.get")
    def test_non_200_or_bad_json_is_a_fetch_error(self, get):
        get.return_value = mock.Mock(status_code=500)
        with self.assertRaises(FetchError):
            scan.fetch_bdjobs("bd", ["x"])
        get.return_value = mock.Mock(status_code=200, **{"json.side_effect": ValueError("not json")})
        with self.assertRaises(FetchError):
            scan.fetch_bdjobs("bd", ["x"])

    def test_bdjobs_is_site_wide_only_and_a_keyless_search(self):
        self.assertIn("bdjobs", dict(JobSource.CONNECTORS))
        self.assertNotIn("bdjobs", JobSource.OWN_CONNECTORS)

    def test_not_seeded_by_default_anywhere(self):
        """Ships off by default: no admin gets this connector without adding it themselves."""
        from tracker.seed_sources import DEFAULT_SOURCES, JOOBLE, REGIONAL

        self.assertNotIn("bdjobs", {c for _, c, _ in DEFAULT_SOURCES})
        self.assertNotIn("bdjobs", {c for _, c, _ in JOOBLE})
        self.assertNotIn("bdjobs", {c for _, c, _ in REGIONAL})


class BdjobsInSearch(TestCase):
    def setUp(self):
        cache.clear()
        self.u = person(roles="Backend Engineer")
        self.src = JobSource.objects.create(name="Bangladesh (bdjobs.com)", connector="bdjobs", board_token="bd")

    def test_skipped_for_someone_with_no_roles(self):
        UserProfile.objects.filter(user=self.u).update(target_roles="")
        self.assertEqual(scan.searchable_sources(self.u).count(), 0)

    def test_included_once_the_person_has_a_role(self):
        self.assertEqual(scan.searchable_sources(self.u).count(), 1)

    def test_a_search_adds_a_bdjobs_posting_and_asks_with_this_persons_roles(self):
        payload = {"data": [{"Jobid": "99", "jobTitle": "Backend Engineer", "companyName": "Pathao", "location": "Dhaka",
                              "jobDescription": "C# SQL Server REST APIs Docker Kubernetes", "eduRec": "", "experience": ""}]}
        with mock.patch("requests.get") as get:
            get.return_value = mock.Mock(status_code=200, **{"json.return_value": payload})
            run = scan.start_run(self.u, background=False)
        self.assertEqual(run.added, 1)
        app = Application.objects.get(owner=self.u)
        self.assertEqual((app.company, app.url), ("Pathao", "https://bdjobs.com/h/details/99"))
        self.assertEqual(get.call_args.kwargs["params"]["keyword"], "backend engineer")

    def test_disabled_source_is_never_searched(self):
        JobSource.objects.filter(pk=self.src.pk).update(enabled=False)
        self.assertEqual(scan.searchable_sources(self.u).count(), 0)


class BikroyConnector(TestCase):
    def blob(self, adverts):
        """A minimal devalue-style __NUXT_DATA__ array matching the shape scan._nuxt_resolve expects --
        smaller than bikroy's real payload, but the same reference scheme (root fixed at index 1)."""
        import json

        arr = [None, None]

        def push(v):
            arr.append(v)
            return len(arr) - 1

        advert_idxs = [push(a) for a in adverts]
        adverts_list_i = push({"adverts": advert_idxs})
        listing_i = push({"adverts_list": adverts_list_i})
        page_i = push({"listing": listing_i})
        jobs_key_i = push({"/jobs": page_i})
        arr[1] = {"data": jobs_key_i}
        return json.dumps(arr)

    def page(self, adverts, status=200):
        html = f'<html><body><script id="__NUXT_DATA__" type="application/json">{self.blob(adverts)}</script></body></html>'
        return mock.Mock(status_code=status, text=html)

    def a(self, **kw):
        base = {
            "is_job": True, "id": "ad900001", "title": "Backend Developer", "region": "Dhaka, Gulshan",
            "url": "/gulshan/computing-and-it-jobs/backend-developer-abc123.html",
            "details": "We need a Backend Developer with REST APIs.", "short_description": "",
        }
        base.update(kw)
        return base

    @mock.patch("requests.get")
    def test_asks_bikroy_with_the_persons_roles(self, get):
        get.return_value = self.page([self.a()])
        out = scan.fetch_bikroy("bd", ["backend developer", "python developer"])
        queries = [c.kwargs["params"]["query"] for c in get.call_args_list]
        self.assertEqual(queries, ["backend developer", "python developer"])
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        self.assertEqual(len(out), 1)  # the same ad id from both role searches is one job
        j = out[0]
        self.assertEqual((j["title"], j["url"], j["location"]), ("Backend Developer", "https://bikroy.com/gulshan/computing-and-it-jobs/backend-developer-abc123.html", "Dhaka, Gulshan"))
        self.assertIn("REST APIs", j["description"])
        self.assertEqual(j["company"], "")  # a classifieds poster, never assumed to be a named employer

    @mock.patch("requests.get")
    def test_non_job_adverts_in_the_same_search_are_dropped(self, get):
        get.return_value = self.page([self.a(is_job=False, id="ad1"), self.a(is_job=True, id="ad2")])
        out = scan.fetch_bikroy("bd", ["developer"])
        self.assertEqual(len(out), 1)

    @mock.patch("requests.get")
    def test_at_most_three_roles_per_search(self, get):
        get.return_value = self.page([])
        scan.fetch_bikroy("bd", ["a", "b", "c", "d", "e"])
        self.assertEqual(get.call_count, 3)

    @mock.patch("requests.get")
    def test_nothing_to_ask_without_roles(self, get):
        self.assertEqual(scan.fetch_bikroy("bd", []), [])
        self.assertEqual(scan.fetch_bikroy("bd", None), [])
        get.assert_not_called()

    @mock.patch("requests.get")
    def test_non_200_or_missing_data_script_is_a_fetch_error(self, get):
        get.return_value = mock.Mock(status_code=500, text="")
        with self.assertRaises(FetchError):
            scan.fetch_bikroy("bd", ["x"])
        get.return_value = mock.Mock(status_code=200, text="<html><body>no data here</body></html>")
        with self.assertRaises(FetchError):
            scan.fetch_bikroy("bd", ["x"])

    def test_bikroy_is_site_wide_only_and_a_keyless_search(self):
        self.assertIn("bikroy", dict(JobSource.CONNECTORS))
        self.assertNotIn("bikroy", JobSource.OWN_CONNECTORS)

    def test_not_seeded_by_default_anywhere(self):
        from tracker.seed_sources import DEFAULT_SOURCES, JOOBLE, REGIONAL

        self.assertNotIn("bikroy", {c for _, c, _ in DEFAULT_SOURCES})
        self.assertNotIn("bikroy", {c for _, c, _ in JOOBLE})
        self.assertNotIn("bikroy", {c for _, c, _ in REGIONAL})


class BikroyInSearch(TestCase):
    def setUp(self):
        cache.clear()
        self.u = person(roles="Backend Engineer")
        self.src = JobSource.objects.create(name="Bangladesh (bikroy.com)", connector="bikroy", board_token="bd")

    def test_skipped_for_someone_with_no_roles(self):
        UserProfile.objects.filter(user=self.u).update(target_roles="")
        self.assertEqual(scan.searchable_sources(self.u).count(), 0)

    def test_included_once_the_person_has_a_role(self):
        self.assertEqual(scan.searchable_sources(self.u).count(), 1)

    def test_a_search_adds_a_bikroy_posting(self):
        blob = BikroyConnector().blob([BikroyConnector().a(id="ad900002", title="Backend Engineer")])
        html = f'<html><body><script id="__NUXT_DATA__" type="application/json">{blob}</script></body></html>'
        with mock.patch("requests.get") as get:
            get.return_value = mock.Mock(status_code=200, text=html)
            run = scan.start_run(self.u, background=False)
        self.assertEqual(run.added, 1)
        app = Application.objects.get(owner=self.u)
        self.assertEqual(app.url, "https://bikroy.com/gulshan/computing-and-it-jobs/backend-developer-abc123.html")
        self.assertEqual(get.call_args.kwargs["params"]["query"], "backend engineer")


class RegionalSources(TestCase):
    def test_regional_and_jooble_lists_are_well_formed(self):
        from tracker.seed_sources import JOOBLE, JOOBLE_MORE, REGIONAL
        self.assertGreaterEqual(len(REGIONAL), 15)
        self.assertEqual({t for _, c, t in JOOBLE + JOOBLE_MORE}, set(scan.JOOBLE_PLACES))
        for _, connector, token in REGIONAL:
            self.assertIn(connector, JobSource.OWN_CONNECTORS)
            self.assertRegex(token, r"^[A-Za-z0-9._-]+$")

    def test_page_count_ignores_jooble_until_there_is_a_key(self):
        seed.ensure_default_sources(JobSource)
        u = person()
        self.client.login(username="rina", password=PW)
        total = JobSource.objects.filter(owner__isnull=True).count()
        jooble = JobSource.objects.filter(connector="jooble").count()
        adzuna = JobSource.objects.filter(connector="adzuna").count()
        self.assertEqual((jooble, adzuna), (21, 19))
        self.assertEqual(len(self.client.get("/api/v1/sources").json()["shared"]), total - jooble - adzuna)
        SiteConfig.objects.filter(pk=1).update(jooble_api_key="k")
        self.assertEqual(len(self.client.get("/api/v1/sources").json()["shared"]), total - adzuna)

    def test_one_seed_run_gives_every_region_its_sources(self):
        seed.ensure_default_sources(JobSource)
        names = set(JobSource.objects.values_list("name", flat=True))
        for expected in ("Bybit", "Grab", "Lalamove", "Careem", "Jooble Bangladesh", "Jooble Malaysia", "Jooble United Arab Emirates"):
            self.assertIn(expected, names)

    @mock.patch("tracker.services.scan.safe_get")
    def test_smartrecruiters_reads_every_page_up_to_the_cap(self, get):
        def page(start, n, total):
            r = mock.Mock(status_code=200)
            r.json.return_value = {"totalFound": total, "content": [{"id": str(start + i), "name": f"Role {start + i}", "location": {"fullLocation": "Kuala Lumpur, Malaysia"}} for i in range(n)]}
            return r
        get.side_effect = [page(0, 100, 230), page(100, 100, 230), page(200, 30, 230)]
        out = scan.fetch_smartrecruiters("grab")
        self.assertEqual(len(out), 230)
        self.assertIn("offset=200", get.call_args.args[0])
        get.reset_mock()
        get.side_effect = lambda url, **kw: page(int(url.split("offset=")[1]), 100, 5000)
        self.assertEqual(len(scan.fetch_smartrecruiters("big")), scan.SMARTRECRUITERS_MAX)


class SameRoleManyTimes(TestCase):
    def setUp(self):
        cache.clear()
        self.u = person()
        JobSource.objects.create(name="Grab", connector="greenhouse", board_token="grab")

    def test_identical_postings_collapse_to_one_and_stay_collapsed_on_the_next_search(self):
        rows = [job(url=f"https://g.test/{i}", company="Grab", title="Software Engineer, Backend", location="Petaling Jaya, Malaysia") for i in range(6)]
        with mock.patch("tracker.services.scan.fetch_greenhouse", return_value=rows):
            first = scan.start_run(self.u, background=False)
            second = scan.start_run(self.u, background=False)
        self.assertEqual((first.added, second.added), (1, 0))
        self.assertEqual(Application.objects.filter(owner=self.u).count(), 1)

    def test_different_places_are_still_different_jobs(self):
        rows = [job(url=f"https://g.test/{c}", company="Grab", title="Software Engineer, Backend", location=c) for c in ("Petaling Jaya, Malaysia", "Singapore", "Jakarta, Indonesia")]
        with mock.patch("tracker.services.scan.fetch_greenhouse", return_value=rows):
            run = scan.start_run(self.u, background=False)
        self.assertEqual(run.added, 3)


class UsajobsConnector(TestCase):
    KEY, EMAIL = "sekret-key-123", "admin@example.com"

    def response(self, items, status=200):
        r = mock.Mock(status_code=status)
        r.json.return_value = {"SearchResult": {"SearchResultCount": len(items), "SearchResultItems": items}}
        return r

    def item(self, **kw):
        descriptor = {
            "PositionTitle": "IT Specialist (INFOSEC)", "PositionURI": "https://www.usajobs.gov/GetJob/ViewDetails/1",
            "PositionLocationDisplay": "San Diego, California", "OrganizationName": "Department of the Navy",
            "DepartmentName": "Department of Defense", "QualificationSummary": "Plain summary.",
            "PositionFormattedDescription": [{"Content": "A <b>Dynamic Teaser</b>.", "Label": "Dynamic Teaser"}],
        }
        descriptor.update(kw)
        return {"MatchedObjectId": "1", "MatchedObjectDescriptor": descriptor}

    @mock.patch("requests.get")
    def test_asks_usajobs_with_the_persons_roles_and_the_right_headers(self, get):
        get.return_value = self.response([self.item()])
        out = scan.fetch_usajobs("bd", ["backend engineer", "python developer"], self.KEY, self.EMAIL)
        self.assertEqual(get.call_args_list[0].args[0], "https://data.usajobs.gov/api/search")
        headers = get.call_args_list[0].kwargs["headers"]
        self.assertEqual(headers, {"Host": "data.usajobs.gov", "User-Agent": self.EMAIL, "Authorization-Key": self.KEY})
        self.assertEqual(get.call_args_list[0].kwargs["params"], {"Keyword": "backend engineer"})
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        self.assertEqual(len(out), 1)  # the same link from both roles is one job
        j = out[0]
        self.assertEqual((j["title"], j["company"], j["url"]), ("IT Specialist (INFOSEC)", "Department of the Navy", "https://www.usajobs.gov/GetJob/ViewDetails/1"))
        self.assertEqual(j["location"], "San Diego, California")
        self.assertNotIn("<b>", j["description"])

    @mock.patch("requests.get")
    def test_at_most_three_roles_per_search(self, get):
        get.return_value = self.response([])
        scan.fetch_usajobs("bd", ["a", "b", "c", "d", "e"], self.KEY, self.EMAIL)
        self.assertEqual(get.call_count, 3)

    @mock.patch("requests.get")
    def test_nothing_to_ask_without_a_key_an_email_or_roles(self, get):
        self.assertEqual(scan.fetch_usajobs("bd", ["x"], "", self.EMAIL), [])
        self.assertEqual(scan.fetch_usajobs("bd", ["x"], self.KEY, ""), [])
        self.assertEqual(scan.fetch_usajobs("bd", [], self.KEY, self.EMAIL), [])
        get.assert_not_called()

    @mock.patch("requests.get")
    def test_bad_key_or_http_error_is_a_plain_message(self, get):
        for status in (401, 403, 500):
            get.return_value = self.response([], status=status)
            with self.assertRaises(FetchError):
                scan.fetch_usajobs("bd", ["x"], self.KEY, self.EMAIL)

    def test_usajobs_is_site_wide_only_and_a_keyed_connector(self):
        self.assertIn("usajobs", dict(JobSource.CONNECTORS))
        self.assertNotIn("usajobs", JobSource.OWN_CONNECTORS)


class UsajobsInSearch(TestCase):
    def setUp(self):
        cache.clear()
        self.u = person(roles="Backend Engineer")
        self.src = JobSource.objects.create(name="USAJobs", connector="usajobs", board_token="x")

    def test_skipped_without_a_key_or_email(self):
        self.assertEqual(scan.searchable_sources(self.u).count(), 0)
        SiteConfig.objects.filter(pk=1).update(usajobs_api_key="k")
        self.assertEqual(scan.searchable_sources(self.u).count(), 0)  # key alone is not enough
        SiteConfig.objects.filter(pk=1).update(usajobs_email="admin@example.com")
        self.assertEqual(scan.searchable_sources(self.u).count(), 1)

    def test_skipped_for_someone_with_no_roles(self):
        SiteConfig.objects.filter(pk=1).update(usajobs_api_key="k", usajobs_email="admin@example.com")
        UserProfile.objects.filter(user=self.u).update(target_roles="")
        self.assertEqual(scan.searchable_sources(self.u).count(), 0)

    def test_environment_key_and_email_count(self):
        with mock.patch.dict("os.environ", {"USAJOBS_API_KEY": "envkey", "USAJOBS_EMAIL": "env@example.com"}):
            self.assertEqual(scan.searchable_sources(self.u).count(), 1)
            self.assertEqual(SiteConfig.load().effective_usajobs_key, "envkey")

    def test_a_search_adds_a_usajobs_posting(self):
        SiteConfig.objects.filter(pk=1).update(usajobs_api_key="k", usajobs_email="admin@example.com")
        payload = {"SearchResult": {"SearchResultItems": [UsajobsConnector().item(PositionTitle="Backend Engineer")]}}
        with mock.patch("requests.get") as get:
            get.return_value = mock.Mock(status_code=200, **{"json.return_value": payload})
            run = scan.start_run(self.u, background=False)
        self.assertEqual(run.added, 1)
        app = Application.objects.get(owner=self.u)
        self.assertEqual(app.url, "https://www.usajobs.gov/GetJob/ViewDetails/1")
        self.assertEqual(get.call_args.kwargs["params"], {"Keyword": "backend engineer"})
