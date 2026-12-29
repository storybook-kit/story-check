"""Fresh eyes: people who know nothing are shown the pictures and asked one open question.

The other checkers ask whether what the plan wants is there. Whoever knows the plan sees what is meant, and a list of
questions finds what its writer thought of. So nobody here is told a plan, a story, a doubt or an earlier remark.
What matters is what they are shown: a picture alone, each figure large, each figure from all its pages, the whole book.
Whoever sees a piece cut out finds more, also in a classic; so a piece alone never blocks.

What they say cannot be declined, graded or marked as repaired. A changed picture gets new viewers, and only they can fall silent about it.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .book import sha256
from .eyes import Eyes, Misshapen, Question
from .schema import BOX, FLAG, TEXT, array, obj

VIEWERS = 2         # for each thing shown; they never hear of each other
SMALLEST = 60       # pixels: a figure smaller than this shows nothing more when it is cut out
BESIDE = 1 / 3      # of the largest figure in its picture: a smaller one is not shown large, where any brush stroke looks like a fault

ASK = {
    "alone": "This is a picture from a picture book for young children that is meant to be sold. What do you honestly think of it?",
    "large": "This is a piece cut out of a larger picture in a children's book that is meant to be sold. What do you honestly think of how it is drawn?",
    "sheet": "These are pieces cut out of the pages of one children's book that is meant to be sold. They show the same figure, page after page. "
             "What do you honestly think of how it is drawn?",
    "book": "These are the pages of a picture book for young children that is meant to be sold, in order. Read it, then tell me honestly what you think of it.",
    "dummy": "This is the dummy of a picture book for young children: rough sketches with the real words, made before anything is painted. "
             "Read it, then tell me honestly what you think of it.",
}
MEND = " Then `mend`: what would have to be mended before you {would}, one thing in each line, in your own words; nothing, if nothing has to be."
SAID = obj(says=TEXT, mend=array(TEXT))

FIGURES = ("Here are the pictures of one book. For every animal and every person in each picture, also one of whom only a part is seen, give the box around "
           "all that is seen of it, [left, top, right, bottom] in the picture's own pixels, and a short plain name such as \"gray cat\". The same one has the "
           "same name in every picture. `picture` is the picture's number, counted from 1.")

GATHER = """Below is what several people said, each alone, about {about}. Each saw something else of it, as is noted.

List everything they found wrong, odd, weak or unpleasant, each thing once.{only} Praise is not a fault; everything else is in, however small, and you do not judge whether they are right. Leave out only advice about files, resolution and printing. Two people mean the same when they point at the same fault in the same place, also if they explain it differently or would mend it another way.

`what`: the fault in a few plain words. `pages`: the names of the pictures it concerns, or none when it concerns the whole. `said`: for everybody who said it, their letter and one sentence of theirs, copied exactly, letter by letter. `must`: when it stands in their list of what has to be mended, that line of the list, copied exactly; else empty. `overall`: true when it is about the whole manner of the pictures, the style or the story, and not about a thing in one place.

