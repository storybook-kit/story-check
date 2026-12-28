import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from story_check import bible, book, picture, words
from test_checks import FIXTURES, cli, copy_of

STUB = f"{sys.executable} {Path(__file__).parent / 'agent.py'}"


def agent(answers=None):
    env = {"STORY_CHECK_AGENT": STUB, "STUB_ANSWERS": str(answers) if answers else ""}
    return mock.patch.dict(os.environ, env)


class Questions(unittest.TestCase):
    """The agent is never told what a picture should show."""

    def test_the_table_does_not_reach_the_agent(self):
        b = bible.load(FIXTURES / "drawn")
        bk = book.load(FIXTURES / "drawn", "long-candle")
        page = bk.editions["good"]
        before = picture.question(b, bk, page, "3").prompt
        row = next(r for r in page.pictures if r["at"] == "3")
        row["who"]["nib"] = {"facing": "left", "wet": False}
        row["props"]["candle"]["size"] = 9.9
        row["show"] = [["nib", "in", "stream"]]
        row["words"] = "He never came to the stream."
        self.assertEqual(picture.question(b, bk, page, "3").prompt, before)


class Asking(unittest.TestCase):
    def test_an_answer_is_kept_and_asked_again_only_when_the_page_changes(self):
        root = copy_of(self, "drawn")
        for looks in root.rglob("looks"):
            for f in looks.iterdir():
                f.unlink()
        with agent(FIXTURES / "nothing-wrong.json"):
            _, out, _ = cli("-s", root, "--json", "run", "long-candle/good", "--eyes")
            first = json.loads(out)
            self.assertEqual((first["due"], first["cost_usd"]), ([], 6.5))
            _, out, _ = cli("-s", root, "--json", "run", "long-candle/good", "--eyes")
            self.assertEqual(json.loads(out)["cost_usd"], 0)
        page = root / "books/long-candle/good/3.png"
        page.write_bytes(page.read_bytes() + b"changed")
        _, out, _ = cli("-s", root, "plan", "long-candle/good")
        self.assertEqual([line.split()[1] for line in out.splitlines()[:-1]], ["picture-3", "likeness-nib-3", "reader"])

    def test_no_answer_is_never_a_pass(self):
        root = copy_of(self, "drawn")
        for f in root.glob("books/long-candle/good/looks/*"):
            f.unlink()
        with agent():
            code, _, err = cli("-s", root, "run", "long-candle/good", "--eyes")
        self.assertEqual(code, 2)
        self.assertIn("I am sorry", err)
        code, out, _ = cli("-s", root, "gate", "long-candle/good")
        self.assertEqual(code, 1)
        self.assertIn("not looked at since the last change", out)


class Drawn(unittest.TestCase):
    """What a real agent saw on the drawn pages and read in the texts, compared with the table. The answers are kept in looks/."""

    def results(self):
        root = copy_of(self, "drawn")
        _, out, _ = cli("-s", root, "--json", "run")
        got = json.loads(out)
        self.assertEqual(got["due"], [], "a question changed: run story-check -s tests/fixtures/drawn run --eyes")
        return got["findings"]

    def test_the_good_edition_has_no_open_finding(self):
        # what a careful reader still remarked on was declined with a reason, as the owner of a real book would
        self.assertEqual([f["wrong"] for f in self.results() if f["book"] == "long-candle" and f["edition"] in ("", "good")], [])

    def test_every_planted_fault_is_found_by_its_checker(self):
        found = {(f["book"], f["edition"], f["checker"], f["at"], f["kind"]) for f in self.results()}
        for fault in json.loads((FIXTURES / "drawn/planted.json").read_text()):
            self.assertIn(tuple(fault[k] for k in ("book", "edition", "checker", "at", "kind")), found, fault["fault"])


class Sizes(unittest.TestCase):
    def setUp(self):
        self.bible = bible.load(FIXTURES / "drawn")

    def seen(self, **thing):
        nib = {"who": "nib", "box": [0, 0, 100, 200], "whole": True, "pose": "standing"}
        return {"characters": [nib], "things": [{"what": "candle", "box": [0, 0, 20, 100], "whole": True, "depth": "same", **thing}]}

    def test_measured_only_side_by_side_and_whole(self):
        self.assertEqual(picture.measured(self.bible, self.seen()), {"candle": 0.5})
        self.assertEqual(picture.measured(self.bible, self.seen(depth="nearer")), {})
        self.assertEqual(picture.measured(self.bible, self.seen(whole=False)), {})


class Words(unittest.TestCase):
    def test_only_what_a_listener_hears_is_counted(self):
        text = "# Title\n_A kind_\n\n### 01\nNib sat down.\n\n**Art direction**\nA long note\nover two lines.\n\nHe slept."
        self.assertEqual(words.told(text), "Nib sat down.\n\nHe slept.")

    def test_grade_rises_with_long_words_and_sentences(self):
        easy = "The cat sat on the mat. It was a big red mat. " * 6
        hard = "Considerable meteorological irregularities notwithstanding, the municipality perseveres. " * 8
        self.assertLess(words.grade(easy), 2)
        self.assertGreater(words.grade(hard), 12)
        self.assertIsNone(words.grade("Too short."))


if __name__ == "__main__":
    unittest.main()
