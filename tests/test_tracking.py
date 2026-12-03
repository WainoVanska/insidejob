from datetime import date

import pytest

from insidejob.state import State, StateError
from insidejob.tracking import APPLIED, DISMISSED, Tracking
from tests.helpers import make_job

TODAY = date(2027, 1, 10)


def closing(day: int, job_id: str = "1"):
    return make_job(job_id, deadline=date(2027, 1, day))


@pytest.mark.parametrize(("day", "due"), [(9, False), (10, True), (13, True), (14, False)])
def test_due_window(day, due):
    assert bool(Tracking().due([closing(day)], TODAY, 3)) is due


def test_due_soonest_first_and_needs_a_deadline():
    late, soon = closing(13, "a"), closing(11, "b")
    assert Tracking().due([late, make_job("c"), soon], TODAY, 3) == [soon, late]


def test_reminded_once():
    tracking = Tracking()
    tracking.mark_reminded([closing(12)], TODAY)
    assert tracking.due([closing(12)], TODAY, 3) == []


def test_reaction_marks_and_stops_reminders():
    tracking, job = Tracking(), closing(12)
    tracking.apply_reactions([("m1", job.url, APPLIED)], [job], TODAY)
    assert tracking.handled(job)
    assert tracking.jobs[job.id]["since"] == "2027-01-10"
    assert tracking.due([job], TODAY, 3) == []


def test_removed_reaction_clears_but_scrolling_away_does_not():
    tracking, job = Tracking(), make_job()
    tracking.apply_reactions([("m1", job.url, DISMISSED)], [job], TODAY)
    tracking.apply_reactions([], [job], TODAY)
    tracking.apply_reactions([("m2", job.url, None)], [job], TODAY)  # another message
    assert tracking.handled(job)
    tracking.apply_reactions([("m1", job.url, None)], [job], TODAY)
    assert not tracking.handled(job)


def test_any_message_about_the_job_counts():
    tracking, job = Tracking(), make_job()
    readings = [("m2", job.url, None), ("m1", job.url, APPLIED)]
    tracking.apply_reactions(readings, [job], TODAY)
    assert tracking.handled(job)


def test_round_trip_and_retain(tmp_path):
    path, job = tmp_path / "track.json", make_job("1")
    tracking = Tracking()
    tracking.mark_reminded([job, make_job("gone")], TODAY)
    tracking.retain(State({"greenhouse:acme": {"1": {}}}))
    tracking.save(path)
    assert Tracking.load(path).jobs == {job.id: {"reminded": "2027-01-10"}}


def test_missing_and_broken_file(tmp_path):
    assert Tracking.load(tmp_path / "none.json").jobs == {}
    bad = tmp_path / "bad.json"
    bad.write_text("[]", encoding="utf-8")
    with pytest.raises(StateError):
        Tracking.load(bad)
