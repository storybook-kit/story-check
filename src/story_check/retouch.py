"""The retouch checker: when a page is mended, did the mend change only what it was meant to?

A retouch that takes two legs off a crab can smear her shell on the way. Nobody looks for that, since everybody looks at
the legs. The edition names the picture each mended page replaced, and what the mend was for:

    [edition.before]
    5 = { file = "before/p005.webp", meant = "two of the crab's legs painted out, so she has ten" }
    6 = "before/p006.webp"                  # what it was meant to change not written down

The agent sees the picture before and after, is told what was meant, and names every other difference. An answer is kept
for that pair of pictures, so the look is asked again when either changes.
"""
from __future__ import annotations

from pathlib import Path

from .bible import GRADES
from .eyes import Question
from .findings import Finding
from .schema import TEXT, array, choice, obj

CHECKER = "retouch"
KINDS = ("smear", "blur", "seam", "patch", "lost-detail", "colour", "shape", "added", "removed", "moved", "other")

PROMPT = ("The first picture is a page of a picture book before it was mended. The second is the same page after. {meant}"
          "Compare the two closely, part by part: every figure, face, hand, paw, shell and edge, the background, the light and the colours, "
          "and the words if there are any. List every difference that is not the mend itself: smears, blurred or muddy patches, seams or "
          "boxes where one part was pasted over another, lost texture or detail, colours that shifted, shapes that changed, anything added, "
          "removed or moved. `mend` says whether the mend that was meant is done; `mend_note` what is missing, if anything. `where` says where on the page, in plain words. Grades: BREAKS: a "
          "reader would notice it at once; DISTRACTS: a child who looks closely would ask about it; SMALL: only a side-by-side look finds it. "
          "An empty list is a good answer when only what was meant has changed and it was done.")
SCHEMA = obj(mend=choice(("done", "partly", "not-done", "nothing-was-meant")), mend_note=TEXT, changes=array(obj(where=TEXT, kind=choice(KINDS), what=TEXT, grade=choice(GRADES))))


def befores(edition):
    """{page: (file, what was meant)} of the pages the edition says were mended. Raises ValueError for a file that is not there."""
    out = {}
    for page, entry in edition.info.get("before", {}).items():
        page = str(page)
        name, meant = (entry, "") if isinstance(entry, str) else (entry.get("file", ""), entry.get("meant", ""))
        path = (edition.folder / Path(name).expanduser()).absolute()
        if not name or not path.is_file():
            raise ValueError(f"{edition.folder}/state.toml: before {page}: {path} does not exist")
        out[page] = (path, meant.strip())
    return out


def question(edition, page):
    before = befores(edition).get(page)
    if before is None or page not in edition.pages:
        return None
    file, meant = before
    said = f"The mend was meant to do this: {meant}. " if meant else "What the mend was meant to change is not written down: name every difference. "
    return Question(f"retouch-{page}", PROMPT.format(meant=said), [file, edition.pages[page]], SCHEMA, [page], CHECKER)


def check(edition, answers):
    """`answers` is {page: answer}. A reader's own words change from one look to the next, so a key is made of page and kind."""
    out, seen = [], {}
    for page, answer in answers.items():
        for c in answer["changes"]:
            n = seen[page, c["kind"]] = seen.get((page, c["kind"]), 0) + 1
            kind = c["kind"] if n == 1 else f"{c['kind']} {n}"
            out.append(Finding(CHECKER, page, kind, c["kind"], f"Changed by the mend, besides what it was meant to change: {c['what']} ({c['where']}).",
                               c["grade"], repair="Mend it again from the picture before, changing only what was meant, and look at the two side by side."))
        if answer["mend"] in ("partly", "not-done"):
            out.append(Finding(CHECKER, page, "mend", "mend", f"The mend that was meant is {answer['mend'].replace('-', ' ')}: {answer['mend_note']}",
                               "DISTRACTS", repair="Do the mend that was meant."))
    return out
