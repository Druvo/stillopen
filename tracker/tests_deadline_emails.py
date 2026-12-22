"""The deadline reminder email and the forgot-password link."""
from datetime import timedelta
from io import StringIO

from allauth.account.models import EmailAddress
from django.contrib.auth.models import User
from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from tracker.models import Application, SiteConfig, Status, UserProfile
from tracker.services import tz


class DeadlineEmails(TestCase):
    def setUp(self):
        SiteConfig.load()
        SiteConfig.objects.filter(pk=1).update(followup_emails_enabled=True, urgent_days=7)
        self.u = User.objects.create_user("ann", email="ann@example.com", password="x")
        EmailAddress.objects.create(user=self.u, email=self.u.email, verified=True, primary=True)
        today = tz.today_for(self.u)
        status = Status.objects.filter(counts_as_applied=False, is_terminal=False).first()
        for company, days in (("Soon", 2), ("Later", 40), ("Past", -1)):
            Application.objects.create(owner=self.u, company=company, role="Engineer", status=status, deadline=today + timedelta(days=days))

    def run_command(self):
        call_command("send_followup_emails", stdout=StringIO())
        return mail.outbox

    def test_only_close_deadlines_and_only_once(self):
        [message] = self.run_command()
        self.assertIn("Soon", message.body)
        self.assertNotIn("Later", message.body)
        self.assertNotIn("Past", message.body)
        self.assertEqual(len(self.run_command()), 1)  # not sent again for the same date

    def test_person_and_site_can_switch_it_off(self):
        UserProfile.for_user(self.u)
        UserProfile.objects.filter(user=self.u).update(email_deadlines=False)
        self.assertEqual(len(self.run_command()), 0)
        UserProfile.objects.filter(user=self.u).update(email_deadlines=True)
        SiteConfig.objects.filter(pk=1).update(followup_emails_enabled=False)
        self.assertEqual(len(self.run_command()), 0)

    def test_sign_in_page_links_to_password_reset(self):
        self.assertContains(self.client.get(reverse("account_login")), reverse("account_reset_password"))
