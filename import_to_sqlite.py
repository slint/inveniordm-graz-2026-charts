#!/usr/bin/env python3
"""Import fetched contribution data into SQLite.

Reads gh-stats/{prs,issues}.jsonl and users.json, creates contributions.db.
The `users.affiliation` column can be manually edited afterwards.
"""

import json
import sqlite3
import sys
from pathlib import Path

DATA_DIR = Path("gh-stats")
DB_PATH = DATA_DIR / "contributions.db"

# ── Manual affiliation overrides ────────────────────────────────────
# login → affiliation (takes priority over GitHub company field)
AFFILIATION_OVERRIDES = {
    # CERN (CDS, Zenodo, CERN Open Data, Invenio core team)
    "zzacharo": "CERN",
    "jrcastro2": "CERN",
    "jennur": "CERN",
    "carlinmack": "CERN",
    "mairasalazar": "CERN",
    "psaiz": "CERN",
    "Biscgit": "CERN",
    "JakobMiesner": "CERN",
    "NRodriguezcuellar": "CERN",
    "Pineirin": "CERN",
    "zubeydecivelek": "CERN",
    "audrium": "CERN",
    "tiborsimko": "CERN",
    "diegodelemos": "CERN",
    "egabancho": "CERN",
    "dfdan": "CERN",
    "TLGINO": "CERN",
    "KonstantinaStoikou": "CERN",
    "ines-cruz": "CERN",
    "effervescent-shot": "CERN",
    "mitsosf": "CERN",
    "ppanero": "CERN",
    "Glignos": "CERN",
    "ThiefMaster": "CERN",
    "yashlamba": "CERN",
    # Graz University of Technology
    "mb-wali": "Graz University of Technology",
    "rekt-hard": "Graz University of Technology",
    # Northwestern University
    "fenekku": "Northwestern University",
    # KTH
    "Samk13": "KTH",
    # CESNET
    "Ducica": "CESNET",
    "corovcam": "CESNET",
    # University of Münster
    "karkraeg": "University of Münster",
    "SarahW91": "University of Münster",
    # Other
    "apirogov": "Forschungszentrum Jülich",
    "lindhe": "KTH",
    "avivace": "CERN",
    # Bots
    "dependabot": "bot",
    "github-actions": "bot",
    # Not real affiliations → clear
    "jayvdb": None,
    "obalci": None,
    "hugebig": None,
    "Eden790": None,
}

# GitHub company field → cleaned affiliation name
AFFILIATION_MAP = {
    # CERN variations
    "CERN": "CERN",
    "@CERN": "CERN",
    "@cern": "CERN",
    "CERN / @indico ": "CERN",
    "@CERNDocumentServer ": "CERN",
    # CESNET
    "CESNET z.s.p.o": "CESNET",
    "CESNET z.s.p.o.": "CESNET",
    "@CESNET": "CESNET",
    # Caltech
    "California Institute of Technology": "Caltech",
    "Caltech": "Caltech",
    "@caltechlibrary ": "Caltech",
    # Messy multi-value company fields
    "Dartmouth College, @dandi, @Debian, @DataLad, @neurodebian, @PyMVPA, @fail2ban": "Dartmouth College",
    "Louis Dreyfus Company  @Louis-Dreyfus-Company | former FAO @openforis": "Louis Dreyfus Company",
    "@restore-plus  @e-sensing @geo-knowledge-hub": "geo-knowledge-hub",
    "OSPO @pagopa": "PagoPA",
    "QBiC @qbicsoftware ": "QBiC",
    "Research Institute for Nature and Forest @inbo  ": "INBO",
    "@inbo": "INBO",
    "Cognizant / NHS England": "Cognizant",
    "@SCDH @ulbmuenster": "University of Münster",
    "Universitäts- und Landesbibliothek": "University of Münster",
    "@NYULibraries": "New York University",
    # GitHub handles → clean names
    "@ImperialCollegeLondon ": "Imperial College London",
    "@HakaiInstitute ": "Hakai Institute",
    "@SOSChildrensVillages ": "SOS Children's Villages",
    "@SopraSteria": "Sopra Steria",
    "@WZBSocialScienceCenter": "WZB Berlin Social Science Center",
    "@ub-regensburg": "University of Regensburg",
    "@ubrostock": "University of Rostock",
    "@ptb-library ": "PTB Library",
    "@harvard-lts ": "Harvard Library",
    "@OHSU-Library ": "OHSU Library",
    "@kstatelibraries ": "Kansas State University",
    "@microsoft ": "Microsoft",
    "@uber ": "Uber",
    "@rero ": "rero",
    "@rero": "rero",
    "@EUROCONTROL": "EUROCONTROL",
    "@conoa": "conoa",
    "@iterative": "iterative",
    "@basecamp": "basecamp",
    "@dashhudson": "dashhudson",
    "@deltablot": "deltablot",
    "@eden790": None,
    "@rohberg": "rohberg",
    "@jambit": "jambit",
    "Back-End Engineer @preply ": "Preply",
    "Institute for Environmental Sciences - University of Geneva": "University of Geneva",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    login TEXT PRIMARY KEY,
    name TEXT,
    company TEXT,
    orgs TEXT,          -- JSON array of org logins
    affiliation TEXT    -- editable; defaults to company
);

CREATE TABLE IF NOT EXISTS prs (
    repo TEXT,
    number INTEGER,
    author TEXT REFERENCES users(login),
    created_at TEXT,
    merged_at TEXT,
    state TEXT,
    PRIMARY KEY (repo, number)
);

CREATE TABLE IF NOT EXISTS issues (
    repo TEXT,
    number INTEGER,
    author TEXT REFERENCES users(login),
    created_at TEXT,
    closed_at TEXT,
    state TEXT,
    PRIMARY KEY (repo, number)
);

