"""The words checker: limits an edition sets for its words, measured; and an agent that reads the text aloud.

Limits come from the edition's entry in style.toml and are only checked where they are given: a comic for every age has no
reading grade. A row's `words` is what the reader sees in that picture (one text or a list), `balloons` how many balloons it has.
"""
from __future__ import annotations

import re

from .eyes import Question
from .findings import Finding, page_of
from .picture import TEXT, _choice, _list, _object

CHECKER = "words"
KINDS = ("stumble", "repetition", "double-meaning", "too-hard", "unclear", "more-than-one-idea", "against-picture")
WORD = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*")
DIRECTION = re.compile(r"^\*\*(Art direction|Artwork|Illustration|Pictures|Title|Narrative voice)[^*]*\*\*")


def count(text):
    return len(WORD.findall(text))


def told(text, notes=()):
    """The words a reader hears: the text without headings, notes in bold lead-ins and what follows them in their paragraph.

    `notes` are the beginnings of lines that are notes too; a series sets them as [text] notes in series.toml.
    """
    text = "\n".join(line for line in text.splitlines() if not notes or not line.startswith(tuple(notes)))
    parts = re.split(r"\n\s*\n", "\n".join("" if line.startswith("#") else line for line in text.splitlines()))
    return "\n\n".join(p.strip() for p in parts if p.strip() and not DIRECTION.match(p.strip()) and not re.match(r"^[_|*-]", p.strip()))


def _syllables(word):
    word = re.sub(r"[^a-z]", "", word.lower())
    groups = len(re.findall(r"[aeiouy]+", word))
    if word.endswith("e") and not word.endswith("le") and groups > 1:
        groups -= 1
    return max(groups, 1)


def grade(text):
    """The Flesch-Kincaid grade, or None for a text too short to have one."""
    words = WORD.findall(text)
    sentences = max(len(re.findall(r"[.!?]+(?=[\s\"”’')]|$)", text)), 1)
    if len(words) < 50:
        return None
    return round(0.39 * len(words) / sentences + 11.8 * sum(map(_syllables, words)) / len(words) - 15.59, 1)


def check_edition(bible, edition):
    """An edition's own limits: words and balloons on a page or in a picture."""
    style = bible.editions.get(edition.info.get("style", edition.kind), {})
    rule = bible.rule_id(style)
    pages, out = {}, []
    for row in edition.pictures:
        if "words" in row:
            words = row["words"] if isinstance(row["words"], str) else " ".join(row["words"])
            pages[page_of(row["at"])] = pages.get(page_of(row["at"]), 0) + count(words)
        most = style.get("balloons_per_picture")
        if most and row.get("balloons", 0) > most:
            out.append(Finding(CHECKER, row["at"], "balloons", "balloons", f"{row['balloons']} balloons; the limit is {most}", "DISTRACTS",
                               repair="Take one out, or split the picture.", rule=rule))
    low, high = style.get("words_per_page", (0, None))
    for page, n in pages.items():
        if high and n > high:
            out.append(Finding(CHECKER, page, "words", "too-many", f"{n} words; the limit is {high}", "DISTRACTS", repair="Cut, or move words to the next page.",
                               rule=rule))
        elif n < low:
            out.append(Finding(CHECKER, page, "words", "too-few", f"{n} words; the least is {low}", "SMALL", rule=rule))
    return out


def _notes(bible):
    return bible.series.get("text", {}).get("notes", ())


def check_text(bible, book):
    """The reading grade of the text, when the book or its style sets one."""
    most = book.info.get("reading_grade_max")
    measured = grade(told(book.text, _notes(bible))) if most is not None else None
    if measured is None or measured <= most:
        return []
    return [Finding(CHECKER, "", "text", "reading-grade", f"the text reads at grade {measured}; the limit is {most}", "DISTRACTS",
                    repair="Shorter sentences and shorter words.")]


def question(bible, book):
    text = told(book.text, _notes(bible))
    if not text:
        return None
    age = f"It is for {book.info['readers']}." if book.info.get("readers") else ""
    prompt = (f"Read this picture-book text aloud, as a tired parent would at bedtime. {age} List only places that need a change, each with the exact words "
              "it is about: where the tongue stumbles; a word or phrase repeated without being a refrain; a double meaning an adult would hear and "
              "should not; a word too hard for its listeners; a sentence that can be misunderstood; a second idea that pulls away from the first. "
              "A refrain, a joke and a deliberate rhythm are not faults. An empty list is a good answer. "
              f"BREAKS: it cannot be printed so; DISTRACTS: a listener stops; SMALL: a matter of polish.\n\n<text>\n{text}\n</text>")
    return Question("words", prompt, [], _object(places=_list(_object(words=TEXT, kind=_choice(KINDS), wrong=TEXT, better=TEXT,
                                                                       grade=_choice(("BREAKS", "DISTRACTS", "SMALL"))))))


def check_answer(answer):
    return [Finding(CHECKER, "", p["words"][:60], p["kind"], f"\"{p['words']}\": {p['wrong']}", p["grade"], repair=p["better"]) for p in answer["places"]]
