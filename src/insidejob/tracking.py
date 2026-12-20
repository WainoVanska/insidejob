"""What the user has done about a job: reminded, applied or dismissed.

Stored next to `seen.json` as `track.json`, keyed by job id:

    { "greenhouse:relex:801": {"reminded": "2026-12-03", "reminded_for": "2026-12-05"},
      "ashby:iceye:ab12":     {"status": "applied", "message": "123", "since": "2026-12-03"} }

`message` is the Discord message that carried the reaction: the status is only cleared
when that message is read again without it, never because it scrolled out of reach.

`reminded_for` is the deadline the reminder was about: when a deadline moves later
(extended, or first misread from the ad text), the job is reminded again.
"""

import json
import os
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path

from insidejob.models import Job
from insidejob.state import State, StateError

APPLIED = "applied"
DISMISSED = "dismissed"

# One scanned Discord message: its id, the job link in it, and the status reacted.
Reading = tuple[str, str, str | None]


class Tracking:
    def __init__(self, jobs: dict[str, dict[str, str]] | None = None) -> None:
        self.jobs: dict[str, dict[str, str]] = jobs or {}

    @classmethod
    def load(cls, path: Path) -> "Tracking":
        if not path.exists():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise StateError(f"cannot read {path}: {exc}") from exc
        if not isinstance(data, dict) or not all(isinstance(v, dict) for v in data.values()):
            raise StateError(f"{path}: expected {{job id: {{...}}}}")
        return cls(data)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        text = json.dumps(self.jobs, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        tmp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(tmp, path)

    def handled(self, job: Job) -> bool:
        """Applied or dismissed: leave it out of reminders and the top list."""
        return "status" in self.jobs.get(job.id, {})

    def apply_reactions(self, readings: Iterable[Reading], jobs: Iterable[Job], today: date):
        """Update statuses from scanned messages (newest first)."""
        by_url: dict[str, list[Reading]] = {}
        for reading in readings:
            by_url.setdefault(reading[1], []).append(reading)
        for job in jobs:
            seen = by_url.get(link_key(job.url), [])
            entry = self.jobs.get(job.id, {})
            reacted = [r for r in seen if r[2]]
            if reacted:
                message, _, status = reacted[0]
                if entry.get("status") != status:
                    entry["since"] = today.isoformat()
                entry |= {"status": status or "", "message": message}
                self.jobs[job.id] = entry
            elif entry.get("message") in {r[0] for r in seen}:
                for key in ("status", "message", "since"):
                    entry.pop(key, None)

    def due(self, jobs: Iterable[Job], today: date, days_before: int) -> list[Job]:
        """Jobs closing within `days_before` days, not handled or reminded: soonest first."""
        found = [
            job
            for job in jobs
            if job.deadline
            and 0 <= (job.deadline - today).days <= days_before
            and not self.handled(job)
            and not self._reminded_for(job, days_before)
        ]
        return sorted(found, key=lambda job: (job.deadline, job.id))

    def _reminded_for(self, job: Job, days_before: int) -> bool:
        """Already reminded about this deadline (not an earlier one it moved from)?"""
        entry = self.jobs.get(job.id, {})
        if "reminded" not in entry:
            return False
        if "reminded_for" in entry:
            return entry["reminded_for"] == job.deadline.isoformat()
        # Saved before `reminded_for` existed: a reminder sent then was about a deadline
        # at most `days_before` days later, so a later deadline is a new one.
        return job.deadline <= date.fromisoformat(entry["reminded"]) + timedelta(days_before)

    def mark_reminded(self, jobs: Iterable[Job], today: date) -> None:
        for job in jobs:
            entry = self.jobs.setdefault(job.id, {})
            entry["reminded"] = today.isoformat()
            if job.deadline:
                entry["reminded_for"] = job.deadline.isoformat()

    def retain(self, state: State) -> None:
        """Forget jobs the state has forgotten, and entries with nothing left in them."""
        known = {f"{source}:{key}" for source, board in state.boards.items() for key in board}
        self.jobs = {k: v for k, v in self.jobs.items() if v and k in known}


def link_key(url: str) -> str:
    return url.strip().rstrip("/")


def tracking_path(state_path: Path) -> Path:
    return state_path.with_name("track.json")
