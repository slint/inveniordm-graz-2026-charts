#!/usr/bin/env python3
"""Generate contribution charts for the Invenio Partners Workshop."""

import shutil
import sqlite3
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np
from matplotlib.animation import FuncAnimation, PillowWriter

DB_PATH = Path("gh-stats/contributions.db")
OUT_DIR = Path("charts")

# Partial-year filter (used only for yearly bar charts)
YEAR_CUTOFF = "AND SUBSTR(c.created_at, 1, 4) < '2026'"
NO_CUTOFF = ""

# ── Color palette ───────────────────────────────────────────────────
CERN_BLUE = "#0033A0"
COMMUNITY_ORANGE = "#E8590C"
LIGHT_GRAY = "#E0E0E0"
DARK_GRAY = "#555555"

AFFILIATION_COLORS = [
    "#E8590C",
    "#2B8A3E",
    "#7048E8",
    "#D6336C",
    "#1098AD",
    "#E67700",
    "#5C940D",
    "#862E9C",
    "#495057",
    "#0B7285",
    "#C92A2A",
    "#364FC7",
]


def get_db():
    return sqlite3.connect(DB_PATH)


def savefig(fig, name):
    OUT_DIR.mkdir(exist_ok=True)
    fig.savefig(OUT_DIR / f"{name}.png", dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  {name}")


# ── Queries ─────────────────────────────────────────────────────────


def query_monthly_cern_vs_community(db, pr_only=False):
    type_filter = "AND c.type = 'pr'" if pr_only else ""
    rows = db.execute(f"""
        SELECT
            SUBSTR(c.created_at, 1, 7) AS month,
            CASE WHEN u.affiliation = 'CERN' THEN 'CERN' ELSE 'Community' END AS grp,
            COUNT(*) AS cnt
        FROM contributions c
        JOIN users u ON c.author = u.login
        WHERE u.affiliation IS NOT NULL AND u.affiliation != 'bot'
          {YEAR_CUTOFF} {type_filter}
        GROUP BY month, grp
        ORDER BY month
    """).fetchall()
    data = defaultdict(lambda: {"CERN": 0, "Community": 0})
    for month, grp, cnt in rows:
        data[month][grp] = cnt
    return dict(sorted(data.items()))


def query_yearly_cern_vs_community(db, pr_only=False):
    type_filter = "AND c.type = 'pr'" if pr_only else ""
    rows = db.execute(f"""
        SELECT
            SUBSTR(c.created_at, 1, 4) AS year,
            CASE WHEN u.affiliation = 'CERN' THEN 'CERN' ELSE 'Community' END AS grp,
            COUNT(*) AS cnt
        FROM contributions c
        JOIN users u ON c.author = u.login
        WHERE u.affiliation IS NOT NULL AND u.affiliation != 'bot'
          {YEAR_CUTOFF} {type_filter}
        GROUP BY year, grp
        ORDER BY year
    """).fetchall()
    data = defaultdict(lambda: {"CERN": 0, "Community": 0})
    for year, grp, cnt in rows:
        data[year][grp] = cnt
    return dict(sorted(data.items()))


def query_distinct_contributors_yearly(db, pr_only=False):
    type_filter = "AND c.type = 'pr'" if pr_only else ""
    rows = db.execute(f"""
        SELECT
            SUBSTR(c.created_at, 1, 4) AS year,
            CASE WHEN u.affiliation = 'CERN' THEN 'CERN' ELSE 'Community' END AS grp,
            COUNT(DISTINCT c.author) AS cnt
        FROM contributions c
        JOIN users u ON c.author = u.login
        WHERE u.affiliation IS NOT NULL AND u.affiliation != 'bot'
          {YEAR_CUTOFF} {type_filter}
        GROUP BY year, grp
        ORDER BY year
    """).fetchall()
    data = defaultdict(lambda: {"CERN": 0, "Community": 0})
    for year, grp, cnt in rows:
        data[year][grp] = cnt
    return dict(sorted(data.items()))


def query_new_contributors_yearly(db, pr_only=False):
    type_filter = "AND c.type = 'pr'" if pr_only else ""
    rows = db.execute(f"""
        SELECT
            MIN(SUBSTR(c.created_at, 1, 4)) AS first_year,
            CASE WHEN u.affiliation = 'CERN' THEN 'CERN' ELSE 'Community' END AS grp,
            COUNT(*) AS cnt
        FROM contributions c
        JOIN users u ON c.author = u.login
        WHERE u.affiliation IS NOT NULL AND u.affiliation != 'bot'
          {YEAR_CUTOFF} {type_filter}
        GROUP BY c.author
    """).fetchall()
    data = defaultdict(lambda: {"CERN": 0, "Community": 0})
    for first_year, grp, _cnt in rows:
        data[first_year][grp] += 1
    return dict(sorted(data.items()))


def query_type_breakdown_yearly(db):
    rows = db.execute(f"""
        SELECT
            SUBSTR(c.created_at, 1, 4) AS year,
            CASE WHEN u.affiliation = 'CERN' THEN 'CERN' ELSE 'Community' END AS grp,
            c.type,
            COUNT(*) AS cnt
        FROM contributions c
        JOIN users u ON c.author = u.login
        WHERE u.affiliation IS NOT NULL AND u.affiliation != 'bot'
          {YEAR_CUTOFF}
        GROUP BY year, grp, c.type
        ORDER BY year
    """).fetchall()
    data = defaultdict(lambda: defaultdict(lambda: {"pr": 0, "issue": 0}))
    for year, grp, typ, cnt in rows:
        data[year][grp][typ] = cnt
    return dict(sorted(data.items()))


def query_merged_closed_yearly(db):
    """Merged PRs and closed issues per year, CERN vs Community."""
    rows = db.execute("""
        SELECT SUBSTR(p.merged_at, 1, 4) AS year,
               CASE WHEN u.affiliation = 'CERN' THEN 'CERN' ELSE 'Community' END AS grp,
               COUNT(*) AS cnt
        FROM prs p
        JOIN users u ON p.author = u.login
        WHERE p.merged_at IS NOT NULL
          AND u.affiliation IS NOT NULL AND u.affiliation != 'bot'
          AND SUBSTR(p.merged_at, 1, 4) < '2026'
        GROUP BY year, grp
    """).fetchall()
    merged = defaultdict(lambda: {"CERN": 0, "Community": 0})
    for year, grp, cnt in rows:
        merged[year][grp] = cnt

    rows2 = db.execute("""
        SELECT SUBSTR(i.closed_at, 1, 4) AS year,
               CASE WHEN u.affiliation = 'CERN' THEN 'CERN' ELSE 'Community' END AS grp,
               COUNT(*) AS cnt
        FROM issues i
        JOIN users u ON i.author = u.login
        WHERE i.closed_at IS NOT NULL AND i.state = 'CLOSED'
          AND u.affiliation IS NOT NULL AND u.affiliation != 'bot'
          AND SUBSTR(i.closed_at, 1, 4) < '2026'
        GROUP BY year, grp
    """).fetchall()
    closed = defaultdict(lambda: {"CERN": 0, "Community": 0})
    for year, grp, cnt in rows2:
        closed[year][grp] = cnt

    all_years = sorted(set(merged) | set(closed))
    return all_years, dict(merged), dict(closed)


def query_top_affiliations(db, limit=12, pr_only=False):
    type_filter = "AND c.type = 'pr'" if pr_only else ""
    rows = db.execute(
        f"""
        SELECT u.affiliation, COUNT(*) AS total,
               SUM(CASE WHEN c.type = 'pr' THEN 1 ELSE 0 END) AS prs,
               SUM(CASE WHEN c.type = 'issue' THEN 1 ELSE 0 END) AS issues,
               COUNT(DISTINCT c.author) AS contributors
        FROM contributions c
        JOIN users u ON c.author = u.login
        WHERE u.affiliation IS NOT NULL
          AND u.affiliation NOT IN ('CERN', 'bot')
          {NO_CUTOFF} {type_filter}
        GROUP BY u.affiliation
        ORDER BY total DESC
        LIMIT ?
    """,
        (limit,),
    ).fetchall()
    return rows


def query_all_affiliations(db, pr_only=False):
    type_filter = "AND c.type = 'pr'" if pr_only else ""
    rows = db.execute(f"""
        SELECT u.affiliation, COUNT(*) AS total,
               COUNT(DISTINCT c.author) AS contributors
        FROM contributions c
        JOIN users u ON c.author = u.login
        WHERE u.affiliation IS NOT NULL AND u.affiliation != 'bot'
          {NO_CUTOFF} {type_filter}
        GROUP BY u.affiliation
        ORDER BY total DESC
    """).fetchall()
    return rows


def query_monthly_cumulative_by_affiliation(db, top_n=10, pr_only=False):
    """Monthly cumulative contributions per affiliation (for bar chart race)."""
    type_filter = "AND c.type = 'pr'" if pr_only else ""
    # Get top affiliations overall
    top = db.execute(
        f"""
        SELECT u.affiliation, COUNT(*) AS total
        FROM contributions c JOIN users u ON c.author = u.login
        WHERE u.affiliation IS NOT NULL AND u.affiliation != 'bot'
          {NO_CUTOFF} {type_filter}
        GROUP BY u.affiliation ORDER BY total DESC LIMIT ?
    """,
        (top_n,),
    ).fetchall()
    top_names = [r[0] for r in top]

    rows = db.execute(
        f"""
        SELECT SUBSTR(c.created_at, 1, 7) AS month, u.affiliation, COUNT(*) AS cnt
        FROM contributions c JOIN users u ON c.author = u.login
        WHERE u.affiliation IN ({",".join("?" * len(top_names))})
          {NO_CUTOFF} {type_filter}
        GROUP BY month, u.affiliation ORDER BY month
    """,
        top_names,
    ).fetchall()

    monthly = defaultdict(lambda: defaultdict(int))
    for month, aff, cnt in rows:
        monthly[month][aff] = cnt

    months = sorted(monthly.keys())
    cumulative = defaultdict(int)
    frames = []
    for m in months:
        for aff in top_names:
            cumulative[aff] += monthly[m].get(aff, 0)
        frames.append((m, dict(cumulative)))

    return top_names, frames


# ── Charts ──────────────────────────────────────────────────────────


def chart_stacked_area(db, pr_only=False):
    """1. CERN vs Community stacked area chart (monthly)."""
    suffix = "_prs" if pr_only else ""
    label = " (PRs Only)" if pr_only else ""
    data = query_monthly_cern_vs_community(db, pr_only=pr_only)
    months = list(data.keys())
    cern = [data[m]["CERN"] for m in months]
    community = [data[m]["Community"] for m in months]

    fig, ax = plt.subplots(figsize=(14, 6))
    x = np.arange(len(months))
    ax.fill_between(
        x, 0, community, alpha=0.85, color=COMMUNITY_ORANGE, label="Community"
    )
    ax.fill_between(
        x,
        community,
        [c + cm for c, cm in zip(cern, community)],
        alpha=0.85,
        color=CERN_BLUE,
        label="CERN",
    )

    # Label every January
    jan_indices = [i for i, m in enumerate(months) if m.endswith("-01")]
    ax.set_xticks(jan_indices)
    ax.set_xticklabels([months[i][:4] for i in jan_indices], fontsize=11)
    ax.set_ylabel(
        "PRs per month" if pr_only else "Contributions per month", fontsize=12
    )
    fig.suptitle(
        "Five Years of Contributions" + (" (PRs)" if pr_only else ""),
        fontsize=16,
        fontweight="bold",
        y=1.02,
    )
    ax.set_title(
        "Monthly pull requests from CERN and the community"
        if pr_only
        else "Monthly PRs and issues from CERN and the community",
        fontsize=11,
        color=DARK_GRAY,
        style="italic",
        pad=12,
    )
    ax.legend(loc="upper left", fontsize=12)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_xlim(0, len(months) - 1)
    savefig(fig, f"01_stacked_area{suffix}")


def chart_community_share(db, pr_only=False):
    """2. Community share % over time (monthly)."""
    suffix = "_prs" if pr_only else ""
    label = " (PRs Only)" if pr_only else ""
    data = query_monthly_cern_vs_community(db, pr_only=pr_only)
    months = list(data.keys())
    pct = [
        data[m]["Community"] / max(data[m]["CERN"] + data[m]["Community"], 1) * 100
        for m in months
    ]

    # 3-month rolling average for smoother line
    kernel = np.ones(3) / 3
    pct_smooth = np.convolve(pct, kernel, mode="valid")
    x_smooth = np.arange(1, 1 + len(pct_smooth))

    fig, ax = plt.subplots(figsize=(14, 5))
    x = np.arange(len(months))
    ax.plot(x, pct, color=COMMUNITY_ORANGE, linewidth=0.8, alpha=0.35)
    ax.plot(
        x_smooth,
        pct_smooth,
        color=COMMUNITY_ORANGE,
        linewidth=2.5,
        label="3-month rolling avg",
    )
    ax.fill_between(x, 0, pct, alpha=0.1, color=COMMUNITY_ORANGE)

    jan_indices = [i for i, m in enumerate(months) if m.endswith("-01")]
    ax.set_xticks(jan_indices)
    ax.set_xticklabels([months[i][:4] for i in jan_indices], fontsize=11)
    ax.set_ylabel("Community share (%)", fontsize=12)
    fig.suptitle(
        f"Community Share: {pct_smooth[0]:.0f}% to {pct_smooth[-1]:.0f}%"
        + (" (PRs)" if pr_only else ""),
        fontsize=16,
        fontweight="bold",
        y=1.02,
    )
    ax.set_title(
        "Share of pull requests from outside CERN, 3-month rolling avg."
        if pr_only
        else "Share of PRs and issues from outside CERN, 3-month rolling avg.",
        fontsize=11,
        color=DARK_GRAY,
        style="italic",
        pad=12,
    )
    ax.yaxis.set_major_formatter(ticker.FormatStrFormatter("%.0f%%"))
    ax.legend(fontsize=11, loc="upper left")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_xlim(0, len(months) - 1)
    ax.set_ylim(0, max(pct) * 1.15)

    # Annotate endpoints of rolling average
    ax.annotate(
        f"{pct_smooth[0]:.0f}%",
        (x_smooth[0], pct_smooth[0]),
        textcoords="offset points",
        xytext=(10, 10),
        fontsize=11,
        color=COMMUNITY_ORANGE,
        fontweight="bold",
    )
    ax.annotate(
        f"{pct_smooth[-1]:.0f}%",
        (x_smooth[-1], pct_smooth[-1]),
        textcoords="offset points",
        xytext=(-35, 10),
        fontsize=11,
        color=COMMUNITY_ORANGE,
        fontweight="bold",
    )
    savefig(fig, f"02_community_share{suffix}")


def chart_distinct_contributors(db, pr_only=False):
    """3. Distinct community contributors per year."""
    suffix = "_prs" if pr_only else ""
    label = " (PR Authors)" if pr_only else ""
    data = query_distinct_contributors_yearly(db, pr_only=pr_only)
    years = list(data.keys())
    cern = [data[y]["CERN"] for y in years]
    community = [data[y]["Community"] for y in years]

    fig, ax = plt.subplots(figsize=(10, 6))
    x = np.arange(len(years))
    w = 0.35
    bars_community = ax.bar(
        x - w / 2, community, w, color=COMMUNITY_ORANGE, label="Community"
    )
    bars_cern = ax.bar(x + w / 2, cern, w, color=CERN_BLUE, label="CERN")

    ax.bar_label(bars_community, padding=3, fontsize=10)
    ax.bar_label(bars_cern, padding=3, fontsize=10)
    ax.set_xticks(x)
    ax.set_xticklabels(years, fontsize=11)
    ax.set_ylabel(
        "Distinct PR authors" if pr_only else "Distinct contributors", fontsize=12
    )
    fig.suptitle(
        "Active Code Contributors per Year" + (" (PRs)" if pr_only else ""),
        fontsize=16,
        fontweight="bold",
        y=1.02,
    )
    ax.set_title(
        "Distinct PR authors from CERN and the community"
        if pr_only
        else "Distinct contributors (PRs and issues) from CERN and the community",
        fontsize=11,
        color=DARK_GRAY,
        style="italic",
        pad=12,
    )
    ax.legend(fontsize=12)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    savefig(fig, f"03_distinct_contributors{suffix}")


def chart_top_affiliations(db, pr_only=False):
    """4. Top community affiliations horizontal bar chart."""
    suffix = "_prs" if pr_only else ""
    label = " (PRs Only)" if pr_only else ""
    rows = query_top_affiliations(db, limit=12, pr_only=pr_only)
    names = [r[0] for r in rows][::-1]
    totals_list = [r[1] for r in rows][::-1]
    prs = [r[2] for r in rows][::-1]
    issues = [r[3] for r in rows][::-1]
    contributors = [r[4] for r in rows][::-1]

    fig, ax = plt.subplots(figsize=(12, 7))
    y = np.arange(len(names))
    if pr_only:
        ax.barh(y, prs, color=CERN_BLUE, alpha=0.8, label="Pull Requests")
    else:
        ax.barh(y, prs, color=CERN_BLUE, alpha=0.8, label="Pull Requests")
        ax.barh(y, issues, left=prs, color=COMMUNITY_ORANGE, alpha=0.8, label="Issues")

    ax.set_yticks(y)
    ax.set_yticklabels(
        [
            f"{n}  ({c} {'person' if c == 1 else 'people'})"
            for n, c in zip(names, contributors)
        ],
        fontsize=11,
    )
    ax.set_xlabel("Pull Requests" if pr_only else "Contributions", fontsize=12)
    fig.suptitle(
        "Where Community Contributions Come From" + (" (PRs)" if pr_only else ""),
        fontsize=16,
        fontweight="bold",
        y=1.02,
    )
    ax.set_title(
        "Top institutions outside CERN, by PRs and issues"
        if not pr_only
        else "Top institutions outside CERN, by pull requests",
        fontsize=11,
        color=DARK_GRAY,
        style="italic",
        pad=12,
    )
    ax.legend(loc="lower right", fontsize=11)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    for i, t in enumerate(totals_list):
        ax.text(t + 5, i, str(t), va="center", fontsize=10, color=DARK_GRAY)
    savefig(fig, f"04_top_affiliations{suffix}")


def chart_new_contributors(db, pr_only=False):
    """5. New contributors per year (CERN vs Community)."""
    suffix = "_prs" if pr_only else ""
    label = " (PR Authors)" if pr_only else ""
    data = query_new_contributors_yearly(db, pr_only=pr_only)
    years = list(data.keys())
    cern = [data[y]["CERN"] for y in years]
    community = [data[y]["Community"] for y in years]

    fig, ax = plt.subplots(figsize=(10, 6))
    x = np.arange(len(years))
    w = 0.35
    bars_community = ax.bar(
        x - w / 2, community, w, color=COMMUNITY_ORANGE, label="Community"
    )
    bars_cern = ax.bar(x + w / 2, cern, w, color=CERN_BLUE, label="CERN")

    ax.bar_label(bars_community, padding=3, fontsize=10)
    ax.bar_label(bars_cern, padding=3, fontsize=10)
    ax.set_xticks(x)
    ax.set_xticklabels(years, fontsize=11)
    ax.set_ylabel(
        "First-time PR authors" if pr_only else "First-time contributors", fontsize=12
    )
    ax.set_title(
        f"New PR Authors per Year{label}" if pr_only else "New Contributors per Year",
        fontsize=16,
        fontweight="bold",
    )
    ax.legend(fontsize=12)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    savefig(fig, f"05_new_contributors{suffix}")


def chart_prs_vs_issues(db):
    """6. PRs vs Issues — CERN vs Community, yearly stacked bars."""
    data = query_type_breakdown_yearly(db)
    years = list(data.keys())
    x = np.arange(len(years))
    w = 0.35

    cern_prs = [data[y]["CERN"]["pr"] for y in years]
    cern_issues = [data[y]["CERN"]["issue"] for y in years]
    comm_prs = [data[y]["Community"]["pr"] for y in years]
    comm_issues = [data[y]["Community"]["issue"] for y in years]

    fig, ax = plt.subplots(figsize=(12, 6))
    ax.bar(x + w / 2, cern_prs, w, color=CERN_BLUE, alpha=0.9, label="CERN PRs")
    ax.bar(
        x + w / 2,
        cern_issues,
        w,
        bottom=cern_prs,
        color=CERN_BLUE,
        alpha=0.4,
        label="CERN Issues",
    )
    ax.bar(
        x - w / 2, comm_prs, w, color=COMMUNITY_ORANGE, alpha=0.9, label="Community PRs"
    )
    ax.bar(
        x - w / 2,
        comm_issues,
        w,
        bottom=comm_prs,
        color=COMMUNITY_ORANGE,
        alpha=0.4,
        label="Community Issues",
    )

    ax.set_xticks(x)
    ax.set_xticklabels(years, fontsize=11)
    ax.set_ylabel("Contributions", fontsize=12)
    ax.set_title("PRs vs Issues: CERN vs Community", fontsize=16, fontweight="bold")
    ax.legend(fontsize=10, ncol=2)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    savefig(fig, "06_prs_vs_issues")


def chart_merged_closed(db):
    """7. Merged PRs and closed issues — shows community code is accepted."""
    years, merged, closed = query_merged_closed_yearly(db)
    x = np.arange(len(years))
    w = 0.35

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6), sharey=False)

    # Merged PRs
    cm = [merged.get(y, {"CERN": 0, "Community": 0})["CERN"] for y in years]
    comm_m = [merged.get(y, {"CERN": 0, "Community": 0})["Community"] for y in years]
    b1 = ax1.bar(x - w / 2, comm_m, w, color=COMMUNITY_ORANGE, label="Community")
    b2 = ax1.bar(x + w / 2, cm, w, color=CERN_BLUE, label="CERN")
    ax1.bar_label(b1, padding=2, fontsize=9)
    ax1.bar_label(b2, padding=2, fontsize=9)
    ax1.set_xticks(x)
    ax1.set_xticklabels(years, fontsize=10)
    ax1.set_title("Merged Pull Requests", fontsize=14, fontweight="bold")
    ax1.legend(fontsize=10)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Closed Issues
    cc = [closed.get(y, {"CERN": 0, "Community": 0})["CERN"] for y in years]
    comm_c = [closed.get(y, {"CERN": 0, "Community": 0})["Community"] for y in years]
    b3 = ax2.bar(x - w / 2, comm_c, w, color=COMMUNITY_ORANGE, label="Community")
    b4 = ax2.bar(x + w / 2, cc, w, color=CERN_BLUE, label="CERN")
    ax2.bar_label(b3, padding=2, fontsize=9)
    ax2.bar_label(b4, padding=2, fontsize=9)
    ax2.set_xticks(x)
    ax2.set_xticklabels(years, fontsize=10)
    ax2.set_title("Closed Issues", fontsize=14, fontweight="bold")
    ax2.legend(fontsize=10)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.suptitle(
        "Accepted Contributions: CERN vs Community",
        fontsize=16,
        fontweight="bold",
        y=1.02,
    )
    fig.tight_layout()
    savefig(fig, "07_merged_closed")


