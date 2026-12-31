"""One review of one edition: which questions there are, which are still due, and the findings of all checkers."""
from __future__ import annotations

from . import counts, design, lettering, picture, reader, retouch, script, state, words
from .bible import digest
from .book import sha256
from .eyes import Eyes, Misshapen
from .findings import Ledger, page_of

SEEING = ("picture", "lettering", "likeness", "setting", "count", "retouch", "reader")
READING = ("script", "words")


def _put(eyes, questions, tell, again=False):
    """Put questions to the agent one at a time, and return what it answered in a wrong shape."""
    wrong = []
    for i, q in enumerate(questions, 1):
        tell(f"{q.name}: {i} of {len(questions)}")
        try:
            eyes.ask(q, again)
        except Misshapen as e:
            wrong.append(str(e))
    return wrong


class Review:
    def __init__(self, bible, book, edition, checkers=SEEING, page=None):
        self.bible, self.book, self.edition, self.page = bible, book, edition, page
        self.checkers = checkers
        self.eyes = Eyes(edition.folder / "looks")
        self.ledger = Ledger(edition.folder / "findings.json")

    def questions(self):
        """Every question the pages of this edition raise. The reader's comparison follows from the reader's answer."""
        out = []
        if "picture" in self.checkers:
            for page in self.edition.pages:
                q = picture.question(self.bible, self.book, self.edition, page) if self.page in (None, page) else None
                if q:
                    out.append(q)
        if "lettering" in self.checkers:
            asked = (lettering.question(self.bible, self.book, self.edition, p) for p in self.edition.pages if self.page in (None, p))
            out += [q for q in asked if q]
        for page in self.edition.pages:
            if self.page in (None, page) and {"likeness", "setting"} & set(self.checkers):
                out += [q for q in design.questions(self.bible, self.book, self.edition, page) if q.checker in self.checkers]
        for checker, ask in (("count", lambda p: counts.question(self.book, self.edition, p)), ("retouch", lambda p: retouch.question(self.edition, p))):
            if checker in self.checkers:
                out += [q for p in self.edition.pages if self.page in (None, p) and (q := ask(p))]
        if "reader" in self.checkers and self.page is None:
            q = reader.question(self.edition)
            if q:
                out.append(q)
                account = self.eyes.kept(q)
                then = reader.comparison(self.book, account) if account else None
                if then:
                    out.append(then)
        return out

    def due(self):
        return [q for q in self.questions() if self.eyes.kept(q) is None]

    def worded_before(self):
        """The questions whose kept answer was given to an earlier wording."""
        return [q for q in self.questions() if self.eyes.worded_before(q)]

    def ask(self, tell=lambda text: None, again=False):
        """Ask everything that is due, one at a time, and each question once. The reader's answer raises one more.

        `again` first asks what is not due, except the comparison, which follows from the reader's new answer. Returns what was answered in a wrong shape; those questions stay due.
        """
        old = [q for q in self.questions() if q.name != reader.COMPARED and self.eyes.kept(q) is not None] if again else []
        asked, wrong = set(), _put(self.eyes, old, lambda text: tell(f"{text}, again"), again=True)
        while due := [q for q in self.due() if q.name not in asked]:
            wrong += _put(self.eyes, due, tell)
            asked |= {q.name for q in due}
        return wrong

    def _basis(self, checker, page):
        """What a finding about this page rests on: the picture and what it was compared with, and for `retouch` what the mend was meant to change."""
        parts = [sha256(self.edition.pages[page])]
        if checker == "picture":
            rows = [r for r in self.edition.pictures if page_of(r["at"]) == page]
            b = self.bible
            parts += [rows, [b.places.get(r.get("place")) for r in rows], [b.props.get(p) for r in rows for p in r.get("props", {})]]
            parts += [q for r in rows for q in state.named_questions(b, r)]
            story = b.stories.get(self.book.story, {})
            parts += [[who, tall] for r in rows for m in state.moments(r) for who in m.get("who", {}) if (tall := picture.heights(b, who, story))]
        elif checker == "lettering":
            parts.append(lettering.expected(self.bible, self.book, self.edition, page))
        elif checker == "retouch":
            before, meant = retouch.befores(self.edition).get(page, (None, ""))
            parts.append(sha256(before) if before and before.is_file() else "")      # a picture before that is gone keeps the gate shut
            parts.append(meant)         # what was meant decides what counts as a change besides it, so a new meant asks again
        elif checker in ("likeness", "setting"):
            parts += [q.fingerprint("", "") for q in design.questions(self.bible, self.book, self.edition, page) if q.checker == checker]
        return digest(parts)

    def findings(self):
        """(findings, covered) of the free checks and of every answer that is kept. What is due is not covered."""
        found = state.check(self.bible, self.edition, self.bible.stories.get(self.book.story, {}).get("date")) + words.check_edition(self.bible, self.edition)
        covered = {(c, page_of(r["at"])): "" for r in self.edition.pictures for c in ("state", "words")}
        kept = {q.name: a for q in self.questions() if (a := self.eyes.kept(q)) is not None}
        seen = []
        looks = {p: kept[f"picture-{p}"] for p in self.edition.pages if f"picture-{p}" in kept}
        if looks:
            seen += picture.check(self.bible, self.book, self.edition, looks)
            covered |= {(c, p): self._basis("picture", p) for p in looks for c in ("picture", "rights")}
        copied = {p: kept[f"lettering-{p}"] for p in self.edition.pages if f"lettering-{p}" in kept}
        if copied:
            seen += lettering.check(self.bible, self.book, self.edition, copied)
            covered |= {("lettering", p): self._basis("lettering", p) for p in copied}
        designs = {(q.checker, q.about, q.pages[0]): kept[q.name] for q in self.questions() if q.checker in ("likeness", "setting") and q.name in kept}
        if designs:
            seen += design.check(self.bible, self.book, self.edition, designs)
            # a page is covered once every character or place on it has been compared
            waiting = {(q.checker, q.pages[0]) for q in self.questions() if q.checker in ("likeness", "setting") and q.name not in kept}
            covered |= {(c, p): self._basis(c, p) for c, _, p in designs if (c, p) not in waiting}
        for checker, check in (("count", counts.check), ("retouch", retouch.check)):
            answers = {p: kept[f"{checker}-{p}"] for p in self.edition.pages if f"{checker}-{p}" in kept}
            if answers:
                seen += check(self.edition, answers)
                covered |= {(checker, p): self._basis(checker, p) for p in answers}
        # a page whose entry was taken out of [edition.before] is no longer a mend: what was found on it is gone with it
        listed = retouch.befores(self.edition)
        covered |= {("retouch", p): "not a mend" for p in self.edition.pages if p not in listed}
        if "reader" in kept:
            seen += reader.check(self.edition, kept["reader"], kept.get("reader-compared"))
            covered |= {("reader", p): self._basis("reader", p) for p in self.edition.pages}
        for f in seen:
            pages = {page_of(at) for at in (f.at, *f.also)} & set(self.edition.pages)
            f.basis = {p: covered[f.checker, p] for p in sorted(pages) if (f.checker, p) in covered}
        return found + seen, covered

    def update(self, save=True):
        found, covered = self.findings()
        self.ledger.read()
        self.ledger.merge(found, covered)
        if save:
            self.ledger.save()
        return self.ledger

    def nobody_looked(self):
        """What no checker can have seen, however clean the list of findings is."""
        out = [f"page {p} is in the state table and has no picture" for p in dict.fromkeys(page_of(r["at"]) for r in self.edition.pictures) if p not in self.edition.pages]
        if names := design.not_compared(self.bible, self.book, self.edition):
            out.append(f"no approved picture to compare with: {', '.join(names)}")
        return out

    def closed_because(self):
        """Why this edition may not be exported; empty when it may."""
        reasons = []
        pages = {page_of(r["at"]) for r in self.edition.pictures}
        if not self.edition.pictures:
            reasons.append("it has no state table")
        if not self.edition.pages:
            reasons.append("it has no finished pages")
        for page in sorted(pages - set(self.edition.pages)):
            reasons.append(f"page {page} is in the state table and has no picture file")
        for page in sorted(set(self.edition.pages) - pages):
            reasons.append(f"page {page} has a picture file and no row in the state table")
        if "retouch" in self.checkers:
            reasons += retouch.missing(self.edition)
        due = self.due()
        if due:
            reasons.append("not looked at since the last change: " + ", ".join(q.name for q in due))
        reasons += [f"open: {r['at'] or 'book'}: {r['wrong']} ({r['checker']}, id {r['key']})"
                    for r in self.update().with_status("open") if r["grade"] == "BREAKS"]
        return reasons


