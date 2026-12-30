"""The command line. Exit codes: 0 passed, 1 something is open, 2 could not run."""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import __version__, bible as bibles, book as books, fresh, hand, history, records, releases, script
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
    if rec.get("decided"):
        parts.append(f"    decided by {rec['decided']['by']}, {rec['decided']['date']}: {rec['decided']['repair']}")
    if rec.get("regraded"):
        parts.append(f"    graded by {rec['regraded']['by']}, {rec['regraded']['date']}: {rec['regraded']['reason']}")
    if rec.get("key"):
        parts.append(f"    id: {rec['key']}")
    return "\n".join(parts)


def left_alone(rec, named=False):
    """One line for somebody who only wants to know what is still there, why, and who decided that."""
    where = (f"Page {rec['at']}" if rec["at"] else "The book") + (f" of {rec['edition']}" if named and rec["edition"] else "")
    wrong = rec["wrong"].rstrip(". ")
    if rec["status"] == DECLINED:
        why = f"Left by {rec['declined']['by']}, {rec['declined']['date']}: {rec['declined']['reason']}"
    elif rec.get("decided"):
        why = f"Not mended yet. {rec['decided']['by']} decided, {rec['decided']['date']}: {rec['decided']['repair']}"
    else:
        why = "Open: nobody has decided about it."
    graded = f" Graded by {rec['regraded']['by']}: {rec['regraded']['reason'].rstrip('. ')}." if rec.get("regraded") else ""
    return f"- {where} ({LABEL[rec['grade']]}): {wrong}.{graded} {why}"


def _print_left(recs):
    print("\nLeft alone" + ("" if recs else ": nothing"))
    named = len({r["edition"] for r in recs if r["edition"]}) > 1
    for rec in recs:
        print(left_alone(rec, named))


def _split(target):
    book, _, edition = target.partition("/")
    return book, edition


def cmd_bible(args):
    if args.same_as:
        differ = bibles.differ_from(args.series, args.same_as)
        if args.json:
            print(json.dumps({"same_as": args.same_as, "same": not differ, "differ": [{"file": f, "state": st} for f, st in differ]}))
        elif differ:
            word = {"changed": "changed", "missing": f"only at {args.same_as}", "extra": f"not at {args.same_as}"}
            print(f"bible/ differs from {args.same_as} in {len(differ)} file(s):")
            for f, st in differ:
                print(f"  {f}: {word[st]}")
        else:
            print(f"bible/ is the same as {args.same_as}")
        return 1 if differ else 0
    b = bibles.load(args.series)
    counts = {"characters": b.characters, "places": b.places, "props": b.props, "stories": b.stories, "rules": b.rules}
    if args.json:
        print(json.dumps({"name": b.name, **{k: len(v) for k, v in counts.items()}}))
    else:
        print(f"{b.name}: " + ", ".join(f"{len(v)} {k}" for k, v in counts.items()))
    return 0


def _records(book, edition, recs):
    """Kept findings with the book and edition they belong to; "" is the book's text."""
    return [{"book": book.id, "edition": edition, **r} for r in recs]


def _worded_before(names):
    """What to say of answers that were graded before the marks were worded as they are now."""
    return f"Graded by an earlier wording: {', '.join(names)}. run --eyes --again --checker reader asks again, at a cost." if names else ""


def _reviews(b, args, targets):
    for book_id, only in targets:
        book = books.load(args.series, book_id)
        if only and only not in book.editions:
            raise books.BookError(f"{book_id} has no edition {only}")
        if only and book.editions[only].retired:
            raise books.BookError(f"{book_id}/{only} is retired: {book.editions[only].retired['reason']}")
        chosen = [only] if only else [name for name in book.editions if not book.editions[name].retired]
        yield book, only, [Review(b, book, book.editions[name], args.checker or SEEING, args.page) for name in chosen]