def chart_donut(db, pr_only=False):
    """8. Donut chart — ecosystem overview (replaces treemap)."""
    suffix = "_prs" if pr_only else ""
    label = " (PRs Only)" if pr_only else ""
    rows = query_all_affiliations(db, pr_only=pr_only)

    # Build slices: CERN, top community, Other
    cern_total = 0
    community = []
    for name, total, _contributors in rows:
        if name == "CERN":
            cern_total = total
        else:
            community.append((name, total))

    # Top 8 community, rest as Other
    top = community[:8]
    other = sum(t for _, t in community[8:])

    labels = ["CERN"] + [r[0] for r in top] + ["Other"]
    sizes = [cern_total] + [r[1] for r in top] + [other]
    colors = [CERN_BLUE] + AFFILIATION_COLORS[: len(top)] + [LIGHT_GRAY]

    fig, ax = plt.subplots(figsize=(10, 10))
    wedges, texts, autotexts = ax.pie(
        sizes,
        labels=None,
        colors=colors,
        autopct=lambda p: f"{p:.0f}%" if p > 3 else "",
        pctdistance=0.82,
        startangle=90,
        wedgeprops={"width": 0.45, "edgecolor": "white", "linewidth": 2},
    )
    for t in autotexts:
        t.set_fontsize(11)
        t.set_fontweight("bold")
        t.set_color("white")

    # Legend on the side
    ax.legend(
        wedges,
        [f"{l}  ({s:,})" for l, s in zip(labels, sizes)],
        loc="center left",
        bbox_to_anchor=(1.0, 0.5),
        fontsize=11,
        frameon=False,
    )
    fig.suptitle(
        "Who Contributes to Invenio" + (" (PRs)" if pr_only else ""),
        fontsize=16,
        fontweight="bold",
        y=1.02,
    )
    ax.set_title(
        "All contributions by affiliation, 2021–2025"
        if not pr_only
        else "Pull requests by affiliation, 2021–2025",
        fontsize=11,
        color=DARK_GRAY,
        style="italic",
        pad=12,
    )
    savefig(fig, f"08_donut{suffix}")


