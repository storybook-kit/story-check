"""Releases of a book: what was published, exactly, and what a later one changed and why.

One JSON file for each release, `books/BOOK/releases/PRODUCT/N.json`, written once and never rewritten. A product is what a
buyer buys: the storybook, the comic, a print, a film. Two folders of one book may be the same product at two times.

A preview is what somebody was shown before there was anything to buy. It is kept as exactly, in `releases/PRODUCT/previews/`,
with a number of its own; no buyer has it, so no promise hangs on it and the gate does not hold it back.

A record holds the hashes of its files, not the files. Where they are kept outside this computer is written beside it, in
`releases/PRODUCT/copies/`, because a copy is often made after the record and may move, and the record itself never changes.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import os
from pathlib import Path

from . import records
from .book import sha256
from .findings import place_key
from .store import FORMAT, known, located, portable, series_of, write_json

KINDS = ("first", "correction", "new-edition")
CHANNELS = ("shelf", "print", "ebook", "shop", "film")
# a digital copy, a printed book and a film are bought apart, so one product never mixes them
SOLD_AS = {"shelf": "digital", "ebook": "digital", "shop": "digital", "print": "print", "film": "film"}
# what a copy holds: the pages, the published files, both, or something the record does not list, such as the art before lettering
HOLDS = ("all", "pages", "files", "other")
ISBN_RULE = ("ISBN Users' Manual, 6.2: a separate ISBN is assigned for significant changes to any part of a publication; "
             "corrected misprints, a new cover design and a new price keep it")
KDP_RULE = "KDP: a page count that changes by more than 10% needs a new edition (https://kdp.amazon.com/en_US/help/topic/G202176900)"


class ReleaseError(Exception):
    """The release cannot be recorded as asked."""


def folder(book, product):
    return book.folder / "releases" / product


def load(book, product):
    files = sorted(folder(book, product).glob("*.json"), key=lambda p: int(p.stem))
    return [_read(p) for p in files]


def _read(path):
    text = path.read_text()
    if not text.strip():
        # store.write_json claims a name this way on a disk without hard links
        raise ReleaseError(f"{path} is empty: it is being written, or was cut off while it was. If nothing is writing it, delete it and make the record again")
    try:
        data = json.loads(text)
    except ValueError as e:
        raise ReleaseError(f"{path} is damaged ({e}): put it back from a copy, a release is never written again") from None
    return known(data, path)


def previews(book, product):
    files = sorted((folder(book, product) / "previews").glob("*.json"), key=lambda p: int(p.stem))
    return [_read(p) for p in files]


def latest(book, product):
    """What a new edition is compared with: the last release or, before there is one, the last preview; None when there is neither."""
    done = load(book, product) or previews(book, product)
    return done[-1] if done else None


def product_of(edition):
    return edition.info.get("product", edition.kind)


def pages(edition):
    """Each page's file and hash, and the version of its picture record where there is one."""
    kept, out = records.load(edition), {}
    for page, path in sorted(edition.pages.items(), key=lambda kv: place_key(kv[0])):
        digest = sha256(path)
        version = next((r["version"] for r in reversed(kept.get(page, [])) if r["sha256"] == digest), None)
        out[page] = {"file": portable(path, series_of(edition.folder)), "sha256": digest, "version": version}
    return out


def differences(old, new):
    """Pages that were changed, added and removed from one release (or page list) to another.

    `text`: the story's text changed. `words`: the pictures whose balloons, captions and sounds changed, or None when that
    is not known, because one of the two was recorded before they were kept.
    """
    said, says = old.get("words"), new.get("words")
    a, b = old["pages"], new["pages"]
    return {"changed": [p for p in b if p in a and a[p]["sha256"] != b[p]["sha256"]], "added": [p for p in b if p not in a],
            "removed": [p for p in a if p not in b], "text": old.get("text_sha256") != new.get("text_sha256"),
            "words": sorted((at for at in {*said, *says} if said.get(at) != says.get(at)), key=place_key) if None not in (said, says) else None}


def words_note(diff):
    if diff["words"] is None:
        return "whether the words in the pictures changed is not known"
    # the tables are what is compared: a table may leave out words that are on a page
    return f"the words in the pictures changed in {', '.join(diff['words'])}" if diff["words"] else "the words the state tables give are the same"


def _isbn(value):
    digits = [c for c in value.upper() if c.isdigit() or c == "X"]
    if len(digits) != 13 or "X" in digits or sum(int(d) * (1, 3)[i % 2] for i, d in enumerate(digits)) % 10:
        raise ReleaseError(f"{value} is not a valid ISBN-13")
    return "".join(digits)


def _text_hash(book):
    return hashlib.sha256(book.text.encode()).hexdigest() if book.text else None


def draft(book, edition):
    words = {r["at"]: [r["words"]] if isinstance(r["words"], str) else list(r["words"]) for r in edition.pictures if r.get("words")}
    return {"pages": pages(edition), "text_sha256": _text_hash(book), "words": words}