def cmd_run(args):
    b = bibles.load(args.series)
    if args.again and not args.eyes:
        raise ValueError("--again needs --eyes")
    report, left, due, before, spent, failed, blind = [], [], [], [], 0.0, [], []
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
                try:
                    failed += [f"{name} {w}" for w in review.ask(lambda text: print(f"looking: {name} {text}", file=sys.stderr, flush=True), args.again)]
                except EyesError as e:
                    failed.append(f"{name}: {e}")
                    args.eyes = False       # the agent itself does not work: the next question would fail too
                spent += review.eyes.spent
            due += [f"{name} {q.name}" for q in review.due()]
            before += [f"{name} {q.name}" for q in review.worded_before()]
            ledger = review.update(not args.dry_run)
            report += _records(book, edition, ledger.with_status(OPEN))
            left += _records(book, edition, ledger.left())
            if edition and review.edition.pages:
                blind += [f"{name}: {text}" for text in review.nobody_looked() + hand.of_edition(b.root, review.edition)[1]]
        if not only:
            blind += [f"{book.id}/{name}: it is retired" for name, edition in book.editions.items() if edition.retired]
        if only:
            # a finished book carries its text too: what was last found in it belongs on the same list
            left += _records(book, "", Ledger(book.folder / "findings.json").left())
    if args.json:
        out = {"findings": report, **({"left": ranked(left)} if args.target else {}), "due": due, "worded_before": before, "nobody_looked": blind, "failed": failed, "cost_usd": round(spent, 4)}
        print(json.dumps(out, indent=1, ensure_ascii=False))
        return 2 if failed else 1 if report else 0
    shown = None
    for rec in report:
        head = "/".join(x for x in (rec["book"], rec["edition"]) if x) or b.name
        if head != shown:
            print(f"\n{head}")
            shown = head
        print(line(rec))
    print(f"\n{len(report)} open: " + ", ".join(f"{sum(r['grade'] == g for r in report)} {LABEL[g]}" for g in LABEL))
    if args.eyes or failed:
        print(f"This run's questions cost ${spent:.2f} at list price.")
    if due:
        print(f"Not looked at: {len(due)} questions are due (story-check plan lists them, run --eyes asks them).")
    if before:
        print(_worded_before(before))
    if blind:
        print("\nNOBODY LOOKED AT\n" + "\n".join(f"- {text}" for text in blind))
    if args.target:
        _print_left(ranked(left))
    for text in failed:
        print(f"story-check: no usable answer: {text}", file=sys.stderr)
    return 2 if failed else 1 if report else 0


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
    if edition.retired:
        return [f"it is retired: {edition.retired['reason']} ({edition.retired['by']}, {edition.retired['date']})"]
    reasons = Review(b, book, edition).closed_because() + fresh.closed_because(edition)
    reasons += hand.closed_because(hand.of_edition(b.root, edition)[0].values())
    if book.text:
        reasons += [f"open in the text: {r['wrong']} (id {r['key']})" for r in TextReview(b, book).update().with_status(OPEN) if r["grade"] == "BREAKS"]
    return reasons


