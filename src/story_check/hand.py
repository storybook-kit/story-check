"""One hand: does a character stay the same drawing from page to page and from book to book?

Asked whether two pictures show the same character, viewers say yes and put any difference down to the light. So they are told something false: that
several illustrators drew it, and that the list is lost. Where there are seams, two viewers cut at the same places and say what gave them away.
Where one hand drew it, they have to contradict.
"""
from __future__ import annotations

import hashlib
import math
from collections import Counter
from dataclasses import dataclass

from . import book as books, fresh
from .eyes import Eyes, Misshapen, Question
from .schema import NUMBER, TEXT, array, obj

VIEWERS = 2
MOST = 8            # pictures of one book: more add cost and no seam
SAME_CUT = 0.5      # from here on two viewers count as having found the same seams; 1 is the same cut, 0 is chance

ASK = ("All these pictures show the same character. They were not all drawn by the same illustrator, though, and I have lost the list. Please look closely at how the character "
       "itself is drawn: shape, proportions, fur or skin, line, color, eyes. Sort the pictures into piles, one for each illustrator you believe was at work. Leave out what a story "
       "changes: pose, place, time of day, size in the picture. The pictures are numbered from 1; each belongs to exactly one pile. `why`: what gave this hand away. "
       "`sure`: from 0 to 100, how sure you are that these piles are right; 0 when you could only guess.")
PILES = obj(piles=array(obj(pictures=array(NUMBER), why=TEXT)), sure=NUMBER)

LIMITS = ("One hand is not yet a living one: whether the drawing is any good is for `fresh`.",
          "Pictures in nearly the same pose are easy to keep alike. It counts only when the character runs, sleeps and turns.",
          "A character who grows older between two books is meant to change in size and coat. Compare the same age as well.")


@dataclass
class Picture:
    book: str
    page: str
    file: object
    made_of: str        # what the picture is, in words that stay the same on another computer


def agreement(a, b):
    """The adjusted Rand index of two ways to sort the same things."""
    pairs = lambda counts: sum(math.comb(n, 2) for n in counts.values())
    both, one, other, all_pairs = pairs(Counter(zip(a, b))), pairs(Counter(a)), pairs(Counter(b)), math.comb(len(a), 2)
    chance, most = one * other / all_pairs, (one + other) / 2
    return 1.0 if most == chance else (both - chance) / (most - chance)


class Hand:
    """The pictures of one character, from one book or several, and where viewers think its illustrators change."""

    def __init__(self, folder, character, pictures):
        self.character, self.pictures, self.eyes = character, pictures, Eyes(folder)
        if len(pictures) < 4:
            raise ValueError(f"{character}: {len(pictures)} pictures are too few to find a seam in; four or more")

    def looks(self):
        """[(question, the pictures in the order of this viewer)]. The order says nothing of the books, and is the same on every computer."""
        out = []
        for n in range(1, VIEWERS + 1):
            order = sorted(self.pictures, key=lambda p: hashlib.sha256(f"{n} {p.made_of}".encode()).hexdigest())
            out.append((Question(f"{self.character}-viewer-{n}", ASK, [p.file for p in order], PILES, [], "hand", self.character, made_of=[p.made_of for p in order]), order))
        return out

    @staticmethod
    def _piles(answer, order):
        """[(pictures, why)], or None when a picture is missing or lies in two piles."""
        if answer is None or sorted(n for p in answer["piles"] for n in p["pictures"]) != list(range(1, len(order) + 1)):
            return None
        return [([order[n - 1] for n in p["pictures"]], p["why"]) for p in answer["piles"] if p["pictures"]]

    def due(self):
        return [q for q, order in self.looks() if self._piles(self.eyes.kept(q), order) is None]

    def ask(self):
        """Ask whoever is due, a second time when the piles do not add up. Returns what got no usable answer."""
        failed = []
        for again in (False, True):
            for q in self.due():
                try:
                    self.eyes.ask(q, again=again)
                except Misshapen as e:
                    failed.append(str(e))
        return failed if self.due() else []

    def result(self):
        """{character, due, verdict, agree, viewers: [{sure, piles: [{pictures, why}]}]}; while somebody is due, the verdict is None and nothing follows it.

        `one-hand`: every viewer contradicts and makes one pile. `seams`: they cut at the same places. `unclear`: each cuts elsewhere, or only one cuts.
        """
        seen = [(self.eyes.kept(q), self._piles(self.eyes.kept(q), order)) for q, order in self.looks()]
        if any(piles is None for _, piles in seen):
            return {"character": self.character, "due": True, "verdict": None}
        labels = [{p.made_of: i for i, (some, _) in enumerate(piles) for p in some} for _, piles in seen]
        cuts = [[label[p.made_of] for p in self.pictures] for label in labels]
        agree = round(min(agreement(cuts[0], c) for c in cuts[1:]), 2)
        piled = [len(piles) for _, piles in seen]
        verdict = "one-hand" if max(piled) == 1 else "seams" if min(piled) > 1 and agree >= SAME_CUT else "unclear"
        return {"character": self.character, "due": False, "verdict": verdict, "agree": agree,
                "viewers": [{"sure": a["sure"], "piles": [{"pictures": sorted(f"{p.book} {p.page}" for p in some), "why": why} for some, why in piles]} for a, piles in seen]}


def spread(pictures):
    """At most MOST of them, from the first to the last."""
    if len(pictures) <= MOST:
        return list(pictures)
    return [pictures[round(i * (len(pictures) - 1) / (MOST - 1))] for i in range(MOST)]


def of_edition(series_root, edition):
    """({character: Hand}, what nobody can look at yet). Each character of this edition, with every other edition of its kind that is in use.

    `[edition.figures] nib = "gray hedgehog"` in state.toml says which figure, by the name `fresh` found it under, is which character.
    """
    named, out, blind = edition.info.get("figures", {}), {}, []
    if not named:
        return {}, ["whether its characters are the same drawing as in the other books: name them in [edition.figures]"]
    kind = [(b, e) for b in (books.load(series_root, i) for i in books.ids(series_root)) for e in b.editions.values()
            if e.kind == edition.kind and not e.retired and not e.info.get("dummy")]
    for character, figure in named.items():
        pictures = []
        for b, e in kind:
            theirs = figure if e.folder == edition.folder else e.info.get("figures", {}).get(character)
            some = fresh.of_edition(e).pieces(theirs) if theirs else []
            pictures += spread([Picture(b.id, page, file, made_of) for page, file, made_of in some])
        if len(pictures) < 4 or not any(p.book == edition.folder.parent.name for p in pictures):
            blind.append(f"whether {character} is one drawing: there are too few large pictures of {figure!r}")
        else:
            out[character] = Hand(series_root / "hand" / edition.kind, character, pictures)
    return out, blind


def make_pieces(series_root, edition):
    """Cut out every figure the question shows, in all editions it comes from."""
    for i in books.ids(series_root):
        for e in books.load(series_root, i).editions.values():
            if e.kind == edition.kind and not e.retired and e.info.get("figures"):
                fresh.of_edition(e).make_pieces()


def closed_because(hands):
    """Why the hand keeps a book from being exported."""
    out = []
    for h in hands:
        r = h.result()
        if r["due"]:
            out.append(f"nobody has looked whether {h.character} is one drawing across the series (story-check hand)")
        elif r["verdict"] == "seams":
            out.append(f"{h.character} comes apart: two viewers, each alone, saw the same change of illustrator")
    return out