def chart_bar_race(db, pr_only=False):
    """9. Animated bar chart race — cumulative contributions over time."""
    suffix = "_prs" if pr_only else ""
    label = " (PRs Only)" if pr_only else ""
    top_names, frames = query_monthly_cumulative_by_affiliation(
        db, top_n=10, pr_only=pr_only
    )

    # Institutional colors (use short names since bars use those)
    colors = {
        "CERN": CERN_BLUE,
        "TU Graz": "#E4154B",
        "Northwestern": "#504689",
        "KTH": "#000061",
        "TU Wien": "#016699",
        "Caltech": "#FF6E1F",
        "CESNET": "#E67700",
        "Uni Münster": "#333E49",
        "conoa": "#5C940D",
        "EUROCONTROL": "#003399",
        "Front Matter": "#0B7285",
        "rero": "#C92A2A",
    }

    # Shorten long names for animation readability
    short_names = {
        "Graz University of Technology": "TU Graz",
        "Northwestern University": "Northwestern",
        "University of Münster": "Uni Münster",
        "Forschungszentrum Jülich": "FZ Jülich",
    }

    fig, ax = plt.subplots(figsize=(14, 7))
    fig.subplots_adjust(left=0.22)

    # Every month, then freeze last frame for ~3 seconds
    sampled = frames
    freeze_count = 25
    sampled = sampled + [sampled[-1]] * freeze_count

    global_max = max(max(f[1].values()) for f in sampled)

    def animate(frame_idx):
        ax.clear()
        month, cumul = sampled[frame_idx]
        total = sum(cumul.values())

        # Sort by value for this frame
        sorted_items = sorted(cumul.items(), key=lambda x: x[1])
        names = [short_names.get(x[0], x[0]) for x in sorted_items]
        vals = [x[1] for x in sorted_items]
        bar_colors = [colors.get(n, LIGHT_GRAY) for n in names]

        bars = ax.barh(range(len(names)), vals, color=bar_colors, height=0.7)
        ax.set_yticks(range(len(names)))
        ax.set_yticklabels(names, fontsize=11)

        # Value labels
        for i, (bar, v) in enumerate(zip(bars, vals)):
            ax.text(
                v + global_max * 0.008,
                i,
                f"{v:,}",
                va="center",
                fontsize=10,
                color=DARK_GRAY,
            )

        ax.set_title(
            f"Cumulative PRs by Affiliation{label}"
            if pr_only
            else "Cumulative Contributions by Affiliation",
            fontsize=16,
            fontweight="bold",
            pad=10,
        )
        ax.set_xlabel("Total PRs" if pr_only else "Total contributions", fontsize=12)

        # Month + total watermark
        ax.text(
            0.98,
            0.05,
            month,
            transform=ax.transAxes,
            fontsize=28,
            fontweight="bold",
            color=LIGHT_GRAY,
            ha="right",
            va="bottom",
        )
        ax.text(
            0.98,
            0.15,
            f"Total: {total:,}",
            transform=ax.transAxes,
            fontsize=14,
            color=DARK_GRAY,
            ha="right",
            va="bottom",
        )

        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.set_xlim(0, global_max * 1.12)

    anim = FuncAnimation(fig, animate, frames=len(sampled), interval=180, repeat=False)
    OUT_DIR.mkdir(exist_ok=True)
    anim.save(OUT_DIR / f"09_bar_race{suffix}.gif", writer=PillowWriter(fps=6))
    plt.close(fig)
    print(f"  09_bar_race{suffix}")