def cmd_fresh(args):
    """Show pictures to people who know nothing, and print what they said in their own words."""
    if bool(args.target) == bool(args.pictures) or bool(args.pictures) != bool(args.keep) or args.at_once < 1:
        raise ValueError("name BOOK/EDITION, or --pictures with --keep FOLDER; --at-once is 1 or more")
    if args.target and (args.book or args.dummy or args.shown):
        raise ValueError("--book, --dummy and --shown go with --pictures; an edition says `dummy = true` and `shown = \"…\"` in its state.toml")
    if args.shown and not (args.book or args.dummy):
        raise ValueError("--shown is told to whoever sees the whole, so it goes with --book or --dummy")
    if args.target:
        _, _, edition = _one(args)
        if edition.retired:
            raise ValueError(f"{args.target} is retired: {edition.retired['reason']}")
        look, name = fresh.of_edition(edition), args.target
    else:
        for path in args.pictures:
            if not path.is_file():
                raise ValueError(f"{path}: no such file")
        pages = {path.stem: path for path in args.pictures}
        if len(pages) < len(args.pictures):
            raise ValueError("two pictures have the same name")
        look, name = fresh.Fresh(args.keep, pages, args.dummy, args.shown, book=args.book), str(args.keep)
    failed = []
    if args.eyes:
        failed = look.ask(lambda text: print(f"looking: {name} {text}", file=sys.stderr, flush=True), args.at_once)
    due, remarks = look.due(), look.remarks()
    several = [r for r in remarks or [] if fresh.blocks(r)]
    if args.json:
        print(json.dumps({"due": [q.name for q in due], "remarks": remarks and [{**r, "verdict": fresh.verdict(r)} for r in remarks], "nobody_looked": look.unseen(), "failed": failed, "cost_usd": round(look.eyes.spent, 4)}, indent=1, ensure_ascii=False))
    else:
        if remarks is None:
            print(f"{len(due)} questions are due" + ("." if args.eyes else "; --eyes asks them, and what follows from them."))
        else:
            one_place = [r for r in remarks if not r["overall"]]
            for title, some in (("ABOUT THE WHOLE, whoever said it", [r for r in remarks if r["overall"]]),
                                ("TWO OR MORE WANT IT MENDED, each alone, and one of them saw it whole: this blocks", [r for r in one_place if fresh.blocks(r)]),
                                ("TWO OR MORE WANT IT MENDED who saw only pieces cut out: to be tried once", [r for r in one_place if fresh.try_once(r)]),
                                ("TWO SAID IT, or one wants it mended: goes along with the finished book", [r for r in one_place if fresh.goes_along(r)])):
                print(f"\n{title} ({len(some)})")
                for r in some:
                    print(f"- {', '.join(r['pages']) or 'all'}: {r['what']}" + (" (this blocks)" if r["overall"] and fresh.blocks(r) else ""))
                    for s in r["said"]:
                        print(("    wants it mended, who saw " if s["must"] else "    who saw ") + f"{s['saw']}: {s['words']}")
            print(f"\n{sum(not (fresh.blocks(r) or fresh.try_once(r) or fresh.goes_along(r)) for r in one_place)} more, each said by one who can live with it, are in --json.")
        print("\nNOBODY COULD HAVE SEEN")
        for text in look.unseen():
            print(f"- {text}")
        if args.eyes:
            print(f"\nThis run's questions cost ${look.eyes.spent:.2f} at list price.")
    for text in failed:
        print(f"story-check: no usable answer: {text}", file=sys.stderr)
    return 2 if failed else 1 if several or due else 0


def cmd_hand(args):
    """Whether a character is one drawing from page to page and from book to book."""
    if bool(args.target) == bool(args.from_book) or (args.from_book and not (args.keep and args.character)) or args.at_once < 1:
        raise ValueError("name BOOK/EDITION, or --character with --from-book NAME PICTURES… and --keep FOLDER")
    blind = []
    if args.target:
        b, _, edition = _one(args)
        hands, blind = hand.of_edition(b.root, edition)
        if args.eyes and any(h.due() for h in hands.values()):
            hand.make_pieces(b.root, edition)
    else:
        pictures = []
        for name, *files in args.from_book:
            if not files or not all(Path(f).is_file() for f in files):
                raise ValueError(f"--from-book {name} needs its pictures, and each must exist")
            pictures += hand.spread([hand.Picture(name, Path(f).stem, Path(f), books.sha256(f)) for f in files])
        hands = {args.character: hand.Hand(args.keep, args.character, pictures)}
    failed = []
    if args.eyes:
        due = [h for h in hands.values() if h.due()]
        for h in due:
            print(f"looking: {h.character}, {len(h.pictures)} pictures", file=sys.stderr, flush=True)
        with ThreadPoolExecutor(args.at_once) as pool:
            failed = [text for some in pool.map(lambda h: h.ask(), due) for text in some]
    results, spent = {name: h.result() for name, h in hands.items()}, sum(h.eyes.spent for h in hands.values())
    if args.json:
        print(json.dumps({"characters": results, "nobody_looked": [*blind, *hand.LIMITS], "failed": failed, "cost_usd": round(spent, 4)}, indent=1, ensure_ascii=False))
    else:
        says = {"one-hand": "one hand: every viewer was told of several illustrators, and contradicted",
                "seams": "comes apart: the viewers, each alone, cut at the same places", "unclear": "unclear: no two viewers found the same seams"}
        for name, r in results.items():
            print(f"\n{name}: " + (says[r["verdict"]] if not r["due"] else "not looked at yet" + ("" if args.eyes else "; --eyes asks two viewers")))
            for i, v in enumerate(r.get("viewers", []), 1):
                print(f"  viewer {i}, {v['sure']} % sure:")
                for pile in v["piles"]:
                    print(f"    - {', '.join(pile['pictures'])}: {pile['why']}")
        print("\nNOBODY COULD HAVE SEEN\n" + "\n".join(f"- {text}" for text in [*blind, *hand.LIMITS]))
        if args.eyes:
            print(f"\nThis run's questions cost ${spent:.2f} at list price.")
    for text in failed:
        print(f"story-check: no usable answer: {text}", file=sys.stderr)
    return 2 if failed else 1 if any(r["due"] or r["verdict"] == "seams" for r in results.values()) else 0


