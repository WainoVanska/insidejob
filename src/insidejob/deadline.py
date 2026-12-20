"""Find an application deadline in a job's text (EN + FI).

Most hiring systems have no deadline field, but many ads say it in a sentence:
"Applications close on 20.12.2026", "viimeistään su 3.1.2027". A date only counts next
to words about applying, so "we work to tight deadlines" or a start date never matches.

A date without a year is the first one on or after the posting date; without a posting
date it's left out. Slash dates (1/2/2027) are ambiguous and ignored.

The text is only a fallback: a deadline the hiring system lists in its own field wins
(see `enrich`), because ads often keep the old date when the deadline is extended.
"""

import re
from datetime import UTC, date, datetime, timedelta

MAX_AHEAD = timedelta(days=270)  # a year-less date further away is probably a misread

_EN = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_FI = (
    "tammi", "helmi", "maalis", "huhti", "touko", "kesä",
    "heinä", "elo", "syys", "loka", "marras", "joulu",
)  # fmt: skip
_EN_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?"
)
_FI_MONTH = r"(?:" + "|".join(_FI) + r")kuu\w*"

_DATE_FORMS = (
    r"20\d\d-\d\d-\d\d",
    r"\d{1,2}\.\s?\d{1,2}\.(?:\s?20\d\d)?(?!\d)",
    r"\d{1,2}(?:st|nd|rd|th)?\.?\s+(?:of\s+)?(?:" + _EN_MONTH + "|" + _FI_MONTH + r")"
    r"(?:,?\s+20\d\d\b)?",
    _EN_MONTH + r"\s+\d{1,2}(?:st|nd|rd|th)?\b(?:,?\s+20\d\d\b)?",
)
_DATE = r"(?<!\d)(?P<date>" + "|".join(_DATE_FORMS) + ")"
_RANGE_START = r"(?:\d{1,2}\.(?:\d{1,2}\.)?(?:20\d\d)?\s*[-–]\s*)?"
_GAP = r"[^.!?\d]{0,30}?"
_ABOUT_APPLYING = r"(?:\bhae\b|\bhake|\bhaku|\bCV\b)"

_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bapplications?\s+(?:will\s+)?(?:close[sd]?|closing|end[s]?|(?:are\s+|is\s+)?due)\b"
        + _GAP + _DATE,
        r"\bapplication\s+(?:deadline|period\s+(?:ends|closes|is\s+open\s+until))\b"
        + _GAP + _DATE,
        r"\bdeadline\s+(?:for\s+(?:applications?|applying)|to\s+apply)\b" + _GAP + _DATE,
        r"\bdeadline\s*:\s*" + _DATE,
        r"\b(?:closing\s+date|last\s+(?:day|date)\s+to\s+apply)\b" + _GAP + _DATE,
        r"\b(?:apply|(?:submit|send)\b[^.!?]{0,60}?\b(?:application|CV|resume))\b[^.!?]{0,60}?"
        r"\b(?:by|before|until|no\s+later\s+than|latest)\b" + _GAP + _DATE,
        r"\bhakuaika\s*:?\s*(?:päätty\w+|on\s+(?:auki\s+)?)?\s*" + _RANGE_START
        + r"(?:\w+\s+){0,1}?" + _DATE,
        r"\bhaku\s+(?:päättyy|sulkeutuu|on\s+auki)\b" + _GAP + _DATE,
        _ABOUT_APPLYING + r"[^.!?]{0,120}?\bviimeistään\b" + _GAP + _DATE,
        _ABOUT_APPLYING + r"[^.!?]{0,60}?" + _DATE + r"\s*(?:mennessä|asti|saakka)\b",
    )
]  # fmt: skip
_STARTS = re.compile(r"\b(?:alkaa|starts?|opens?)\b", re.IGNORECASE)


def find_deadline(text: str, posted: date | None = None) -> date | None:
    """The first application deadline named in `text`, or None."""
    for pattern in _PATTERNS:
        for m in pattern.finditer(text):
            if _STARTS.search(m.group()[: m.start("date") - m.start()]):
                continue
            found = _parse(m.group("date"), posted)
            if found and (posted is None or found >= posted):
                return found
    return None


def _parse(text: str, posted: date | None) -> date | None:
    if m := re.fullmatch(r"(20\d\d)-(\d\d)-(\d\d)", text):
        return _date(int(m[1]), int(m[2]), int(m[3]))
    year_match = re.search(r"20\d\d", text)
    year = int(year_match.group()) if year_match else None
    rest = text.replace(year_match.group(), "") if year_match else text
    numbers = [int(n) for n in re.findall(r"\d+", rest)]
    month = _month(rest)
    if month is None:
        if len(numbers) != 2:
            return None
        month = numbers[1]
    day = numbers[0]
    if year:
        return _date(year, month, day)
    if posted is None:
        return None
    for guess in (posted.year, posted.year + 1):
        found = _date(guess, month, day)
        if found and posted <= found <= posted + MAX_AHEAD:
            return found
    return None


def _month(text: str) -> int | None:
    word = re.search(r"[^\W\d]{3,}", re.sub(r"\d+(?:st|nd|rd|th)", "", text.lower()))
    if not word:
        return None
    for number, (en, fi) in enumerate(zip(_EN, _FI, strict=True), 1):
        if word.group().startswith((fi + "kuu", en)):
            return number
    return None


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def last_day(closes: datetime) -> date:
    """The last day to apply when applications close at the moment `closes`.

    Hiring systems store a moment, often midnight in the company's own time zone
    ("20.1.2027 0.00 UTC+2" = 2027-01-19T22:00Z), and the time zone isn't given. The
    UTC date 12 hours earlier is the right day for a deadline at midnight or at the end
    of the day anywhere from UTC-12 to UTC+12; one in the middle of the day comes out
    a day early, which is the safe side.
    """
    if closes.tzinfo is None:
        closes = closes.replace(tzinfo=UTC)
    return (closes.astimezone(UTC) - timedelta(hours=12)).date()
