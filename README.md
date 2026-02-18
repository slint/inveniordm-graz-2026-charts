# InvenioRDM Contribution Analysis

Generates contribution charts for the [InvenioRDM](https://inveniosoftware.org/products/rdm/) project across the `inveniosoftware` GitHub org.
Built for the **Graz 2026 Invenio Partners Workshop** — tracks 5 years of PRs and issues (Feb 2021 – Feb 2026) and visualizes CERN vs. community contributions.

## Pipeline

Three scripts, run in order:

```
fetch_contributions.py → import_to_sqlite.py → generate_charts.py
      (GitHub API)           (SQLite DB)           (matplotlib)
```

### 1. Fetch data from GitHub

```bash
uv run python fetch_contributions.py
```

Queries the GitHub GraphQL API via `gh api` in monthly windows (to stay under the 1000-result search cap).
Batch-resolves author profiles (name, company, orgs).

**Output** (`gh-stats/`): `prs.jsonl`, `issues.jsonl`, `users.json`

Slowest step (~10 min). Respects rate limits automatically.

### 2. Import into SQLite

```bash
uv run python import_to_sqlite.py
```

Creates `gh-stats/contributions.db` with tables (`users`, `prs`, `issues`) and convenience views (`contributions`, `by_affiliation`, `by_user`, `by_affiliation_year`).

Applies **manual affiliation overrides** — hardcoded mappings for CERN staff and known institutional contributors whose GitHub profiles are incomplete/ambiguous.
After import, you can fix affiliations directly:

```bash
sqlite3 gh-stats/contributions.db "UPDATE users SET affiliation = 'TU Graz' WHERE login = 'someuser'"
```

Then re-run `generate_charts.py`.

### 3. Generate charts

```bash
uv run python generate_charts.py
```

Produces 20 PNGs + 2 animated GIFs in `charts/`, each in two variants:
- **All contributions** (PRs + issues)
- **PRs only** (suffix `_prs`)

Also generates a curated 7-chart `charts/narrative/` subset for presentations.

| # | Chart | What it shows |
|---|-------|---------------|
| 01 | Stacked area | Monthly contributions over time (CERN vs. community) |
| 02 | Community share | Community % trend with 3-month rolling average |
| 03 | Distinct contributors | Yearly active contributor counts |
| 04 | Top affiliations | Horizontal bars of top institutions |
| 05 | New contributors | First-time contributors per year |
| 06 | PRs vs. issues | Contribution type breakdown by affiliation |
| 07 | Merged/closed | Accepted contributions (2-panel) |
| 08 | Donut | Ecosystem overview pie chart |
| 09 | Bar race | Animated cumulative contribution race (GIF) |
| 10 | Productivity | Contributions per person per year |
| 11 | Dot strip | Individual contributors as dot clusters |

## Requirements

- Python 3.10+
- [GitHub CLI](https://cli.github.com/) (`gh`) — authenticated
- [`uv`](https://docs.astral.sh/uv/) for dependency management

```bash
uv sync
```

Dependencies (`matplotlib`, `numpy`, `Pillow`) are declared in `pyproject.toml` with exact versions pinned in `uv.lock`.

## Rerunning for a future workshop

To adapt this for, say, **2027**:

1. **`fetch_contributions.py`** — update `END` date (line ~23):
   ```python
   END = date(2027, 2, 17)
   ```
   Optionally extend `START` if you want a longer window.

2. **`import_to_sqlite.py`** — review and update:
   - `AFFILIATION_OVERRIDES` dict — add new CERN team members or contributors whose profiles lack affiliation info
   - `COMPANY_TO_AFFILIATION` dict — add new institutional mappings as the community grows

3. **`generate_charts.py`** — update:
   - `YEAR_CUTOFF` (line ~18) — change `'2027'` to exclude the partial current year from bar charts
   - Chart title text if it references a specific year/event

4. **Re-run the pipeline**:
   ```bash
   uv run python fetch_contributions.py        # ~10 min, fetches everything fresh
   uv run python import_to_sqlite.py
   uv run python generate_charts.py
   ```

5. **Spot-check affiliations** — after import, query unresolved contributors:
   ```sql
   SELECT login, company, affiliation FROM users
   WHERE affiliation IS NULL AND login IN (
     SELECT author FROM contributions GROUP BY author HAVING COUNT(*) > 5
   );
   ```
   Fix them with `UPDATE` statements and regenerate charts.

## Project structure

```
├── pyproject.toml           # Python dependencies
├── uv.lock                  # Pinned dependency versions
├── fetch_contributions.py   # Step 1: GitHub GraphQL data collection
├── import_to_sqlite.py      # Step 2: SQLite import + affiliation mapping
├── generate_charts.py       # Step 3: Chart generation
├── gh-stats/
│   ├── prs.jsonl            # Raw PR data (one JSON per line)
│   ├── issues.jsonl         # Raw issue data
│   ├── users.json           # Resolved author profiles
│   └── contributions.db     # SQLite database
└── charts/
    ├── 01_stacked_area.png  # ... through 11_dot_strip_prs.png
    ├── 09_bar_race.gif
    └── narrative/           # Curated 7-chart presentation subset
```