def cmd_retire(args):
    _, _, edition = _one(args)
    if edition.retired and Ledger(edition.folder / "findings.json").with_status(DECLINED) == []:
        raise ValueError(f"{args.target} is retired already: {edition.retired['reason']}")
    if not edition.retired:                     # else an earlier try stopped before the findings were opened; who retired it stays
        edition.retire(args.by, args.reason)
    ledger = Ledger(edition.folder / "findings.json")
    n = ledger.withdraw()
    ledger.save()
    print(f"{args.target} is retired: {edition.retired['reason']} {n} findings that had been declined are open again; nothing was deleted.")
    return 0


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


def cmd_decide(args):
    ledger = _ledger(args)
    ledger.decide(args.id, args.by, args.repair)
    ledger.save()
    print(f"{args.id} stays open until this is done: {args.repair}")
    return 0


def cmd_seen(args):
    ledger = _ledger(args)
    ledger.seen(args.id, args.by, args.what)
    ledger.save()
    was = ledger.records[args.id].get("was_declined")
    print(f"{args.id} repaired, seen by {args.by}: {args.what}" + (f" It had been declined by {was['by']}, {was['date']}: {was['reason']}" if was else ""))
    return 0


def cmd_grade(args):
    ledger = _ledger(args)
    ledger.regrade(args.id, args.by, args.grade, args.reason)
    ledger.save()
    print(f"{args.id} is {LABEL[args.grade]}, graded by {args.by}: {args.reason}")
    return 0


def cmd_left(args):
    """The findings as they are kept, of the book's text and of one edition or all; nothing is checked again."""
    book_id, only = _split(args.target)
    book = books.load(args.series, book_id)
    if only and only not in book.editions:
        raise books.BookError(f"{book_id} has no edition {only}")
    recs = _records(book, "", Ledger(book.folder / "findings.json").left())
    for name in [only] if only else book.editions:
        recs += _records(book, name, Ledger(book.editions[name].folder / "findings.json").left())
    recs = ranked(recs)
    if args.json:
        print(json.dumps({"left": recs}, indent=1, ensure_ascii=False))
    else:
        _print_left(recs)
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


def _made(path):
    try:
        made = json.loads(path.read_text())
    except OSError as e:
        raise ValueError(f"--made {path}: {e.strerror}") from None
    except ValueError as e:
        raise ValueError(f"--made {path}: not JSON: {e}") from None
    if not isinstance(made, dict):
        raise ValueError(f"--made {path}: not an object with any of {', '.join(records.MADE)}")
    return made


def cmd_record(args):
    b, book, edition = _one(args)
    made = _made(args.made) if args.made else {}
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
    if rec["kind"] == "preview":
        return (f"{rec['book']} {rec['product']}, preview {rec['number']}, {rec['date']}, seen by {rec['seen_by']}\n"
                f"    what: {rec['public_note']}\n    why: {rec['reason']}")
    return (f"{rec['book']} {rec['product']}, release {rec['number']} (edition {rec['edition']}, {rec['kind']}), {rec['date']}, {rec['channel']}\n"
            f"    for buyers: {rec['public_note']}\n    why: {rec['reason']}")


