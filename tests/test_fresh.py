import json
import shutil
import unittest
from unittest import mock

from story_check import book, findings, fresh
from test_checks import FIXTURES, cli, copy_of
from test_eyes import agent, look_fresh as look

try:
    from PIL import Image
except ImportError:
    Image = None

GOOD = "long-candle/good"


class Fresh(unittest.TestCase):
    def setUp(self):
        self.root = copy_of(self, "drawn")
        self.edition = book.load(self.root, "long-candle").editions["good"]
        self.pages = self.edition.pages

    def said(self, *remarks):
        """A look at two pictures where the answers were laid side by side as given."""
        pages = dict(list(self.pages.items())[:2])
        f = fresh.Fresh(self.root / "loose", pages)
        kept = {"figures": {"figures": []}}
        def answer(q):
            if q.name.startswith("gathered-"):
                return {"remarks": list(remarks) if q.name == "gathered-1" else []}
            return kept.get(q.name, {"says": f"{q.name} says: the *arm* is far too long. I like it.", "mend": ["The arm is far too long.", "I’d make it likable"]})
        for r in remarks:
            r.setdefault("overall", False)
        f.eyes.kept = answer
        return f

    def test_viewers_are_told_no_plan_no_words_and_nothing_of_each_other(self):
        look(self.root)
        looks = fresh.of_edition(self.edition).looks()
        self.assertEqual([len([v for v, _ in looks if v.kind == k]) for k in ("alone", "book")], [10, 2])
        for view, q in looks:
            self.assertEqual(q.prompt, fresh.ASK[view.kind] + fresh.MEND.format(would="would buy the book"))
        self.assertEqual(looks[-1][1].images, list(self.pages.values()))

    def test_the_gate_waits_for_them_and_for_every_changed_picture(self):
        self.assertIn("fresh eyes have not seen it", cli("-s", self.root, "gate", GOOD)[1])
        self.assertEqual(cli("-s", self.root, "fresh", GOOD)[0], 1)
        code, out, _ = look(self.root)
        self.assertEqual((code, json.loads(out)["due"], json.loads(out)["remarks"]), (0, [], []))
        self.assertEqual(cli("-s", self.root, "gate", GOOD)[0], 0)
        page = self.pages["3"]
        page.write_bytes(page.read_bytes() + b"changed")
        self.assertIn("fresh eyes have not seen it", cli("-s", self.root, "gate", GOOD)[1])

    def test_only_what_two_viewers_want_mended_blocks(self):
        two = {"what": "The arm is too long.", "pages": [], "said": [{"who": w, "words": "The arm is far too long.", "must": "The arm is far too long"} for w in "AB"]}
        agreed = {"what": "It is likable too.", "pages": [], "said": [{"who": w, "words": "I like it.", "must": "I'd make it likable" if w == "A" else ""} for w in "AB"]}
        one = {"what": "It is likable.", "pages": [], "said": [{"who": "A", "words": "I like it.", "must": ""}]}
        f = self.said(one, agreed, two)
        self.assertEqual([(r["pages"], r["what"], len(r["said"])) for r in f.remarks()], [(["1"], two["what"], 2), (["1"], agreed["what"], 2), (["1"], one["what"], 1)])
        self.assertEqual([(fresh.blocks(r), fresh.goes_along(r)) for r in f.remarks()], [(True, False), (False, True), (False, False)])
        with mock.patch.object(fresh, "of_edition", return_value=f):
            self.assertEqual(fresh.closed_because(self.edition), ["2 viewers say, each alone, that it must be mended: 1: The arm is too long."])

    def test_what_only_a_piece_cut_out_shows_does_not_block(self):
        near, whole = {"must": True, "whole": False}, {"must": True, "whole": True}
        for said, stops in (([near, near], False), ([near, whole], True), ([whole], False), ([near, {"must": False, "whole": True}], False)):
            tried = said == [near, near]
            self.assertEqual(fresh.verdict({"said": said}), "blocks" if stops else "try-once" if tried else "goes-along")
            self.assertEqual([f({"said": said}) for f in (fresh.blocks, fresh.try_once, fresh.goes_along)], [stops, tried, not stops and not tried])

    def test_one_viewer_named_twice_is_one_viewer(self):
        f = self.said({"what": "x", "pages": [], "said": [{"who": "A", "words": "I like it.", "must": ""}, {"who": "A", "words": "far too long", "must": ""}]})
        self.assertEqual(len(f.remarks()[0]["said"]), 1)

    def test_a_sentence_nobody_said_is_no_answer(self):
        for said in ([{"who": "A", "words": "The leg is short."}], [{"who": "Z", "words": "I like it."}], [{"who": "A", "words": "I like it.", "must": "The leg."}], []):
            f = self.said({"what": "x", "pages": [], "said": [{"must": "", **s} for s in said]})
            self.assertEqual(([q.name for q in f.due()], f.remarks()), (["gathered-1"], None))

    def test_a_dummy_is_read_whole_and_never_exported(self):
        pages = [str(p) for p in self.pages.values()]
        with agent(FIXTURES / "fresh.json"):
            code, out, _ = cli("fresh", "--pictures", *pages, "--keep", self.root / "loose", "--dummy", "--eyes")
        self.assertEqual(code, 0)
        self.assertIn("nobody saw how anything is painted", out)
        self.assertIn("can have slipped through", out)
        self.assertEqual(sorted(p.stem for p in (self.root / "loose").glob("*.json")), ["book-viewer-1", "book-viewer-2", "gathered-book"])
        self.edition.info["dummy"] = True
        self.assertEqual(fresh.closed_because(self.edition), ["it is a dummy"])

    def test_what_is_said_of_the_pages_goes_to_whoever_sees_them_all(self):
        pages = [str(p) for p in self.pages.values()]
        shown = "It is a comic, one page in each image."
        with mock.patch.object(fresh.Fresh, "ask", autospec=True, side_effect=lambda self, *_: asked.extend(self.looks()) or []):
            asked = []
            cli("fresh", "--pictures", *pages, "--keep", self.root / "loose", "--book", "--shown", shown, "--eyes")
        self.assertEqual({v.kind for v, q in asked if shown in q.prompt}, {"book"})
        self.assertEqual(cli("fresh", "--pictures", *pages, "--keep", self.root / "loose", "--shown", shown)[0], 2)
        self.assertEqual(cli("-s", self.root, "fresh", GOOD, "--shown", shown)[0], 2)

    def test_loose_pictures_are_not_read_as_a_book(self):
        loose = fresh.Fresh(self.root / "loose", self.pages, book=False)
        self.assertEqual({v.kind for v in loose.views()}, {"alone"})
        self.assertIn("without their book", " ".join(loose.unseen()))

    def test_no_answer_is_never_a_pass(self):
        with agent():
            code, _, err = cli("-s", self.root, "fresh", GOOD, "--eyes")
        self.assertEqual(code, 2)
        self.assertIn("I am sorry", err)

    @unittest.skipUnless(Image, "needs Pillow")
    def test_figures_are_cut_out_and_laid_beside_themselves(self):
        with Image.open(self.pages["1"]) as im:
            w, h = im.size
        answers = json.loads((FIXTURES / "fresh.json").read_text())
        answers["figures"]["figures"] = [{"picture": n, "name": "Hedgehog", "box": [0, 0, w // 2, h // 2]} for n in (1, 2)] + [
            {"picture": 1, "name": "fly", "box": [5, 5, 9, 9]}, {"picture": 1, "name": "owl far off", "box": [0, 0, w // 7, h // 7]}, {"picture": 9, "name": "ghost", "box": [0, 0, w, h]}]
        (self.root / "answers.json").write_text(json.dumps(answers))
        with agent(self.root / "answers.json"):
            code, out, _ = cli("-s", self.root, "--json", "fresh", GOOD, "--eyes")
        self.assertEqual((code, json.loads(out)["due"]), (0, []))
        views = [(v.name, v.pages) for v in fresh.of_edition(self.edition).views() if v.kind in ("large", "sheet")]
        self.assertEqual(views, [("large-hedgehog-1", ["1"]), ("large-hedgehog-2", ["2"]), ("sheet-hedgehog", ["1", "2"])])
        self.assertNotIn("nobody saw one large", out)
        # whether the answers still count is known without the pieces, on a computer without Pillow
        shutil.rmtree(self.root / "books/long-candle/good/fresh/cuts")
        self.assertEqual(fresh.of_edition(self.edition).due(), [])


class NobodyArguesAReaderAway(unittest.TestCase):
    def test_a_readers_remark_cannot_be_closed_or_graded(self):
        root = copy_of(self, "drawn")
        cli("-s", root, "run", GOOD)
        found = json.loads(cli("-s", root, "--json", "findings", GOOD)[1])["findings"]
        rec = next(r for r in found if r["checker"] == "reader")
        self.assertEqual(rec["was_declined"]["by"], "the fixture's author")
        for command in (["decline", GOOD, rec["key"], "--reason", "Meant."], ["seen", GOOD, rec["key"], "--what", "It."], ["grade", GOOD, rec["key"], "SMALL", "--reason", "Meant."]):
            code, _, err = cli("-s", root, *command, "--by", "Ann")
            self.assertEqual(code, 2)
            self.assertIn("what a reader stumbled over", err)


    def test_the_last_decline_is_the_one_that_is_kept(self):
        ledger = findings.Ledger(copy_of(self, "drawn") / "f.json")
        f = findings.Finding("reader", "1", "x", "other", "w", "SMALL")
        ledger.records[f.key] = {"key": f.key, "checker": "reader", "status": "declined", "first_seen": "d", "declined": {"by": "Ben"}, "was_declined": {"by": "Ann"}}
        ledger.merge([f], {})
        self.assertEqual((ledger.records[f.key]["status"], ledger.records[f.key]["was_declined"]), ("open", {"by": "Ben"}))


class NobodyLooked(unittest.TestCase):
    def test_what_was_compared_with_nothing_is_said(self):
        root = copy_of(self, "drawn")
        said = lambda: json.loads(cli("-s", root, "--json", "run", GOOD)[1])["nobody_looked"]
        self.assertNotIn("nib", " ".join(said()))
        state = root / "books/long-candle/good/state.toml"
        state.write_text(state.read_text().replace('5 = "5.png"\n', ""))
        for path in (root / "bible").glob("characters.toml"):
            path.write_text("".join(line for line in path.read_text().splitlines(True) if not line.startswith(("approved", "in_use"))))
        self.assertIn("page 5 is in the state table and has no picture", " ".join(said()))
        self.assertRegex(" ".join(said()), "no approved picture to compare with: .*nib")


class Retired(unittest.TestCase):
    def test_it_is_kept_open_and_never_exported(self):
        root = copy_of(self, "drawn")
        target = "long-candle/faulty"
        key = next(r for r in json.loads(cli("-s", root, "--json", "run", target)[1])["findings"] if r["checker"] != "reader")
        cli("-s", root, "decline", target, key["key"], "--by", "Ann", "--reason", "Meant.")
        before = (root / "books/long-candle/faulty/findings.json").read_text()
        self.assertEqual(cli("-s", root, "retire", target, "--by", "", "--reason", "x")[0], 2)
        self.assertEqual((root / "books/long-candle/faulty/findings.json").read_text(), before)
        code, out, _ = cli("-s", root, "retire", target, "--by", "Ann", "--reason", "It is painted anew.")
        self.assertEqual(code, 0)
        self.assertIn("1 findings", out)
        kept = {r["key"]: r for r in json.loads(cli("-s", root, "--json", "findings", target)[1])["findings"]}
        self.assertEqual(kept[key["key"]]["was_declined"]["by"], "Ann")
        self.assertIn("is retired", cli("-s", root, "run", target)[2])
        self.assertIn("long-candle/faulty: it is retired", json.loads(cli("-s", root, "--json", "run", "long-candle")[1])["nobody_looked"])
        self.assertIn("it is retired: It is painted anew.", cli("-s", root, "gate", target)[1])
        self.assertEqual(cli("-s", root, "fresh", target)[0], 2)
        cli("-s", root, "decline", target, key["key"], "--by", "Ben", "--reason", "No.")
        cli("-s", root, "retire", target, "--by", "Ben", "--reason", "Other words.")
        self.assertEqual(json.loads((root / "books/long-candle/faulty/retired.json").read_text())["by"], "Ann")
        self.assertEqual(cli("-s", root, "retire", target, "--by", "Ann", "--reason", "Again.")[0], 2)