-- Union view for all contributions
CREATE VIEW IF NOT EXISTS contributions AS
SELECT 'pr' AS type, repo, number, author, created_at, state FROM prs
UNION ALL
SELECT 'issue' AS type, repo, number, author, created_at, state FROM issues;

-- Per-affiliation summary
CREATE VIEW IF NOT EXISTS by_affiliation AS
SELECT
    u.affiliation,
    COUNT(*) AS total,
    SUM(CASE WHEN c.type = 'pr' THEN 1 ELSE 0 END) AS prs,
    SUM(CASE WHEN c.type = 'issue' THEN 1 ELSE 0 END) AS issues,
    COUNT(DISTINCT c.author) AS contributors
FROM contributions c
JOIN users u ON c.author = u.login
WHERE u.affiliation IS NOT NULL
GROUP BY u.affiliation
ORDER BY total DESC;

-- Per-user summary
CREATE VIEW IF NOT EXISTS by_user AS
SELECT
    c.author,
    u.affiliation,
    COUNT(*) AS total,
    SUM(CASE WHEN c.type = 'pr' THEN 1 ELSE 0 END) AS prs,
    SUM(CASE WHEN c.type = 'issue' THEN 1 ELSE 0 END) AS issues
FROM contributions c
LEFT JOIN users u ON c.author = u.login
GROUP BY c.author
ORDER BY total DESC;

-- Yearly breakdown by affiliation
CREATE VIEW IF NOT EXISTS by_affiliation_year AS
SELECT
    u.affiliation,
    SUBSTR(c.created_at, 1, 4) AS year,
    COUNT(*) AS total,
    SUM(CASE WHEN c.type = 'pr' THEN 1 ELSE 0 END) AS prs,
    SUM(CASE WHEN c.type = 'issue' THEN 1 ELSE 0 END) AS issues
FROM contributions c
JOIN users u ON c.author = u.login
WHERE u.affiliation IS NOT NULL
GROUP BY u.affiliation, year
ORDER BY u.affiliation, year;
"""


def load_jsonl(path):
    items = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def resolve_affiliation(login, company):
    """Determine affiliation: manual override > company mapping > cleaned company."""
    if login in AFFILIATION_OVERRIDES:
        return AFFILIATION_OVERRIDES[login]
    if company and company in AFFILIATION_MAP:
        return AFFILIATION_MAP[company]
    return clean_company(company)


def clean_company(raw):
    """Normalize the GitHub company field."""
    if not raw:
        return None
    s = raw.strip()
    if s.startswith("@"):
        s = s[1:]
    return s if s else None


def ensure_user(db, login):
    """Insert a stub user row if not already present (for unresolved authors)."""
    if login:
        db.execute("INSERT OR IGNORE INTO users (login) VALUES (?)", (login,))


def main():
    if not DATA_DIR.exists():
        sys.exit(f"Error: {DATA_DIR}/ not found. Run fetch_contributions.py first.")

    DB_PATH.unlink(missing_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.executescript(SCHEMA)

    # ── Users ───────────────────────────────────────────────────────
    users_path = DATA_DIR / "users.json"
    if users_path.exists():
        users = json.loads(users_path.read_text())
        db.executemany(
            "INSERT OR IGNORE INTO users (login, name, company, orgs, affiliation) "
            "VALUES (?, ?, ?, ?, ?)",
            [
                (
                    login,
                    info.get("name"),
                    info.get("company"),
                    json.dumps(info.get("orgs", [])),
                    resolve_affiliation(login, info.get("company")),
                )
                for login, info in users.items()
            ],
        )
        print(f"  users:  {len(users)}")

    # ── PRs ─────────────────────────────────────────────────────────
    prs_path = DATA_DIR / "prs.jsonl"
    if prs_path.exists():
        prs = load_jsonl(prs_path)
        for pr in prs:
            author = (pr.get("author") or {}).get("login")
            repo = (pr.get("repository") or {}).get("name", "")
            ensure_user(db, author)
            db.execute(
                "INSERT OR IGNORE INTO prs (repo, number, author, created_at, merged_at, state) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    repo,
                    pr["number"],
                    author,
                    pr.get("createdAt"),
                    pr.get("mergedAt"),
                    pr.get("state"),
                ),
            )
        print(f"  prs:    {len(prs)}")

    # ── Issues ──────────────────────────────────────────────────────
    issues_path = DATA_DIR / "issues.jsonl"
    if issues_path.exists():
        issues = load_jsonl(issues_path)
        for issue in issues:
            author = (issue.get("author") or {}).get("login")
            repo = (issue.get("repository") or {}).get("name", "")
            ensure_user(db, author)
            db.execute(
                "INSERT OR IGNORE INTO issues (repo, number, author, created_at, closed_at, state) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    repo,
                    issue["number"],
                    author,
                    issue.get("createdAt"),
                    issue.get("closedAt"),
                    issue.get("state"),
                ),
            )
        print(f"  issues: {len(issues)}")

    # Apply overrides for users that came from PRs/issues but aren't in users.json
    for login, affiliation in AFFILIATION_OVERRIDES.items():
        db.execute(
            "UPDATE users SET affiliation = ? WHERE login = ? AND affiliation IS NULL",
            (affiliation, login),
        )

    db.commit()
    db.close()
    print(f"\nDatabase: {DB_PATH}")
    print("Edit affiliations:  sqlite3 gh-stats/contributions.db")
    print("  UPDATE users SET affiliation = 'CERN' WHERE login = '...';")
    print("  SELECT * FROM by_affiliation;")


if __name__ == "__main__":
    main()
