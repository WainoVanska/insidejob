"""Eightfold adapter tests. Fixture: Ericsson's real Finland listings (2026-12-03)."""

from datetime import UTC, datetime

import httpx
import pytest

from insidejob.adapters import eightfold
from insidejob.models import Workplace

BOARD = "jobs.ericsson.com"
OPTIONS = {"domain": "ericsson.com", "location": "Finland"}


def test_parse(load_fixture):
    jobs = eightfold.parse(load_fixture("eightfold_ericsson.json"), BOARD, "Ericsson")
    assert len(jobs) == 4
    job = jobs[0]
    assert job.id == "eightfold:jobs.ericsson.com:563121777584524"
    assert job.title == "Research Summer Interns: Security Research"
    assert job.location == "Jorvas, Kirkkonummi, Finland"
    assert job.url == "https://jobs.ericsson.com/careers/job/563121777584524"
    assert job.posted_at == datetime.fromtimestamp(1795177233, tz=UTC)
    assert job.workplace == Workplace.ONSITE
    assert jobs[2].location == "Jorvas, Kirkkonummi, Finland; Stockholm, Sweden"


def test_fetch_pages_until_count(monkeypatch):
    monkeypatch.setattr(eightfold, "PAGE_PAUSE", 0)
    starts = []

    def handler(request):
        start = int(request.url.params["start"])
        starts.append(start)
        assert request.url.params["location"] == "Finland"
        page = [{"id": n} for n in range(start, min(start + 10, 12))]
        return httpx.Response(200, json={"data": {"count": 12, "positions": page}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        raw = eightfold.fetch(client, BOARD, OPTIONS)
    assert len(raw["positions"]) == 12
    assert starts == [0, 10]


def test_fetch_needs_options():
    with httpx.Client() as client, pytest.raises(ValueError, match="options.domain"):
        eightfold.fetch(client, BOARD, {"domain": "ericsson.com"})
