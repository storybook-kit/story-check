import json
import unittest
from unittest import mock

from story_check import bible, book, records, releases, store
from test_checks import cli, copy_of
from test_eyes import look_fresh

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
        self.assertEqual(rec["changes"], {"changed": ["1", "2", "3", "4", "5"], "added": [], "removed": [], "text": False, "words": []})

    def test_the_words_in_the_pictures_are_compared(self):
        first = self.record()
        b, e = self.edition()
        e.pictures[3]["words"] = ["He walked until he was dry."]
        diff = releases.differences(first, releases.draft(b, e))
        self.assertEqual((diff["changed"], diff["text"], diff["words"]), ([], False, [e.pictures[3]["at"]]))
        case = self.root / "case.html"
        releases.case(first, releases.draft(b, e), [], case, self.root)
        self.assertIn(f"the words in the pictures changed in {e.pictures[3]['at']}", case.read_text())
        # a release recorded before the words were kept says nothing about them
        old = {k: v for k, v in first.items() if k != "words"}
        self.assertIn("not known", releases.words_note(releases.differences(old, releases.draft(b, e))))

    def test_words_that_come_and_go_and_none_at_all(self):
        def words(old, new):
            return releases.differences({"pages": {}, "words": old}, {"pages": {}, "words": new})["words"]
        said = {"2": ["Nib sat."], "10": ["He slept."]}
        self.assertEqual((words(said, {}), words({}, said), words({}, {})), (["2", "10"], ["2", "10"], []))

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
        self.assertEqual(releases.problems(rec, self.root), [])
        page = self.root / "books/long-candle/good/2.png"
        page.write_bytes(b"other")
        self.assertEqual(len(releases.problems(rec, self.root)), 1)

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
        code, out, _ = cli("-s", self.root, "--json", "release", "access", "long-candle/storybook", "--bought", 1)
        self.assertEqual((code, json.loads(out)["may_open"]), (0, [1]))
        look_fresh(self.root)
        self.assertEqual(cli("-s", self.root, "release", "record", "long-candle/good", "--kind", "new-edition", *common)[0], 0)
        code, out, _ = cli("-s", self.root, "--json", "release", "list", "long-candle/storybook")
        self.assertEqual((code, [r["number"] for r in json.loads(out)["releases"]]), (0, [1, 2]))
        code, out, _ = cli("-s", self.root, "release", "compare", "long-candle/storybook", "--old", 1, "--new", 2)
        self.assertEqual((code, out.splitlines()[0]), (0, "changed: 1, 2, 3, 4, 5"))
        self.assertEqual(cli("-s", self.root, "release", "compare", "long-candle/storybook", "--old", 1, "--new", 9)[0], 2)
        for n in (1, 2):
            cli("-s", self.root, "release", "copy", "long-candle/storybook", "--release", n, "--at", "https://drive.example/candle", "--date", "2026-01-11")
        self.assertEqual(cli("-s", self.root, "release", "check", "long-candle/storybook")[0], 0)
        (self.root / "books/long-candle/good/2.png").unlink()
        (self.root / "books/long-candle/good/state.toml").unlink()
        code, out, _ = cli("-s", self.root, "--json", "release", "check", "long-candle/storybook")
        self.assertEqual((code, json.loads(out)["problems"]), (1, {"2": [f"{self.root.resolve()}/books/long-candle/good/2.png is gone"]}))

    def test_a_bad_date_and_a_missing_file_are_named(self):
        with self.assertRaisesRegex(releases.ReleaseError, "'soon', not YYYY-MM-DD"):
            self.record(date="soon")
        code, _, err = cli("-s", self.root, "record", "long-candle/good", "--made", self.root / "no.json")
        self.assertEqual(code, 2)
        self.assertIn("--made", err)

    def test_a_release_holds_on_another_computer(self):
        rec = self.record(files=[self.root / "books/long-candle/story.md"])
        self.assertEqual((rec["pages"]["2"]["file"], rec["files"][0]["file"]), ("books/long-candle/good/2.png", "books/long-candle/story.md"))
        self.assertEqual(releases.problems(rec, copy_of(self, "drawn")), [])

    def test_a_release_names_the_version_of_each_picture(self):
        cli("-s", self.root, "record", "long-candle/good", "--page", "3")
        rec = self.record()
        self.assertEqual((rec["pages"]["3"]["version"], rec["pages"]["2"]["version"]), (1, None))


    def test_a_file_of_a_newer_format_is_not_guessed_at(self):
        self.record()
        path = self.root / "books/long-candle/releases/storybook/1.json"
        path.write_text(json.dumps({"format": store.FORMAT + 1, "number": 1}))
        code, _, err = cli("-s", self.root, "release", "check", "long-candle/storybook")
        self.assertEqual(code, 2)
        self.assertIn("update story-check", err)

    def test_a_book_may_be_a_link_to_another_disk(self):
        there = copy_of(self, "drawn") / "art"
        (self.root / "books/long-candle").rename(there)
        (self.root / "books/long-candle").symlink_to(there)
        bk = book.load(self.root, "long-candle")
        self.assertEqual(releases.pages(bk.editions["good"])["2"]["file"], "books/long-candle/good/2.png")

    def test_a_preview_is_kept_and_is_no_release(self):
        code, out, err = cli("-s", self.root, "release", "preview", "long-candle/faulty", "--date", "2026-01-02", "--seen-by", "the owner",
                             "--note", "A first look.", "--why", "Replaced: the candle grows.")
        self.assertEqual((code, out.splitlines()[0]), (0, "long-candle storybook, preview 1, 2026-01-02, seen by the owner"), err)
        self.assertEqual(cli("-s", self.root, "release", "access", "long-candle/storybook", "--bought", 1)[0], 2)
        self.assertIn("5 changed", cli("-s", self.root, "release", "case", "long-candle/good", "--out", self.root / "case.html")[1])
        rec = self.record(copies=["https://drive.example/candle"])
        self.assertEqual((rec["number"], rec["kind"], rec["changes"]["changed"]), (1, "first", ["1", "2", "3", "4", "5"]))
        code, out, _ = cli("-s", self.root, "release", "check", "long-candle/storybook")
        self.assertEqual((code, out), (1, "preview 1: no copy of the pages outside this computer is written down (release copy)\n"))
        code, out, err = cli("-s", self.root, "release", "copy", "long-candle/storybook", "--preview", 1, "--at", "the blue disk", "--holds", "pages",
                             "--date", "2026-01-03")
        self.assertEqual((code, out.splitlines()[-1]), (0, "    kept at: the blue disk (pages, 2026-01-03)"), err)
        code, out, _ = cli("-s", self.root, "release", "check", "long-candle/storybook")
        self.assertEqual((code, out), (0, "1 releases and 1 previews can be made again exactly, and each names a copy outside this computer.\n"))
        with self.assertRaises(releases.ReleaseError):
            releases.preview(*self.edition(), date="2026-01-03", seen_by=" ", public_note="x", reason="y")

    def test_where_the_files_are_kept_is_added_and_the_record_stays(self):
        rec = self.record()
        path = self.root / "books/long-candle/releases/storybook/1.json"
        before, bk = path.read_bytes(), self.edition()[0]
        self.assertEqual(releases.copies(bk, rec), [])
        for place in ("the blue disk", "https://drive.example/candle"):
            kept = releases.add_copy(bk, rec, at=place, date="2026-01-11")
        self.assertEqual([c["at"] for c in kept], ["the blue disk", "https://drive.example/candle"])
        self.assertEqual((path.read_bytes(), len(releases.load(bk, "storybook"))), (before, 1))
        self.assertEqual(cli("-s", self.root, "release", "copy", "long-candle/storybook", "--release", 7, "--at", "x", "--date", "2026-01-11")[0], 2)

    def test_a_copy_of_some_files_is_not_a_copy_of_all(self):
        rec, bk = self.record(files=[self.root / "books/long-candle/story.md"]), self.edition()[0]
        releases.add_copy(bk, rec, at="the blue disk", date="2026-01-11", holds="pages")
        releases.add_copy(bk, rec, at="the red disk", date="2026-01-11", holds="other", note="the art before lettering")
        self.assertEqual(releases.not_copied(bk, rec), ["files"])
        code, out, _ = cli("-s", self.root, "--json", "release", "check", "long-candle/storybook")
        self.assertEqual((code, json.loads(out)["no_copy"], json.loads(out)["problems"]), (1, {"1": ["files"]}, {}))
        releases.add_copy(bk, rec, at="the green disk", date="2026-01-11", holds="files")
        self.assertEqual(releases.not_copied(bk, rec), [])
        with self.assertRaisesRegex(releases.ReleaseError, "in the note"):
            releases.add_copy(bk, rec, at="the red disk", date="2026-01-11", holds="other")

    def test_a_damaged_copy_is_named_and_a_failed_one_does_not_ask_for_a_second_record(self):
        rec, bk = self.record(copies=["the blue disk"]), self.edition()[0]
        there = self.root / "books/long-candle/releases/storybook/copies/release-1"
        stray = there / "1 (conflicted copy).json"
        stray.write_text(next(there.glob("*.json")).read_text().replace("blue", "red"))
        self.assertEqual({c["at"] for c in releases.copies(bk, rec)}, {"the blue disk", "the red disk"})
        with self.assertRaisesRegex(releases.ReleaseError, "recorded already"):
            releases.add_copy(bk, rec, at="the blue disk", date=rec["date"])
        stray.write_text('{"at": "x"}')
        with self.assertRaisesRegex(releases.ReleaseError, "damaged"):
            releases.copies(bk, rec)
        with mock.patch.object(releases, "add_copy", side_effect=OSError("disk full")), self.assertRaisesRegex(releases.ReleaseError, "do not record it again"):
            releases.preview(*self.edition(), date="2026-01-03", seen_by="Ann", public_note="x", reason="y", copies=["the blue disk"])
        self.assertEqual(len(releases.previews(bk, "storybook")), 1)

    def test_a_copy_on_the_same_disk_is_no_copy(self):
        for place, says in ((str(self.root), "same disk"), (" ", "say where"), ("https://ann:secret@drive.example/x", "password")):
            with self.assertRaisesRegex(releases.ReleaseError, says):
                self.record(copies=[place])
        self.assertEqual(releases.load(self.edition()[0], "storybook"), [])

    def test_a_release_cut_off_is_named(self):
        self.record()
        for text, says in (("", "cut off"), ('{"number": 1', "put it back from a copy")):
            (self.root / "books/long-candle/releases/storybook/1.json").write_text(text)
            code, _, err = cli("-s", self.root, "release", "list", "long-candle/storybook")
            self.assertEqual(code, 2)
            self.assertIn(says, err)

    def test_a_disk_without_hard_links_will_do(self):
        with mock.patch("os.link", side_effect=PermissionError("not permitted")):
            self.assertEqual(self.record()["number"], 1)
            with self.assertRaises(FileExistsError):
                store.write_json(self.root / "books/long-candle/releases/storybook/1.json", {}, new=True)

    def test_a_release_is_not_written_over(self):
        path = self.root / "1.json"
        store.write_json(path, {"a": 1}, new=True)
        with self.assertRaises(FileExistsError):
            store.write_json(path, {"a": 2}, new=True)
        self.assertEqual((json.loads(path.read_text()), list(self.root.glob(".*.tmp"))), ({"a": 1}, []))

    def test_a_history_to_read(self):
        story = self.root / "books/long-candle/story.md"
        self.assertEqual(cli("-s", self.root, "release", "history", "long-candle")[0], 2)
        releases.preview(*self.edition("faulty"), date="2026-01-10", seen_by="Ann", public_note="The proof.", reason="To see it on paper.", files=[story])
        self.record(copies=["the blue disk"], outside_number="B-7")
        code, out, err = cli("-s", self.root, "release", "history", "long-candle")
        self.assertEqual(code, 0, err)
        self.assertLess(out.index("First edition (release 1)"), out.index("Not yet for sale: preview 1"))
        for line in ("- **Pages:** changed: 1, 2, 3, 4, 5", "- **Kept at:** the blue disk (all, 2026-01-10)", "- **Number outside:** B-7", "- **Seen by:** Ann",
                     "- **NOT FINISHED:** no copy of the pages and files outside the computer is written down", "nothing to compare with"):
            self.assertEqual(out.count(line), 1, line)
        five = [self.root / f"books/long-candle/good/{n}.png" for n in range(1, 6)]
        releases.preview(*self.edition(), date="2026-01-11", seen_by="Ann", public_note="On the shelf.", reason="To read.", files=five)
        code, out, _ = cli("-s", self.root, "release", "history", "long-candle")
        self.assertIn("- **Files:** 5, 1.png to 5.png; their sums are in the record", out)
        page = self.root / "HISTORY.md"
        self.assertEqual(cli("-s", self.root, "release", "history", "long-candle/storybook", "--out", page)[:2], (0, f"{page} is written.\n"))
        self.assertEqual(page.read_text(encoding="utf-8"), out)
        self.assertEqual(cli("-s", self.root, "release", "history", "long-candle", "--out", self.root / "nowhere/HISTORY.md")[0], 2)
        self.assertEqual(cli("-s", self.root, "release", "history", "long-candle/comic")[0], 2)
        self.assertEqual(json.loads(cli("-s", self.root, "--json", "release", "history", "long-candle")[1])["products"]["storybook"][1]["kind"], "first")

    def test_a_shops_own_record_names_the_same_files(self):
        story, candle = self.root / "books/long-candle/story.md", self.root / "books/long-candle/good/2.png"
        releases.preview(*self.edition(), date="2026-01-02", seen_by="Ann", public_note="x", reason="y", files=[story])
        self.record(files=[story, candle])

        def shop(name, *files):
            path = self.root / name
            path.write_text(json.dumps({"state": "live", "files": [{"sha256": book.sha256(f)} for f in files]}))
            return path

        def agree(*paths):
            code, out, err = cli("-s", self.root, "release", "agree", "long-candle/storybook", *paths)
            return code, out + err
        old, new, other = shop("1.json", story), shop("2.json", candle, story), shop("3.json", candle)
        self.assertEqual(agree(old, new), (0, "The same files as First edition (release 1).\n"))
        self.assertIn("older one here (Not yet for sale: preview 1)", agree(old)[1])
        code, said = agree(new, other)
        self.assertEqual((code, "3.json: no release or preview here has exactly these files" in said), (1, True))
        kinds = [p["kind"] for f in (old, other) for p in json.loads(cli("-s", self.root, "--json", "release", "agree", "long-candle/storybook", f)[1])["problems"]]
        self.assertEqual(kinds, ["older-than-newest", "unknown-files"])
        for text in ("no json", "[]", '{"files": []}', '{"files": [{"sha256": "abc"}]}'):
            other.write_text(text)
            self.assertEqual(agree(other)[0], 2, text)


