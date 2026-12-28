"""The lettering checker: is what is printed on the page what the script says?

A row's `words` is what stands in that picture: one text, or a list with one for each balloon, caption and sound. A series may
also say what every book of a volume prints on a page, in series.toml:

    [[volumes.print]]
    page = "back"
    kind = "comic"                       # left out: every kind of edition
    text = "Vol. {number}: {title}"

The agent copies the writing down; it is not told what should stand there.
"""
from __future__ import annotations

import difflib
import re

from .eyes import Question
from .findings import Finding, page_of
from .schema import TEXT, array, choice, obj

CHECKER = "lettering"
WHERE = ("balloon", "caption", "sound", "title", "label", "small-print", "sign-in-the-art")
IGNORED = ("small-print", "sign-in-the-art")      # small print is not in a script; signs belong to `rights`
ALIKE = 0.75                                      # from this likeness on, a text is the same one with a mistake in it

PROMPT = ("Copy down all writing on this page of a picture book or comic, in reading order, one entry for each balloon, caption, sound word, title or block of text. "
          "Copy letter by letter: keep every spelling mistake, missing word and repeated word, and correct nothing. Join lines of one block with a space. "
          "`where`: what kind of writing it is; `label` is a small tag or tab, `sign-in-the-art` is writing on something that is drawn. "
          "An empty list is a good answer for a page without writing.")


def _list_of(words):
    return [words] if isinstance(words, str) else list(words)


def expected(bible, book, edition, page):
    """[(at, text, rule id)] of what must be printed on a page. A text of signs alone ("?!") is left out, since `check` does not compare signs."""
    out = [(r["at"], text, "") for r in edition.pictures if page_of(r["at"]) == page and "words" in r for text in _list_of(r["words"]) if _plain(text)]
    number = edition.volume
    volume = next((v for v in bible.volumes if v["number"] == number), None)
    if volume:
        for line in bible.series.get("volumes", {}).get("print", []):
            if line["page"] == page and line.get("kind", edition.kind) == edition.kind:
                out.append((page, line["text"].format(number=number, title=volume.get("title", "")), bible.rule_id(volume)))
    return out


def question(bible, book, edition, page):
    if page not in edition.pages or not expected(bible, book, edition, page):
        return None
    return Question(f"lettering-{page}", PROMPT, [edition.pages[page]], obj(writing=array(obj(text=TEXT, where=choice(WHERE)))), [page], CHECKER)


def _plain(text):
    return " ".join(re.findall(r"[^\W_]+(?:'[^\W_]+)*", text.replace("’", "'").lower()))


def check(bible, book, edition, answers):
    """`answers` is {page: answer}. Case and punctuation do not count, since lettering may set both its own way."""
    out = []
    for page, answer in answers.items():
        pieces = [(w["text"], _plain(w["text"])) for w in answer["writing"] if w["where"] not in IGNORED and _plain(w["text"])]
        left = dict.fromkeys(range(len(pieces)))
        running = " ".join(p for _, p in pieces)
        texts = expected(bible, book, edition, page)
        # exact ones first, so that a text with a mistake is not matched with its neighbour
        for at, text, rule in sorted(texts, key=lambda t: _plain(t[1]) not in running):
            want = _plain(text)
            within = [i for i in left if pieces[i][1] in want or want in pieces[i][1]]
            if f" {want} " in f" {running} ":
                for i in within:
                    if pieces[i][1] in want:
                        left.pop(i)
                    else:
                        # one block that holds several of the script's texts
                        rest = f" {pieces[i][1]} ".replace(f" {want} ", " ", 1).strip()
                        pieces[i] = (pieces[i][0], rest)
                        if not rest:
                            left.pop(i)
                continue
            near = max(left, key=lambda i: difflib.SequenceMatcher(None, want, pieces[i][1]).ratio(), default=None)
            if near is not None and difflib.SequenceMatcher(None, want, pieces[near][1]).ratio() >= ALIKE:
                out.append(Finding(CHECKER, at, text[:60], "differs", f"the page says {pieces[near][0]!r}, the script says {text!r}", "DISTRACTS",
                                   "It is a misprint.", "Set it as in the script, or change the script.", rule))
                left.pop(near)
            else:
                out.append(Finding(CHECKER, at, text[:60], "missing", f"{text!r} is not on the page", "DISTRACTS" if rule else "BREAKS",
                                   "" if rule else "Something was left out.", "Set it on the page.", rule))
        # only a page whose every picture has its words in the table can have too many
        if all("words" in r for r in edition.pictures if page_of(r["at"]) == page):
            for n, i in enumerate(left, 1):
                # the agent may copy it a little differently next time, so the key counts instead of quoting
                out.append(Finding(CHECKER, page, f"extra {n}", "extra", f"the page says {pieces[i][0]!r}, which is not in the script", "DISTRACTS",
                                   repair="Take it out, or add it to the script."))
    return out
