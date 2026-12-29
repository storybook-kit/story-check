import json
import unittest
from unittest import mock

from story_check import book, hand
from test_checks import FIXTURES, cli, copy_of
from test_eyes import agent, look_fresh

try:
    from PIL import Image
except ImportError:
    Image = None


def pictures(**books):
    return [hand.Picture(b, str(i), None, f"{b} {i}") for b, n in books.items() for i in range(n)]


class OneHand(unittest.TestCase):
    def answered(self, *sorts, some=None):
        """A hand whose viewers sorted by the given functions of a picture."""
        h = hand.Hand("unused", "nib", some or pictures(one=4, two=4))
        answers = {}
        for (q, order), by in zip(h.looks(), sorts):
            piles = {}
            for n, p in enumerate(order, 1):
                piles.setdefault(by(p), []).append(n)
            answers[q.name] = {"piles": [{"pictures": v, "why": "the eyes"} for v in piles.values()], "sure": 50}
        h.eyes.kept = lambda q: answers.get(q.name)
        return h

    def test_the_books_do_not_reach_the_viewers_and_each_sees_another_order(self):
        h = hand.Hand("unused", "nib", pictures(one=4, two=4))
        (q, order), (_, other) = h.looks()
        self.assertEqual(q.prompt, hand.ASK)
        self.assertNotEqual(order, other)
        self.assertEqual(sorted(p.made_of for p in order), sorted(p.made_of for p in other))
        self.assertEqual([o for _, o in h.looks()], [order, other])

    def test_what_follows_from_the_piles(self):
        by_book, all_one, odd = (lambda p: p.book), (lambda p: 0), (lambda p: int(p.page) % 2)
        for sorts, verdict in (((all_one, all_one), "one-hand"), ((by_book, by_book), "seams"), ((by_book, all_one), "unclear"), ((by_book, odd), "unclear")):
            h = self.answered(*sorts)
            self.assertEqual(h.result()["verdict"], verdict)
            self.assertEqual(len(hand.closed_because([h])), int(verdict == "seams"))

    def test_agreement(self):
        self.assertEqual((hand.agreement([0, 0, 1, 1], [1, 1, 0, 0]), hand.agreement([0, 0, 0, 0], [0, 0, 0, 0])), (1, 1))
        self.assertLess(hand.agreement([0, 0, 1, 1], [0, 1, 0, 1]), 0.1)

    def test_a_picture_left_out_is_no_answer(self):
        h = self.answered(lambda p: p.book, lambda p: p.book)
        kept = h.eyes.kept
        h.eyes.kept = lambda q: {**kept(q), "piles": kept(q)["piles"][:1]}
        self.assertEqual((len(h.due()), h.result()["verdict"]), (2, None))
        self.assertIn("nobody has looked", hand.closed_because([h])[0])

    def test_few_pictures_are_refused_and_many_are_spread(self):
        with self.assertRaises(ValueError):
            hand.Hand("unused", "nib", pictures(one=3))
        some = hand.spread(pictures(one=20))
        self.assertEqual((len(some), some[0].page, some[-1].page), (hand.MOST, "0", "19"))


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.root = copy_of(self, "drawn")
        self.pages = [str(self.root / f"books/long-candle/good/{n}.png") for n in range(1, 6)]

    def answers(self, **more):
        path = self.root / "answers.json"
        path.write_text(json.dumps({**json.loads((FIXTURES / "fresh.json").read_text()), **more}))
        return agent(path)

    def test_loose_pictures(self):
        call = ["--json", "hand", "--character", "nib", "--from-book", "one", *self.pages[:3], "--from-book", "two", *self.pages[3:], "--keep", self.root / "looks"]
        self.assertEqual(json.loads(cli(*call)[1])["characters"], {"nib": {"character": "nib", "due": True, "verdict": None}})
        with self.answers(piles={"piles": [{"pictures": [1, 2, 3, 4, 5], "why": "one hand"}], "sure": 90}):
            code, out, _ = cli(*call, "--eyes")
        self.assertEqual((code, json.loads(out)["characters"]["nib"]["verdict"]), (0, "one-hand"))
        self.assertEqual(cli("hand", "--character", "nib", "--from-book", "one", "nowhere.png", "--keep", "x")[0], 2)

    @unittest.skipUnless(Image, "needs Pillow")
    def test_an_edition_beside_the_others_and_the_gate(self):
        target = "long-candle/good"
        state = self.root / "books/long-candle/good/state.toml"
        figures = {"figures": [{"picture": n, "name": "Gray hedgehog", "box": [0, 0, 600, 600]} for n in range(1, 6)]}
        with self.answers(figures=figures):
            cli("-s", self.root, "fresh", target, "--eyes", "--at-once", 4)
        self.assertIn("[edition.figures]", cli("-s", self.root, "run", target)[1])
        self.assertEqual(cli("-s", self.root, "gate", target)[0], 0)
        state.write_text(state.read_text().replace("[edition.pages]", '[edition.figures]\nnib = "gray hedgehog"\n\n[edition.pages]', 1))
        self.assertIn("nobody has looked whether nib is one drawing", cli("-s", self.root, "gate", target)[1])
        with self.answers(piles={"piles": [{"pictures": [1, 2], "why": "round eyes"}, {"pictures": [3, 4, 5], "why": "dots"}], "sure": 60}):
            code, out, _ = cli("-s", self.root, "hand", target, "--eyes")
        # the stub sorts by number, and each viewer has another order: so they cut elsewhere
        self.assertEqual(code, 0)
        self.assertIn("unclear", out)
        self.assertIn("round eyes", out)
        with mock.patch.object(hand.Hand, "result", return_value={"character": "nib", "due": False, "verdict": "seams", "agree": 1.0, "viewers": []}):
            self.assertEqual(cli("-s", self.root, "hand", target)[0], 1)
            self.assertIn("nib comes apart", cli("-s", self.root, "gate", target)[1])

    def test_too_few_pictures_are_said(self):
        look_fresh(self.root)
        edition = book.load(self.root, "long-candle").editions["good"]
        edition.info["figures"] = {"nib": "gray hedgehog"}
        hands, blind = hand.of_edition(self.root, edition)
        self.assertEqual(hands, {})
        self.assertIn("too few large pictures", blind[0])