def _copies_note(book, rec):
    out = [f"kept at: {c['at']} ({', '.join(filter(None, (c['holds'], c['note'], c['date'])))})" for c in releases.copies(book, rec)]
    if missing := releases.not_copied(book, rec):
        out.append(_no_copy(missing))
    return "".join(f"\n    {line}" for line in out)


def _no_copy(parts):
    return f"no copy of the {' and '.join(parts)} outside this computer is written down (release copy)"


def _say(args, data, text):
    print(json.dumps(data, indent=1, ensure_ascii=False) if args.json else text)


def _released(args):
    """The book, and every release of the product a command is about."""
    book_id, product = _split(args.target)
    book = books.load(args.series, book_id)
    done = releases.load(book, product)
    if not done:
        raise ValueError(f"{args.target} has no release")
    return book, done


def _kept(args):
    """The book, and every release and preview of the product a command is about."""
    book_id, product = _split(args.target)
    book = books.load(args.series, book_id)
    done, shown = releases.load(book, product), releases.previews(book, product)
    if not done and not shown:
        raise ValueError(f"{args.target} has no release and no preview")
    return book, done, shown


def cmd_release_preview(args):
    b, book, edition = _one(args)
    rec = releases.preview(book, edition, date=args.date, seen_by=args.seen_by, public_note=args.note, reason=args.why, files=args.file or (),
                           outside_number=args.outside_number, gate=_closed(b, book, edition),
                           findings=Ledger(edition.folder / "findings.json").records.values(), copies=args.copy or ())
    _say(args, {**rec, "copies": releases.copies(book, rec)}, _note(rec) + _copies_note(book, rec))
    return 0


def cmd_release_record(args):
    b, book, edition = _one(args)
    last = releases.latest(book, releases.product_of(edition))
    # what this release repairs was found in the edition before it
    before = book.editions.get(last["edition_folder"], edition) if last else edition
    found = Ledger(before.folder / "findings.json").records or Ledger(edition.folder / "findings.json").records
    rec = releases.record(book, edition, kind=args.kind, channel=args.channel, date=args.date, approved_by=args.approved_by, public_note=args.note,
                          reason=args.why, files=args.file or (), isbn=args.isbn, outside_number=args.outside_number, gate=_closed(b, book, edition),
                          past=args.past, findings=found.values(), copies=args.copy or ())
    _say(args, {**rec, "copies": releases.copies(book, rec)}, _note(rec) + _copies_note(book, rec))
    return 0


def cmd_release_case(args):
    _, book, edition = _one(args)
    last = releases.latest(book, releases.product_of(edition))
    if not last:
        raise ValueError(f"{args.target} has no earlier release or preview to compare with")
    before = book.editions.get(last["edition_folder"], edition)
    diff = releases.case(last, releases.draft(book, edition), list(Ledger(before.folder / "findings.json").records.values()), args.out, args.series)
    _say(args, diff, f"{args.out}: {len(diff['changed'])} changed, {len(diff['added'])} added, {len(diff['removed'])} removed. "
         "Whether that is a correction or a new edition is the owner's decision.")
    return 0


def cmd_release_list(args):
    book, done, shown = _kept(args)
    with_copies = [[{**r, "copies": releases.copies(book, r)} for r in those] for those in (done, shown)]
    _say(args, {"releases": with_copies[0], "previews": with_copies[1]}, "\n".join(_note(r) + _copies_note(book, r) for r in shown + done))
    return 0


def cmd_release_copy(args):
    book, done, shown = _kept(args)
    what, those, number = ("release", done, args.release) if args.release is not None else ("preview", shown, args.preview)
    rec = next((r for r in those if r["number"] == number), None)
    if not rec:
        raise ValueError(f"{args.target} has no {what} {number}")
    kept = releases.add_copy(book, rec, at=args.at, date=args.date, holds=args.holds, note=args.note)
    _say(args, {**rec, "copies": kept}, _note(rec) + _copies_note(book, rec))
    return 0


