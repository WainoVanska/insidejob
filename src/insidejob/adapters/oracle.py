"""Oracle Recruiting Cloud adapter.

Uses the JSON API that Oracle's own career sites call (undocumented for the public):

    GET https://<host>/hcmRestApi/resources/latest/recruitingCEJobRequisitions
        ?finder=findReqs;siteNumber=<site>,locationId=<id>,...

`board` is the Oracle host and site, e.g. `fa-evmr-saasfaprod1.fa.ocs.oraclecloud.com/CX_1`.

The required `location_id` option narrows the list server-side, since these employers
list hundreds of jobs worldwide. It's the number in the career site's URL after picking a
location (`locationId=300000000471640` is Finland on Nokia's site). The id is used rather
than a name because the API only returns its ten biggest locations.

Locations are countries only, and listings have just a short description.
"""

import time
from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import Any

import httpx

from insidejob.models import Job, Workplace
from insidejob.text import html_to_text

TYPE = "oracle"
OPTIONS = {"location_id": True}  # option name -> required

PAGE_SIZE = 200
MAX_PAGES = 3
PAGE_PAUSE = 0.5  # seconds between pages

WORKPLACE = {
    "ORA_ON_SITE": Workplace.ONSITE,
    "ORA_HYBRID": Workplace.HYBRID,
    "ORA_REMOTE": Workplace.REMOTE,
}


def split_board(board: str) -> tuple[str, str]:
    host, _, site = board.removeprefix("https://").strip("/").partition("/")
    if not host.endswith(".oraclecloud.com") or not site or "/" in site:
        raise ValueError(
            f"oracle board must look like <host>.oraclecloud.com/<site>, got {board!r}"
        )
    return host, site


def fetch(
    client: httpx.Client, board: str, options: Mapping[str, str] | None = None
) -> dict[str, Any]:
    location_id = (options or {}).get("location_id", "")
    if not location_id.isdigit():
        raise ValueError("oracle sources need options.location_id, a number in quotes")
    host, site = split_board(board)
    url = f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"

    jobs: list[dict[str, Any]] = []
    for number in range(MAX_PAGES):
        if number:
            time.sleep(PAGE_PAUSE)
        finder = (
            f"findReqs;siteNumber={site},facetsList=NONE,limit={PAGE_SIZE},"
            f"offset={len(jobs)},locationId={location_id},sortBy=POSTING_DATES_DESC"
        )
        response = client.get(
            url,
            params={
                "onlyData": "true",
                "expand": "requisitionList.secondaryLocations",
                "finder": finder,
            },
        )
        response.raise_for_status()
        result = response.json()["items"][0]
        page = result["requisitionList"]
        jobs.extend(page)
        if not page or len(jobs) >= result["TotalJobsCount"]:
            break
    return {"requisitionList": jobs}


def parse(raw: dict[str, Any], board: str, company: str) -> list[Job]:
    """Turn fetched requisitions into `Job`s. Pure: no I/O."""
    host, site = split_board(board)
    source = f"{TYPE}:{board}"
    jobs = {}
    for item in raw["requisitionList"]:
        job_id = item["Id"]
        posted = _date(item.get("PostedDate"))
        jobs[job_id] = Job(
            id=f"{source}:{job_id}",
            source=source,
            company=company,
            title=item["Title"].strip(),
            location=_locations(item),
            url=f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{job_id}",
            posted_at=datetime(posted.year, posted.month, posted.day, tzinfo=UTC)
            if posted
            else None,
            workplace=WORKPLACE.get(item.get("WorkplaceTypeCode") or ""),
            deadline=_date(item.get("PostingEndDate")),
            description=html_to_text(item.get("ShortDescriptionStr") or ""),
        )
    return list(jobs.values())


def _locations(item: dict[str, Any]) -> str:
    names = [item.get("PrimaryLocation")]
    names += [loc.get("Name") for loc in item.get("secondaryLocations") or []]
    return "; ".join(dict.fromkeys(n.strip() for n in names if n and n.strip()))


def _date(value: str | None) -> date | None:
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None
