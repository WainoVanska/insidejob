"""Optional Discord bot: reads the ✅ / ❌ reactions on insidejob's own messages.

A webhook can post but not read, so this needs a bot token (`DISCORD_BOT_TOKEN`). Nothing
is hosted: each run reads the channel's recent messages over plain REST. The channel and
the webhook's id come from the webhook itself, so the token is the only extra setting.

Only messages posted by that webhook count, and only those with exactly one job. The bot
adds both reactions to every job it sends, so marking one is a single click; its own
reactions are not counted. Anyone who can react in the channel can mark a job.

The bot needs View Channel, Read Message History and Add Reactions, plus the Message
Content intent (without it Discord hides the embeds, so we can't tell which job it is).
"""

import time
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import httpx

from insidejob.tracking import APPLIED, DISMISSED, Reading, link_key

API = "https://discord.com/api/v10"
CHOICES = {"✅": APPLIED, "❌": DISMISSED}  # applied wins if both are set
HINT = "✅ applied · ❌ not interested"
PAGES = 3  # of 100 messages
PAGE_SIZE = 100
PAUSE = 0.3


class BotError(Exception):
    """The bot can't do its job; the message says what to fix."""


class ReactionBot:
    def __init__(
        self,
        token: str,
        webhook_url: str,
        client: httpx.Client,
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.token = token
        self.webhook_url = webhook_url
        self.client = client
        self.sleep = sleep

    def read(self) -> list[Reading]:
        """(message id, job link, status or None) for each of our one-job messages."""
        response = self.client.get(self.webhook_url)
        response.raise_for_status()
        webhook = response.json()

        ours: list[dict[str, Any]] = []
        params = {"limit": str(PAGE_SIZE)}
        for number in range(PAGES):
            if number:
                self.sleep(PAUSE)
            page = self._call("GET", f"/channels/{webhook['channel_id']}/messages", params).json()
            ours += [m for m in page if m.get("webhook_id") == webhook["id"]]
            if len(page) < PAGE_SIZE:
                break
            params["before"] = page[-1]["id"]

        if ours and not any(m.get("embeds") or m.get("content") for m in ours):
            raise BotError("turn on Message Content Intent for the bot (Developer Portal → Bot)")
        return [
            (m["id"], link_key(m["embeds"][0]["url"]), _status(m))
            for m in ours
            if len(m.get("embeds") or []) == 1 and m["embeds"][0].get("url")
        ]

    def add_choices(self, message: dict[str, Any]) -> None:
        for emoji in CHOICES:
            self.sleep(PAUSE)
            path = f"/channels/{message['channel_id']}/messages/{message['id']}/reactions"
            self._call("PUT", f"{path}/{quote(emoji)}/@me")

    def _call(self, method: str, path: str, params: dict[str, str] | None = None) -> httpx.Response:
        headers = {"Authorization": f"Bot {self.token}"}
        response = self.client.request(method, API + path, params=params, headers=headers)
        if response.status_code == 429:  # rate limited: wait as told, retry once
            self.sleep(min(float(response.json().get("retry_after", 1.0)), 30.0))
            response = self.client.request(method, API + path, params=params, headers=headers)
        if response.status_code == 401:
            raise BotError("Discord rejected DISCORD_BOT_TOKEN: copy a fresh token")
        if response.status_code in (403, 404):
            raise BotError(
                "the bot can't use the alert channel: invite it and allow View Channel, "
                "Read Message History and Add Reactions"
            )
        response.raise_for_status()
        return response


def _status(message: dict[str, Any]) -> str | None:
    people = {
        r["emoji"].get("name"): r.get("count", 0) - bool(r.get("me"))
        for r in message.get("reactions") or []
    }
    return next((status for emoji, status in CHOICES.items() if people.get(emoji, 0) > 0), None)