def _query_team_rates(db, pr_only=False):
    """Shared query: avg yearly rate and team size per affiliation."""
    type_filter = "AND c.type = 'pr'" if pr_only else ""
    rows = db.execute(f"""
        SELECT u.affiliation,
               SUBSTR(c.created_at, 1, 4) AS year,
               COUNT(*) AS total,
               COUNT(DISTINCT c.author) AS contributors
        FROM contributions c
        JOIN users u ON c.author = u.login
        WHERE u.affiliation IS NOT NULL AND u.affiliation != 'bot'
          {YEAR_CUTOFF} {type_filter}
        GROUP BY u.affiliation, year
    """).fetchall()

    yearly = defaultdict(list)
    for aff, _year, total, contributors in rows:
        yearly[aff].append((total, contributors))

    result = {}
    for aff, year_data in yearly.items():
        if len(year_data) < 2:
            continue
        avg_output = sum(t for t, _ in year_data) / len(year_data)
        avg_team = sum(c for _, c in year_data) / len(year_data)
        if avg_output < 10:
            continue
        result[aff] = (avg_output / avg_team, avg_team)
    return result


def chart_productivity(db, pr_only=False):
    """10. How active each community group is, per person."""
    suffix = "_prs" if pr_only else ""
    unit = "PRs" if pr_only else "contributions"
    data = _query_team_rates(db, pr_only=pr_only)

    plot_data = [(aff, rate, team) for aff, (rate, team) in data.items()]
    plot_data.sort(key=lambda x: x[1])  # ascending (highest at top)

    names = [d[0] for d in plot_data]
    rates = [d[1] for d in plot_data]
    teams = [d[2] for d in plot_data]

    fig, ax = plt.subplots(figsize=(12, 7))
    y = np.arange(len(names))
    bar_colors = [_INST_COLORS.get(n, COMMUNITY_ORANGE) for n in names]
    ax.barh(y, rates, color=bar_colors, height=0.7, alpha=0.85)

    ax.set_yticks(y)
    ax.set_yticklabels(
        [
            f"{n}  ({t:.0f} {'person' if t < 1.5 else 'people'})"
            for n, t in zip(names, teams)
        ],
        fontsize=11,
    )

    for i, rate in enumerate(rates):
        ax.text(
            rate + max(rates) * 0.01,
            i,
            f"{rate:.0f}",
            va="center",
            fontsize=10,
            fontweight="bold",
            color=DARK_GRAY,
        )

    ax.set_xlabel(f"Avg. {unit} per person, per year", fontsize=12)
    fig.suptitle(
        "Contributions per Person" + (" (PRs)" if pr_only else ""),
        fontsize=16,
        fontweight="bold",
        y=1.02,
    )
    ax.set_title(
        "Avg. yearly contributions per active contributor",
        fontsize=11,
        color=DARK_GRAY,
        style="italic",
        pad=12,
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_xlim(0, max(rates) * 1.15)
    savefig(fig, f"10_productivity{suffix}")


def _dot_strip_data(db, top_n=6, pr_only=False):
    """Shared data for dot-strip variants."""
    data = _query_team_rates(db, pr_only=pr_only)
    plot_data = [(aff, rate, round(team)) for aff, (rate, team) in data.items()]
    plot_data.sort(key=lambda x: x[1], reverse=True)
    plot_data = plot_data[:top_n]
    plot_data.sort(key=lambda x: x[1])  # back to ascending for plotting
    return plot_data


# Institution colors for dot strips (same as chart 10 / bar race)
_INST_COLORS = {
    "CERN": CERN_BLUE,
    "Graz University of Technology": "#E4154B",
    "Northwestern University": "#504689",
    "KTH": "#000061",
    "TU Wien": "#016699",
    "Caltech": "#FF6E1F",
    "CESNET": "#E67700",
    "University of Münster": "#333E49",
    "conoa": "#5C940D",
    "EUROCONTROL": "#003399",
    "Front Matter": "#0B7285",
    "rero": "#C92A2A",
    "Forschungszentrum Jülich": "#7048E8",
}


def chart_dot_strip(db, pr_only=False):
    """11. Dot strip — each dot = 1 person, arranged in clustered bundles."""
    suffix = "_prs" if pr_only else ""
    unit = "PRs" if pr_only else "contributions"
    plot_data = _dot_strip_data(db, pr_only=pr_only)

    names = [d[0] for d in plot_data]
    rates = [d[1] for d in plot_data]
    teams = [d[2] for d in plot_data]
    max_rate = max(rates)

    fig, ax = plt.subplots(figsize=(14, 8))
    fig.subplots_adjust(top=0.88)

    DOT_SIZE = 160
    cols_per_row = 4  # bundle width
    dx_gap = max_rate * 0.013  # horizontal gap between dots
    dy_gap = 0.11  # vertical gap between dots within a bundle

    for row, (name, rate, team) in enumerate(plot_data):
        color = _INST_COLORS.get(name, COMMUNITY_ORANGE)
        # Lay out dots in a grid: cols_per_row wide, as many rows as needed
        n_rows = (team + cols_per_row - 1) // cols_per_row
        for i in range(team):
            c = i % cols_per_row  # column within bundle
            r = i // cols_per_row  # row within bundle
            # Center the grid around (rate, row)
            n_in_this_row = min(cols_per_row, team - r * cols_per_row)
            x = rate + (c - (n_in_this_row - 1) / 2) * dx_gap
            y = row + (r - (n_rows - 1) / 2) * dy_gap
            ax.scatter(
                x,
                y,
                s=DOT_SIZE,
                color=color,
                alpha=0.85,
                edgecolors="white",
                linewidth=1.2,
                zorder=3,
            )

    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names, fontsize=12)

    for row, (name, rate, team) in enumerate(plot_data):
        n_rows = (team + cols_per_row - 1) // cols_per_row
        # Rightmost dot position
        last_row_count = team - (n_rows - 1) * cols_per_row
        rightmost_col = max(cols_per_row, last_row_count) - 1
        rightmost_x = (
            rate + (rightmost_col - (min(cols_per_row, team) - 1) / 2) * dx_gap
        )
        ax.text(
            rightmost_x + max_rate * 0.025,
            row,
            f"{rate:.0f}",
            va="center",
            fontsize=10,
            color=DARK_GRAY,
            fontweight="bold",
        )

    ax.set_axisbelow(True)
    ax.xaxis.grid(True, alpha=0.15, linewidth=0.8)

    ax.set_xlabel(f"Avg. {unit} per person, per year", fontsize=12)
    fig.suptitle(
        "Small Teams, Big Impact" + (" (PRs)" if pr_only else ""),
        fontsize=18,
        fontweight="bold",
        y=0.96,
    )
    ax.set_title(
        "each dot is one active contributor per year (pull requests only)"
        if pr_only
        else "each dot is one active contributor per year (PRs and issues)",
        fontsize=11,
        color=DARK_GRAY,
        style="italic",
        pad=12,
    )

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.tick_params(left=False)
    min_rate = min(rates)
    ax.set_xlim(min_rate * 0.8, max_rate * 1.22)
    ax.set_ylim(-0.8, len(names) - 0.2)
    savefig(fig, f"11_dot_strip{suffix}")


