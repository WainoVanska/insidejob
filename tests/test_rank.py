"""The ranking rules in rank.py, with a fixed date so deadlines stay stable."""

import re
from datetime import date, timedelta

import pytest

from insidejob.rank import DEFAULT_RANK, max_score, rank_jobs, score
from tests.helpers import EXAMPLE_RANK, make_job

TODAY = date(2026, 11, 18)


@pytest.mark.parametrize(
    ("title", "points"),
    [("Software Intern", 3), ("Junior Developer", 2), ("Graduate Engineer", 1)],
)
def test_default_title_levels(title, points):
    rank = score(make_job(title=title), DEFAULT_RANK, TODAY)
    assert rank.score == points


@pytest.mark.parametrize(
    ("location", "points"),
    [
        ("Espoo", 3),
        ("Tampere, Finland", 2),
        ("Remote - EMEA", 1),
        ("", 2),
    ],
)
def test_example_location_rules(location, points):
    rank = score(make_job(title="Coordinator", location=location), EXAMPLE_RANK, TODAY)
    assert rank.score == points


@pytest.mark.parametrize(
    ("title", "description", "points", "reason"),
    [
        ("OpenGL Engineer", "", 3, "OpenGL +3"),
        ("Engineer", "We use OpenGL", 1.5, "OpenGL +1.5"),
    ],
)
def test_interests_score_full_in_title_and_half_in_description(title, description, points, reason):
    rank = score(
        make_job(title=title, description=description, location="Helsinki"),
        EXAMPLE_RANK,
        TODAY,
    )
    assert rank.score == 3 + points
    assert reason in rank.reasons


def test_best_interest_tier_wins_without_adding_tiers():
    rank = score(make_job(title="OpenGL AI Engineer", location="Helsinki"), EXAMPLE_RANK, TODAY)
    interest_reasons = [reason for reason in rank.reasons if reason.startswith(("OpenGL", "AI"))]
    assert interest_reasons == ["OpenGL +3"]


def test_title_only_interest_ignores_the_description():
    rank = score(
        make_job(title="Coordinator", description="We use AI", location="Helsinki"),
        EXAMPLE_RANK,
        TODAY,
    )
    assert rank.score == 3
    assert not any(reason.startswith("AI") for reason in rank.reasons)


def test_start_date_adds_its_example_points():
    rank = score(
        make_job(title="Coordinator", location="Helsinki", start="summer 2027"),
        EXAMPLE_RANK,
        TODAY,
    )
    assert rank.score == 5


@pytest.mark.parametrize(
    ("days", "points"),
    [(10, 2), (20, 1), (40, 0), (-1, 0)],
)
def test_deadline_points(days, points):
    rank = score(
        make_job(title="Coordinator", location="Helsinki", deadline=TODAY + timedelta(days=days)),
        EXAMPLE_RANK,
        TODAY,
    )
    assert rank.score == 3 + points


def test_colours_are_shares_of_the_best_score():
    # EXAMPLE_RANK tops out at 13: 65 % is 8.45 and 40 % is 5.2.
    assert max_score(EXAMPLE_RANK) == 13
    top = score(
        make_job(
            title="Intern OpenGL",
            location="Espoo",
            start="summer 2027",
            deadline=TODAY + timedelta(days=10),
        ),
        EXAMPLE_RANK,
        TODAY,
    )
    assert top.score == 13 and top.stars == 3
    assert score(make_job(title="Intern", location="Helsinki"), EXAMPLE_RANK, TODAY).stars == 2
    assert score(make_job(title="Intern", location="Tokyo"), EXAMPLE_RANK, TODAY).stars == 1


def test_rank_jobs_orders_by_score_then_closer_deadline():
    jobs = [
        make_job("far", title="Intern", deadline=TODAY + timedelta(days=30)),
        make_job("near", title="Intern", deadline=TODAY + timedelta(days=10)),
        make_job("low", title="Graduate", deadline=TODAY + timedelta(days=1)),
    ]
    assert [item.job.id for item in rank_jobs(jobs, DEFAULT_RANK, TODAY)] == [
        "greenhouse:acme:near",
        "greenhouse:acme:far",
        "greenhouse:acme:low",
    ]


def test_reason_points_add_up_to_the_score():
    rank = score(
        make_job(
            id="1",
            title="Summer Trainee OpenGL",
            location="Espoo",
            description="OpenGL rendering",
            start="summer 2027",
            deadline=TODAY + timedelta(days=10),
        ),
        EXAMPLE_RANK,
        TODAY,
    )
    reason_points = sum(
        float(value)
        for value in re.findall(r"([+-]\d+(?:\.\d+)?)$", "\n".join(rank.reasons), re.MULTILINE)
    )
    assert reason_points == rank.score == 13