class TextReview:
    """The review of a book's text. The free checks always run; the reading aloud is an agent's."""

    def __init__(self, bible, book, checkers=READING):
        self.bible, self.book, self.checkers = bible, book, checkers
        self.eyes = Eyes(book.folder / "looks")
        self.ledger = Ledger(book.folder / "findings.json")

    def questions(self):
        asked = {"script": script.question(self.bible, self.book), "words": words.question(self.bible, self.book)}
        return {k: q for k, q in asked.items() if q and k in self.checkers}

    def due(self):
        return [q for q in self.questions().values() if self.eyes.kept(q) is None]

    def worded_before(self):
        return [q for q in self.questions().values() if self.eyes.worded_before(q)]

    def ask(self, tell=lambda text: None, again=False):
        return _put(self.eyes, self.questions().values() if again else self.due(), tell, again)

    def update(self, save=True):
        story = self.bible.stories.get(self.book.story)
        found = script.check_text(self.bible, self.book) + words.check_text(self.bible, self.book)
        found += script.check_story(self.bible, story) if story else []
        covered = {(c, ""): "" for c in ("script", "series", "words")}
        for name, q in self.questions().items():
            answer = self.eyes.kept(q)
            if answer is None:
                # what the last reading found stays open until the new text has been read
                covered.pop((name, ""), None)
            else:
                # it rests on the text and on what the text was read against, so a second reading that misses it does not close it
                covered[name, ""] = digest(q.prompt)
                read = script.check_answer(self.bible, answer) if name == "script" else words.check_answer(answer)
                for f in read:
                    f.basis = {"": covered[name, ""]}
                found += read
        self.ledger.read()
        self.ledger.merge(found, covered)
        if save:
            self.ledger.save()
        return self.ledger
