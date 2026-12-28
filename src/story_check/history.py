"""A book's history the way its owner reads it, and whether a shop's or printer's own record names the same files.

Everything here is worked out from the records in `releases/`; nothing is written there.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import releases

TITLE = re.compile(r"^#\s+(.+?)\s*$", re.M)
FEW = 4        # so many files are named one by one
SHA256 = re.compile(r"[0-9a-f]{64}")


def title(bible, book):
    story = bible.stories.get(book.story, {})
    heading = TITLE.search(book.text)
    return book.info.get("title") or story.get("title") or (heading and heading[1]) or book.id


def products(book):
    """The products of a book that have a release or a preview."""
    root = book.folder / "releases"
    return sorted(p.name for p in root.glob("*") if p.is_dir() and (releases.load(book, p.name) or releases.previews(book, p.name)))


def entries(book, product):
    """Every release and preview of a product, the newest first, each with its copies and what is still missing."""
    kept = releases.previews(book, product) + releases.load(book, product)
    # on one day a preview comes before the release it led to
    kept.sort(key=lambda r: (r["date"], r["kind"] != "preview", r["number"]), reverse=True)
    return [{**r, "copies": releases.copies(book, r), "no_copy": releases.not_copied(book, r)} for r in kept]


def name(rec):
    if rec["kind"] == "preview":
        return f"Not yet for sale: preview {rec['number']}"
    if rec["kind"] == "correction":
        return f"Correction of edition {rec['edition']} (release {rec['number']})"
    return f"{'First edition' if rec['kind'] == 'first' else 'Edition ' + str(rec['edition'])} (release {rec['number']})"


def _changed(rec):
    diff = rec["changes"]
    if diff is None:
        return "nothing to compare with, it is the first on record"
    parts = [f"{what} {', '.join(diff[key])}" for key, what in (("changed", "changed:"), ("added", "added:"), ("removed", "removed:")) if diff[key]]
    if diff["text"]:
        parts.append("the story's text changed")
    return "; ".join(parts) or "no page"


def markdown(heading, by_product):
    out = [f"# {heading}: history", "", "Newest first. Made by `story-check release history`; do not edit."]
    for product, those in by_product.items():
        out += ["", f"## {product}"]
        for r in those:
            seen = r["kind"] == "preview"
            out += ["", f"### {r['date']}: {name(r)}", "", r["public_note"], "",
                    f"- **Why:** {r['reason']}",
                    f"- **Pages:** {_changed(r)}",
                    f"- **{'Seen by' if seen else 'Approved by'}:** {r['seen_by' if seen else 'approved_by']}"]
            if not seen:
                out.append(f"- **Sold as:** {r['channel']}" + (f", ISBN {r['isbn']}" if r["isbn"] else ""))
            if r["outside_number"]:
                out.append(f"- **Number outside:** {r['outside_number']}")
            if len(r["files"]) > FEW:
                out.append(f"- **Files:** {len(r['files'])}, {Path(r['files'][0]['file']).name} to {Path(r['files'][-1]['file']).name}; their sums are in the record")
            else:
                out += [f"- **File:** {Path(f['file']).name}, sha256 {f['sha256'][:12]}" for f in r["files"]]
            out += [f"- **Kept at:** {c['at']} ({', '.join(filter(None, (c['holds'], c['note'], c['date'])))})" for c in r["copies"]]
            if r["no_copy"]:
                out.append(f"- **NOT FINISHED:** no copy of the {' and '.join(r['no_copy'])} outside the computer is written down")
    return "\n".join(out) + "\n"


def outside(path):
    """The sums of the published files in a shop's or printer's own record: JSON with `files`, each with a `sha256`."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        found = {f["sha256"] for f in data["files"]}
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise releases.ReleaseError(f"{path} is no record of files with their sha256 ({type(e).__name__}: {e})") from None
    if not found or not all(isinstance(s, str) and SHA256.fullmatch(s) for s in found):
        raise releases.ReleaseError(f"{path} names no files, or a sum that is not a sha256")
    return found


def disagreements(those, paths):
    """What keeps a product's own records and an outside record from naming the same files. `those` newest first, `paths` oldest first.

    Each is {"file": the outside record, "kind": "unknown-files" or "older-than-newest", "says": the same in words}.
    """
    ours = [(name(r), {f["sha256"] for f in r["files"]}) for r in those]
    out, last = [], None
    for path in paths:
        theirs = outside(path)
        last = next((i for i, (_, files) in enumerate(ours) if files == theirs), None)
        if last is None:
            out.append({"file": str(path), "kind": "unknown-files",
                        "says": f"{path}: no release or preview here has exactly these files: {', '.join(sorted(s[:12] for s in theirs))}"})
    if last:
        out.append({"file": str(paths[-1]), "kind": "older-than-newest",
                    "says": f"{paths[-1]} names the files of an older one here ({ours[last][0]}); the newest here is {ours[0][0]}"})
    return out
