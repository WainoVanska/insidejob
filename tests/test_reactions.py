"""Reaction bot tests against a fake Discord."""

import json

import httpx
import pytest

from insidejob.notify.discord import DiscordNotifier
from insidejob.notify.reactions import PAGE_SIZE, BotError, ReactionBot
from insidejob.rank import Rank, RankedJob
from insidejob.tracking import APPLIED, DISMISSED
from tests.helpers import make_job

WEBHOOK = "https://discord.test/api/webhooks/1/token"


def message(id_, *reactions, urls=("https://example.com/1",), webhook="1"):
    return {
        "id": id_,
        "webhook_id": webhook,
        "content": "",
        "embeds": [{"url": u} for u in urls],
        "reactions": [
            {"emoji": {"name": e}, "count": count, "me": me} for e, count, me in reactions
        ],
    }


def make_bot(pages=(), status=200):
    calls = []

    def handler(request):
        calls.append(request)
        if request.url.host == "discord.test":
            if request.method == "POST":
                return httpx.Response(200, json={"id": "m9", "channel_id": "c"})
            return httpx.Response(200, json={"id": "1", "channel_id": "c"})
        if request.method == "PUT":
            return httpx.Response(204 if status == 200 else status)
        number = sum(c.method == "GET" and c.url.host != "discord.test" for c in calls) - 1
        return httpx.Response(status, json=pages[number] if number < len(pages) else [])

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return ReactionBot("tok", WEBHOOK, client, sleep=lambda s: None), calls


@pytest.mark.parametrize(
    ("reactions", "status"),
    [
        ([], None),
        ([("✅", 1, True), ("❌", 1, True)], None),  # only the bot's own
        ([("✅", 2, True), ("❌", 1, True)], APPLIED),
        ([("✅", 1, True), ("❌", 2, True)], DISMISSED),
        ([("✅", 2, True), ("❌", 2, True)], APPLIED),
        ([("✅", 1, False)], APPLIED),
        ([("👍", 3, False)], None),
    ],
)
def test_status(reactions, status):
    bot, _ = make_bot([[message("m1", *reactions)]])
    assert bot.read() == [("m1", "https://example.com/1", status)]


def test_only_own_one_job_messages_count():
    other = message("a", ("✅", 1, False), webhook="2")
    digest = message("b", ("✅", 1, False), urls=("https://x/1", "https://x/2"))
    bot, _ = make_bot([[other, digest]])
    assert bot.read() == []


def test_pages_with_before():
    full = [message(str(n)) for n in range(PAGE_SIZE)]
    bot, calls = make_bot([full, [message("last")]])
    assert len(bot.read()) == PAGE_SIZE + 1
    assert calls[-1].url.params["before"] == str(PAGE_SIZE - 1)
    assert calls[-1].headers["Authorization"] == "Bot tok"
    assert "Authorization" not in calls[0].headers  # the webhook itself needs no token


def test_hidden_content_explains_the_intent():
    bot, _ = make_bot([[message("m1", urls=())]])
    with pytest.raises(BotError, match="Message Content Intent"):
        bot.read()


@pytest.mark.parametrize(("status", "text"), [(401, "DISCORD_BOT_TOKEN"), (403, "invite")])
def test_setup_errors_explain(status, text):
    bot, _ = make_bot([[]], status)
    with pytest.raises(BotError, match=text):
        bot.read()


def send_two(bot):
    notifier = DiscordNotifier(WEBHOOK, bot.client, bot=bot, sleep=lambda s: None)
    notifier.send([RankedJob(make_job(i), Rank(0, 1, ())) for i in "12"])


def test_each_job_is_its_own_message_with_both_choices():
    bot, calls = make_bot()
    send_two(bot)
    posts = [c for c in calls if c.method == "POST"]
    assert [len(json.loads(p.content)["embeds"]) for p in posts] == [1, 1]
    assert posts[0].url.params["wait"] == "true"
    assert "✅ applied" in json.loads(posts[0].content)["content"]
    puts = [c.url.raw_path.decode() for c in calls if c.method == "PUT"]
    assert len(puts) == 4
    assert puts[0] == "/api/v10/channels/c/messages/m9/reactions/%E2%9C%85/@me"


def test_failed_choices_never_fail_the_alert():
    bot, calls = make_bot(status=403)
    send_two(bot)
    assert sum(c.method == "POST" for c in calls) == 2