"""

UNSEEN = ("A single fault in the drawing of a body can have slipped through: two viewers do not see everything. Somebody has to look at every page at full size.",
          "Nobody here knows the real animals or people behind the figures, or how such an animal behaves through a whole day.",
          "Nobody read the book aloud to a child, or held it printed.",
          "The viewers are agents. They are politer than a buyer, and they find something in every picture, so silence would mean that something went wrong.")


@dataclass
class View:
    kind: str           # a key of ASK
    name: str
    images: list
    pages: list         # what it shows a part of
    boxes: list = field(default_factory=list)       # for pieces: which part of each page; the pieces are cut when somebody is asked


def _plain(text):
    return re.sub(r"[\s*_`\"“”]+", " ", text.replace("’", "'")).strip(" .-").lower()


def _longest(box):
    return max(box[2] - box[0], box[3] - box[1])


def blocks(remark):
    """Whether two or more viewers want it mended, each alone, and at least one of them saw the picture or the book whole."""
    want = [s for s in remark["said"] if s["must"]]
    return len(want) > 1 and any(s["whole"] for s in want)


def try_once(remark):
    """Whether two or more want it mended who saw only pieces cut out: whoever paints tries it once, and what is still said then goes along."""
    return not blocks(remark) and sum(s["must"] for s in remark["said"]) > 1


def goes_along(remark):
    """Whether it is told with the finished book: two said it, or one wants it mended."""
    return not blocks(remark) and not try_once(remark) and (len(remark["said"]) > 1 or any(s["must"] for s in remark["said"]))


def verdict(remark):
    """What follows from a remark: "blocks", "try-once", "goes-along" or "minor"."""
    return "blocks" if blocks(remark) else "try-once" if try_once(remark) else "goes-along" if goes_along(remark) else "minor"


def letter(i):
    return chr(65 + i) if i < 26 else letter(i // 26 - 1) + letter(i % 26)


class Fresh:
    """One set of pictures, {page: file}, and what fresh eyes said about it. Everything is kept in `folder`.

    With `book`, they are all its pages in reading order, and are also read as a whole.
    """

    def __init__(self, folder, pages, dummy=False, shown="", book=True):
        self.folder, self.pages, self.dummy, self.shown, self.book = Path(folder), dict(pages), dummy, shown, book
        self.eyes = Eyes(self.folder)

    def figures(self):
        """The question who is where; None for a dummy, whose sketches have nothing to look at closely."""
        if self.dummy or not self.pages:
            return None
        return Question("figures", FIGURES, list(self.pages.values()), obj(figures=array(obj(picture={"type": "integer"}, name=TEXT, box=BOX))), list(self.pages))

    def _cuts(self):
        """{figure: [(page, file, box)]}: every figure that is large enough, with a little of what is around it. The files need not be there yet."""
        q = self.figures()
        found = self.eyes.kept(q) if q else None
        out, names = {}, list(self.pages)
        for f in found["figures"] if found else []:
            left, top, right, bottom = f["box"]
            if not 1 <= f["picture"] <= len(names) or min(right - left, bottom - top) <= 0 or max(right - left, bottom - top) < SMALLEST:
                continue
            page, name = names[f["picture"] - 1], f["name"].strip().lower()
            nth, edge = sum(p == page for p, *_ in out.get(name, [])), max(right - left, bottom - top) // 8
            file = re.sub(r"\W+", "-", f"{name}-{page}" + (f"-{nth + 1}" if nth else "")) + ".png"
            out.setdefault(name, []).append((page, self.folder / "cuts" / file, [left - edge, top - edge, right + edge, bottom + edge]))
        return out

    def _cut(self):
        """Make the pieces. Only asking needs them, and Pillow: which answers still count is known from the pages and the boxes."""
        cuts = [c for some in self._cuts().values() for c in some]
        if not cuts:
            return
        try:
            from PIL import Image
        except ImportError:
            raise ValueError("cutting the figures out needs Pillow: pip install 'story-check[fresh]'") from None
        (self.folder / "cuts").mkdir(parents=True, exist_ok=True)
        for page, path, (left, top, right, bottom) in cuts:
            with Image.open(self.pages[page]) as im:
                box = (max(0, left), max(0, top), min(im.width, right), min(im.height, bottom))
                im.convert("RGB").crop(box if box[0] < box[2] and box[1] < box[3] else None).save(path)

    def pieces(self, figure):
        """[(page, file, what it is made of)] of one figure, where it is large enough to be judged. `make_pieces` makes the files."""
        cuts = self._cuts()
        largest = self._largest(cuts)
        return [(p, path, f"{sha256(self.pages[p])} {box}") for p, path, box in cuts.get(figure.strip().lower(), []) if _longest(box) >= BESIDE * largest[p]]

    def make_pieces(self):
        self._cut()

    @staticmethod
    def _largest(cuts):
        out = {}
        for p, _, box in (c for some in cuts.values() for c in some):
            out[p] = max(out.get(p, 0), _longest(box))
        return out

    def views(self):
        """Everything that is shown to somebody."""
        pages = list(self.pages)
        out = [View("alone", f"alone-{p}", [path], [p]) for p, path in self.pages.items()] if not self.dummy else []
        largest = self._largest(self._cuts())
        for name, cuts in self._cuts().items():
            slug = re.sub(r"\W+", "-", name)
            out += [View("large", f"large-{path.stem}", [path], [p], [box]) for p, path, box in cuts if _longest(box) >= BESIDE * largest[p]]
            if len(cuts) > 1:
                out.append(View("sheet", f"sheet-{slug}", [path for _, path, _ in cuts], [p for p, *_ in cuts], [box for *_, box in cuts]))
        if self.dummy or (self.book and len(pages) > 1):
            out.append(View("dummy" if self.dummy else "book", "book", list(self.pages.values()), pages))
        return out

    def looks(self):
        """One question for each viewer of each view."""
        extra = f" {self.shown}" if self.shown else ""
        print_of = {p: sha256(path) for p, path in self.pages.items()}
        return [(v, Question(f"{v.name}-viewer-{n}", ASK[v.kind] + (extra if v.kind in ("book", "dummy") else "")
                             + MEND.format(would="would have it painted" if v.kind == "dummy" else "would buy the book"), v.images, SAID, v.pages,
                             made_of=[f"{print_of[p]} {box}" for p, box in zip(v.pages, v.boxes)]))
                for v in self.views() for n in range(1, VIEWERS + 1)]

    def due(self):
        q = self.figures()
        if q and self.eyes.kept(q) is None:
            return [q]                          # who is cut out follows from it
        return [q for _, q in self.looks() if self.eyes.kept(q) is None] or [q for q, who in self._gatherings() if self._remarks(q, who) is None]

    def _gatherings(self):
        """The questions that lay the answers side by side, one for the whole and one for each picture somebody saw closely. [(question, {letter: (view, answer)})]"""
        said = [(v, self.eyes.kept(q)) for v, q in self.looks()]
        if not said or any(a is None for _, a in said):
            return []
        out, names = [], list(self.pages)
        whole = [s for s in said if s[0].kind in ("sheet", "book", "dummy")]
        groups = [("book", "a picture book for children, whose pictures are named, in order: " + ", ".join(names) + ".", "", whole, names)] if whole else []
        for p in names:
            near = [s for s in said if s[0].kind in ("alone", "large") and p in s[0].pages]
            if near:
                far = [s for s in whole if s[0].kind != "sheet"]
                only = (" Leave out what only those say who saw the whole book; it is gathered elsewhere. But when one of them means the same as somebody who saw "
                        "the picture, name them too.") if far else ""
                groups.append((p, f"picture {p}, number {names.index(p) + 1} of {len(names)} in a children's book, and only about that one", only, near + far, [p]))
        schema = obj(remarks=array(obj(what=TEXT, overall=FLAG, pages=array(TEXT), said=array(obj(who=TEXT, words=TEXT, must=TEXT)))))
        for name, about, only, answers, pages in groups:
            who = {letter(i): s for i, s in enumerate(answers)}
            told = "\n\n".join(f"<{k} saw=\"{self._saw(v)}\">\n{a['says']}\n\nHas to be mended:\n{chr(10).join('- ' + m for m in a['mend']) or 'nothing'}\n</{k}>" for k, (v, a) in who.items())
            out.append((Question(f"gathered-{name}", GATHER.format(about=about, only=only) + told, [], schema, pages), who))
        return out

    def _saw(self, view):
        return {"alone": f"picture {view.pages[0]}", "large": f"a piece of picture {view.pages[0]}",
                "sheet": "one figure cut out of pictures " + ", ".join(dict.fromkeys(view.pages))}.get(view.kind, "the whole book")

    def _remarks(self, question, who):
        """The gathered remarks, or None when there are none yet or a sentence in them was never said."""
        answer = self.eyes.kept(question)
        if answer is None:
            return None
        for r in answer["remarks"]:
            if not r["said"]:
                return None
            for one in r["said"]:
                if one["who"] not in who:
                    return None
                own = who[one["who"]][1]
                if _plain(one["words"]) not in _plain(own["says"] + " " + " ".join(own["mend"])):
                    return None
                if one["must"].strip() and _plain(one["must"]) not in [_plain(m) for m in own["mend"]]:
                    return None
        return answer["remarks"]

    def ask(self, tell=lambda text: None, at_once=1):
        """Ask whatever is due, at most `at_once` people at a time. Returns what got no usable answer."""
        failed, tried = [], {}

        def one(q):
            try:
                self.eyes.ask(q, again=q.name in tried and q.name.startswith("gathered-"))
            except Misshapen as e:
                failed.append(str(e))

        while due := [q for q in self.due() if tried.get(q.name, 0) < 2]:
            tell(f"{len(due)} questions, from {due[0].name}")
            if any(q.made_of for q in due):
                self._cut()
            with ThreadPoolExecutor(at_once) as pool:
                list(pool.map(one, due))
            for q in due:
                tried[q.name] = tried.get(q.name, 0) + 1
        return failed + [f"{q.name}: no usable answer" for q in self.due()]

    def remarks(self):
        """[{pages, what, overall, said: [{who, whole, saw, words, must}]}], what most people want mended first; None while something is due."""
        if self.due():
            return None
        out = []
        for q, who in self._gatherings():
            for r in self._remarks(q, who):
                said = {s["who"]: s for s in r["said"]}
                out.append({"pages": [p for p in self.pages if p in r["pages"]] if len(q.pages) > 1 else q.pages, "what": r["what"], "overall": r["overall"],
                            "said": [{"who": w, "whole": who[w][0].kind not in ("large", "sheet"), "saw": self._saw(who[w][0]), "words": s["words"], "must": bool(s["must"].strip())} for w, s in said.items()]})
        return sorted(out, key=lambda r: (-sum(s["must"] for s in r["said"]), -len(r["said"])))

    def unseen(self):
        """What nobody could have seen here, said as loudly as a fault."""
        out = []
        if self.due():
            out.append(f"{len(self.due())} questions were not asked yet, so this list is not complete.")
        if self.dummy:
            out.append("These are sketches: nobody saw how anything is painted.")
        elif not self.book or len(self.pages) == 1:
            out.append("These are pictures without their book: nobody could see how the story goes, or whether a thing stays the same from page to page.")
        if not self.dummy and not self._cuts():
            out.append("No animal or person was cut out: nobody saw one large.")
        return [*out, *UNSEEN]


def of_edition(edition):
    return Fresh(edition.folder / "fresh", edition.pages, bool(edition.info.get("dummy")), edition.info.get("shown", ""))


def closed_because(edition):
    """Why fresh eyes keep an edition from being exported."""
    if edition.info.get("dummy"):
        return ["it is a dummy"]
    fresh = of_edition(edition)
    if due := fresh.due():
        return [f"fresh eyes have not seen it since the last change: {len(due)} questions are due (story-check fresh)"]
    return [f"{sum(s['must'] for s in r['said'])} viewers say, each alone, that it must be mended: {', '.join(r['pages']) or 'the book'}: {r['what']}" for r in fresh.remarks() if blocks(r)]
