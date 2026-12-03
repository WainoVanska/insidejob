"""Oracle adapter tests. Fixture: two real Nokia listings (2026-12-03), descriptions cut."""

from datetime import UTC, datetime

import httpx
import pytest

from insidejob.adapters import oracle
from insidejob.models import Workplace

BOARD = "fa-evmr-saasfaprod1.fa.ocs.oraclecloud.com/CX_1"
OPTIONS = {"location_id": "300000000471640"}


def test_parse(load_fixture):
    trainee, senior = oracle.parse(load_fixture("oracle_nokia.json"), BOARD, "Nokia")
    assert trainee.id == f"oracle:{BOARD}:41680"
    assert "Trainee" in trainee.title
    assert trainee.location == "Finland"
    assert trainee.url.endswith("/hcmUI/CandidateExperience/en/sites/CX_1/job/41680")
    assert trainee.posted_at == datetime(2026, 10, 30, tzinfo=UTC)
    assert trainee.workplace == Workplace.HYBRID
    assert trainee.deadline is None
    assert senior.location == "Finland; Denmark; India; Poland"


def test_fetch_pages_until_total(monkeypatch):
    monkeypatch.setattr(oracle, "PAGE_PAUSE", 0)
    finders = []

    def handler(request):
        finders.append(request.url.params["finder"])
        page = [{"Id": str(len(finders) * 10 + n)} for n in range(2 if len(finders) == 1 else 1)]
        return httpx.Response(200, json={"items": [{"TotalJobsCount": 3, "requisitionList": page}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        raw = oracle.fetch(client, BOARD, OPTIONS)
    assert len(raw["requisitionList"]) == 3
    assert len(finders) == 2
    assert "siteNumber=CX_1," in finders[0] and "locationId=300000000471640," in finders[0]
    assert "offset=0," in finders[0] and "offset=2," in finders[1]


@pytest.mark.parametrize("options", [None, {"location_id": "Finland"}])
def test_fetch_needs_location_id(options):
    with httpx.Client() as client, pytest.raises(ValueError, match="location_id"):
        oracle.fetch(client, BOARD, options)


@pytest.mark.parametrize("board", ["nokia", "example.com/CX_1", "x.oraclecloud.com"])
def test_bad_board(board):
    with pytest.raises(ValueError, match="oracle board must look like"):
        oracle.split_board(board)
