# Project tracker

One place to see what ScholarPath has, what's in progress and what's left.

| File | What it is | Edited by |
| --- | --- | --- |
| `features.json` | Every feature: area, status, owner, priority, notes, ADR/PR refs, and the code `paths` it lives in | hand (Claude keeps it current) |
| `events.json` | Things git can't see: deploys, production migrations, incidents, decisions, data changes | hand |
| `template.html` | Dashboard page design | rarely |
| `build.py` | Merges the two JSON files with `git log` → `dashboard.html` | — |
| `dashboard.html` | **Open this in a browser.** Generated, not committed | generated |
| `artifact.html` | Same page, body only, for the claude.ai copy. Generated, not committed | generated |

## Open the dashboard

```bash
python3 project-tracker/build.py
open project-tracker/dashboard.html          # macOS
```

There's also a private copy on claude.ai (link in the chat / project memory),
republished by Claude after every change.

## What updates by itself

`build.py` reads git on every run, so without touching any JSON:

- every commit appears in the **Change log**, tagged with the features whose
  `paths` it touched;
- each feature shows its **last-changed date** and **commit count**.

To rebuild automatically after every commit, merge, pull and checkout:

```bash
sh scripts/install-tracker-hooks.sh          # once per clone
```

## What needs a hand edit

- A feature's `status` changes (`done`, `in_progress`, `pending`, `blocked`, `later`).
- A new feature is planned → add it to `features.json` (with `paths` once code exists).
- Something happens outside git (deploy, migration on production, outage,
  decision) → add an entry at the top of `events.json`.

Then run `python3 project-tracker/build.py` (`--check` validates the JSON and
that every `paths` entry exists).

## Status meanings

- **done**: shipped and working
- **in_progress**: being worked on now
- **pending**: planned next, not started (`owner`: `you` or `claude`; lower `priority` = sooner)
- **blocked**: waiting on something outside the code
- **later**: backlog / out of scope for now (not counted in the % done)
