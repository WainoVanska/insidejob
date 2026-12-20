"""Source adapters. Each module exposes `fetch()` (HTTP) and a pure `parse()`.

An adapter module may declare `OPTIONS = {"name": required}` for per-source settings
from the config's `options:`; config validation enforces it, and `fetch` receives them.

An adapter may also have `details(client, board, job) -> Job`: a second request that
fills in what the job list leaves out (Ashby: the deadline). It runs only for jobs that
pass the filters, and a failure keeps the job as it was.
"""

from collections.abc import Mapping
from typing import Any, Protocol

import httpx

from insidejob.adapters import ashby, eightfold, greenhouse, oracle, rss, workable, workday
from insidejob.models import Job


class Adapter(Protocol):
    TYPE: str

    def fetch(
        self, client: httpx.Client, board: str, options: Mapping[str, str] | None = None
    ) -> Any: ...

    def parse(self, raw: Any, board: str, company: str) -> list[Job]: ...


# Config `type:` value -> adapter module. Add new adapters here.
ADAPTERS: dict[str, Adapter] = {
    greenhouse.TYPE: greenhouse,
    rss.TYPE: rss,
    ashby.TYPE: ashby,
    workday.TYPE: workday,
    workable.TYPE: workable,
    oracle.TYPE: oracle,
    eightfold.TYPE: eightfold,
}
