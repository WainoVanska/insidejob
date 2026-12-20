"""One run: fetch -> parse -> diff against state -> filter -> details -> enrich, per source.

The state diff runs on *all* parsed jobs (see `state.py`), and only the matching ones
get details and enrichment; the new ones among them are reported. A failing source is
logged and skipped: its state is left untouched, and the other sources still run.
"""

import dataclasses
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

import httpx

from insidejob import __version__
from insidejob.adapters import ADAPTERS
from insidejob.config import Config, Source
from insidejob.enrich import enrich
from insidejob.filters import matches
from insidejob.models import Job
from insidejob.state import State

log = logging.getLogger(__name__)

USER_AGENT = f"insidejob/{__version__} (+https://github.com/WainoVanska/insidejob)"
TIMEOUT = 20.0
PAUSE_SECONDS = 1.0  # between sources: be polite to the APIs
DETAILS_PAUSE_SECONDS = 0.3  # between the per-job `details` requests of one source


@dataclass
class SourceResult:
    source: Source
    fetched: int = 0
    matched: list[Job] = field(default_factory=list)
    new: list[Job] = field(default_factory=list)
    seeded: bool = False
    error: str | None = None


@dataclass
class RunResult:
    sources: list[SourceResult]

    @property
    def new_jobs(self) -> list[Job]:
        return [job for result in self.sources for job in result.new]

    @property
    def failed(self) -> list[SourceResult]:
        return [result for result in self.sources if result.error]


def make_client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT,
        follow_redirects=True,
    )


def run(
    config: Config,
    state: State,
    client: httpx.Client,
    *,
    today: date,
    pause: float = PAUSE_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
) -> RunResult:
    results: list[SourceResult] = []
    for i, source in enumerate(config.sources):
        if i:
            sleep(pause)
        results.append(_run_source(source, state, client, today, sleep))

    ok = [r.source.key for r in results if not r.error]
    state.prune(ok, today)
    state.retain(s.key for s in config.sources)
    return RunResult(results)


def _run_source(
    source: Source,
    state: State,
    client: httpx.Client,
    today: date,
    sleep: Callable[[float], None] = time.sleep,
) -> SourceResult:
    result = SourceResult(source)
    adapter = ADAPTERS[source.type]
    try:
        raw = adapter.fetch(client, source.board, source.options)
        jobs = adapter.parse(raw, source.board, source.company)
    except Exception as exc:  # one broken source must never stop the others
        result.error = f"{type(exc).__name__}: {exc}"
        log.error("%s failed: %s", source.key, result.error)
        return result

    result.fetched = len(jobs)
    result.seeded = not state.knows(source.key)
    new_ids = state.update(source.key, jobs, today)
    matched = [job for job in jobs if matches(job, source.filters)]
    matched = _with_details(adapter, client, source, matched, sleep)
    result.matched = [_drop_passed_deadline(enrich(job), today) for job in matched]
    result.new = [job for job in result.matched if job.id in new_ids]

    log.info(
        "%s fetched=%d matched=%d new=%d%s",
        source.key,
        result.fetched,
        len(result.matched),
        len(result.new),
        " (first run: seeded silently)" if result.seeded else "",
    )
    return result


def _with_details(adapter, client, source: Source, jobs: list[Job], sleep) -> list[Job]:
    """Ask the source for what its job list leaves out (Ashby: the deadline).

    Best-effort: a failure keeps the job as it was (then `enrich` guesses from the text).
    """
    details = getattr(adapter, "details", None)
    if details is None:
        return jobs
    out = []
    for i, job in enumerate(jobs):
        if i:
            sleep(DETAILS_PAUSE_SECONDS)
        try:
            out.append(details(client, source.board, job))
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            log.warning("%s: no details for %s: %s", source.key, job.id, error)
            out.append(job)
    return out


def _drop_passed_deadline(job: Job, today: date) -> Job:
    """A job still listed after its deadline was extended, or the date was misread:
    the old date would only mislead, so it's left out (and earns no points)."""
    if job.deadline is None or job.deadline >= today:
        return job
    return dataclasses.replace(job, deadline=None, inferred=job.inferred - {"deadline"})
