import json
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from story_check import bible, book, script, state
from story_check.cli import main
from story_check.findings import Finding, Ledger

FIXTURES = Path(__file__).parent / "fixtures"


def copy_of(test, name):
    """A series fixture in a temporary folder that the test may change."""
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    root = Path(tmp.name) / name
    shutil.copytree(FIXTURES / name, root)
    return root


def cli(*args):
    out, err = StringIO(), StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


class Clean(unittest.TestCase):
    def test_no_findings(self):
        code, out, _ = cli("-s", FIXTURES / "clean", "run", "--dry-run")
        self.assertEqual((code, out.strip().splitlines()[0]), (0, "0 open: 0 BREAKS THE STORY, 0 DISTRACTS, 0 SMALL"))


class Faulty(unittest.TestCase):
    """Every planted fault is found, and nothing else."""

    def setUp(self):
        self.bible = bible.load(FIXTURES / "faulty")
        self.book = book.load(FIXTURES / "faulty", "long-candle")
        self.expected = json.loads((FIXTURES / "faulty/expected.json").read_text())

    def compare(self, found, checker):
        self.assertEqual(sorted([f.at, f.about, f.kind, f.grade, f.rule] for f in found), sorted(self.expected[checker]))

    def test_state(self):
        self.compare(state.check(self.bible, self.book.editions["comic"]), "state")

    def test_series(self):
        self.compare(script.check_series(self.bible), "series")

    def test_text(self):
        self.compare(script.check_text(self.bible, self.book), "script")


class BadBible(unittest.TestCase):
    def test_every_problem_is_named(self):
        with self.assertRaises(bible.BibleError) as e:
            bible.load(FIXTURES / "bad-bible")
        self.assertEqual(e.exception.problems, json.loads((FIXTURES / "bad-bible/expected.json").read_text()))


class Findings(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "findings.json"

    def finding(self, basis=None):
        return Finding("picture", "4.2", "candle", "size", "too big", "BREAKS", basis=basis or {})

    def test_repaired_when_no_longer_reported(self):
        ledger = Ledger(self.path)
        ledger.merge([self.finding()], {("picture", "4"): ""})
        ledger.merge([], {("picture", "5"): ""})
        self.assertEqual(len(ledger.with_status("open")), 1, "page 4 was not looked at")
        ledger.merge([], {("picture", "4"): ""})
        self.assertEqual(len(ledger.with_status("repaired")), 1)

    def test_eyes_that_miss_it_on_the_same_picture_have_not_repaired_it(self):
        ledger = Ledger(self.path)
        ledger.merge([self.finding({"4": "same"})], {("picture", "4"): "same"})
        ledger.merge([], {("picture", "4"): "same"})
        self.assertEqual(len(ledger.with_status("open")), 1)
        ledger.merge([], {("picture", "4"): "new"})
        self.assertEqual(ledger.with_status("open"), [])

    def test_declined_stays_declined_and_needs_a_reason(self):
        ledger = Ledger(self.path)
        ledger.merge([self.finding()], {("picture", "4"): ""})
        key = self.finding().key
        with self.assertRaises(ValueError):
            ledger.decline(key, "Ann", " ")
        ledger.decline(key, "Ann", "It is a dream.")
        ledger.merge([self.finding()], {("picture", "4"): ""})
        ledger.save()
        again = Ledger(self.path)
        self.assertEqual(again.with_status("open"), [])
        self.assertEqual(again.records[key]["declined"]["reason"], "It is a dream.")


class CommandLine(unittest.TestCase):
    def test_run_keeps_findings_and_decline_closes_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "series"
            shutil.copytree(FIXTURES / "faulty", root)
            code, out, _ = cli("-s", root, "--json", "run", "long-candle/comic")
            self.assertEqual(code, 1)
            found = json.loads(out)["findings"]
            self.assertEqual(found[0]["grade"], "BREAKS")
            code, *_ = cli("-s", root, "decline", "long-candle/comic", found[0]["key"], "--by", "Ann", "--reason", "A dream.")
            self.assertEqual(code, 0)
            _, out, _ = cli("-s", root, "--json", "run", "long-candle/comic")
            self.assertEqual(len(json.loads(out)["findings"]), len(found) - 1)

    def test_what_cannot_run_exits_2(self):
        self.assertEqual(cli("-s", FIXTURES / "nowhere", "bible")[0], 2)
        self.assertEqual(cli("-s", FIXTURES / "clean", "run", "long-candle/film")[0], 2)
        self.assertEqual(cli("-s", FIXTURES / "clean", "run", "no-book")[0], 2)


class SameAs(unittest.TestCase):
    """bible --same-as REF: a copy of the bible on another branch has not fallen behind."""

    def setUp(self):
        self.root = copy_of(self, "clean")
        self.git = lambda *a: subprocess.run(["git", "-C", str(self.root), *a], check=True, capture_output=True)
        self.git("init", "-q", "-b", "main")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "add", ".")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "one")

    def test_same(self):
        code, out, _ = cli("-s", self.root, "bible", "--same-as", "main")
        self.assertEqual((code, out.strip()), (0, "bible/ is the same as main"))

    def test_changed_added_and_missing(self):
        (self.root / "bible/places.toml").write_text((self.root / "bible/places.toml").read_text() + "\n# later\n")
        (self.root / "bible/extra.toml").write_text("")
        name = sorted(p.name for p in (self.root / "bible").glob("*.toml") if p.name not in ("places.toml", "extra.toml", "series.toml"))[0]
        (self.root / "bible" / name).unlink()
        code, out, _ = cli("-s", self.root, "--json", "bible", "--same-as", "main")
        self.assertEqual(code, 1)
        got = json.loads(out)
        self.assertFalse(got["same"])
        self.assertEqual(sorted((d["file"], d["state"]) for d in got["differ"]), sorted([("places.toml", "changed"), ("extra.toml", "extra"), (name, "missing")]))

    def test_unusual_file_name(self):
        (self.root / "bible/café notes.md").write_text("x")
        self.git("add", ".")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "two")
        code, out, _ = cli("-s", self.root, "bible", "--same-as", "main")
        self.assertEqual((code, out.strip()), (0, "bible/ is the same as main"))

    def test_unknown_ref(self):
        code, _, err = cli("-s", self.root, "bible", "--same-as", "nope")
        self.assertEqual(code, 2)
        self.assertIn("nope: no such commit or branch", err)

    def test_not_a_repository(self):
        plain = copy_of(self, "clean")
        code, out, err = cli("-s", plain, "--json", "bible", "--same-as", "main")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("bible: ", err)


if __name__ == "__main__":
    unittest.main()
