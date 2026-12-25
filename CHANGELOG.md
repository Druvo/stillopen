# Changelog

All notable changes. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow [semantic versioning](https://semver.org/).

**Release flow.** Work is listed under **Unreleased**. To release: move the entries into a new `## X.Y.Z - YYYY-MM-DD` section, update `VERSION`, commit, then
`git tag vX.Y.Z && git push --tags`. The release workflow publishes that section as the GitHub release notes and the image workflow builds the container
image. Details, version rules and rollback: [docs/RELEASING.md](docs/RELEASING.md).

## [Unreleased]

- When an employer's reply saved from your Gmail plainly reads like a rejection, an interview invitation or an offer, the job offers to move to that status. You press the button; nothing moves by itself.
- Fixed: the weekly digest counts your week in your own time zone, and an AI assistant can no longer save an interview at a clock time that is skipped or happens twice when the clocks change.
- Fixed: if your time zone is not the site's, the phone app, the AI assistant connection, the private calendar link and interview reminder emails now use yours. They used the site's, so an interview added from the phone app or by an assistant could be saved at the wrong time, and the calendar link could leave out today's follow-ups. Times already saved that way are not changed; check any upcoming interview you added from either.
- Fixed: a public profile the site owner had hidden could be brought back by deleting it and saving a new one.
- Fixed: the app's front end did not build because of two apostrophes on the Connections page.
- The starting privacy text now covers public profiles, the Google, Discord and Telegram connections and the country searches. It replaces the old starting text only where you never edited it.
- Import LinkedIn job alerts straight from your Gmail: on Add job, a new "From your Gmail" card reads your recent LinkedIn job-alert emails when you press its button, lists the jobs in them, and adds the ones you tick. It looks only at LinkedIn's job-alert addresses, only the last two weeks, and keeps nothing from your mailbox except the jobs you choose; it never changes or sends anything in Gmail. Needs your Google account connected (Profile > Connections). The Connections page now says plainly what is read.
- The header logo is no longer cut off on 360 px phones, company cards are tappable all over, and interview cards fit their buttons on one row.
- Luxury industry jobs: your searches now also ask Cerulean (a job board for the luxury industry, worldwide) for your target roles, up to three roles and 48 openings each. Each result credits Cerulean and links to the original listing, and like other searches by role these openings stay off the public job board. The site owner can pause the source in the admin.
- App sign-in through the website's own page: a "Sign in with Google, GitHub or Facebook" button in the Android app opens the site's sign-in page in the phone's browser (so every method the site offers works, including Clerk), then hands back a one-time code that is traded for a normal token together with a secret only the app holds (`/auth/mobile/start`, `finish`, `exchange`). The app never sees a provider password or token.
- The "Get the Android app" page is now a full public page for the app (what you get, screenshots, install steps, questions) and is linked from the top menu and footer.

## 0.2.0 - 2026-12-22

New things people can do, and updated dependencies. Migrations run on start and your data is kept; take a backup first as usual ([docs/SELF-HOSTING.md](docs/SELF-HOSTING.md#backups)).

- Updated dependencies: Django 6.1, psycopg 3.3.10 or later, pypdf 7.4 or later.
- Fixed: sending an application from your own Gmail with a CV or cover letter attached no longer stops with "The message changed since you looked at it". The attached file is now identical every time it is made from the same text, so the preview you checked is the message that goes out.
- A public candidate directory at `/people/`: anyone can publish a profile page (name, headline, skills, an "Open to work" badge, and the contact email and links they choose), shown as cards and a details page with no sign-in to read. Off until the person publishes, search engines are told to skip it unless they agree, and the site owner can switch the directory off or hide a page from the admin.
- A "Forgot password?" link on the sign-in page, and a deadline reminder email (sent by the follow-up cron, once per deadline, when the site owner has reminder emails on; each person can turn it off).
- Notices can be copied to your own Discord channel (paste a webhook) or Telegram chat (once the site owner adds a bot token under Site configuration). Off until you connect one.
- More company job boards you can add: Teamtailor, Personio, Rippling and Workday (paste the careers page address). Workday is read from the list its own careers page loads, which is not a documented API, so nothing seeds it and it may refuse busy searches.

## 0.1.0 - 2026-12-16

The first numbered release. StillOpen searches company career pages and job boards for you, keeps the openings you can really take, tailors your CV and cover letter with a fact check, and tracks every application. You press apply yourself. Run it with Docker: see [docs/SELF-HOSTING.md](docs/SELF-HOSTING.md).

- A redesigned landing page, and updated dependencies (django-allauth, gunicorn, WhiteNoise, dj-database-url).
- Interview and company depth: a hiring-process timeline per job (stages in order, outcome incl. no-show, "Round 2 of 4, passed", only *suggests* a status), interviewers linked to your contacts, "This came up" ticks with a tally on prep questions, a personal question bank (tags, search, links to jobs/stages) and company pages (jobs, contacts, interviews, offers, notes, https links kept as text, watch star).

- Android app download: a public "Get the Android app" page at `/android/` (install steps, this server's address, a link that fills the address into the app) and an admin setting for where the file comes from (Site configuration > Mobile app, or a file at `media/downloads/stillopen.apk`). The app asks for the server address on sign-in, so one file works for every server.
- Sign-in and email verification through Clerk (optional, off until a publishable and secret key are set in Site configuration > Clerk sign-in or in `CLERK_PUBLISHABLE_KEY`/`CLERK_SECRET_KEY`). The sign-in and sign-up pages then show Clerk's forms; we check the signed session token and Clerk's own word that the email is verified before opening a normal session. A Clerk person is always a new account here (never matched to an older one by email); registration follows the existing open/closed switch. Staff keep the admin password login.

- "Check my fit" on All postings: a free, zero-token keyword match against any posting, before you track it. Fetches the full posting text on demand the same guarded way the quick-add bar does, cached per posting for a day and falling back to the stored excerpt if the fetch fails. Nothing is saved.
- Saved searches (Profile > Saved searches): extra, named role lists searched alongside your profile's own target roles -- "Remote Backend Roles" as well as "Dhaka On-site, Any Role", say. Each is unioned into your search and scheduled digest only while it's on (up to 10, `STILLOPEN_MAX_SAVED_SEARCHES`); turning one off keeps it without searching it.
- Fixed a dark-default persistence bug: `preferences.read()` fell back to a hard-coded "light" default for anyone with no stored theme choice, ignoring the site's own configured default (`SiteConfig.default_theme`). A signed-in person with no saved preference now actually sees the admin's chosen default theme, not light.
- Full visual redesign (`design.md`): Bento Grid in light mode (clean modular tiles on neutral paper, an
  accessible dark-olive accent), Dark Command Center in dark mode (near-black, the same hue at full glowing
  lime brightness), one humanist sans (Albert Sans) for both headings and body text, moderate 12-18px corner
  radius, admin-selectable default (Site configuration > Appearance, dark out of the box) applied to both
  frontends -- the Next.js app's static export is patched per-request with the admin's choice, so it takes
  effect with no rebuild. A door-ajar logo mark replaces the old generic checkmark. Also fixed two real
  dashboard filter bugs found along the way: the "Posting" filter was missing its "Unclear" option
  (`live_state: "uncertain"` had no matching dropdown entry, so it could never be selected), and the mobile
  "Filters" toggle button was ambiguously labelled next to the always-visible search box; added sort
  (newest/oldest/company/title) to the "All postings" page, which previously had none; and fixed two leftover
  "stock blue" spots a full page sweep turned up (native checkbox/radio `accent-color`, and two `bg-blue-lt`
  Tabler badges that should have been `bg-primary-lt`).
- UI/UX polish pass (audit in `docs/design/ux-audit.md`): `?` keyboard-shortcuts help, `/` and Ctrl/Cmd+K jump-to palette (every screen, Add job, Search for jobs now, light/dark; a header button on phones), `g` then a letter go-to keys, a dismissible "Getting started" checklist on the dashboard (`checklist_dismissed` preference); one date format everywhere; no sideways scroll on Postings and CV compare at 375 px; the dashboard no longer opens scrolled down on a phone; errors stay on screen 20 s.
- Sign-out now always leaves nothing of the person in the tab's storage (a queued cache write could land after the clearing); first load no longer repeats requests; the dashboard answers in 40 queries instead of 45.

- CV import: "Start from a CV you already have" in the builder reads a PDF, Word, Markdown or text file (5 MB, real type checked, macros/embedded files refused, time limit) and sorts it into review cards (Accept / Edit / Skip per section) with plain rules or, optionally, the person's own AI (only words found in the file survive). Nothing is saved until the builder is finished.
- Live CV preview (builder and CV page): the exact print page for the chosen look, in a no-permission sandboxed frame.
- "Download CV and cover letter (zip)" per job: DOCX, plain text and Markdown; refuses anything flagged and unapproved.
- Launch kit: a new README top (what it is, screenshots, quick start, honest limits, measured sizes), a project site in `site/` published by `.github/workflows/pages.yml`, a release workflow that turns the matching changelog section into the GitHub release notes (`scripts/release_notes.py`, `docs/RELEASING.md`, a `VERSION` file), one-line update scripts (`deploy/update.sh`, `deploy/update.ps1`), a sponsor-button placeholder, blank issues off, and `pnpm readme:images`, which makes the README pictures from invented demo data (`manage.py e2e_seed --demo`).
- How you match: open a job's "How you match" card (dashboard details, Edit details, Apply) to see what the posting asks for, each ask ticked only when a line of your own CV or notes says it (with where it is from and the line itself) or marked as a gap. A gap has "Add to my profile", which saves a fact you typed to your notes under a clear label; nothing is ever added without your words. Free by default; "Read it with my AI" is optional and only keeps lines that come from the posting. Profile now shows a profile strength meter with the three most useful missing things. Cover letters have a tone (warm, direct, formal) that is remembered. Archive hides a job from your list and numbers without losing it; restore it from Archived below the list (also in bulk).
- Notification bell: a bell in the header with an unread count, the latest notices in a dropdown and a full Notifications page (grouped by day, mark read, mark all read, clear). Notices are made when a search finishes with new jobs, a deadline is within your urgent days, a follow-up falls due, a check finds a job closed, an interview reminder email goes out, or CV drafts are waiting; each kind can be switched off on the Notifications page. At most 200 are kept per person. The bell asks one tiny question a minute (`/notifications/summary`, answered 304 when nothing changed) and tells screen readers only when the count goes up.
- AI usage page (Profile > AI settings > "See the details"): this month's calls, tokens, estimated cost per model (never a guess for a model with no known price), a breakdown by purpose, failed calls, how long answers take (p50/p95, recorded from now on) and your last 25 calls. Only numbers are stored, never prompts or replies.
- Version and update check: the running version (`VERSION` file, `/api/v1/version`) shows in Help. Optional, off by default: Site configuration > "Check GitHub for a newer release" lets the server make one plain GET to `https://api.github.com/repos/Druvo/stillopen/releases/latest` at most every six hours (nothing about any person or the install is sent; failures are silent) and shows admins a notice with a link to the release notes. See docs/SELF-HOSTING.md.
- Dashboard and Insights visuals: a "Worth a look next" card (upcoming interviews, offers waiting for an answer, due follow-ups, CV drafts, quiet applications; at most six, each with a reason and a link; "quiet" after 3 to 30 days you choose under Profile > Reminders and goals), a funnel from applications sent to offers for 30 days / 90 days / all time, a year-of-activity heatmap, a month calendar and week ahead you can use with the arrow keys, and optional daily or weekly goals with a Today ring, streak and monthly line (off until you set a number). Every chart has its numbers as text for screen readers. Plain counts from your own search, never predictions.
- "Ask for changes" on a CV version and on a cover letter: type what you want different ("make it shorter", "lead with my Django work", "less formal") and your own AI sends back a revised copy. It is fact-checked like a tailored CV (anything not in your own CV or documents is flagged, and a flagged copy cannot be downloaded until you approve it). On a CV the result is a new version and the old one is kept; on a cover letter the earlier text is kept and "Undo" brings it back. Needs your AI set up; limited per hour by `STILLOPEN_REFINE_PER_HOUR`.
- CV builder: optional Publications (plain one-line citations, "plain" or "APA-like") and References ("available on request" line, or up to three people) sections; three more plain download looks (Serif, Forest, Slate; font and colour only). "Export my data" now carries a format marker and the home country and time zone, and Profile > Your data can add an export back into the same account: a preview first, then a merge that only fills what is empty (profile answers, CV history, cover letters, job notes) and never overwrites.
- Optional Google connection (off until the site admin enters a Google OAuth client under Site configuration > Google connection): connect your own Google account on Profile > Connections to send an application from your own Gmail (only after you preview the exact message and press Send), see employer replies next to the job, get a draft reply and three free interview times, and keep your Google Calendar in step with your interviews both ways. Nothing is ever sent automatically, by the scheduler or by an AI assistant.
- Dashboard: a list with stage tabs is the default again (the board is one click away), filters hide behind a Filters button, a "Your search" card shows what drives your matches, and a layout you choose is remembered on your account for every device (view, tab, sort, filters, sidebar, theme, text size, density; set text size and density under Profile > Display). Opening the app is much faster: the job list now costs about 30 database queries instead of one per job (it was 187 for 45 jobs), answers are compressed and revalidated instead of re-sent, the per-source search log is only fetched when opened, and a reload paints from what the tab already had while it refreshes.
- Your numbers (Insights, and a "This week" card on the dashboard): jobs found, checked and applied to each week, how good your matches are, replies and who has been waiting longest, where your jobs come from, kinds of work and countries, skills that keep coming up in fit checks, prep progress, and how many new postings match your roles on the boards this week. Plain counts from your own search, never predictions or comparisons with others.
- Startups hiring: a new admin opt-in source reads Hacker News' monthly "Who is hiring?" threads (startups, current and
  previous month). Each post shows the apply email or link it publishes itself, as a plain link on the job card and
  All postings; nothing is ever sent for you. YC's job list was checked and not added (its terms forbid scraping).
- A private calendar link (Interviews screen > "Show these dates in your calendar"): subscribe Google, Apple or Outlook
  Calendar to `/calendar/<token>.ics` and upcoming interviews, follow-up days and apply-by days appear there. Read-only, dates plus
  company and role only (never notes, job text, meeting links or contacts), rate-limited per address, "Make a new link" revokes the old one
  at once, "Turn off" deletes it. Tunable with `STILLOPEN_CALENDAR_FEED_PER_HOUR`, `STILLOPEN_CALENDAR_FEED_BAD_PER_HOUR`,
  `STILLOPEN_CALENDAR_LINKS_PER_HOUR`.
- Container image: the `Dockerfile` now has an entrypoint that makes a secret key and migrates on start, a health check and image labels;
  `.github/workflows/image.yml` builds on pull requests and pushes `ghcr.io/<owner>/<repo>` on `v*` tags. New `docs/INSTALL.md`
  covers Docker Compose, plain Docker, from source, an Ubuntu service and CapRover/Coolify/Dokploy.

- Optional shared cache: set `REDIS_URL` and `pip install -r requirements-redis.txt` so per-person rate limits
  and the search-source cache are shared across every process/machine instead of split per worker. Unset,
  nothing changes. Fixed two Playwright e2e specs left broken by the earlier quick-add-bar removal (CI on
  `main` had been red for the last three pushes because of it) and corrected a stale doc claim that Postgres
  was only exercised through SQLite -- a `test-postgres` CI job against a real Postgres service already exists.
- Optional "Check writing" button on CVs and cover letters: a grammar/clarity check via LanguageTool
  (self-hostable, open-source). Off by default -- set `LANGUAGETOOL_URL` (Site configuration > Job search
  keys & writing check) to turn it on. Real linting only, no invented metrics.
- Every job card now shows "Recognized technologies": named tools the posting mentions (Docker, Kubernetes,
  React...), each marked whether your own CV/knowledge already covers it. Grounded in the US Department of
  Labor's O*NET database (a real, CC-licensed, named-technology vocabulary), not generic word frequency --
  ESCO was tried for this earlier and rejected as a poor fit; O*NET live-checked well. Zero-token, works
  without an AI key.
- A typography/radius redesign across both frontends, DNA studied from impeccable.style: display headings now
  use Alumni Sans (a tall, light condensed grotesque) with Albert Sans for body/UI text, corners sharpened
  (Tabler 8-12px / Tailwind rounded-2xl down to 4-6px). Both fonts are vendored locally (never loaded from
  Google). Brand colour, routes and copy are unchanged. See `design.md`.
- A browser extension (`browser-extension/`, not yet published to a store -- install unpacked) adds a one-click
  "Add this job" button: it opens the current tab's link in your own StillOpen's Add Job page, which now reads
  a `?url=` link automatically. The extension never reads page content or talks to any server directly; it only
  ever opens one URL in a new tab, using the session you already have open there.
- A public API reference page (`/developers/`) lists every `/api/v1/` endpoint and MCP tool straight from the
  running API's own schema, so it can't go stale. Honest about the auth model: the REST API needs a signed-in
  session, same as the app itself; MCP needs a personal token.
- Sample interview questions (`/tools/sample-interview-questions/`) -- a few hand-picked, sourced questions per
  common role, clearly labelled as fixed samples (not AI-generated, not from a real plan), with a link to build
  a real prep plan.
- Four free, no-sign-in tools at `/tools/`: a job-fit checker (the same free keyword match, paste a posting and
  a CV), "is this job still open?" (the same liveness check, paste a link), an offer comparator (the same
  per-currency comparison, never converted) and an RSS feed of the public job board. Nothing is saved; each is
  rate-limited per IP and shares the sign-up form's bot-trap discipline (a honeypot field, a minimum fill time,
  no CAPTCHA).
- "Draft ahead" (Profile > Job alerts): after a scheduled search, optionally prepares tailored CV drafts for the best
  new matches (top score band, at most `STILLOPEN_DRAFT_AHEAD_MAX`, default 3, per run) with the person's own AI
  settings. Drafts go through the normal tailoring and fact check, are never approved, exported or sent for them,
  and wait on the dashboard ("Drafts waiting for you") to open, approve or discard; the job-alert email mentions them
  in one line. Off at two levels: `SiteConfig.draft_ahead_site_enabled` and each person's own switch.
- A weekly digest email (Profile > Job alerts): applications sent, interviews, offers and follow-ups from the
  last 7 days, the same plain counts the Insights page shows. Off at two levels like the scheduled search
  email -- a site admin switches it on (Site configuration > Dashboard), each person opts in separately. Run
  `manage.py send_weekly_digest` on a weekly cron.
- Optional "Translate to English" button on a job's description, via LibreTranslate (self-hostable,
  open-source). Off by default -- set `LIBRETRANSLATE_URL`. The result is shown for reading only, never saved.
- CV downloads (DOCX and print/PDF) now offer a choice of three built-in looks -- Classic (unchanged), Modern
  (serif headings, a blue accent) and Compact (smaller, tighter spacing) -- font and colour variation only,
  still a plain single-column document so applicant-tracking systems can read it.
- A USAJobs source, off by default: the official, documented US federal job search API (needs a free key plus
  the email it was requested with -- Site configuration > Job search keys). A dashboard banner nudges admins
  when the source is enabled site-wide but missing one of those.
- Insights: a new "Does a higher match score lead anywhere?" table groups your own applied jobs by match band
  and shows interview/offer counts and rates per band (`services/pipeline.py`'s `by_score`, `/api/v1/insights`,
  `frontend/src/features/pipeline/insights.tsx`). Plain counts from the person's own data, no prediction.
- Optional self-hosted error tracking: set `GLITCHTIP_DSN` (or `SENTRY_DSN`) and `pip install -r
  requirements-errors.txt` to send uncaught errors to GlitchTip (open-source, Sentry-DSN-compatible) or Sentry.
  Off by default, `send_default_pii` stays off. See `docs/HOSTING.md`.
- Guided CV builder: a short Q&A (`/cv/build`) assembles a first CV from scratch for a candidate with nothing
  to paste yet -- no AI, nothing beyond what was typed. Saves through the same path as every other CV-creation
  method, so matching, tailoring and export treat it identically.
- Two more Bangladesh job sources, off by default (an admin opts in): `bdjobs.com` (an undocumented but real
  JSON search API) and `bikroy.com` Jobs (decoded from its server-rendered page). A dashboard banner nudges
  admins toward a Jooble key when Jooble sources exist site-wide but no key is configured.
- The classic candidate pages are removed. `/app/` is now the only interface for signed-in people, for everyone: the "New app (beta)" switch (site setting and per-person option) is gone, and so are the old Django-template screens, their forms and endpoints (dashboard, welcome, add and edit job, postings, profile and AI settings, documents, CVs and cover letters, apply assistant, interviews, contacts, offers, insights, prep plans, job sources, assistant tokens, and the old JSON calls for status, evaluate, liveness, scan, import and Paperless, which have twins under `/api/v1/`). Old addresses keep working: each redirects to the same screen in the app and keeps its query string. Sign-in lands on `/app/` (a new person on the welcome questions). Public pages, sign-in, the admin, `/mcp/`, and the file downloads the app links to (CV and cover letter downloads, the print page, document files, the data export) are unchanged. Running Django without Docker now needs the front end built once (`cd frontend && pnpm install && pnpm build`); until then `/app/` shows a plain page explaining that, with status 503. A migration drops the two switch columns.
- New app (beta): every signed-in screen is now also available in a newer interface at `/app/` (Next.js built as a static export that Django serves; no Node on the server). A board you can drag jobs across (also by keyboard, and from a status menu on every card), a list view, search and sorting, prep plans and daily practice, add and edit job, apply assistant, CVs (edit, compare, approve, restore) and cover letters, documents, all postings, interviews, contacts and referrals, offers, insights, profile, AI settings, job sources, assistant tokens and the welcome questions. Behind it is a JSON API at `/api/v1/` (django-ninja; normal sign-in session, CSRF on every change, another person's data is a 404, and a test walks every route to prove it). The page is served with a strict content security policy (`STILLOPEN_APP_CSP=0` turns it off). Off until the admin ticks "New app (beta)" in Site configuration; each person then opts in from their profile, classic pages with a twin send them there, and `?classic=1` is the way back. The classic pages stay for now; they are deleted only after the new app has been live for a release. Downloads and print pages stay on their classic addresses.
- Operations: `deploy/backup-postgres.sh` (verified nightly dump with retention) and `deploy/crontab.docker.example` for the Docker setup.
- Prep plans (phase 2): a daily practice of 3 questions per plan (admin setting) drawn from this week and earlier, exact-match scoring, explanations with the official source after answering, a streak, and topics that need another look (two different questions missed within 30 days; clears after right answers on three separate days across two questions). The dashboard nudges when today's practice is waiting. Answers are in the data export.

- Prep plans (phase 1): from a job with skill gaps, "Prepare for this job" has the person's own AI account write a short study plan (default 4 weeks, 6 hours a week) with official-source reading and cited quiz questions. Everything the model returns is checked before it is saved; the person reviews the draft and starts it, ticks lessons off, and finished lessons count as study in the next fit check. The daily quiz comes next. Admin settings under Site configuration > Prep plans. See docs/design/prep-plans.md.

- Admin: email sending (Brevo or any SMTP, with a test page) and Google, GitHub and Facebook sign-in (client ID, secret, on/off) are now set in Site configuration and apply at once; environment variables still take precedence. Secrets are stored encrypted and never shown again. AI settings now ask only for a provider and a key, with the technical fields under Advanced.

- Connect an AI assistant: each person can make personal tokens (read only or read and change, with expiry and revoke) under Profile, and use Claude Code or any MCP client against the website at `/mcp/`. Same small tool list as the local server, always acting as the token's owner only. See docs/MCP.md.

- Sign-in: optional two-step sign-in for everyone (authenticator app, security key, recovery codes), and GitHub and Facebook sign-in beside Google, each with its own switch in the admin.

- PostgreSQL: the whole suite now also runs on PostgreSQL in CI; `docker-compose.postgres.yml` adds a database to the self-host setup; `manage.py copy_to_postgres` moves an existing SQLite install over and checks row counts. Background search and open/closed workers no longer close the calling thread's database connection.

- Public job board: every country in the world in the country filter (not just the top 40), plus filters for visa sponsorship, relocation help, kind of job, level and how recently posted. These are read from each posting's own words.

### Added
- **Open source under Apache-2.0**, with `LICENSE`, `NOTICE`, a code of conduct, a security policy, a contributing guide, issue and pull-request templates,
  Dependabot, and a self-hosting guide (`docs/SELF-HOSTING.md`).
- **Public side**: a landing page that explains the product with live numbers and charts, a public job board (`/openings/`) with search, filters and a
  page per opening, `robots.txt` and a sitemap. Only sources whose terms allow it are shown, with credit links, short excerpts and no JobPosting markup.
- **A standard look**: light by default with a remembered dark toggle, one brand colour, logo, system fonts only.
- **Jobs find themselves**: about 120 key-free sources ship by default (remote feeds and employer hiring boards, including Malaysia, the Gulf and Dhaka);
  a search starts when the dashboard opens, reads sources in parallel, drops jobs outside a person's places, scores the rest for free (skill coverage, no AI) and
  shows the best first. Optional Jooble connector for Bangladesh, Malaysia and the Gulf.
- Dashboard shows every job first, then filters (stage, search, fit, match, work, country, posting, found) and five sorts.
- Fact-checked **cover letters**; **interviews**, **contacts and referrals**, **offers** with comparison, an **Insights** funnel; interview reminders and
  opt-in job-alert emails; the same pipeline through the **MCP server**.
- Candidates can add their own company boards (private, guarded fetch).
- Operator tools: `check_email`, `check_jooble`, `refresh_postings`, `seed_sources`, `update_legal_text`; cron and Windows Task Scheduler files; plain-language
  privacy and terms templates; GitHub Actions running the tests and a migration check.

### Changed
- Sign-up works without SMTP (email confirmation applies only where email can be delivered), and the welcome page asks where a person would work.
- Search is about twice as fast (first jobs in about 25 seconds) with a visible progress bar.

### Fixed
- Greenhouse's escaped HTML no longer leaks tags into excerpts or match scoring; a fresh-install migration crash; wrong canonical URLs; and many smaller
  first-run problems found by walking the app as a new person.

[Unreleased]: https://github.com/Druvo/stillopen/commits/main


### The first version

- Searches 100+ job sources with no setup and no AI key, checks which postings are still open and flags reposts and ghost jobs.
- Tracks every application from saved to offer, with interviews, contacts, referrals and offers; the numbers page shows plain counts.
- Tailors CVs and cover letters with a fact check: a claim that is not in your own material is flagged and locks the download until you approve it.
- Self-hosted with Docker (or from source), Apache-2.0, an MCP server for Claude Code, strict per-person data isolation.
