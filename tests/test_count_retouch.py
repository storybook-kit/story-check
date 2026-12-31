import json
import shutil
import tempfile
import unittest
from pathlib import Path

from story_check import book, counts, retouch
from test_checks import cli, copy_of
from test_eyes import FIXTURES, agent


def edition(pages=None, info=None, folder=Path(".")):
    return book.Edition("e", folder, pages=pages or {"4": Path("4.png")}, info=info or {})


class Counting(unittest.TestCase):
    def test_a_text_that_numbers_nothing_asks_nothing(self):
        self.assertEqual(counts.claims("One morning he set off. It was one o'clock, and he counted to a hundred."), [])
        b = book.Book("b", Path("."), "s", text="He went out alone.")
        self.assertIsNone(counts.question(b, edition(), "4"))

    def test_counts_are_found_in_the_text(self):
        found = [(n, thing) for n, thing, _ in counts.claims("She fell over, with all ten of her legs waving. Four little chicks ran. Both shoes were wet.")]
        self.assertEqual(found, [(10, "legs"), (4, "chicks"), (2, "shoes")])

    def test_a_crabs_eye_stalks_are_not_counted_as_legs(self):
        """A real agent's answer, kept in tests/fixtures/counting: ten legs are her eight walking legs and two claws."""
        root = copy_of(self, "counting")
        _, out, _ = cli("-s", root, "--json", "run", "kaya/good", "--checker", "count")
        got = json.loads(out)
        self.assertEqual((got["due"], [f for f in got["findings"] if f["checker"] == "count"]), ([], []))
        answer = json.loads((root / "books/kaya/good/looks/count-1.json").read_text())["answer"]["counts"][0]
        self.assertEqual((answer["said"], answer["seen"], len(answer["counted"])), (10, 10, 10))
        self.assertTrue(any("eye stalk" in x for x in answer["left_out"]))

    def test_a_count_finding_asks_for_a_count_on_the_painting_before_any_mend(self):
        answer = {"counts": [{"words": "all ten of her legs", "thing": "legs", "said": 10, "seen": 12, "all_shown": True,
                              "counted": [f"leg {i}" for i in range(1, 13)], "left_out": []}]}
        [f] = counts.check(edition(), {"5": answer})
        self.assertIn("leg 12", f.wrong)
        self.assertTrue(f.repair.startswith("Count them yourself on the painting"))

    def test_a_count_that_differs_is_a_finding(self):
        answer = {"counts": [{"words": "all ten of her legs", "thing": "legs", "said": 10, "seen": 12, "all_shown": True, "counted": [], "left_out": []}]}
        [f] = counts.check(edition(), {"5": answer})
        self.assertEqual((f.checker, f.at, f.kind, f.grade), ("count", "5", "count", "DISTRACTS"))
        self.assertIn("12", f.wrong)

    def test_what_may_be_hidden_or_go_on_across_the_gutter_is_no_finding(self):
        answer = {"counts": [{"words": "four chicks", "thing": "chicks", "said": 4, "seen": 3, "all_shown": False, "counted": [], "left_out": []},
                             {"words": "three stairs", "thing": "stairs", "said": 3, "seen": 3, "all_shown": True, "counted": [], "left_out": []}]}
        self.assertEqual(counts.check(edition(), {"2": answer}), [])

    def test_the_key_does_not_hang_on_the_agents_words(self):
        said = lambda thing: {"counts": [{"words": "ten legs", "thing": thing, "said": 10, "seen": 12, "all_shown": True, "counted": [], "left_out": []}]}
        self.assertEqual(counts.check(edition(), {"5": said("legs")})[0].key, counts.check(edition(), {"5": said("walking legs and claws")})[0].key)


