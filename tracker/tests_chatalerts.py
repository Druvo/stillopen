"""Copying a person's notices to their own Discord or Telegram."""
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from tracker.models import ChatAlert, SiteConfig
from tracker.services import chatalerts, notifications

HOOK = "https://discord.com/api/webhooks/123456789012/" + "a" * 40


def reply(data=None, status=200):
    return mock.Mock(status_code=status, json=mock.Mock(return_value=data or {}))


@mock.patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "123:abc"})
@mock.patch.object(chatalerts, "_start", lambda work: work())
class Alerts(TestCase):
    def setUp(self):
        self.ann = User.objects.create_user("ann", password="x")
        self.bob = User.objects.create_user("bob", password="x")

    def test_only_a_discord_webhook_address_is_accepted_and_it_is_stored_encrypted(self):
        for bad in ("http://discord.com/api/webhooks/1/x", "https://evil.example/api/webhooks/123456/" + "a" * 40, HOOK + "?x=1"):
            with self.assertRaises(chatalerts.ChatError):
                chatalerts.set_discord(self.ann, bad)
        chatalerts.set_discord(self.ann, HOOK)
        self.assertNotIn("discord.com", ChatAlert.objects.get(owner=self.ann).discord_webhook_encrypted)

    @mock.patch("tracker.services.chatalerts.requests.post")
    def test_a_notice_goes_only_to_its_owners_channel(self, post):
        post.return_value = reply(status=204)
        chatalerts.set_discord(self.ann, HOOK)
        notifications.notify(self.bob, "search", "For Bob")
        post.assert_not_called()
        notifications.notify(self.ann, "search", "For Ann", "details")
        self.assertEqual(post.call_args.args[0], HOOK)
        self.assertEqual(post.call_args.kwargs["json"]["content"], "For Ann\ndetails")
        self.assertFalse(post.call_args.kwargs["allow_redirects"])

    @mock.patch("tracker.services.chatalerts.requests.post")
    def test_a_failed_send_does_not_lose_the_notice(self, post):
        post.return_value = reply(status=404)
        chatalerts.set_discord(self.ann, HOOK)
        self.assertIsNotNone(notifications.notify(self.ann, "search", "Still kept"))

    @mock.patch("tracker.services.chatalerts.requests.post")
    def test_telegram_connects_only_the_chat_that_sent_the_code(self, post):
        post.return_value = reply({"ok": True, "result": {"username": "so_bot"}})
        link = chatalerts.telegram_start(self.ann)
        code = link.split("start=")[1]
        other = {"message": {"text": "/start nope", "chat": {"id": 1, "type": "private"}}}
        post.return_value = reply({"ok": True, "result": [other]})
        with self.assertRaises(chatalerts.ChatError):
            chatalerts.telegram_confirm(self.ann)
        post.return_value = reply({"ok": True, "result": [other, {"message": {"text": f"/start {code}", "chat": {"id": 42, "type": "private"}}}]})
        chatalerts.telegram_confirm(self.ann)
        self.assertEqual(ChatAlert.objects.get(owner=self.ann).telegram_chat_id, "42")

    def test_api_never_returns_the_secrets(self):
        SiteConfig.load()
        self.client.force_login(self.ann)
        out = self.client.put("/api/v1/chat-alerts/discord", {"webhook": HOOK}, content_type="application/json")
        self.assertEqual(out.json(), {"discord": True, "telegram": False, "telegram_available": True})
        self.client.force_login(self.bob)
        self.assertFalse(self.client.get("/api/v1/chat-alerts").json()["discord"])
