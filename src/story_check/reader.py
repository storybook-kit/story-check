"""The blind reader: sees only the finished pages, says what happens, and what does not add up.

A second question, without pictures, lays the reader's account beside the story's text. The reader never sees the text.
"""
from __future__ import annotations

from .bible import GRADES
from .eyes import Question
from .findings import Finding, page_of, place_key
from .schema import TEXT, array, choice, obj

CHECKER = "reader"
COMPARED = "reader-compared"      # the question that follows from the reader's answer
KINDS = ("order", "place", "object", "size", "who", "wet-or-dry", "side", "cause", "words", "drawing", "other")
MARKS = {"BREAKS": "a reader follows a wrong story, or none",
         "DISTRACTS": "a reader stops and wonders, or a child who follows, counts or looks for somebody or something would ask about it",
         "SMALL": "only a second look finds it, and no child would ask"}
# Answers to these earlier wordings still count: they asked for the same problems, and `run` says that their grades follow the old wording.
# Whoever changes MARKS adds the replaced wording here, or every book has to be read again.
EARLIER_MARKS = ({"BREAKS": "a reader follows a wrong story, or none", "DISTRACTS": "a reader stops and wonders", "SMALL": "only a second look finds it"},)

PROMPT = """You are the first reader of a picture book or comic. You know nothing about it. Look at every page in order, closely.

First, panel by panel, say in a few plain words what you see happen and what you believed at that moment, also where you were wrong or unsure.
Name a place "PAGE.PANEL", with the page name given below and panels counted in reading order from 1; for a page with one picture give only the page name.

Then go through the whole book again, once for each of these: where everybody stands from one picture to the next; every thing that is carried, its size against whoever carries it, and what it loses; steps, doors, gates, paths and water, which side they are on and where they lead; wet and dry; who or what appears or vanishes; what causes what; whether each balloon belongs to its speaker; whether words and picture agree. Compare each picture with the ones before it.

List every problem once, with the panel that should be repaired as `at` and the other panels it concerns in `also`. `believes` is what a reader would wrongly believe. `repair` is the smallest change that mends it. Marks: """


def _prompt(edition, pages, marks):
    prompt = PROMPT + "; ".join(f"{k}: {v}" for k, v in marks.items()) + ".\n\nThe pages are named, in order: " + ", ".join(pages) + "."
    if edition.info.get("shown"):
        # how the pages lie, such as "each image is one page; facing pages are one picture"; never what they mean
        prompt += " " + edition.info["shown"]
    return prompt


def question(edition):
    pages = list(edition.pages)     # as the table lists them: names such as "closing" and "back" do not say where they stand
    if not pages:
        return None
    schema = obj(story=TEXT, pictures=array(obj(at=TEXT, happens=TEXT)),
                     problems=array(obj(at=TEXT, also=array(TEXT), kind=choice(KINDS), about=TEXT, wrong=TEXT, believes=TEXT, repair=TEXT,
                                            grade=choice(GRADES))))
    return Question("reader", _prompt(edition, pages, MARKS), [edition.pages[p] for p in pages], schema, pages,
                    earlier=[_prompt(edition, pages, m) for m in EARLIER_MARKS])


def comparison(book, account):
    """The question that lays the reader's account beside the text, or None when the book has no text."""
    if not book.text.strip():
        return None
    told = account["story"] + "\n" + "\n".join(f"{p['at']}: {p['happens']}" for p in account["pictures"])
    prompt = ("Below are a story as it was written, and what a reader understood from the finished pages without having seen the text. "
              "The pages may tell it in other words, and may leave out what a storyteller says: that is no fault. List only events, causes or endings of the "
              "written story that this reader understood wrongly or missed, so that the story no longer works for them. `at` is the panel in the reader's "
              f"account where it went wrong.\n\n<story>\n{book.text}\n</story>\n\n<reader>\n{told}\n</reader>")
    return Question(COMPARED, prompt, [], obj(missed=array(obj(at=TEXT, event=TEXT, understood=TEXT, grade=choice(GRADES)))),
                    account and sorted({page_of(p["at"]) for p in account["pictures"]}, key=place_key))


def check(edition, account, compared=None):
    out, seen = [], {}
    known = {r["at"] for r in edition.pictures} | set(edition.pages)

    def add(at, kind, **rest):
        at = at.split(",")[0].strip()      # "4, 5" and "4," are about page 4 first
        # a reader's own words change from one reading to the next, so the key is made of place and kind
        n = seen[at, kind] = seen.get((at, kind), 0) + 1
        out.append(Finding(CHECKER, at if at in known else page_of(at), kind if n == 1 else f"{kind} {n}", kind, **rest))

    for p in account["problems"]:
        add(p["at"], p["kind"], wrong=p["wrong"] + (f" (with {', '.join(p['also'])})" if p["also"] else ""), believes=p["believes"],
            repair=p["repair"], grade=p["grade"], also=p["also"])
    for m in (compared or {}).get("missed", []):
        add(m["at"], "missed", wrong=f"the story says: {m['event']}", believes=m["understood"], grade=m["grade"],
            repair="Show it, or say it in words.")
    return out
