"""The command line. Exit codes: 0 passed, 1 something is open, 2 could not run."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, bible as bibles, book as books, script, state
from .findings import DECLINED, OPEN, Ledger, ranked

LABEL = {"BREAKS": "BREAKS THE STORY", "DISTRACTS": "DISTRACTS", "SMALL": "SMALL"}


def line(rec):
    where = f"page {rec['at']}" if rec["at"] else "book"
    parts = [f"{LABEL[rec['grade']]}  {where}  [{rec['checker']}{' ' + rec['rule'] if rec['rule'] else ''}]  {rec['wrong']}"]
    if rec["believes"]:
        parts.append(f"    a reader would believe: {rec['believes']}")
    if rec["repair"]:
        parts.append(f"    repair: {rec['repair']}")
    if rec.get("key"):
        parts.append(f"    id: {rec['key']}")
    return "\n".join(parts)


def _split(target):
    book, _, edition = target.partition("/")
    return book, edition


def cmd_bible(args):
    b = bibles.load(args.series)
    counts = {"characters": b.characters, "places": b.places, "props": b.props, "stories": b.stories, "rules": b.rules}
    if args.json:
        print(json.dumps({"name": b.name, **{k: len(v) for k, v in counts.items()}}))
    else:
        print(f"{b.name}: " + ", ".join(f"{len(v)} {k}" for k, v in counts.items()))
    return 0


def _run_book(b, book, only):
    """Run the checks that cost nothing. Text findings are kept with the book, picture findings with their edition."""
    results = {}
    if book.text and not only:
        story = b.stories.get(book.story)
        found = script.check_text(b, book) + (script.check_story(b, story) if story else [])
        results[""] = (Ledger(book.folder / "findings.json"), found, {("script", ""): "", ("series", ""): ""})
    for name, edition in book.editions.items():
        if only and name != only:
            continue
        found = state.check(b, edition)
        pages = {("state", row["at"].split(".")[0]): "" for row in edition.pictures}
        results[name] = (Ledger(edition.folder / "findings.json"), found, pages)
    if only and only not in results:
        raise books.BookError(f"{book.id} has no edition {only}")
    return results


def cmd_run(args):
    b = bibles.load(args.series)
    report, worst = [], 0
    if args.target:
        targets = [_split(args.target)]
    else:
        targets = [(i, "") for i in books.ids(args.series)]
        for f in script.check_series(b):
            report.append({"book": "", "edition": "", "status": OPEN, "key": f.key, **f.__dict__})
    for book_id, only in targets:
        book = books.load(args.series, book_id)
        for name, (ledger, found, covered) in _run_book(b, book, only).items():
            ledger.merge(found, covered)
            if not args.dry_run:
                ledger.save()
            report += [{"book": book_id, "edition": name, **r} for r in ledger.with_status(OPEN)]
    worst = 1 if report else 0
    if args.json:
        print(json.dumps({"findings": report}, indent=1, ensure_ascii=False))
        return worst
    shown = None
    for rec in report:
        head = "/".join(x for x in (rec["book"], rec["edition"]) if x) or b.name
        if head != shown:
            print(f"\n{head}")
            shown = head
        print(line(rec))
    print(f"\n{len(report)} open: " + ", ".join(f"{sum(r['grade'] == g for r in report)} {LABEL[g]}" for g in LABEL))
    return worst


def _ledger(args):
    book_id, name = _split(args.target)
    book = books.load(args.series, book_id)
    if name and name not in book.editions:
        raise books.BookError(f"{book_id} has no edition {name}")
    return Ledger((book.editions[name].folder if name else book.folder) / "findings.json")


def cmd_decline(args):
    ledger = _ledger(args)
    ledger.decline(args.id, args.by, args.reason)
    ledger.save()
    print(f"{args.id} declined by {args.by}: {args.reason}")
    return 0


def cmd_findings(args):
    ledger = _ledger(args)
    recs = ledger.with_status(args.status) if args.status != "all" else ranked(ledger.records.values())
    if args.json:
        print(json.dumps({"findings": recs}, indent=1, ensure_ascii=False))
        return 0
    for rec in recs:
        print(line(rec))
        if rec["status"] == DECLINED:
            print(f"    declined by {rec['declined']['by']}, {rec['declined']['date']}: {rec['declined']['reason']}")
    print(f"{len(recs)} {args.status}")
    return 0


def parser():
    p = argparse.ArgumentParser(prog="story-check", description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("-s", "--series", type=Path, default=Path("."), help="the series' folder, which holds bible/ and books/ (default: here)")
    p.add_argument("--json", action="store_true", help="print JSON")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("bible", help="load the bible and name everything that is wrong with it").set_defaults(run=cmd_bible)
    r = sub.add_parser("run", help="check a book, one of its editions, or the whole series")
    r.add_argument("target", nargs="?", help="BOOK or BOOK/EDITION; the whole series when left out")
    r.add_argument("--dry-run", action="store_true", help="write nothing")
    r.set_defaults(run=cmd_run)
    f = sub.add_parser("findings", help="list the findings kept for a book or an edition")
    f.add_argument("target")
    f.add_argument("--status", choices=("open", "repaired", "declined", "all"), default="open")
    f.set_defaults(run=cmd_findings)
    d = sub.add_parser("decline", help="close a finding without a repair")
    d.add_argument("target")
    d.add_argument("id")
    d.add_argument("--by", required=True)
    d.add_argument("--reason", required=True)
    d.set_defaults(run=cmd_decline)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return args.run(args)
    except bibles.BibleError as e:
        for problem in e.problems:
            print(f"bible: {problem}", file=sys.stderr)
    except (books.BookError, KeyError, ValueError) as e:
        print(f"story-check: {e.args[0] if e.args else e}", file=sys.stderr)
    return 2