def cmd_release_check(args):
    book, done, shown = _kept(args)
    bad, gone = ({r["number"]: found for r in those if (found := releases.problems(r, args.series))} for those in (done, shown))
    bare, bare_shown = ({r["number"]: parts for r in those if (parts := releases.not_copied(book, r))} for those in (done, shown))
    lines = [f"{what} {n}: {p}" for what, those in (("release", bad), ("preview", gone)) for n, found in those.items() for p in found]
    lines += [f"{what} {n}: {_no_copy(parts)}" for what, those in (("release", bare), ("preview", bare_shown)) for n, parts in those.items()]
    _say(args, {"checked": len(done), "problems": bad, "previews_checked": len(shown), "preview_problems": gone,
                "no_copy": bare, "previews_no_copy": bare_shown},
         "\n".join(lines) or f"{len(done)} releases and {len(shown)} previews can be made again exactly, and each names a copy outside this computer.")
    return 1 if lines else 0


def cmd_release_history(args):
    book_id, _, product = args.target.partition("/")
    b, book = bibles.load(args.series), books.load(args.series, book_id)
    found = {p: history.entries(book, p) for p in history.products(book) if product in ("", p)}
    if not found:
        raise ValueError(f"{args.target} has no release and no preview")
    heading = history.title(b, book)
    text = history.markdown(heading, found)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    _say(args, {"title": heading, "products": found, "out": str(args.out) if args.out else None}, f"{args.out} is written." if args.out else text.rstrip("\n"))
    return 0


def cmd_release_agree(args):
    book, _, _ = _kept(args)
    those = history.entries(book, _split(args.target)[1])
    wrong = history.disagreements(those, args.record)
    _say(args, {"agree": not wrong, "problems": wrong}, "\n".join(p["says"] for p in wrong) or f"The same files as {history.name(those[0])}.")
    return 1 if wrong else 0


def cmd_release_compare(args):
    _, done = _released(args)
    numbers = {r["number"]: r for r in done}
    for n in (args.old, args.new):
        if n not in numbers:
            raise ValueError(f"{args.target} has no release {n}")
    diff = releases.differences(numbers[args.old], numbers[args.new])
    _say(args, diff, "\n".join(f"{k}: {', '.join(diff[k]) or 'none'}" for k in ("changed", "added", "removed")) + f"\ntext: {'changed' if diff['text'] else 'the same'}\n{releases.words_note(diff)}")
    return 0


def cmd_release_access(args):
    _, done = _released(args)
    rule = bibles.load(args.series).series.get("releases", {}).get("access", "")
    may = releases.access(rule, done, args.bought)
    _say(args, {"bought": args.bought, "may_open": may}, f"A buyer of release {args.bought} may open: {', '.join(map(str, may))}")
    return 0