def record(book, edition, *, kind, channel, date, approved_by, public_note, reason, files=(), isbn=None, outside_number=None, gate=(), past=False,
           findings=(), copies=()):
    """Write the next release. Refuses while the gate is closed, unless `past`: a book already out is recorded as it was."""
    if gate and not past:
        raise ReleaseError("the gate is closed:\n" + "\n".join(f"- {r}" for r in gate))
    if kind not in KINDS or channel not in CHANNELS:
        raise ReleaseError(f"kind is one of {', '.join(KINDS)}; channel is one of {', '.join(CHANNELS)}")
    if not approved_by.strip() or not public_note.strip() or not reason.strip():
        raise ReleaseError("a release needs who approved it, what changed for a buyer, and why")
    _check_places(book, copies)
    product = product_of(edition)
    before = load(book, product)
    if (kind == "first") != (not before):
        raise ReleaseError("only the first release of a product is `first`" if before else f"{product} has no release yet; its first is `first`")
    if before and SOLD_AS[before[0]["channel"]] != SOLD_AS[channel]:
        raise ReleaseError(f"{product} is sold as {SOLD_AS[before[0]['channel']]}; give the {SOLD_AS[channel]} one a product name of its own "
                           "([edition] product in state.toml)")
    isbn = _isbn(isbn) if isbn else None
    last = before[-1] if before else None
    shown = latest(book, product)       # the first release is compared with the last preview
    if last and isbn and kind == "new-edition" and isbn in [r["isbn"] for r in before]:
        raise ReleaseError(f"a new edition cannot keep ISBN {isbn}. {ISBN_RULE}")
    same = [r for r in before if r["channel"] == channel and r["isbn"]]
    if kind == "correction" and same and isbn != same[-1]["isbn"]:
        raise ReleaseError(f"a correction keeps ISBN {same[-1]['isbn']}. {ISBN_RULE}")
    rec = {"format": FORMAT, "book": book.id, "product": product, "number": len(before) + 1, "edition_folder": edition.id, "volume": edition.volume,
           "edition": (last["edition"] if last else 0) + (kind != "correction"), "kind": kind, "channel": channel,
           "date": str(_date(date)), "approved_by": approved_by, "isbn": isbn, "outside_number": outside_number,
           **draft(book, edition), "files": _published(files, book),
           "changes": differences(shown, draft(book, edition)) if shown else None,
           "public_note": public_note, "reason": reason,
           "findings": _kept(findings), "gate_was_closed": list(gate)}
    _write_new(folder(book, product) / f"{rec['number']}.json", rec, f"release {rec['number']} of {product}")
    _copies_of_new(book, rec, copies)
    return rec


def preview(book, edition, *, date, seen_by, public_note, reason, files=(), outside_number=None, gate=(), findings=(), copies=()):
    """Write down what somebody was shown before it could be bought."""
    if not seen_by.strip() or not public_note.strip() or not reason.strip():
        raise ReleaseError("a preview needs who saw it, what it was, and why it was shown or replaced")
    _check_places(book, copies)
    product = product_of(edition)
    before = previews(book, product)
    rec = {"format": FORMAT, "book": book.id, "product": product, "number": len(before) + 1, "edition_folder": edition.id, "volume": edition.volume,
           "kind": "preview", "date": str(_date(date)), "seen_by": seen_by, "outside_number": outside_number,
           **draft(book, edition), "files": _published(files, book), "changes": differences(before[-1], draft(book, edition)) if before else None,
           "public_note": public_note, "reason": reason, "findings": _kept(findings), "gate_was_closed": list(gate)}
    _write_new(folder(book, product) / "previews" / f"{rec['number']}.json", rec, f"preview {rec['number']} of {product}")
    _copies_of_new(book, rec, copies)
    return rec


def _copies_folder(book, rec):
    return folder(book, rec["product"]) / "copies" / f"{'preview' if rec['kind'] == 'preview' else 'release'}-{rec['number']}"


def copies(book, rec):
    """Where the files of a release or preview are kept outside this computer, oldest entry first."""
    out = []
    for path in sorted(_copies_folder(book, rec).glob("*.json")):
        entry = _read(path)
        if not isinstance(entry, dict) or not {"at", "holds", "note", "date"} <= entry.keys() or entry["holds"] not in HOLDS:
            raise ReleaseError(f"{path} is damaged: put it back from a copy, or delete it and write the place down again")
        out.append(entry)
    return sorted(out, key=lambda c: c["date"])


def add_copy(book, rec, *, at, date, holds="all", note=""):
    """Write down one more place where files of a release or preview are kept. The tool cannot look there: it keeps what it is told."""
    if holds not in HOLDS:
        raise ReleaseError(f"a copy holds one of {', '.join(HOLDS)}")
    if holds == "other" and not note.strip():
        raise ReleaseError("say in the note what is kept there")
    _check_places(book, [at])
    entry = {"format": FORMAT, "at": at, "holds": holds, "note": note, "date": str(_date(date))}
    # named after what it says, so that two computers that add a place each never take the same name; by the first format, so that names stay
    said = json.dumps({**entry, "format": 1}, sort_keys=True)
    name = f"{entry['date']}-{hashlib.sha256(said.encode()).hexdigest()[:10]}"
    _write_new(_copies_folder(book, rec) / f"{name}.json", entry, f"the copy at {at}")
    return copies(book, rec)


