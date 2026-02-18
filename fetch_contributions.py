#!/usr/bin/env python3
"""Fetch contribution stats for the inveniosoftware GitHub org.

Uses `gh api graphql` to collect PRs and issues over monthly windows,
then batch-resolves unique authors' profiles (company, orgs).

Output (in gh-stats/):
  prs.jsonl    - one JSON object per PR
  issues.jsonl - one JSON object per issue
  users.json   - {login: {name, company, orgs}} for all authors
"""

import json
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# ── Config ──────────────────────────────────────────────────────────
ORG = "inveniosoftware"
START = date(2021, 2, 17)
END = date(2026, 2, 17)
OUTPUT_DIR = Path("gh-stats")

RATE_LIMIT_BUFFER = 200  # sleep when GraphQL points remaining < this
SEARCH_DELAY_S = 2.5  # between search calls (GitHub caps at 30/min)


# ── GraphQL helpers ─────────────────────────────────────────────────


def gh_graphql(query):
    proc = subprocess.run(
        ["gh", "api", "graphql", "-f", f"query={query}"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gh api error: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def respect_rate_limit(data):
    """Check GraphQL rateLimit field; sleep if approaching the limit."""
    rl = data.get("data", {}).get("rateLimit", {})
    remaining = rl.get("remaining", 5000)
    reset_at = rl.get("resetAt")
    cost = rl.get("cost", 0)
    log(f"    rate: {remaining} left (cost {cost})")
    if remaining < RATE_LIMIT_BUFFER and reset_at:
        reset = datetime.fromisoformat(reset_at.replace("Z", "+00:00"))
        wait = (reset - datetime.now(timezone.utc)).total_seconds() + 5
        if wait > 0:
            log(f"    rate limit low — sleeping {wait:.0f}s")
            time.sleep(wait)


def log(msg):
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()


# ── Date windows ────────────────────────────────────────────────────


def monthly_windows(start, end):
    """Split [start, end] into per-calendar-month windows."""
    windows = []
    cur = start
    while cur <= end:
        next_month = (cur.replace(day=1) + timedelta(days=32)).replace(day=1)
        month_end = next_month - timedelta(days=1)
        windows.append((cur, min(month_end, end)))
        cur = next_month
    return windows


# ── Search ──────────────────────────────────────────────────────────

PR_FRAGMENT = """... on PullRequest {
  number repository { name } author { login }
  createdAt mergedAt state
}"""

ISSUE_FRAGMENT = """... on Issue {
  number repository { name } author { login }
  createdAt closedAt state
}"""


def fetch_search(query_str, fragment):
    """Paginated GitHub search. Returns list of result nodes."""
    items = []
    cursor = None
    page = 0
    while True:
        after = f', after: "{cursor}"' if cursor else ""
        q = f"""{{
  rateLimit {{ remaining resetAt cost }}
  search(query: "{query_str}", type: ISSUE, first: 100{after}) {{
    issueCount
    pageInfo {{ hasNextPage endCursor }}
    edges {{ node {{ {fragment} }} }}
  }}
}}"""
        data = gh_graphql(q)
        if "errors" in data:
            log(f"    GraphQL errors: {data['errors']}")
            break
        respect_rate_limit(data)
        search = data["data"]["search"]
        if page == 0 and search["issueCount"] > 1000:
            log(f"    WARNING: {search['issueCount']} results — exceeds 1000 cap!")
        for edge in search["edges"]:
            if edge["node"]:
                items.append(edge["node"])
        if not search["pageInfo"]["hasNextPage"]:
            break
        cursor = search["pageInfo"]["endCursor"]
        page += 1
        time.sleep(SEARCH_DELAY_S)
    return items


# ── User resolution ─────────────────────────────────────────────────


def resolve_users(logins):
    """Batch-resolve user profiles (20 per GraphQL call)."""
    users = {}
    logins = sorted(logins)
    for batch_start in range(0, len(logins), 20):
        batch = logins[batch_start : batch_start + 20]
        log(f"  users {batch_start + 1}–{batch_start + len(batch)} / {len(logins)}")
        parts = []
        for i, login in enumerate(batch):
            escaped = login.replace("\\", "\\\\").replace('"', '\\"')
            parts.append(
                f'u{i}: user(login: "{escaped}") {{'
                f" login name company"
                f" organizations(first: 10) {{ nodes {{ login }} }}"
                f" }}"
            )
        q = "{ rateLimit { remaining resetAt cost } " + " ".join(parts) + " }"
        try:
            data = gh_graphql(q)
        except RuntimeError as e:
            log(f"    error: {e}")
            continue
        if "data" in data:
            respect_rate_limit(data)
            for i, login in enumerate(batch):
                u = data["data"].get(f"u{i}")
                if u:
                    users[u["login"]] = {
                        "name": u.get("name"),
                        "company": u.get("company"),
                        "orgs": [
                            o["login"]
                            for o in (u.get("organizations") or {}).get("nodes", [])
                        ],
                    }
        time.sleep(1)
    return users


# ── Main ────────────────────────────────────────────────────────────


def main():
    OUTPUT_DIR.mkdir(exist_ok=True)
    windows = monthly_windows(START, END)
    log(f"Fetching {ORG} contributions: {START} → {END} ({len(windows)} windows)\n")

    authors = set()
    pr_count = issue_count = 0

    pr_f = open(OUTPUT_DIR / "prs.jsonl", "w")
    issue_f = open(OUTPUT_DIR / "issues.jsonl", "w")

    try:
        for i, (ws, we) in enumerate(windows, 1):
            label = f"[{i}/{len(windows)}] {ws.strftime('%Y-%m')}"
            date_range = f"{ws}..{we}"

            # PRs
            log(f"{label}  PRs …")
            prs = fetch_search(f"org:{ORG} type:pr created:{date_range}", PR_FRAGMENT)
            for pr in prs:
                pr_f.write(json.dumps(pr, separators=(",", ":")) + "\n")
                a = (pr.get("author") or {}).get("login")
                if a:
                    authors.add(a)
            pr_f.flush()
            pr_count += len(prs)
            log(f"  → {len(prs)} PRs")
            time.sleep(SEARCH_DELAY_S)

            # Issues
            log(f"{label}  Issues …")
            issues = fetch_search(
                f"org:{ORG} type:issue created:{date_range}", ISSUE_FRAGMENT
            )
            for issue in issues:
                issue_f.write(json.dumps(issue, separators=(",", ":")) + "\n")
                a = (issue.get("author") or {}).get("login")
                if a:
                    authors.add(a)
            issue_f.flush()
            issue_count += len(issues)
            log(f"  → {len(issues)} issues")
            time.sleep(SEARCH_DELAY_S)

    finally:
        pr_f.close()
        issue_f.close()

    log(
        f"\nCollected {pr_count} PRs + {issue_count} issues from {len(authors)} authors\n"
    )

    # Filter bots before resolving
    authors = {a for a in authors if "[bot]" not in a and a != "ghost"}
    log(f"Resolving {len(authors)} human users …")
    users = resolve_users(list(authors))

    with open(OUTPUT_DIR / "users.json", "w") as f:
        json.dump(users, f, indent=2, sort_keys=True)

    log(f"\nDone — output in {OUTPUT_DIR}/")
    log(f"  prs.jsonl    {pr_count} PRs")
    log(f"  issues.jsonl {issue_count} issues")
    log(
        f"  users.json   {len(users)} resolved users ({len(authors) - len(users)} failed)"
    )


if __name__ == "__main__":
    main()