def _release_parsers(parent):
    sub = parent.add_subparsers(dest="action", required=True)

    def add(name, run, help, target):
        x = sub.add_parser(name, help=help)
        x.add_argument("target", metavar=target)
        x.set_defaults(run=run)
        return x

    r = add("record", cmd_release_record, "write down a release; refused while the gate is closed", "BOOK/EDITION")
    r.add_argument("--kind", choices=releases.KINDS, required=True)
    r.add_argument("--channel", choices=releases.CHANNELS, required=True)
    r.add_argument("--date", required=True, help="YYYY-MM-DD")
    r.add_argument("--approved-by", required=True)
    r.add_argument("--note", required=True, help="what changed, for a buyer")
    r.add_argument("--why", required=True, help="why, for us")
    r.add_argument("--file", action="append", type=Path, help="a published file; may be repeated")
    r.add_argument("--isbn")
    r.add_argument("--outside-number", help="the printer's or shop's own number")
    r.add_argument("--past", action="store_true", help="it is out already: record it although the gate is closed")
    v = add("preview", cmd_release_preview, "write down what somebody was shown before it could be bought", "BOOK/EDITION")
    v.add_argument("--date", required=True, help="YYYY-MM-DD")
    v.add_argument("--seen-by", required=True)
    v.add_argument("--note", required=True, help="what was shown")
    v.add_argument("--why", required=True, help="why it was shown, or why it is replaced")
    v.add_argument("--file", action="append", type=Path, help="a file that was shown; may be repeated")
    v.add_argument("--outside-number", help="the number it had where it was shown")
    for x in (r, v):
        x.add_argument("--copy", action="append", metavar="PLACE", help="where every page and file is kept outside this computer; may be repeated, or added later with `release copy`")
    k = add("copy", cmd_release_copy, "write down where the files of a release or preview are kept outside this computer", "BOOK/PRODUCT")
    which = k.add_mutually_exclusive_group(required=True)
    which.add_argument("--release", type=int, metavar="N")
    which.add_argument("--preview", type=int, metavar="N")
    k.add_argument("--at", required=True, metavar="PLACE", help="a folder in a cloud drive, the name of a disk, an address; never a link that lets its reader in")
    k.add_argument("--holds", choices=releases.HOLDS, default="all", help="the pages, the published files, all of both (the default), or other: art the record does not list")
    k.add_argument("--note", default="", help="more about what is kept there; needed with --holds other")
    k.add_argument("--date", required=True, help="YYYY-MM-DD, when it was seen there")
    c = add("case", cmd_release_case, "every changed page before and after, for the owner's decision", "BOOK/EDITION")
    c.add_argument("--out", type=Path, required=True, help="the HTML page to write")
    add("list", cmd_release_list, "every release and preview of a product", "BOOK/PRODUCT")
    add("check", cmd_release_check, "exit 0 when every release and preview can still be made again exactly and names a copy outside this computer", "BOOK/PRODUCT")
    h = add("history", cmd_release_history, "every release and preview in plain words, newest first, as a page to read", "BOOK[/PRODUCT]")
    h.add_argument("--out", type=Path, help="the Markdown file to write (default: print it)")
    g = add("agree", cmd_release_agree, "exit 0 when a shop's or printer's own records name the same published files", "BOOK/PRODUCT")
    g.add_argument("record", nargs="+", type=Path, metavar="FILE", help="a JSON file with `files`, each with its `sha256`; the newest last")
    m = add("compare", cmd_release_compare, "the pages, and the words in the pictures, that differ between two releases", "BOOK/PRODUCT")
    m.add_argument("--old", type=int, required=True)
    m.add_argument("--new", type=int, required=True)
    a = add("access", cmd_release_access, "which releases the buyer of one may open", "BOOK/PRODUCT")
    a.add_argument("--bought", type=int, required=True)


