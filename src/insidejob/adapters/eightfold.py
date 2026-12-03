"""Eightfold career site adapter (PCSX).

Uses the JSON API that Eightfold's career sites call. Undocumented, so best-effort:

    GET https://<board>/api/pcsx/search?domain=<domain>&location=<place>&start=<offset>

`board` is the career site's host, e.g. `jobs.ericsson.com`. Both options are required:
`domain` (the company's domain, `ericsson.com`) and `location` (narrows server-side).
Check that the site's robots.txt allows `/api/pcsx` before adding one.

Listings have no description. Locations repeat themselves ("Jorvas, Kirkkonummi,Jorvas,
Kirkkonummi,Finland"), so repeated parts are dropped.
"""

import time
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

import httpx

from insidejob.models import Job, Workplace

TYPE = "eightfold"
OPTIONS = {"domain": True, "location": True}  # option name -> required

MAX_PAGES = 10  # the API returns 10 jobs per page
PAGE_PAUSE = 0.5  # seconds between pages

WORKPLACE = {
    "onsite": Workplace.ONSITE,
    "hybrid": Workplace.HYBRID,
    "remote": Workplace.REMOTE,
}


def fetch(
    client: httpx.Client, board: str, options: Mapping[str, str] | None = None
) -> dict[str, Any]:
    options = options or {}
    if not options.get("domain") or not options.get("location"):
        raise ValueError("eightfold sources need options.domain and options.location")

    positions: list[dict[str, Any]] = []
    for number in range(MAX_PAGES):
        if number:
            time.sleep(PAGE_PAUSE)
        response = client.get(
            f"https://{board}/api/pcsx/search",
            params={
                "domain": options["domain"],
                "query": "",
                "location": options["location"],
                "start": str(len(positions)),
            },
        )
        response.raise_for_status()
        data = response.json()["data"]
        positions.extend(data["positions"])
        if not data["positions"] or len(positions) >= data["count"]:
            break
    return {"positions": positions}


def parse(raw: dict[str, Any], board: str, company: str) -> list[Job]:
    """Turn fetched positions into `Job`s. Pure: no I/O."""
    source = f"{TYPE}:{board}"
    jobs = {}
    for item in raw["positions"]:
        job_id = item["id"]
        posted = item.get("postedTs")
        jobs[job_id] = Job(
            id=f"{source}:{job_id}",
            source=source,
            company=company,
            title=item["name"].strip(),
            location="; ".join(dict.fromkeys(_place(p) for p in item.get("locations") or [])),
            url=f"https://{board}{item['positionUrl']}",
            posted_at=datetime.fromtimestamp(posted, tz=UTC) if posted else None,
            workplace=WORKPLACE.get((item.get("workLocationOption") or "").lower()),
        )
    return list(jobs.values())


def _place(text: str) -> str:
    return ", ".join(dict.fromkeys(p.strip() for p in text.split(",") if p.strip()))