class Records(unittest.TestCase):
    def setUp(self):
        self.root = copy_of(self, "drawn")
        self.bible = bible.load(self.root)

    def write(self, page="3", **made):
        b = book.load(self.root, "long-candle")
        return records.write(self.bible, b, b.editions["good"], page, made), b.editions["good"]

    def test_a_new_picture_makes_a_new_version_and_keeps_the_old_record(self):
        first, _ = self.write(tool="a brush", sheets=["sheets/nib-small.png"])
        again, _ = self.write(rights="ours")
        self.assertEqual((again["version"], again["made"]["tool"], again["made"]["rights"]), (1, "a brush", "ours"))
        (self.root / "books/long-candle/good/3.png").write_bytes(b"new")
        second, edition = self.write(why="he was dry")
        self.assertEqual((second["version"], second["replaces"]), (2, {"version": 1, "sha256": first["sha256"], "why": "he was dry"}))
        self.assertEqual([r["version"] for r in records.load(edition)["3"]], [1, 2])

    def test_find(self):
        _, edition = self.write("3", sheets=["sheets/nib-small.png"])
        self.write("5")

        def pages(**query):
            return [r["page"] for r in records.find(self.bible, [edition], **query)]

        self.assertEqual(pages(has=["stream"]), ["3"])
        self.assertEqual(pages(has=["nib"], stage="nib:small"), ["3", "5"])
        self.assertEqual(pages(sheet="nib-small.png"), ["3"])
        self.assertEqual(pages(sheet="sheets/nib-small.png"), ["3"])
        self.assertEqual(pages(sheet="old/nib-small.png"), [])
        self.assertEqual(pages(stale=True), [])
        (self.root / "sheets/nib-small.png").write_bytes(b"new design")
        self.assertEqual(pages(stale=True), ["3"])

    def test_command_line(self):
        code, out, _ = cli("-s", self.root, "record", "long-candle/good")
        self.assertEqual((code, len(out.splitlines())), (0, 5))
        code, out, _ = cli("-s", self.root, "find", "--has", "stream")
        self.assertEqual((code, out.splitlines()[-1]), (0, "2 pictures"))

    def test_a_made_file_with_an_unknown_name_is_refused(self):
        with self.assertRaisesRegex(ValueError, "unknown in made: colour"):
            self.write(colour="blue")


if __name__ == "__main__":
    unittest.main()
