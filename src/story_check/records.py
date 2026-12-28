"""A record for every picture: what it is, when and where in the story, what is in it, how it was made, how it was checked.

One JSON file for each version of a page, `pictures/<page>.v<N>.json`. A new image makes a new version; an old record is
only ever completed, never replaced. What the painter knows (tool, model, prompt, references, sheets, edits, date, rights,
why it replaces the last one) comes in as `made`; its references and sheets are named from the series' folder, as they are kept.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .book import sha256
from .findings import page_of, place_key
from .store import FORMAT, known, located, portable, series_of, write_json

MADE = ("tool", "model", "prompt", "references", "sheets", "edits", "date", "rights", "why")
FILE = re.compile(r"^(?P<page>.+)\.v(?P<n>\d+)\.json$")


def load(edition):
    """Every record of an edition, {page: [oldest, ..., newest]}."""
    out = {}
    for path in (edition.folder / "pictures").glob("*.json"):
        if FILE.match(path.name):
            rec = known(json.loads(path.read_text()), path)
            out.setdefault(rec["page"], []).append(rec)
    return {page: sorted(recs, key=lambda r: r["version"]) for page, recs in sorted(out.items(), key=lambda kv: place_key(kv[0]))}


def _files(paths, series):
    out = []
    for name in paths or []:
        path = located(name, series)
        if not path.is_file():
            raise ValueError(f"{name}: no such file in {series}, so its hash cannot be kept")
        out.append({"file": portable(path, series), "sha256": sha256(path)})
    return out


def write(bible, book, edition, page, made=None, findings=()):
    """Write or complete the record of the page's present picture, and return it."""
    if page not in edition.pages:
        raise ValueError(f"page {page} has no picture file")
    made = dict(made or {})
    unknown = set(made) - set(MADE)
    if unknown:
        raise ValueError(f"unknown in made: {', '.join(sorted(unknown))}; known are {', '.join(MADE)}")
    for key in ("references", "sheets"):
        if key in made:
            made[key] = _files(made[key], series_of(edition.folder))
    story = bible.stories.get(book.story, {})
    digest = sha256(edition.pages[page])
    before = load(edition).get(page, [])
    same = before[-1] if before and before[-1]["sha256"] == digest else None
    rows = [r for r in edition.pictures if page_of(r["at"]) == page]
    rec = {"format": FORMAT, "page": page, "version": same["version"] if same else len(before) + 1, "series": bible.name, "book": book.id, "edition": edition.id,
           "kind": edition.kind, "file": str(edition.pages[page].name), "sha256": digest,
           "world": {"date": story.get("date"), "season": story.get("season"), "home": story.get("home"), "stages": story.get("stage", {}),
                     "volume": story.get("volume")},
           "pictures": rows,
           "made": {**(same or {}).get("made", {}), **made},
           "checked": [{k: f[k] for k in ("key", "at", "checker", "rule", "grade", "status", "last_seen")} for f in findings if page_of(f["at"]) == page]}
    if before and not same:
        rec["replaces"] = {"version": before[-1]["version"], "sha256": before[-1]["sha256"], "why": made.get("why", "")}
    elif same and "replaces" in same:
        rec["replaces"] = same["replaces"]
    write_json(edition.folder / "pictures" / f"{page}.v{rec['version']}.json", rec)
    return rec


def _mentions(rec, name):
    """Whether a record's rows name a character, prop, landmark or place."""
    if name in rec["world"]["stages"] or name == rec["world"]["home"]:
        return True
    for row in rec["pictures"]:
        parts = [row, *row.get("moment", [])]
        if any(name in p.get("who", {}) or name in p.get("props", {}) or name in (p.get("place"), p.get("beside")) for p in parts):
            return True
        if any(name in (a, b) for a, _, b, *_ in row.get("show", [])):
            return True
    return False


def find(bible, editions, has=(), stage=None, sheet=None, stale=False, newest=True):
    """Records that show every name in `has`, with a character at `stage` ("nib:small"), or made from a sheet, named by its file name or from the series' folder.

    `stale` keeps those made from an approved sheet that has been replaced since: its hash is no longer the file's.
    """
    out = []
    for edition in editions:
        for recs in load(edition).values():
            for rec in recs[-1:] if newest else recs:
                if not all(_mentions(rec, n) for n in has):
                    continue
                if stage:
                    who, _, name = stage.partition(":")
                    if rec["world"]["stages"].get(who) != name:
                        continue
                sheets = rec["made"].get("sheets", [])
                if sheet and not any(str(sheet) in (s["file"], Path(s["file"]).name) for s in sheets):
                    continue
                if stale and not any(_replaced(edition, s) for s in sheets):
                    continue
                out.append(rec)
    return out


def _replaced(edition, sheet):
    path = located(sheet["file"], series_of(edition.folder))
    return not path.is_file() or sha256(path) != sheet["sha256"]
