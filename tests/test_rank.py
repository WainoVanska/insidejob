"""Scoring, match levels and ordering of rank.py (issue #36).

The experience penalty, the title-only AI rule, deadline points and the deadline
tie-break are in tests/test_rank_rules.py.
"""

from datetime import date, timedelta

import pytest

from insidejob.rank import DEFAULT_RANK, max_score, rank_jobs, score
from tests.helpers import EXAMPLE_RANK, make_job

TODAY = date(2026, 11, 18)


def reasons(job, config=EXAMPLE_RANK):
    return score(job, config, TODAY).reasons


@pytest.mark.parametrize(
    ("title", "points", "reason"),
    [
        ("Software Intern", 3, "intern +3"),
        ("Junior Developer", 2, "junior +2"),
        ("Graduate Engineer", 1, "graduate +1"),
    ],
)
def test_default_title_levels(title, points, reason):
    rank = score(make_job(title=title, location=""), DEFAULT_RANK, TODAY)
    assert rank.score == points
    assert rank.reasons == (reason,)


@pytest.mark.parametrize(
    ("location", "reason"),
    [
        ("Espoo", "Espoo +3"),
        ("Tampere, Finland", "Finland +2"),
        ("Remote - EMEA", "Remote +1"),
        ("", "no location +2"),
    ],
)
def test_example_locations(location, reason):
    assert reason in reasons(make_job(location=location))


def test_interest_in_the_title_gets_full_points():
    assert "OpenGL +3" in reasons(make_job(title="OpenGL Trainee"))


def test_interest_only_in_the_description_gets_half():
    job = make_job(title="Trainee", description="You will write OpenGL code.")
    assert "OpenGL +1.5" in reasons(job)


def test_best_interest_tier_wins_and_tiers_are_not_added():
    job = make_job(title="Trainee", description="OpenGL and Python and Unity.")
    interest = [r for r in reasons(job) if "OpenGL" in r or "Python" in r or "Unity" in r]
    assert interest == ["OpenGL +1.5"]


def test_ai_only_in_the_description_gives_nothing():
    job = make_job(title="Trainee", description="AI, AI and more AI.")
    assert not any("AI" in r for r in reasons(job))


def test_start_date_gives_points():
    assert "summer 2027 +2" in reasons(make_job(start="summer 2027"))


def test_start_date_that_does_not_match_gives_nothing():
    assert not any("summer 2027" in r for r in reasons(make_job(start="autumn 2026")))


@pytest.mark.parametrize(
    ("days", "reason"),
    [(10, "closes in 10 days +2"), (20, "closes in 20 days +1")],
)
def test_example_deadline_points(days, reason):
    job = make_job(deadline=TODAY + timedelta(days=days))
    assert reason in reasons(job)


@pytest.mark.parametrize("days", [40, -3])
def test_far_or_past_deadline_gives_nothing(days):
    job = make_job(deadline=TODAY + timedelta(days=days))
    assert not any("closes" in r for r in reasons(job))


def test_max_scores():
    assert max_score(DEFAULT_RANK) == 3
    assert max_score(EXAMPLE_RANK) == 13


@pytest.mark.parametrize(
    ("job", "points", "stars"),
    [
        (make_job(title="OpenGL Summer Trainee", location="Helsinki"), 9, 3),
        (make_job(title="Summer Trainee", location="Helsinki"), 6, 2),
        (make_job(title="Engineer", location="Finland"), 3, 1),
    ],
)
def test_colours_are_shares_of_the_max_score(job, points, stars):
    rank = score(job, EXAMPLE_RANK, TODAY)
    assert (rank.score, rank.stars) == (points, stars)


def test_colours_with_the_default_config():
    stars = {
        title: score(make_job(title=title), DEFAULT_RANK, TODAY).stars
        for title in ("Intern", "Junior", "Graduate")
    }
    assert stars == {"Intern": 3, "Junior": 3, "Graduate": 1}


def test_rank_jobs_orders_by_score():
    low = make_job("1", title="Graduate")
    high = make_job("2", title="Intern")
    mid = make_job("3", title="Junior")
    ranked = rank_jobs([low, high, mid], DEFAULT_RANK, TODAY)
    assert [item.job.id for item in ranked] == [high.id, mid.id, low.id]


def test_reason_points_add_up_to_the_score():
    job = make_job(
        title="OpenGL Summer Trainee",
        location="Espoo",
        start="summer 2027",
        deadline=TODAY + timedelta(days=10),
        description="Requires 3+ years of experience.",
    )
    rank = score(job, EXAMPLE_RANK, TODAY)
    assert len(rank.reasons) == 6
    assert sum(float(r.rsplit(" ", 1)[1]) for r in rank.reasons) == rank.score