def not_copied(book, rec):
    """The parts of a release or preview, `pages` and `files`, that no copy outside this computer is written down for."""
    held = {c["holds"] for c in copies(book, rec)}
    return [part for part in ("pages", "files") if rec[part] and not held & {part, "all"}]


def _copies_of_new(book, rec, places):
    for place in places:
        try:
            add_copy(book, rec, at=place, date=rec["date"])
        except (OSError, ReleaseError) as e:
            raise ReleaseError(f"{'preview' if rec['kind'] == 'preview' else 'release'} {rec['number']} is recorded, but not its copy at {place} ({e}): do not record it again, "
                               "add the copy with `release copy`") from None


def _check_places(book, places):
    for place in places:
        if not place.strip():
            raise ReleaseError("say where the copy is kept")
        if "@" in place.partition("://")[2].partition("/")[0]:
            raise ReleaseError("a place is a name or an address, never one with a password in it")
        path = Path(place).expanduser()
        if path.exists() and path.stat().st_dev == book.folder.stat().st_dev:
            raise ReleaseError(f"{place} is on the same disk as the book, so it is lost together with it: name a place outside this computer")


def _published(files, book):
    if missing := [str(f) for f in files if not Path(f).is_file()]:
        raise ReleaseError(f"no such file: {', '.join(missing)}")
    return [{"file": portable(f, series_of(book.folder)), "sha256": sha256(f)} for f in files]


def _kept(findings):
    return [{k: f[k] for k in ("key", "at", "checker", "rule", "wrong", "status")} for f in findings]


def _write_new(path, rec, name):
    try:
        write_json(path, rec, new=True)
    except FileExistsError:
        raise ReleaseError(f"{name} is recorded already") from None


def _date(value):
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        raise ReleaseError(f"the date is {value!r}, not YYYY-MM-DD") from None


def problems(rec, series):
    """What keeps a release from being made again exactly: files that are gone or have changed. `series` is the series' folder."""
    out = []
    for entry in [*rec["pages"].values(), *rec["files"]]:
        path = located(entry["file"], series)
        if not path.is_file():
            out.append(f"{path} is gone")
        elif sha256(path) != entry["sha256"]:
            out.append(f"{path} has changed")
    return out


def access(rule, releases, bought):
    """The numbers of the releases a buyer of release `bought` may open.

    `later-free`: that edition and every later one of the same product. `bought-only`: that edition and its corrections.
    """
    numbers = [r["number"] for r in releases]
    if bought not in numbers:
        raise ReleaseError(f"there is no release {bought}")
    if rule == "later-free":
        return [n for n in numbers if n >= bought]
    if rule == "bought-only":
        edition = releases[numbers.index(bought)]["edition"]
        return [r["number"] for r in releases if r["number"] >= bought and r["edition"] == edition]
    raise ReleaseError("the series does not say what buyers of an earlier edition may open: set [releases] access in series.toml "
                       "to later-free or bought-only")


def case(old, new, findings, out, series):
    """An HTML page for the owner's decision, correction or new edition: every changed page, before and after, and why."""
    diff = differences(old, new)
    count = len(old["pages"]), len(new["pages"])
    e = html.escape
    rows = []
    for page in diff["changed"] + diff["added"] + diff["removed"]:
        cells = []
        for side in (old, new):
            entry = side["pages"].get(page)
            src = os.path.relpath(located(entry["file"], series), out.parent.resolve()) if entry else None
            cells.append(f'<td><img src="{e(src)}" alt=""></td>' if src else "<td>not in this one</td>")
        why = "".join(f"<li>{e(f['at'])}: {e(f['wrong'])}</li>" for f in findings if f["at"].split(" ")[0].split(".")[0] == page)
        rows.append(f"<h2>Page {e(page)}</h2><ul>{why}</ul><table><tr><th>before</th><th>after</th></tr><tr>{''.join(cells)}</tr></table>")
    share = abs(count[1] - count[0]) / count[0] if count[0] else 0
    facts = [f"{len(diff['changed'])} pages changed, {len(diff['added'])} added, {len(diff['removed'])} removed; the story's text {'changed' if diff['text'] else 'did not change'}; {words_note(diff)}.",
             ISBN_RULE + ".", KDP_RULE + f". Here: {count[0]} to {count[1]} pages, {share:.0%}."]
    out.write_text('<!doctype html><meta charset="utf-8"><title>Correction or new edition?</title><style>body{font:16px sans-serif;margin:2em;max-width:1200px}'
                   "img{width:100%}td,th{width:50%;vertical-align:top;text-align:left}table{width:100%}</style><h1>Correction or new edition?</h1>"
                   + "".join(f"<p>{e(f)}</p>" for f in facts) + "".join(rows))
    return diff
