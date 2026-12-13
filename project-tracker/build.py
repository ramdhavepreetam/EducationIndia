#!/usr/bin/env python3
"""
Build project-tracker/dashboard.html from features.json + events.json + git history.

    python3 project-tracker/build.py            # writes project-tracker/dashboard.html
    python3 project-tracker/build.py --check    # validate the JSON only

Git is read automatically: every commit is listed in the change log and linked
to the features whose `paths` it touched; each feature shows its last-changed
date and commit count. Only status, notes and non-git events need hand edits.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STATUSES = {"done", "in_progress", "pending", "blocked", "later"}
EVENT_TYPES = {"deploy", "migration", "incident", "decision", "data", "milestone"}
MAX_COMMITS = 150


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def load() -> tuple[dict, dict]:
    features = json.loads((HERE / "features.json").read_text(encoding="utf-8"))
    events = json.loads((HERE / "events.json").read_text(encoding="utf-8"))
    return features, events


def validate(features: dict, events: dict) -> list[str]:
    errs = []
    areas = {a["id"] for a in features["areas"]}
    ids = set()
    for f in features["features"]:
        if f["id"] in ids:
            errs.append(f"duplicate feature id {f['id']}")
        ids.add(f["id"])
        if f["status"] not in STATUSES:
            errs.append(f"{f['id']}: bad status {f['status']!r}")
        if f["area"] not in areas:
            errs.append(f"{f['id']}: unknown area {f['area']!r}")
        for p in f.get("paths", []):
            if not (ROOT / p).exists():
                errs.append(f"{f['id']}: path does not exist: {p}")
    for e in events["events"]:
        if e["type"] not in EVENT_TYPES:
            errs.append(f"event {e['title'][:40]!r}: bad type {e['type']!r}")
        for fid in e.get("features", []):
            if fid not in ids:
                errs.append(f"event {e['title'][:40]!r}: unknown feature {fid!r}")
        datetime.strptime(e["date"], "%Y-%m-%d")
    return errs


def commit_history() -> list[dict]:
    """All commits, newest first, with the files each touched (merges excluded from file lists)."""
    raw = git("log", "--name-only", "--no-renames", "--format=\x1e%h\x1f%cs\x1f%s")
    commits = []
    for chunk in raw.split("\x1e")[1:]:
        head, _, files = chunk.partition("\n")
        h, date, subject = head.split("\x1f")
        commits.append({"hash": h, "date": date, "subject": subject,
                        "files": [f for f in files.splitlines() if f.strip()]})
    return commits


def touches(path: str, prefixes: list[str]) -> bool:
    return any(path == p or path.startswith(p.rstrip("/") + "/") for p in prefixes)


def build() -> Path:
    features, events = load()
    errs = validate(features, events)
    if errs:
        sys.exit("tracker data has errors:\n  " + "\n  ".join(errs))

    commits = commit_history()
    for f in features["features"]:
        paths = f.get("paths", [])
        mine = [c for c in commits if paths and any(touches(p, paths) for p in c["files"])]
        f["commit_count"] = len(mine)
        f["last_changed"] = mine[0]["date"] if mine else None

    commit_rows = []
    for c in commits[:MAX_COMMITS]:
        fids = [f["id"] for f in features["features"]
                if f.get("paths") and any(touches(p, f["paths"]) for p in c["files"])]
        commit_rows.append({"hash": c["hash"], "date": c["date"], "subject": c["subject"], "features": fids})

    data = {
        "generated_at": datetime.now().strftime("%d %b %Y, %H:%M"),
        "git": {
            "branch": git("rev-parse", "--abbrev-ref", "HEAD").strip(),
            "head": git("rev-parse", "--short", "HEAD").strip(),
            "total_commits": len(commits),
        },
        "areas": features["areas"],
        "area_names": {a["id"]: a["name"] for a in features["areas"]},
        "features": features["features"],
        "events": events["events"],
        "commits": commit_rows,
    }
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    page = (HERE / "template.html").read_text(encoding="utf-8").replace("/*__DATA__*/", payload)
    # artifact.html: page body only (the claude.ai Artifact publisher adds the document shell).
    (HERE / "artifact.html").write_text(page, encoding="utf-8")
    # dashboard.html: full standalone document to open locally.
    out = HERE / "dashboard.html"
    out.write_text(
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
        "</head>\n<body>\n" + page + "\n</body>\n</html>\n",
        encoding="utf-8",
    )
    return out


if __name__ == "__main__":
    if "--check" in sys.argv:
        errs = validate(*load())
        print("OK" if not errs else "\n".join(errs))
        sys.exit(1 if errs else 0)
    print(f"wrote {build().relative_to(ROOT)}")
