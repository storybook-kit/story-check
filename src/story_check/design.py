"""The likeness and setting checkers: a page beside the approved picture of a character's stage, or of a place.

The agent is told which picture is the approved one, since that is the comparison it makes; it is not told the story.
"""
from __future__ import annotations

from pathlib import Path

from .eyes import Question
from .findings import Finding, page_of
from .schema import NUMBER, TEXT, array, choice, obj

PARTS = ("markings", "color", "shape", "proportions", "missing-part", "extra-part", "clothes", "drawing-style")
GRADE = {"another": "BREAKS", "noticeable": "DISTRACTS", "slight": "SMALL"}
SCALE = "`another`: a child would take it for another one; `noticeable`: a reader stops at it; `slight`: only a side-by-side look finds it"


def _schema():
    return obj(differences=array(obj(panel=NUMBER, part=choice(PARTS), what=TEXT, how_much=choice(GRADE))))


def questions(bible, book, edition, page):
    """One question for each character with an approved picture, and for each place with one, that the page's rows show."""
    rows = [r for r in edition.pictures if page_of(r["at"]) == page]
    if page not in edition.pages:
        return []
    out = []
    for name in _who(bible, rows):
        stage, sheet = _sheet(bible, book, edition, name)
        if sheet:
            out.append(_question("likeness", name, sheet, edition.pages[page], page, (stage or {}).get("look", name),
                                 "Leave out what a story changes: pose, expression, light, wet hair, size on the page, and parts that are hidden or cut off."))
    for name in sorted({r["place"] for r in rows if r.get("place") in bible.places}):
        sheet = _approved(bible, bible.places[name], edition)
        if sheet:
            out.append(_question("setting", name, sheet, edition.pages[page], page, bible.places[name].get("look", name),
                                 "Leave out what a story changes: light, weather, the point of view, who and what stands there, and parts that are not seen."))
    return out


def _who(bible, rows):
    return sorted({n for r in rows for part in (r, *r.get("moment", [])) for n in part.get("who", {})} & set(bible.characters))


def _sheet(bible, book, edition, name):
    story = bible.stories.get(book.story, {})
    stage = bible.stage_on(name, story["date"]) if "date" in story else None
    return stage, _approved(bible, stage or {}, edition) or _approved(bible, bible.characters[name], edition)


def not_compared(bible, book, edition):
    """Who and what is in the pictures and was compared with nothing, because the bible names no approved picture of it."""
    places = sorted({r["place"] for r in edition.pictures if r.get("place") in bible.places})
    return [n for n in _who(bible, edition.pictures) if not _sheet(bible, book, edition, n)[1]] + [n for n in places if not _approved(bible, bible.places[n], edition)]


def _approved(bible, entry, edition):
    """The approved picture for this edition: one file for all, or a table with one for each kind. None when there is none yet."""
    sheet = entry.get("approved") or entry.get("in_use")      # in use: pages made from it were accepted, the sheet itself not yet
    if isinstance(sheet, dict):
        sheet = sheet.get(edition.kind)
    return bible.root / Path(sheet).expanduser() if sheet else None


def _question(checker, name, sheet, picture, page, look, leave_out):
    if not sheet.is_file():
        raise ValueError(f"the approved picture of {name}, {sheet}, does not exist")
    prompt = (f"The first picture is the approved design of one thing in a picture book: {look}. The second is a page of the book. "
              "Panels are counted in reading order from 1. Wherever the page draws it, compare it with the design and list each difference in the "
              f"design itself, only what you can point to. {leave_out} An empty list is a good answer when it is drawn as approved. `how_much`: {SCALE}.")
    return Question(f"{checker}-{name}-{page}", prompt, [sheet, picture], _schema(), [page], checker, name)


def check(bible, book, edition, answers):
    """`answers` is {(checker, name, page): answer}."""
    out = []
    for (checker, name, page), answer in answers.items():
        rows = [r["at"] for r in edition.pictures if page_of(r["at"]) == page]
        story = bible.stories.get(book.story, {})
        stage = bible.stage_on(name, story["date"]) if checker == "likeness" and "date" in story else None
        entry = stage or (bible.characters if checker == "likeness" else bible.places)[name]
        # one finding for each part of the design in each panel, however many words the agent spends on it
        parts = {}
        for d in answer["differences"]:
            at = rows[d["panel"] - 1] if 0 < d["panel"] <= len(rows) else page
            parts.setdefault((at, d["part"]), []).append(d)
        for (at, part), ds in parts.items():
            worst = min((GRADE[d["how_much"]] for d in ds), key=("BREAKS", "DISTRACTS", "SMALL").index)
            out.append(Finding(checker, at, name, part, f"{name}: {'; '.join(d['what'] for d in ds)}", worst,
                               f"It is another {'place' if checker == 'setting' else 'one'}." if worst == "BREAKS" else "", "Draw it as in the approved picture.",
                               bible.rule_id(entry)))
    return out
