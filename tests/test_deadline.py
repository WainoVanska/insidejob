from datetime import date, datetime

import pytest

from insidejob.deadline import find_deadline, last_day

POSTED = date(2026, 11, 20)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # Real ads (ICEYE, Solita, RELEX; 2026-12-03)
        ("RECRUITMENT PROCESS Applications close on 20.12.2026. We review", date(2026, 12, 20)),
        ("Jätäthän hakemuksesi 18.12.2026 mennessä. Käsittelemme", date(2026, 12, 18)),
        (
            "Lähetä meille CV:si ja halutessasi myös hakemuskirjeesi viimeistään su 3.1.2027.",
            date(2027, 1, 3),
        ),
        # English
        ("Apply by 31 January 2027", date(2027, 1, 31)),
        ("Please apply no later than Sunday, 31st of January 2027.", date(2027, 1, 31)),
        ("Send your application and CV by January 31, 2027", date(2027, 1, 31)),
        ("Application deadline: 2027-01-31", date(2027, 1, 31)),
        ("Application deadline:\n31 Jan", date(2027, 1, 31)),
        ("Deadline: Feb 5th", date(2027, 2, 5)),
        ("Open from 1.1.2027, the application period ends 31.1.2027", date(2027, 1, 31)),
        # Finnish
        ("Hae viimeistään 31.1.", date(2027, 1, 31)),
        ("Hakuaika päättyy 31.1.2027", date(2027, 1, 31)),
        ("Hakuaika: 1.12.2026-31.1.2027", date(2027, 1, 31)),
        ("Hakuaika 1.12.–31.1.2027", date(2027, 1, 31)),
        ("Haku päättyy 31. tammikuuta 2027", date(2027, 1, 31)),
        ("Hae paikkaa 5.12. mennessä", date(2026, 12, 5)),
    ],
)  # fmt: skip
def test_finds(text, expected):
    assert find_deadline(text, POSTED) == expected


@pytest.mark.parametrize(
    "text",
    [
        "You work well under tight deadlines. Start 1.6.2027.",
        "Applications are reviewed on a rolling basis. The job starts on 1 June 2027.",
        "Hakuaika alkaa 1.1.2027",
        "Työ alkaa viimeistään 1.6.2027",
        "Apply by 1/2/2027",
        "Apply by 31.2.2027",
        "Apply by 1.10.2026",  # before the posting date
        "Apply as soon as possible",
        "You must apply yourself by May",
        "",
    ],
)
def test_ignores(text):
    assert find_deadline(text, POSTED) is None


def test_no_year_needs_a_posting_date():
    assert find_deadline("Apply by 31.1.") is None
    assert find_deadline("Apply by 31.1.2027") == date(2027, 1, 31)


@pytest.mark.parametrize(
    ("closes", "day"),
    [
        # ICEYE's Ashby field: "20.1.2027 klo 0.00 UTC+2" -> last day to apply is 19.1.
        ("2027-01-19T22:00:00.000Z", date(2027, 1, 19)),
        ("2026-12-20T22:00:00+00:00", date(2026, 12, 20)),  # matches "close on 20.12."
        ("2027-01-15T23:59:00+02:00", date(2027, 1, 15)),  # end of day in Helsinki
        ("2027-01-15T23:59:00-08:00", date(2027, 1, 15)),  # end of day in California
        ("2027-01-16T00:00:00-08:00", date(2027, 1, 15)),  # midnight in California
        ("2027-01-16T00:00:00+09:00", date(2027, 1, 15)),  # midnight in Tokyo
        ("2027-01-16T00:00:00", date(2027, 1, 15)),  # no offset: read as UTC
    ],
)
def test_last_day_to_apply(closes, day):
    assert last_day(datetime.fromisoformat(closes)) == day