# ── Main ────────────────────────────────────────────────────────────


def generate_set(db, pr_only=False):
    """Generate all parameterized charts for a given mode."""
    chart_stacked_area(db, pr_only=pr_only)
    chart_community_share(db, pr_only=pr_only)
    chart_distinct_contributors(db, pr_only=pr_only)
    chart_top_affiliations(db, pr_only=pr_only)
    chart_new_contributors(db, pr_only=pr_only)
    chart_donut(db, pr_only=pr_only)
    chart_bar_race(db, pr_only=pr_only)
    chart_productivity(db, pr_only=pr_only)
    chart_dot_strip(db, pr_only=pr_only)


def generate_narrative():
    """Build curated narrative set from the generated charts."""

    narr = OUT_DIR / "narrative"
    narr.mkdir(exist_ok=True)
    # (target name, source chart file)
    # fmt: off
    mapping = [
        ("1_who_contributes.png",          "08_donut_prs.png"),
        ("2_five_years.png",               "01_stacked_area.png"),
        ("3_community_share.png",          "02_community_share_prs.png"),
        ("4_where_from.png",               "04_top_affiliations.png"),
        ("5_active_contributors.png",      "03_distinct_contributors.png"),
        ("6_bar_race.gif",                 "09_bar_race_prs.gif"),
        ("7_small_teams.png",              "11_dot_strip_prs.png"),
    ]
    # fmt: on
    for target, source in mapping:
        src = OUT_DIR / source
        if src.exists():
            shutil.copy2(src, narr / target)
    print(f"\nNarrative set → {narr}/")
    for target, _ in mapping:
        print(f"  {target}")


def main():
    db = get_db()
    print("Generating charts (all contributions):")
    generate_set(db, pr_only=False)
    # Charts that only make sense for combined view
    chart_prs_vs_issues(db)
    chart_merged_closed(db)

    print("\nGenerating charts (PRs only):")
    generate_set(db, pr_only=True)

    db.close()

    generate_narrative()
    print(f"\nAll charts saved to {OUT_DIR}/")


if __name__ == "__main__":
    main()
