"""Ashby public job posting API adapter.

Docs: https://developers.ashbyhq.com/docs/public-job-posting-api. No auth, one request
per board, no pagination. Unlike Greenhouse, Ashby *lists* workplace and employment
type, so those come through as listed values (not inferred).

The posting API has no deadline, but Ashby's job page shows a "Deadline to Apply"
field, which the application form enforces. `details` reads it from the JSON endpoint
behind that page (undocumented, so best-effort): one request per *matching* job.
"""

import dataclasses
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

import httpx

from insidejob.deadline import last_day
from insidejob.models import Employment, Job, Workplace

API_URL = "https://api.ashbyhq.com/posting-api/job-board/{board}"
DETAILS_URL = "https://jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobPosting"
_DETAILS_QUERY = (
    "query ApiJobPosting($organizationHostedJobsPageName: String!, $jobPostingId: String!) {"
    " jobPosting(organizationHostedJobsPageName: $organizationHostedJobsPageName,"
    " jobPostingId: $jobPostingId) { id applicationDeadline } }"
)
TYPE = "ashby"

WORKPLACE = {
    "OnSite": Workplace.ONSITE,
    "Hybrid": Workplace.HYBRID,
    "Remote": Workplace.REMOTE,
}

# Ashby describes hours/contract, not the role: ICEYE's "Intern Lab" jobs are FullTime.
EMPLOYMENT = {
    "FullTime": Employment.FULL_TIME,
    "PartTime": Employment.PART_TIME,
    "Intern": Employment.INTERNSHIP,
    "Contract": Employment.FIXED_TERM,
    "Temporary": Employment.FIXED_TERM,
}


def fetch(
    client: httpx.Client, board: str, options: Mapping[str, str] | None = None
) -> dict[str, Any]:
    response = client.get(API_URL.format(board=board), params={"includeCompensation": "false"})
    response.raise_for_status()
    return response.json()


def parse(raw: dict[str, Any], board: str, company: str) -> list[Job]:
    """Turn a job board response into `Job`s, skipping unlisted postings. Pure: no I/O."""
    source = f"{TYPE}:{board}"
    return [
        _parse_job(item, source, company)
        for item in raw.get("jobs", [])
        if item.get("isListed", True) is not False
    ]


def details(client: httpx.Client, board: str, job: Job) -> Job:
    """`job` with the deadline from its Ashby job page, when one is set."""
    response = client.post(
        DETAILS_URL,
        json={
            "operationName": "ApiJobPosting",
            "variables": {
                "organizationHostedJobsPageName": board,
                "jobPostingId": job.id.rsplit(":", 1)[-1],
            },
            "query": _DETAILS_QUERY,
        },
    )
    response.raise_for_status()
    deadline = parse_deadline(response.json())
    return dataclasses.replace(job, deadline=deadline) if deadline else job


def parse_deadline(raw: dict[str, Any]) -> date | None:
    """The last day to apply from a job page response, or None. Pure: no I/O."""
    posting = (raw.get("data") or {}).get("jobPosting") or {}
    value = posting.get("applicationDeadline")
    return last_day(datetime.fromisoformat(value)) if value else None


def _parse_job(item: dict[str, Any], source: str, company: str) -> Job:
    return Job(
        id=f"{source}:{item['id']}",
        source=source,
        company=company,
        title=item["title"].strip(),
        location=_locations(item),
        url=item["jobUrl"],
        posted_at=datetime.fromisoformat(item["publishedAt"]) if item.get("publishedAt") else None,
        workplace=WORKPLACE.get(item.get("workplaceType") or ""),
        employment=EMPLOYMENT.get(item.get("employmentType") or ""),
        description=(item.get("descriptionPlain") or "").strip(),
    )


def _locations(item: dict[str, Any]) -> str:
    """Primary + secondary locations as "City, Country; City, Country"."""
    places = [_place(item.get("location"), item.get("address"))]
    for secondary in item.get("secondaryLocations") or []:
        if isinstance(secondary, dict):
            places.append(_place(secondary.get("location"), secondary.get("address")))
        elif isinstance(secondary, str):
            places.append(secondary.strip())
    unique = []
    for place in places:
        if place and place not in unique:
            unique.append(place)
    return "; ".join(unique)


def _place(name: str | None, address: dict[str, Any] | None) -> str:
    """Add the address country when the name lacks it: Espoo -> "Espoo, Finland".

    This helps the location filter, which looks for e.g. "finland".
    """
    name = (name or "").strip()
    postal = (address or {}).get("postalAddress") or {}
    country = (postal.get("addressCountry") or "").strip()
    if name and country and country.lower() not in name.lower():
        return f"{name}, {country}"
    return name or country
