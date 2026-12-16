"""A person's own notices, copied to their Discord channel or Telegram chat. Opt-in per person; nothing is sent to anyone else.

Discord: the person pastes a webhook address from their own channel. Telegram: the site owner adds one bot token; a person presses
Start on the bot with a one-time code, which is how their chat is proven to be theirs. Both addresses are fixed hosts, the webhook
address and token are secrets (stored encrypted, never returned or logged), and a failed send never disturbs what caused it."""
import logging
import os
import re
import secrets
import threading

import requests

from tracker import crypto
from tracker.models import ChatAlert, SiteConfig

log = logging.getLogger(__name__)

DISCORD_WEBHOOK = re.compile(r"^https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d{5,30}/[A-Za-z0-9_-]{20,200}$")
TELEGRAM = "https://api.telegram.org/bot{token}/{method}"
TIMEOUT = 5


class ChatError(ValueError):
    """Something the person can be told."""


def bot_token() -> str:
    return os.environ.get("TELEGRAM_BOT_TOKEN", "").strip() or crypto.decrypt(SiteConfig.load().telegram_bot_token_encrypted)


def _telegram(token: str, method: str, **payload) -> dict:
    try:
        resp = requests.post(TELEGRAM.format(token=token, method=method), json=payload, timeout=TIMEOUT, allow_redirects=False)
        data = resp.json()
    except (requests.RequestException, ValueError):
        raise ChatError("Telegram could not be reached. Try again in a moment.") from None  # the address holds the token
    if resp.status_code != 200 or not data.get("ok"):
        raise ChatError("Telegram refused the request.")
    return data


def send_discord(webhook: str, text: str) -> None:
    try:
        resp = requests.post(webhook, json={"content": text[:1900], "allowed_mentions": {"parse": []}}, timeout=TIMEOUT, allow_redirects=False)
    except requests.RequestException:
        raise ChatError("Discord could not be reached. Try again in a moment.") from None
    if resp.status_code not in (200, 204):
        raise ChatError("Discord refused the message. Check the webhook address.")


def send_telegram(token: str, chat_id: str, text: str) -> None:
    _telegram(token, "sendMessage", chat_id=chat_id, text=text[:4000], disable_web_page_preview=True)


def status(user) -> dict:
    row = ChatAlert.objects.filter(owner=user).first()
    return {
        "discord": bool(row and row.discord_webhook_encrypted),
        "telegram": bool(row and row.telegram_chat_id),
        "telegram_available": bool(bot_token()),
    }


def set_discord(user, webhook: str) -> None:
    webhook = webhook.strip()
    if webhook and not DISCORD_WEBHOOK.fullmatch(webhook):
        raise ChatError("That is not a Discord webhook address. In Discord: channel settings > Integrations > Webhooks > Copy webhook URL.")
    row, _ = ChatAlert.objects.get_or_create(owner=user)
    row.discord_webhook_encrypted = crypto.encrypt(webhook) if webhook else ""
    row.save()


def telegram_start(user) -> str:
    """A link that opens the site's bot with a one-time code."""
    token = bot_token()
    if not token:
        raise ChatError("Telegram alerts are not set up on this site.")
    name = _telegram(token, "getMe")["result"]["username"]
    row, _ = ChatAlert.objects.get_or_create(owner=user)
    row.telegram_code = "so-" + secrets.token_urlsafe(12)
    row.save()
    return f"https://t.me/{name}?start={row.telegram_code}"


def telegram_confirm(user) -> None:
    row = ChatAlert.objects.filter(owner=user).first()
    token = bot_token()
    if not token or not row or not row.telegram_code:
        raise ChatError("Press Connect Telegram first.")
    for update in _telegram(token, "getUpdates", offset=-100)["result"]:
        message = update.get("message") or {}
        chat = message.get("chat") or {}
        if chat.get("type") == "private" and message.get("text") == f"/start {row.telegram_code}":
            row.telegram_chat_id, row.telegram_code = str(chat["id"]), ""
            row.save()
            return
    raise ChatError("The bot has not received your Start yet. Open the link, press Start, then check again.")


def telegram_remove(user) -> None:
    ChatAlert.objects.filter(owner=user).update(telegram_chat_id="", telegram_code="")


def _targets(user) -> list:
    """(send function, arguments) for every channel this person has connected. Reads the database; the sends do not."""
    row = ChatAlert.objects.filter(owner=user).first()
    if not row:
        return []
    out = []
    webhook = crypto.decrypt(row.discord_webhook_encrypted)
    if webhook:
        out.append((send_discord, (webhook,)))
    token = bot_token() if row.telegram_chat_id else ""
    if token:
        out.append((send_telegram, (token, row.telegram_chat_id)))
    return out


def _start(work) -> None:
    threading.Thread(target=work).start()  # not a daemon: a scheduled command waits for it before exiting


def forward(user, title: str, text: str) -> None:
    """Copy one notice to the person's channels, without holding up whatever made it."""
    targets = _targets(user)
    if not targets:
        return
    message = f"{title}\n{text}".strip()

    def work():
        for send, args in targets:
            try:
                send(*args, message)
            except ChatError as exc:
                log.warning("chat alert not sent (%s)", exc)

    _start(work)


def send_test(user) -> None:
    targets = _targets(user)
    if not targets:
        raise ChatError("Connect Discord or Telegram first.")
    for send, args in targets:
        send(*args, "StillOpen: your alerts are connected.")