class Retouching(unittest.TestCase):
    def mended(self, meant="the fifth stair painted out"):
        """A copy of the drawn fixture whose good edition says page 4 was mended from the faulty edition's page 4."""
        root = copy_of(self, "drawn")
        folder = root / "books/long-candle/good"
        (folder / "before").mkdir()
        shutil.copy(root / "books/long-candle/faulty/4.png", folder / "before/4.png")
        entry = f'{{ file = "before/4.png", meant = "{meant}" }}' if meant else '"before/4.png"'
        state = folder / "state.toml"
        state.write_text(state.read_text() + f"\n[edition.before]\n4 = {entry}\n")
        return root, folder

    def test_only_a_mended_page_is_looked_at_and_with_both_pictures(self):
        root, folder = self.mended()
        e = book.load(root, "long-candle").editions["good"]
        self.assertIsNone(retouch.question(e, "3"))
        q = retouch.question(e, "4")
        self.assertEqual(q.images, [(folder / "before/4.png").absolute(), e.pages["4"]])
        self.assertIn("the fifth stair painted out", q.prompt)

    def test_without_what_was_meant_every_difference_is_asked_for(self):
        root, _ = self.mended(meant="")
        self.assertIn("not written down", retouch.question(book.load(root, "long-candle").editions["good"], "4").prompt)

    def test_a_picture_before_that_is_not_here_keeps_the_gate_closed(self):
        root, folder = self.mended()
        (folder / "before/4.png").unlink()
        self.assertIsNone(retouch.question(book.load(root, "long-candle").editions["good"], "4"))
        code, out, _ = cli("-s", root, "gate", "long-candle/good")
        self.assertEqual(code, 1)
        self.assertIn("page 4: the picture before its mend", out)

    def test_a_wrong_entry_is_named(self):
        root, folder = self.mended()
        state = folder / "state.toml"
        state.write_text(state.read_text().replace('4 = { file = "before/4.png", meant = "the fifth stair painted out" }', "4 = 7"))
        with self.assertRaises(ValueError):
            retouch.befores(book.load(root, "long-candle").editions["good"])

    def test_only_pages_whose_words_number_something_are_asked(self):
        e = book.load(FIXTURES / "drawn", "long-candle").editions["good"]
        b = book.load(FIXTURES / "drawn", "long-candle")
        self.assertEqual([p for p in e.pages if counts.question(b, e, p)], ["3", "4"])
        self.assertEqual(counts.claims("Chapter 1 begins on page 0."), [])

    def test_damage_and_an_undone_mend_are_findings(self):
        answer = {"mend": "partly", "mend_note": "one extra leg is still there",
                  "changes": [{"where": "her shell, top left", "kind": "smear", "what": "the shell's pattern is smeared", "grade": "DISTRACTS"}]}
        found = [(f.checker, f.at, f.kind, f.grade) for f in retouch.check(edition(), {"5": answer})]
        self.assertEqual(found, [("retouch", "5", "smear", "DISTRACTS"), ("retouch", "5", "mend", "DISTRACTS")])
        self.assertEqual(retouch.check(edition(), {"5": {"mend": "done", "mend_note": "", "changes": []}}), [])

    def test_the_look_is_due_again_when_the_picture_before_changes(self):
        root, folder = self.mended()
        with agent(FIXTURES / "nothing-wrong.json"):
            cli("-s", root, "run", "long-candle/good", "--eyes", "--checker", "retouch")
        _, out, _ = cli("-s", root, "plan", "long-candle/good", "--checker", "retouch")
        self.assertNotIn("retouch-4", out)
        before = folder / "before/4.png"
        before.write_bytes(before.read_bytes() + b"another")
        _, out, _ = cli("-s", root, "plan", "long-candle/good", "--checker", "retouch")
        self.assertIn("retouch-4", out)


    def test_a_new_meant_asks_again_and_a_change_it_now_names_is_no_longer_a_finding(self):
        root, folder = self.mended(meant="the fifth stair painted out")
        said = Path(self.enterContext(tempfile.TemporaryDirectory())) / "words.json"
        said.write_text(json.dumps({"answer": {"mend": "done", "mend_note": "", "changes": [
            {"where": "the words", "kind": "other", "what": "a line was reworded", "grade": "BREAKS"}]}, "cost_usd": 0.5}))
        with agent(said):
            _, out, _ = cli("-s", root, "--json", "run", "long-candle/good", "--eyes", "--checker", "retouch")
        self.assertEqual([f["at"] for f in json.loads(out)["findings"] if f["checker"] == "retouch"], ["4"])
        state = folder / "state.toml"
        state.write_text(state.read_text().replace("the fifth stair painted out", "the fifth stair painted out, and a line reworded"))
        _, out, _ = cli("-s", root, "plan", "long-candle/good", "--checker", "retouch")
        self.assertIn("retouch-4", out)
        with agent(FIXTURES / "nothing-wrong.json"):
            _, out, _ = cli("-s", root, "--json", "run", "long-candle/good", "--eyes", "--checker", "retouch")
        self.assertEqual([f for f in json.loads(out)["findings"] if f["checker"] == "retouch"], [])


    def test_a_page_taken_out_of_the_table_leaves_nothing_open(self):
        root, folder = self.mended(meant="the fifth stair painted out")
        said = Path(self.enterContext(tempfile.TemporaryDirectory())) / "smear.json"
        said.write_text(json.dumps({"answer": {"mend": "done", "mend_note": "", "changes": [
            {"where": "the door", "kind": "smear", "what": "the door is smeared", "grade": "DISTRACTS"}]}, "cost_usd": 0.5}))
        with agent(said):
            cli("-s", root, "run", "long-candle/good", "--eyes", "--checker", "retouch")
        state = folder / "state.toml"
        state.write_text(state.read_text().split("\n[edition.before]")[0])     # the page was put back as it was
        with agent(FIXTURES / "nothing-wrong.json"):
            _, out, _ = cli("-s", root, "--json", "run", "long-candle/good", "--eyes", "--checker", "retouch")
        self.assertEqual([f for f in json.loads(out)["findings"] if f["checker"] == "retouch"], [])


if __name__ == "__main__":
    unittest.main()
