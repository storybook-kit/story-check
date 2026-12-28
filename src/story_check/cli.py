"""The command line. Exit codes: 0 passed, 1 something is open, 2 could not run."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, bible as bibles, book as books, records, releases, script
from .eyes import EyesError
from .findings import DECLINED, OPEN, Ledger, ranked
from .review import READING, SEEING, Review, TextReview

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


def _reviews(b, args, targets):
    for book_id, only in targets:
        book = books.load(args.series, book_id)
        if only and only not in book.editions:
            raise books.BookError(f"{book_id} has no edition {only}")
        chosen = [only] if only else list(book.editions)
        yield book, only, [Review(b, book, book.editions[name], args.checker or SEEING, args.page) for name in chosen]


def cmd_run(args):
    b = bibles.load(args.series)
    report, due, spent = [], [], 0.0
    if args.target:
        targets = [_split(args.target)]
    else:
        targets = [(i, "") for i in books.ids(args.series)]
        report += [{"book": "", "edition": "", "status": OPEN, "key": f.key, **f.__dict__} for f in script.check_series(b)]
    for book, only, reviews in _reviews(b, args, targets):
        if book.text and not only:
            reviews = [TextReview(b, book, args.checker or READING), *reviews]
        for review in reviews:
            edition = review.edition.id if isinstance(review, Review) else ""
            name = f"{book.id}/{edition}".rstrip("/")
            if args.eyes:
                review.ask(lambda text: print(f"looking: {name} {text}", file=sys.stderr, flush=True))
                spent += review.eyes.spent
            due += [f"{name} {q.name}" for q in review.due()]
            report += [{"book": book.id, "edition": edition, **r} for r in review.update(not args.dry_run).with_status(OPEN)]
    if args.json:
        print(json.dumps({"findings": report, "due": due, "cost_usd": round(spent, 4)}, indent=1, ensure_ascii=False))
        return 1 if report else 0
    shown = None
    for rec in report:
        head = "/".join(x for x in (rec["book"], rec["edition"]) if x) or b.name
        if head != shown:
            print(f"\n{head}")
            shown = head
        print(line(rec))
    print(f"\n{len(report)} open: " + ", ".join(f"{sum(r['grade'] == g for r in report)} {LABEL[g]}" for g in LABEL))
    if args.eyes:
        print(f"This run's questions cost ${spent:.2f} at list price.")
    if due:
        print(f"Not looked at: {len(due)} questions are due (story-check plan lists them, run --eyes asks them).")
    return 1 if report else 0


def cmd_plan(args):
    b = bibles.load(args.series)
    targets = [_split(args.target)] if args.target else [(i, "") for i in books.ids(args.series)]
    due, costs = [], []
    for book, only, reviews in _reviews(b, args, targets):
        for review in ([TextReview(b, book, args.checker or READING)] if book.text and not only else []) + reviews:
            name = f"{book.id}/{review.edition.id if isinstance(review, Review) else ''}".rstrip("/")
            due += [f"{name} {q.name} ({len(q.images)} pictures)" for q in review.due()]
            costs += review.eyes.past_costs()
    for name in due:
        print(name)
    print(f"{len(due)} questions are due." + (f" Earlier ones cost ${sum(costs) / len(costs):.2f} each at list price." if costs and due else ""))
    return 0


def _one(args):
    """The bible, the book and the one edition a command is about."""
    b = bibles.load(args.series)
    book_id, name = _split(args.target)
    book = books.load(args.series, book_id)
    if name not in book.editions:
        raise books.BookError(f"name an edition of {book_id}: {', '.join(book.editions) or 'it has none'}")
    return b, book, book.editions[name]


def _closed(b, book, edition):
    reasons = Review(b, book, edition).closed_because()
    if book.text:
        reasons += [f"open in the text: {r['wrong']} (id {r['key']})" for r in TextReview(b, book).update().with_status(OPEN) if r["grade"] == "BREAKS"]
    return reasons


def cmd_gate(args):
    b, book, edition = _one(args)
    reasons = _closed(b, book, edition)
    if args.json:
        print(json.dumps({"open": not reasons, "reasons": reasons}, indent=1, ensure_ascii=False))
    else:
        print(f"{args.target} may be exported." if not reasons else f"{args.target} may not be exported:\n" + "\n".join(f"- {r}" for r in reasons))
    return 1 if reasons else 0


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


def cmd_record(args):
    b, book, edition = _one(args)
    made = json.loads(args.made.read_text()) if args.made else {}
    ledger = Ledger(edition.folder / "findings.json")
    for page in [args.page] if args.page else edition.pages:
        rec = records.write(b, book, edition, page, made, ledger.records.values())
        print(f"page {page}: version {rec['version']}" + (f", replaces version {rec['replaces']['version']}" if "replaces" in rec else ""))
    return 0


def cmd_find(args):
    b = bibles.load(args.series)
    editions = [e for i in books.ids(args.series) for e in books.load(args.series, i).editions.values()]
    found = records.find(b, editions, args.has or (), args.stage, args.sheet, args.stale, not args.all_versions)
    if args.json:
        print(json.dumps({"pictures": found}, indent=1, ensure_ascii=False))
    else:
        for r in found:
            print(f"{r['book']}/{r['edition']} page {r['page']} version {r['version']}")
        print(f"{len(found)} pictures")
    return 0


def _note(rec):
    return (f"{rec['book']} {rec['product']}, release {rec['number']} (edition {rec['edition']}, {rec['kind']}), {rec['date']}, {rec['channel']}\n"
            f"    for buyers: {rec['public_note']}\n    why: {rec['reason']}")


def cmd_release(args):
    if args.action == "record":
        b, book, edition = _one(args)
        ledger = Ledger(edition.folder / "findings.json")
        last = releases.load(book, releases.product_of(edition))
        repaired = []
        if last:
            before = book.editions.get(last[-1]["edition_folder"])
            repaired = [r for r in Ledger((before or edition).folder / "findings.json").records.values()]
        needed = {"--kind": args.kind, "--channel": args.channel, "--date": args.date, "--approved-by": args.approved_by, "--note": args.note, "--why": args.why}
        if missing := [k for k, v in needed.items() if not v]:
            raise ValueError(f"a release needs {', '.join(missing)}")
        rec = releases.record(book, edition, kind=args.kind, channel=args.channel, date=args.date, approved_by=args.approved_by, public_note=args.note,
                              reason=args.why, files=args.file or (), isbn=args.isbn, outside_number=args.outside_number, gate=_closed(b, book, edition),
                              past=args.past, findings=repaired or ledger.records.values())
        print(_note(rec))
        return 0
    if args.action == "case":
        b, book, edition = _one(args)
        done = releases.load(book, releases.product_of(edition))
        if not done or not args.out:
            raise ValueError("a case needs an earlier release to compare with, and --out FILE.html")
        before = book.editions.get(done[-1]["edition_folder"], edition)
        diff = releases.case(done[-1], releases.draft(book, edition), list(Ledger(before.folder / "findings.json").records.values()), args.out.resolve())
        print(f"{args.out}: {len(diff['changed'])} changed, {len(diff['added'])} added, {len(diff['removed'])} removed. "
              "Whether that is a correction or a new edition is the owner's decision.")
        return 0
    book_id, product = _split(args.target)
    book = books.load(args.series, book_id)
    done = releases.load(book, product)
    if not done:
        raise ValueError(f"{args.target} has no release")
    if args.action == "list":
        print(json.dumps(done, indent=1, ensure_ascii=False) if args.json else "\n".join(map(_note, done)))
        return 0
    if args.action == "check":
        bad = [f"release {r['number']}: {p}" for r in done for p in releases.problems(r)]
        print("\n".join(bad) or f"{len(done)} releases can be made again exactly.")
        return 1 if bad else 0
    if args.action == "compare":
        numbers = {r["number"]: r for r in done}
        if args.old not in numbers or args.new not in numbers:
            raise ValueError("compare needs --old N and --new N, both existing releases")
        print(json.dumps(releases.differences(numbers[args.old], numbers[args.new]), indent=1))
        return 0
    rule = bibles.load(args.series).series.get("releases", {}).get("access", "")
    print(json.dumps({"bought": args.bought, "may_open": releases.access(rule, done, args.bought)}))
    return 0


def parser():
    p = argparse.ArgumentParser(prog="story-check", description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("-s", "--series", type=Path, default=Path("."), help="the series' folder, which holds bible/ and books/ (default: here)")
    p.add_argument("--json", action="store_true", help="print JSON")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("bible", help="load the bible and name everything that is wrong with it").set_defaults(run=cmd_bible)
    r = sub.add_parser("run", help="check a book, one of its editions, or the whole series")
    r.add_argument("--dry-run", action="store_true", help="write no findings")
    r.add_argument("--eyes", action="store_true", help="ask an agent to look at every page that is due; costs money or usage")
    n = sub.add_parser("plan", help="list the questions run --eyes would ask; costs nothing")
    for x, act in ((r, cmd_run), (n, cmd_plan)):
        x.add_argument("target", nargs="?", help="BOOK or BOOK/EDITION; the whole series when left out")
        x.add_argument("--page", help="only this page (leaves the blind reader out, who needs them all)")
        x.add_argument("--checker", action="append", choices=SEEING + READING, help="only the questions of this checker; may be repeated")
        x.set_defaults(run=act)
    g = sub.add_parser("gate", help="exit 0 only when an edition may be exported: every page looked at, nothing that BREAKS open")
    g.add_argument("target")
    g.set_defaults(run=cmd_gate)
    c = sub.add_parser("record", help="write or complete the record of each page's present picture")
    c.add_argument("target")
    c.add_argument("--page", help="only this page")
    c.add_argument("--made", type=Path, help=f"a JSON file from the painter with any of: {', '.join(records.MADE)}")
    c.set_defaults(run=cmd_record)
    q = sub.add_parser("find", help="find pictures by what their records say")
    q.add_argument("--has", action="append", help="a character, prop, landmark or place; may be repeated")
    q.add_argument("--stage", help="CHARACTER:STAGE")
    q.add_argument("--sheet", help="made from this approved sheet")
    q.add_argument("--stale", action="store_true", help="made from a sheet that has been replaced since")
    q.add_argument("--all-versions", action="store_true", help="older versions too")
    q.set_defaults(run=cmd_find)
    e = sub.add_parser("release", help="record what was published, and compare, check or list it")
    e.add_argument("action", choices=("record", "case", "list", "check", "compare", "access"))
    e.add_argument("target", help="BOOK/EDITION for record and case, BOOK/PRODUCT for the others")
    e.add_argument("--kind", choices=releases.KINDS)
    e.add_argument("--channel", choices=releases.CHANNELS)
    e.add_argument("--date")
    e.add_argument("--approved-by")
    e.add_argument("--note", help="what changed, for a buyer")
    e.add_argument("--why", help="why, for us")
    e.add_argument("--file", action="append", type=Path, help="a published file; may be repeated")
    e.add_argument("--isbn")
    e.add_argument("--outside-number", help="the printer's or shop's own number")
    e.add_argument("--past", action="store_true", help="it is out already: record it although the gate is closed")
    e.add_argument("--out", type=Path, help="case: the HTML page to write")
    e.add_argument("--old", type=int)
    e.add_argument("--new", type=int)
    e.add_argument("--bought", type=int, help="access: the release a buyer bought")
    e.set_defaults(run=cmd_release)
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
    except (books.BookError, EyesError, releases.ReleaseError, KeyError, ValueError) as e:
        print(f"story-check: {e.args[0] if e.args else e}", file=sys.stderr)
    return 2