def parser():
    p = argparse.ArgumentParser(prog="story-check", description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("-s", "--series", type=Path, default=Path("."), help="the series' folder, which holds bible/ and books/ (default: here)")
    p.add_argument("--json", action="store_true", help="print JSON")
    sub = p.add_subparsers(dest="command", required=True)
    bb = sub.add_parser("bible", help="load the bible and name everything that is wrong with it")
    bb.add_argument("--same-as", metavar="REF", help="instead: exit 1 when bible/ differs from its copy at git REF (e.g. origin/main), naming each file; 2, with nothing on stdout, when git cannot tell")
    bb.set_defaults(run=cmd_bible)
    r = sub.add_parser("run", help="check a book, one of its editions, or the whole series")
    r.add_argument("--dry-run", action="store_true", help="write no findings")
    r.add_argument("--eyes", action="store_true", help="ask an agent to look at every page that is due; costs money or usage")
    r.add_argument("--again", action="store_true", help="with --eyes: ask again although nothing changed; what an earlier look found stays open")
    n = sub.add_parser("plan", help="list the questions run --eyes would ask; costs nothing")
    for x, act in ((r, cmd_run), (n, cmd_plan)):
        x.add_argument("target", nargs="?", help="BOOK or BOOK/EDITION; the whole series when left out")
        x.add_argument("--page", help="only this page (leaves the blind reader out, who needs them all)")
        x.add_argument("--checker", action="append", choices=SEEING + READING, help="only the questions of this checker; may be repeated")
        x.set_defaults(run=act)
    h = sub.add_parser("fresh", help="what people who know nothing think of the pictures, in their own words; without --eyes it costs nothing")
    h.add_argument("target", nargs="?", metavar="BOOK/EDITION")
    h.add_argument("--pictures", nargs="+", type=Path, help="loose pictures instead of an edition")
    h.add_argument("--book", action="store_true", help="with --pictures: they are all the pages of a book, in order, and are also read as a whole")
    h.add_argument("--keep", type=Path, help="with --pictures: the folder that keeps the answers")
    h.add_argument("--dummy", action="store_true", help="with --pictures, in place of --book: all the pages of a book, in order, as sketches with the real words, made before anything is painted")
    h.add_argument("--shown", default="", metavar="TEXT", help="with --book or --dummy: how the pages lie or that some are missing, such as \"It is a comic, one page in each image.\"; never what they mean")
    h.add_argument("--eyes", action="store_true", help="ask whatever is due; costs money or usage")
    h.add_argument("--at-once", type=int, default=1, help="how many are asked at the same time (default: 1)")
    h.set_defaults(run=cmd_fresh)
    w = sub.add_parser("hand", help="whether a character is one drawing from page to page and from book to book; without --eyes it costs nothing. Exit code 1 when one comes apart or was not looked at; an unclear one is 0, see the verdict")
    w.add_argument("target", nargs="?", metavar="BOOK/EDITION", help="its characters as [edition.figures] names them, beside the other books of the same kind")
    w.add_argument("--character", help="with --from-book: who is in the pictures")
    w.add_argument("--from-book", nargs="+", action="append", metavar=("NAME", "PICTURE"), help="loose pictures of one character from one book; may be repeated")
    w.add_argument("--keep", type=Path, help="with --from-book: the folder that keeps the answers")
    w.add_argument("--eyes", action="store_true", help="ask whoever is due; costs money or usage")
    w.add_argument("--at-once", type=int, default=1, help="how many characters are asked about at the same time (default: 1)")
    w.set_defaults(run=cmd_hand)
    t = sub.add_parser("retire", help="mark an edition that is replaced: what had been declined is open again, it is checked no more, and it may never be exported; to take it back, delete retired.json")
    t.add_argument("target", metavar="BOOK/EDITION")
    t.add_argument("--by", required=True)
    t.add_argument("--reason", required=True)
    t.set_defaults(run=cmd_retire)
    g = sub.add_parser("gate", help="exit 0 only when an edition may be exported: every page looked at, nothing that BREAKS open, nothing that two fresh viewers want mended")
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
    _release_parsers(e)
    f = sub.add_parser("findings", help="list the findings kept for a book or an edition")
    f.add_argument("target")
    f.add_argument("--status", choices=("open", "repaired", "declined", "all"), default="open")
    f.set_defaults(run=cmd_findings)
    c = sub.add_parser("decide", help="write down which repair will be made; the finding stays open until it is seen")
    c.add_argument("target", metavar="BOOK[/EDITION]")
    c.add_argument("id")
    c.add_argument("--by", required=True)
    c.add_argument("--repair", required=True)
    c.set_defaults(run=cmd_decide)
    s = sub.add_parser("seen", help="close a finding whose repair somebody saw; a run that reports it again opens it again")
    s.add_argument("target", metavar="BOOK[/EDITION]")
    s.add_argument("id")
    s.add_argument("--by", required=True)
    s.add_argument("--what", required=True, help="what was seen, and in which version")
    s.set_defaults(run=cmd_seen)
    a = sub.add_parser("grade", help="give a finding another grade, with a reason")
    a.add_argument("target", metavar="BOOK[/EDITION]")
    a.add_argument("id")
    a.add_argument("grade", choices=list(LABEL))
    a.add_argument("--by", required=True)
    a.add_argument("--reason", required=True)
    a.set_defaults(run=cmd_grade)
    o = sub.add_parser("left", help="one line for each finding of the text and of the edition, or of all editions, that is open or was declined, with the reason and who decided; goes with a finished book")
    o.add_argument("target", metavar="BOOK[/EDITION]")
    o.set_defaults(run=cmd_left)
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
    except OSError as e:
        print(f"story-check: {e.filename or ''}: {e.strerror}", file=sys.stderr)
    return 2
