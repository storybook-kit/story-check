"""The counting checker: when the words give a number of things that can be seen, does the picture show that many?

"All ten of her legs waving" over a crab with twelve, "four chicks" over five: a child who counts finds it at once, and
nobody else does. The text is searched for counts first, without eyes, so a book that names no number asks nothing.
The agent then reads the words printed on each page itself and counts, in the picture, what they number.
"""
from __future__ import annotations

import re

from .eyes import Question
from .findings import Finding, page_of
from .schema import FLAG, NUMBER, TEXT, array, obj

CHECKER = "count"

NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
           "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
           "eighteen": 18, "nineteen": 19, "twenty": 20, "both": 2, "pair": 2, "dozen": 12}
# what a number may count that no picture shows as so many things
NOT_SEEN = {"o'clock", "oclock", "time", "times", "minute", "minutes", "hour", "hours", "day", "days", "week", "weeks", "month",
            "months", "year", "years", "second", "seconds", "more", "of", "at", "by", "and", "or", "to", "too", "again", "another",
            "way", "ways", "thing", "things", "words", "word", "count", "counts", "hundred", "thousand", "half"}
WORD = r"[a-z]+(?:'[a-z]+)?"
COUNT = re.compile(rf"\b(?:all\s+)?(?P<n>{'|'.join(sorted(NUMBERS, key=len, reverse=True))}|\d{{1,2}})\b"
                   rf"(?:\s+of)?(?:\s+(?:her|his|their|its|the|my|your|our|little|small|big|tiny|baby|fat|thin|white|brown|black|yellow|red|green|blue|grey|gray|pink|round|long|short|new|old))*"
                   rf"\s+(?P<thing>{WORD})", re.I)

PROMPT = ("This is one page of a picture book. Read the words printed on it. Wherever they give a number of things a reader can see "
          "(\"all ten of her legs\", \"four chicks\", \"three stairs\", \"both shoes\"), count those things in the picture of this page. "
          "Count only the thing the words name, taken as a reader of the book takes it: a crab's ten legs are her eight walking legs and "
          "her two claws, a hen's chicks are the chicks and not the hen. Never count what only looks like it: eye stalks, feelers, "
          "antennae, whiskers, tails, fins, shadows or reflections are no legs, a drawn picture of a chick is no chick. Count what is "
          "drawn, one by one, not what ought to be there. In `counted`, name each one you counted by its place, such as \"left 1\" to "
          "\"left 4\", \"right claw\", \"chick by the gate\"; in `left_out`, name what looks like them and was not counted, and why. "
          "A count of the words alone (a time of day, \"count to a hundred\", \"one more time\") is not about the picture: leave it out. "
          "`said` is the number the words give, `seen` the number you counted. `all_shown` is false when some of them may be hidden, cut "
          "off at the edge, or go on onto the facing page, so that the picture cannot show them all. An empty list is a good answer for a "
          "page whose words number nothing that can be seen.")
SCHEMA = obj(counts=array(obj(words=TEXT, thing=TEXT, said=NUMBER, seen=NUMBER, counted=array(TEXT), left_out=array(TEXT), all_shown=FLAG)))


def claims(text):
    """The counts of two or more the text gives of things that might be seen: [(number, thing, the words around it)]. Only decides whether a book is asked at all."""
    out = []
    for m in COUNT.finditer(text):
        thing = m["thing"].lower()
        if thing in NOT_SEEN or thing in NUMBERS:
            continue
        n = m["n"].lower()
        number = NUMBERS.get(n) or int(n)
        if number < 2:
            continue
        start, end = max(0, m.start() - 40), min(len(text), m.end() + 20)
        out.append((number, thing, " ".join(text[start:end].split())))
    return out


def _words(edition, page):
    """What the state table says is printed on a page, or None when it does not say."""
    rows = [r for r in edition.pictures if page_of(r["at"]) == page and "words" in r]
    if not rows:
        return None
    return " ".join(w for r in rows for w in ([r["words"]] if isinstance(r["words"], str) else r["words"]))


def question(book, edition, page):
    """None when the page has no picture file, or its words number nothing that can be seen. Where the state table gives
    the words of the page, only those are searched; otherwise the whole text is, and every page is asked."""
    if page not in edition.pages:
        return None
    if not edition.pictures or not any("words" in r for r in edition.pictures):
        if not claims(book.text):
            return None
    elif not claims(_words(edition, page) or ""):
        return None
    prompt = PROMPT + (" " + edition.info["shown"] if edition.info.get("shown") else "")
    return Question(f"count-{page}", prompt, [edition.pages[page]], SCHEMA, [page], CHECKER)


def check(edition, answers):
    """`answers` is {page: answer}. A count is a finding only when every one of the things is in the picture and the number differs."""
    out, seen = [], {}
    for page, answer in answers.items():
        for c in answer["counts"]:
            said, got = c["said"], c["seen"]
            if said == got or not c["all_shown"]:
                continue
            thing = c["thing"].strip().lower()
            # the agent words the thing its own way each time, so the key holds the number the text gives
            n = seen[page, said] = seen.get((page, said), 0) + 1
            out.append(Finding(CHECKER, page, f"{said}" if n == 1 else f"{said} ({n})", "count",
                               f"The words say \"{c['words']}\": {said} {thing}. The agent counted {got}: {', '.join(c['counted']) or 'none'}"
                               + (f"; left out: {', '.join(c['left_out'])}" if c["left_out"] else "") + ".",
                               "DISTRACTS", believes=f"A child who counts may find {got}, not {said}, and ask which is right.",
                               repair=f"Count them yourself on the painting the page was made from, by the list above, before anything is mended. "
                                      f"An agent miscounts too: if there are {said}, nothing is wrong. Only if there are {got}, paint {said} or change the words."))
    return out
