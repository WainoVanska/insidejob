# insidejob

Watches company career pages through official ATS APIs and RSS feeds, and alerts on new internship, trainee and junior roles. Public template: anyone forks or copies it and puts their own companies and preferences in `config.yaml`.

## Working on this repo
- Each change is a feature branch and a PR into `main`. The PR description explains *why*, so a reviewer can defend every line.
- Ask before big architectural decisions or anything that changes the design in [`docs/design.md`](docs/design.md).
- Record design decisions in [`docs/design.md`](docs/design.md), not here. Nothing personal goes into the public repo: a user's companies, ranking taste and job history live in their own copy's `config.yaml` and `state` branch.

## Hard rules
- No HTML scraping of job boards (LinkedIn, Duunitori, Oikotie, Jobly…). Official ATS APIs and RSS/JSON feeds only.
- Check terms/robots per source and record the result in `docs/sources.md`.
- Polite: sequential requests, short pause, descriptive User-Agent (repo URL, no personal email).
- Don't work around bot protection (see Workday below).
- No secrets in the repo (GitHub Secrets / gitignored `.env`).

## Scope
What insidejob is for. Check new ideas against this before building them.
1. Straight from companies' own hiring systems, hourly (often jobs that never reach job boards).
2. A watchlist of companies you'd love to work at, not a keyword search: low noise.
3. Ranked for you, with the reasons (🟢🟡🔴, score, 💡 points).
4. In Discord: one digest per run, 🆕 on new jobs, Top N on demand.
5. Free and open source, no account, ads or tracking; preferences and job history stay in the user's own copy.
6. Early-career focus (intern, thesis, junior, graduate; seniors filtered, experience asks penalised). Kept subtle in the README.

Don't build: all-jobs feeds (Duunitori, Työmarkkinatori), a hosted website or accounts, HTML scraping, CV storage or parsing in code (the README's "Let AI fill it in" prompt runs in the user's own AI chat), a non-junior focus.

**Setup target:** from "Use this template" to a welcome message in Discord in about 5 minutes, in the browser only: no installs, no git commands, no regex.

## Commands
- `uv sync`, then before every PR: `uv run ruff format`, `uv run ruff check`, `uv run pytest`. Tests never touch the network.
- `uv run insidejob run --dry-run` fetches, filters and prints without alerting or saving state; `uv run insidejob check` validates a config.

## Don't break these
Details and reasons in [`docs/design.md`](docs/design.md); read the relevant section before touching fetch, state, ranking, alerts, config or an adapter.
- The state diff runs on all fetched jobs, not only matches. A new board key seeds silently.
- Alert before saving state; a failed source leaves its state untouched.
- `board` is the state key: never change its format, and presets must use the same strings as hand-written entries.
- Adapters: HTTP `fetch` separate from a pure, fixture-tested `parse`; fill in only what the source lists.
- RSS uses stdlib `xml.etree` (feedparser drops Teamtailor's `tt:` namespace). No pydantic.
- Workday is blocked from GitHub Actions (Cloudflare 429): local only, never in presets.
