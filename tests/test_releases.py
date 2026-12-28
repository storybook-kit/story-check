import json
import unittest

from story_check import bible, book, records, releases
from test_checks import cli, copy_of

ISBN_A, ISBN_B = "978-0-306-40615-7", "978-1-4028-9462-6"


class Releases(unittest.TestCase):
    def setUp(self):
        self.root = copy_of(self, "drawn")

    def edition(self, name="good"):
        b = book.load(self.root, "long-candle")
        return b, b.editions[name]

    def record(self, name="good", **changes):
        b, e = self.edition(name)
        given = {"kind": "first", "channel": "shop", "date": "2026-01-10", "approved_by": "Ann", "public_note": "The first edition.",
                 "reason": "It is ready.", "isbn": ISBN_A, **changes}
        return releases.record(b, e, **given)

    def test_a_correction_keeps_the_isbn_and_a_new_edition_does_not(self):
        self.record()
        with self.assertRaisesRegex(releases.ReleaseError, "keeps ISBN"):
            self.record(kind="correction", isbn=ISBN_B)
        with self.assertRaisesRegex(releases.ReleaseError, "cannot keep ISBN"):
            self.record(kind="new-edition")
        self.assertEqual(self.record(kind="correction")["edition"], 1)
        rec = self.record("faulty", kind="new-edition", isbn=ISBN_B)
        self.assertEqual((rec["number"], rec["edition"]), (3, 2))
        self.assertEqual(rec["changes"], {"changed": ["1", "2", "3", "4", "5"], "added": [], "removed": [], "text": False})

    def test_refusals(self):
        with self.assertRaisesRegex(releases.ReleaseError, "gate is closed"):
            self.record(gate=["open: 4.2"])
        with self.assertRaisesRegex(releases.ReleaseError, "not a valid ISBN"):
            self.record(isbn="978-0-306-40615-8")
        with self.assertRaisesRegex(releases.ReleaseError, "no release yet"):
            self.record(kind="correction")
        self.record()
        with self.assertRaisesRegex(releases.ReleaseError, "sold as digital"):
            self.record(kind="correction", channel="print")

    def test_a_book_already_out_is_recorded_as_it_was(self):
        rec = self.record(gate=["open: 4.2"], past=True)
        self.assertEqual(rec["gate_was_closed"], ["open: 4.2"])

    def test_a_changed_file_is_noticed(self):
        rec = self.record()
        self.assertEqual(releases.problems(rec), [])
        page = self.root / "books/long-candle/good/2.png"
        page.write_bytes(b"other")
        self.assertEqual(len(releases.problems(rec)), 1)

    def test_what_a_buyer_may_open(self):
        done = [{"number": 1, "edition": 1}, {"number": 2, "edition": 1}, {"number": 3, "edition": 2}]
        self.assertEqual(releases.access("later-free", done, 2), [2, 3])
        self.assertEqual(releases.access("bought-only", done, 1), [1, 2])
        with self.assertRaisesRegex(releases.ReleaseError, "does not say"):
            releases.access("", done, 1)
        with self.assertRaises(releases.ReleaseError):
            releases.access("later-free", done, 9)

    def test_command_line(self):
        common = ["--channel", "shelf", "--date", "2026-01-10", "--approved-by", "Ann", "--note", "New.", "--why", "Ready."]
        code, _, err = cli("-s", self.root, "release", "record", "long-candle/faulty", "--kind", "first", *common)
        self.assertEqual(code, 2)
        self.assertIn("gate is closed", err)
        self.assertEqual(cli("-s", self.root, "release", "record", "long-candle/faulty", "--kind", "first", "--past", *common)[0], 0)
        case = self.root / "case.html"
        code, out, _ = cli("-s", self.root, "release", "case", "long-candle/good", "--out", case)
        self.assertEqual(code, 0)
        self.assertIn("5 changed", out)
        self.assertEqual(case.read_text().count("<img"), 10)
        code, out, _ = cli("-s", self.root, "release", "access", "long-candle/storybook", "--bought", 1)
        self.assertEqual((code, json.loads(out)["may_open"]), (0, [1]))


class Records(unittest.TestCase):
    def setUp(self):
        self.root = copy_of(self, "drawn")
        self.bible = bible.load(self.root)

    def write(self, page="3", **made):
        b = book.load(self.root, "long-candle")
        return records.write(self.bible, b, b.editions["good"], page, made), b.editions["good"]

    def test_a_new_picture_makes_a_new_version_and_keeps_the_old_record(self):
        first, _ = self.write(tool="a brush", sheets=["../../../sheets/nib-small.png"])
        again, _ = self.write(rights="ours")
        self.assertEqual((again["version"], again["made"]["tool"], again["made"]["rights"]), (1, "a brush", "ours"))
        (self.root / "books/long-candle/good/3.png").write_bytes(b"new")
        second, edition = self.write(why="he was dry")
        self.assertEqual((second["version"], second["replaces"]), (2, {"version": 1, "sha256": first["sha256"], "why": "he was dry"}))
        self.assertEqual([r["version"] for r in records.load(edition)["3"]], [1, 2])

    def test_find(self):
        _, edition = self.write("3", sheets=["../../../sheets/nib-small.png"])
        self.write("5")

        def pages(**query):
            return [r["page"] for r in records.find(self.bible, [edition], **query)]

        self.assertEqual(pages(has=["stream"]), ["3"])
        self.assertEqual(pages(has=["nib"], stage="nib:small"), ["3", "5"])
        self.assertEqual(pages(sheet="nib-small.png"), ["3"])
        self.assertEqual(pages(stale=True), [])
        (self.root / "sheets/nib-small.png").write_bytes(b"new design")
        self.assertEqual(pages(stale=True), ["3"])

    def test_a_made_file_with_an_unknown_name_is_refused(self):
        with self.assertRaisesRegex(ValueError, "unknown in made: colour"):
            self.write(colour="blue")


if __name__ == "__main__":
    unittest.main()
