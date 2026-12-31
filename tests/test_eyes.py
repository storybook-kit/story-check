import json
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

from story_check import bible, book, eyes, lettering, picture, reader, review, words
from test_checks import FIXTURES, cli, copy_of

STUB = f"{sys.executable} {Path(__file__).parent / 'agent.py'}"


def agent(answers=None):
    env = {"STORY_CHECK_AGENT": STUB, "STUB_ANSWERS": str(answers) if answers else ""}
    return mock.patch.dict(os.environ, env)


def look_fresh(root, target="long-candle/good"):
    """Let the stub be every viewer of an edition, with nothing that two of them say."""
    with agent(FIXTURES / "fresh.json"):
        return cli("-s", root, "--json", "fresh", target, "--eyes", "--at-once", 4)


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
            self.assertEqual((first["due"], first["cost_usd"]), ([], 10.0))
            _, out, _ = cli("-s", root, "--json", "run", "long-candle/good", "--eyes")
            self.assertEqual(json.loads(out)["cost_usd"], 0)
        page = root / "books/long-candle/good/3.png"
        page.write_bytes(page.read_bytes() + b"changed")
        _, out, _ = cli("-s", root, "plan", "long-candle/good")
        self.assertEqual([line.split()[1] for line in out.splitlines()[:-1]], ["picture-3", "lettering-3", "likeness-nib-3", "count-3", "reader"])

    def test_a_second_reading_that_misses_a_fault_does_not_close_it(self):
        root = copy_of(self, "drawn")
        story = root / "books/warm-evening/story.md"
        def wrong():
            _, out, _ = cli("-s", root, "findings", "warm-evening")
            return "frozen in the night" in out
        cli("-s", root, "run", "warm-evening")
        with agent(FIXTURES / "nothing-wrong.json"):
            cli("-s", root, "run", "warm-evening", "--eyes", "--again")
            self.assertTrue(wrong())
            story.write_text(story.read_text().replace("had frozen in the night", "was low"))
            cli("-s", root, "run", "warm-evening", "--eyes")
            self.assertFalse(wrong())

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


    def test_an_answer_of_the_wrong_shape_is_refused_and_not_kept(self):
        for wrong in ('{"answer": null}', '{"answer": {}}', '{"answer": {"panels": [{"panel": "one"}]}}'):
            root = copy_of(self, "drawn")
            looks = root / "books/long-candle/good/looks"
            for f in looks.iterdir():
                f.unlink()
            (root / "wrong.json").write_text(wrong)
            with agent(root / "wrong.json"):
                code, _, err = cli("-s", root, "run", "long-candle/good", "--eyes")
            self.assertEqual((code, list(looks.iterdir())), (2, []), wrong)
            self.assertIn("picture-1: answer", err)
            self.assertIn("picture-2: answer", err)

    def test_what_a_failed_run_cost_is_said(self):
        root = copy_of(self, "drawn")
        for f in root.glob("books/long-candle/good/looks/*"):
            f.unlink()
        (root / "wrong.json").write_text('{"answer": {}, "cost_usd": 0.5}')
        with agent(root / "wrong.json"):
            code, out, _ = cli("-s", root, "--json", "run", "long-candle/good", "--eyes", "--checker", "picture")
        out = json.loads(out)
        self.assertEqual((code, out["cost_usd"], len(out["failed"]), len(out["due"])), (2, 2.5, 5, 5))

    def test_a_finding_declined_during_a_run_stays_declined(self):
        root = copy_of(self, "drawn")
        b, bk = bible.load(root), book.load(root, "long-candle")
        running = review.Review(b, bk, bk.editions["faulty"])
        key = next(iter(running.update().with_status("open")))["key"]
        cli("-s", root, "decline", "long-candle/faulty", key, "--by", "Ann", "--reason", "Meant.")
        self.assertEqual(running.update().records[key]["status"], "declined")

    def test_a_kept_answer_that_cannot_be_read_is_asked_again(self):
        root = copy_of(self, "drawn")
        (root / "books/long-candle/good/looks/picture-2.json").write_text("{")
        _, out, _ = cli("-s", root, "plan", "long-candle/good")
        self.assertIn("long-candle/good picture-2", out)

    def test_the_agent_is_not_given_files_outside_its_folder(self):
        with mock.patch("subprocess.run", return_value=mock.Mock(stdout='{"structured_output": {}}', returncode=0)) as run:
            eyes._claude("Look.", "/somewhere", {}, "m", "low")
        self.assertNotIn("--allowedTools", run.call_args.args[0])
        self.assertEqual(run.call_args.kwargs["cwd"], "/somewhere")

    def test_a_story_without_a_date_can_be_compared_too(self):
        root = copy_of(self, "drawn")
        (root / "books/long-candle/book.toml").write_text('story = "unknown"\n')
        characters = root / "bible/characters.toml"
        characters.write_text(characters.read_text().replace('name = "Nib"', 'name = "Nib"\napproved = "sheets/nib-small.png"'))
        with agent(FIXTURES / "nothing-wrong.json"):
            code, _, err = cli("-s", root, "run", "long-candle/good", "--eyes")
        self.assertNotEqual(code, 2, err)


class Again(unittest.TestCase):
    def test_every_question_is_put_once(self):
        root = copy_of(self, "drawn")
        b, bk = bible.load(root), book.load(root, "long-candle")
        r = review.Review(b, bk, bk.editions["good"])
        put = []
        with agent(FIXTURES / "nothing-wrong.json"):
            r.ask(put.append, again=True)
        names = [p.split(":")[0] for p in put]
        self.assertEqual(sorted(names), sorted(set(names)))
        self.assertIn(reader.COMPARED, names)

    def test_it_needs_eyes(self):
        code, _, err = cli("-s", copy_of(self, "drawn"), "run", "long-candle/good", "--again")
        self.assertEqual(code, 2)
        self.assertIn("--again needs --eyes", err)


class Printed(unittest.TestCase):
    def test_a_line_that_cannot_be_filled_in_is_named(self):
        root = copy_of(self, "drawn")
        with open(root / "bible/series.toml", "a") as f:
            f.write('\n[[volumes.print]]\npage = "back"\ntext = "Vol. {titel}"\n')
        code, _, err = cli("-s", root, "bible")
        self.assertEqual(code, 2)
        self.assertIn("{titel}", err)


class Decisions(unittest.TestCase):
    def test_a_decided_repair_keeps_the_finding_open(self):
        root = copy_of(self, "drawn")
        _, out, _ = cli("-s", root, "--json", "run", "long-candle/faulty")
        key = json.loads(out)["findings"][0]["key"]
        self.assertEqual(cli("-s", root, "decide", "long-candle/faulty", key, "--by", "Ann", "--repair", "Shorten it.")[0], 0)
        cli("-s", root, "run", "long-candle/faulty")
        rec = next(f for f in json.loads(cli("-s", root, "--json", "findings", "long-candle/faulty")[1])["findings"] if f["key"] == key)
        self.assertEqual((rec["status"], rec["decided"]["repair"]), ("open", "Shorten it."))

    def test_only_an_open_finding_can_be_decided(self):
        root = copy_of(self, "drawn")
        key = json.loads(cli("-s", root, "--json", "run", "long-candle/faulty")[1])["findings"][0]["key"]
        cli("-s", root, "decline", "long-candle/faulty", key, "--by", "Ann", "--reason", "Meant.")
        code, _, err = cli("-s", root, "decide", "long-candle/faulty", key, "--by", "Ann", "--repair", "Shorten it.")
        self.assertEqual(code, 2)
        self.assertIn("is declined, not open", err)

    def ledger(self):
        root = copy_of(self, "drawn")
        keys = [f["key"] for f in json.loads(cli("-s", root, "--json", "run", "long-candle/faulty")[1])["findings"]]
        return root, keys

    def test_left_alone_names_what_is_there_why_and_who_decided(self):
        root, keys = self.ledger()
        before = len(json.loads(cli("-s", root, "--json", "left", "long-candle/faulty")[1])["left"])
        cli("-s", root, "decline", "long-candle/faulty", keys[0], "--by", "Ann", "--reason", "It is a dream.")
        cli("-s", root, "decide", "long-candle/faulty", keys[1], "--by", "Ben", "--repair", "Shorten it.")
        for command in ("left", "run"):
            out = cli("-s", root, command, "long-candle/faulty")[1].split("Left alone\n")[1]
            self.assertEqual(len(out.splitlines()), before)
            self.assertRegex(out, r"Left by Ann, \d{4}-\d\d-\d\d: It is a dream\.")
            self.assertRegex(out, r"Not mended yet\. Ben decided, \d{4}-\d\d-\d\d: Shorten it\.")
            self.assertEqual(out.count("Left by Ann"), 1)
        self.assertEqual([r["key"] for r in json.loads(cli("-s", root, "--json", "run", "long-candle/faulty")[1])["left"] if r["status"] == "declined" and r["declined"]["by"] == "Ann"], [keys[0]])

    def test_a_repair_somebody_saw_is_not_left_alone_until_the_fault_is_reported_again(self):
        root, keys = self.ledger()
        self.assertEqual(cli("-s", root, "seen", "long-candle/faulty", keys[0], "--by", "Ann", "--what", "Shorter in version 2.")[0], 0)
        kept = lambda: {r["key"]: r["status"] for r in json.loads(cli("-s", root, "--json", "findings", "long-candle/faulty", "--status", "all")[1])["findings"]}
        self.assertEqual(kept()[keys[0]], "repaired")
        self.assertNotIn(keys[0], [r["key"] for r in json.loads(cli("-s", root, "--json", "left", "long-candle/faulty")[1])["left"]])
        cli("-s", root, "run", "long-candle/faulty")        # the picture is still the old one
        self.assertEqual(kept()[keys[0]], "open")

    def test_run_and_left_give_the_same_list_in_one_shape(self):
        root, _ = self.ledger()
        for target in ("long-candle/faulty", "long-candle"):
            cli("-s", root, "run", target)
            ran, kept = (json.loads(cli("-s", root, "--json", c, target)[1])["left"] for c in ("run", "left"))
            self.assertEqual(ran, kept)
            self.assertEqual({r["book"] for r in kept}, {"long-candle"})
            self.assertIn("faulty", {r["edition"] for r in kept})
        self.assertNotIn("left", json.loads(cli("-s", root, "--json", "run")[1]))

    def test_a_declined_finding_that_was_mended_after_all_keeps_who_declined_it(self):
        root, keys = self.ledger()
        cli("-s", root, "decline", "long-candle/faulty", keys[0], "--by", "Ann", "--reason", "It is a dream.")
        see = ("-s", root, "seen", "long-candle/faulty", keys[0], "--by", "Ben", "--what", "Shorter in version 2.")
        code, out, _ = cli(*see)
        self.assertEqual(code, 0)
        self.assertIn("declined by Ann", out)
        kept = lambda: next(r for r in json.loads(cli("-s", root, "--json", "findings", "long-candle/faulty", "--status", "all")[1])["findings"] if r["key"] == keys[0])
        self.assertEqual((kept()["status"], kept()["was_declined"]["reason"]), ("repaired", "It is a dream."))
        self.assertEqual(cli(*see)[0], 2)       # repaired already
        cli("-s", root, "run", "long-candle/faulty")
        self.assertEqual((kept()["status"], kept()["was_declined"]["by"], kept()["seen"]["by"]), ("open", "Ann", "Ben"))

    def test_findings_of_a_newer_format_are_refused(self):
        root, _ = self.ledger()
        path = root / "books/long-candle/faulty/findings.json"
        data = json.loads(path.read_text())
        path.write_text(json.dumps({**data, "format": eyes.FORMAT + 1}))
        code, _, err = cli("-s", root, "left", "long-candle/faulty")
        self.assertEqual(code, 2)
        self.assertIn("update story-check", err)

    def test_a_grade_somebody_gave_outlives_the_next_run(self):
        root, _ = self.ledger()
        rec = next(r for r in json.loads(cli("-s", root, "--json", "findings", "long-candle/faulty")[1])["findings"] if r["grade"] != "SMALL")
        reason = "The notes allow this; the notes should change."
        self.assertEqual(cli("-s", root, "grade", "long-candle/faulty", rec["key"], "SMALL", "--by", "Ann", "--reason", reason)[0], 0)
        _, out, _ = cli("-s", root, "run", "long-candle/faulty")
        self.assertIn(f"Graded by Ann: {reason}", out)
        now = next(r for r in json.loads(cli("-s", root, "--json", "findings", "long-candle/faulty")[1])["findings"] if r["key"] == rec["key"])
        self.assertEqual(now["grade"], "SMALL")

    def test_grading_and_seeing_need_a_reason(self):
        root, keys = self.ledger()
        for command in (("grade", "long-candle/faulty", keys[0], "SMALL", "--by", "Ann", "--reason", " "),
                        ("seen", "long-candle/faulty", keys[0], "--by", " ", "--what", "It is gone.")):
            self.assertEqual(cli("-s", root, *command)[0], 2)

    def test_an_answer_to_an_earlier_wording_of_the_reader_still_counts(self):
        edition = book.load(FIXTURES / "drawn", "long-candle").editions["good"]
        q = reader.question(edition)
        old = eyes.Question(q.name, q.earlier[0], q.images, q.schema, q.pages)
        self.assertNotEqual(old.prompt, q.prompt)
        self.assertIn(old.fingerprint("m", "e"), q.fingerprints("m", "e"))
        self.assertNotEqual(old.fingerprint("m", "e"), q.fingerprint("m", "e"))

    def test_a_run_names_the_answers_graded_by_an_earlier_wording(self):
        root = copy_of(self, "drawn")
        run = lambda: json.loads(cli("-s", root, "--json", "run", "long-candle/good")[1])["worded_before"]
        self.assertEqual(run(), ["long-candle/good reader"])        # the fixture's reader answered before children were named
        self.assertIn("Graded by an earlier wording", cli("-s", root, "run", "long-candle/good")[1])
        with agent(FIXTURES / "nothing-wrong.json"):
            cli("-s", root, "run", "long-candle/good", "--eyes", "--again", "--checker", "reader")
        self.assertEqual(run(), [])

    def test_the_reader_sees_the_pages_in_the_order_of_the_table(self):
        edition = book.load(copy_of(self, "drawn"), "long-candle").editions["good"]
        one, two, three, *_ = edition.pages.values()
        edition.pages = {"cover": one, "1": two, "closing": three}
        q = reader.question(edition)
        self.assertEqual((q.pages, q.images), (["cover", "1", "closing"], [one, two, three]))
        self.assertIn("named, in order: cover, 1, closing.", q.prompt)

    def test_a_reader_who_names_two_pages_means_the_first(self):
        edition = book.load(FIXTURES / "drawn", "long-candle").editions["good"]
        problem = {"at": "3, 4", "also": [], "kind": "other", "about": "", "wrong": "w", "believes": "b", "repair": "r", "grade": "SMALL"}
        self.assertEqual(reader.check(edition, {"problems": [problem]})[0].at, "3")


class Gate(unittest.TestCase):
    def test_open_for_the_good_edition(self):
        root = copy_of(self, "drawn")
        look_fresh(root)
        code, out, _ = cli("-s", root, "gate", "long-candle/good")
        self.assertEqual((code, out), (0, "long-candle/good may be exported.\n"))

    def test_closed_while_a_story_break_is_open(self):
        code, out, _ = cli("-s", copy_of(self, "drawn"), "gate", "long-candle/faulty")
        self.assertEqual(code, 1)
        self.assertIn("open: 3: candle measures", out)

    def test_closed_by_the_text_and_by_a_page_without_a_row(self):
        root = copy_of(self, "drawn")
        code, out, _ = cli("-s", root, "gate", "warm-evening/first")
        self.assertEqual(code, 1)
        self.assertIn("open in the text", out)
        state = root / "books/long-candle/good/state.toml"
        text = state.read_text()
        state.write_text(text[:text.rindex("[[picture]]")])
        self.assertIn("page 5 has a picture file and no row", cli("-s", root, "gate", "long-candle/good")[1])


class PropsInTime(unittest.TestCase):
    """A prop that comes into the series later leaves the questions about earlier books as they were."""

    def setUp(self):
        self.root = copy_of(self, "drawn")

    def question(self, prop="", row=None):
        props = self.root / "bible/props.toml"
        kept = props.read_text()
        props.write_text(kept + prop)
        b, long_candle = bible.load(self.root), book.load(self.root, "long-candle")
        props.write_text(kept)
        good = long_candle.editions["good"]
        good.pictures[0].update(row or {})
        return picture.question(b, long_candle, good, good.pictures[0]["at"].split(".")[0]).fingerprint("", "")

    def test_only_a_prop_of_its_time_is_asked_about(self):
        kite = '\n[[prop]]\nid = "kite"\nlook = "a red kite"\n'
        before = self.question()
        self.assertNotEqual(self.question(kite), before)
        self.assertEqual(self.question(kite + "from = 2001-06-11\n"), before)       # the story is on 2001-06-10
        self.assertEqual(self.question(kite + "until = 2001-06-09\n"), before)
        self.assertNotEqual(self.question(kite + "from = 2001-06-10\n"), before)

    def test_a_prop_the_table_names_is_asked_about_all_the_same(self):
        late = '\n[[prop]]\nid = "kite"\nlook = "a red kite"\nfrom = 2001-06-11\n'
        for row in ({"absent": ["kite"]}, {"show": [["kite", "above", "nib"]]}):
            self.assertNotEqual(self.question(late, row), self.question("", row))

    def test_a_prop_before_its_time_in_the_table_is_a_finding(self):
        props = self.root / "bible/props.toml"
        props.write_text(props.read_text() + "from = 2001-06-11\n")
        out = json.loads(cli("-s", self.root, "--json", "run", "long-candle/good")[1])
        self.assertEqual({(f["about"], f["rule"]) for f in out["findings"] if f["kind"] == "out-of-time"}, {("candle", "CANDLE")})

    def test_dates_the_wrong_way_round_are_refused(self):
        props = self.root / "bible/props.toml"
        props.write_text(props.read_text() + "from = 2001-06-11\nuntil = 2001-06-10\n")
        with self.assertRaisesRegex(bible.BibleError, "prop candle: from is after until"):
            bible.load(self.root)


class NamedQuestions(unittest.TestCase):
    """A question written once in the bible is asked of the pictures it is meant for, and of no others."""

    def setUp(self):
        self.root = copy_of(self, "drawn")
        shutil.copy(FIXTURES / "questions.toml", self.root / "bible/questions.toml")

    def asked(self):
        """The pages of the good edition whose question holds `way-round`."""
        b, long_candle = bible.load(self.root), book.load(self.root, "long-candle")
        good = long_candle.editions["good"]
        return [p for p in good.pages if "- way-round: " in picture.question(b, long_candle, good, p).prompt]

    def change(self, file, old, new):
        path = self.root / file
        text = path.read_text()
        self.assertEqual(text.count(old), 1)
        path.write_text(text.replace(old, new))

    def test_nobody_is_asked_until_somebody_names_it(self):
        self.assertEqual(self.asked(), [])

    def test_a_part_of_a_place_asks_where_the_picture_is_beside_it(self):
        self.change("bible/places.toml", 'look = "a stream crossing the grass"', 'look = "a stream crossing the grass"\nquestions = ["way-round"]')
        self.assertEqual(self.asked(), ["2", "3"])
        self.change("books/long-candle/good/state.toml", 'at = "5"', 'at = "5"\nmoment = [{ place = "way-home", who = { nib = { beside = "stream" } } }]')
        self.assertEqual(self.asked(), ["2", "3", "5"])

    def test_a_prop_asks_wherever_it_is_shown_and_a_row_for_itself(self):
        self.change("books/long-candle/good/state.toml", 'at = "2"', 'at = "2"\nquestions = ["way-round"]')
        self.assertEqual(self.asked(), ["2"])
        self.change("bible/props.toml", 'against = "nib"', 'against = "nib"\nquestions = ["way-round"]')
        self.assertEqual(self.asked(), ["1", "2", "3", "4", "5"])

    def test_a_wrong_answer_names_the_rule(self):
        b = bible.load(self.root)
        row = {"at": "2", "questions": ["way-round"]}
        def found(answer):
            panel = {"panel": 1, "characters": [], "things": [], "others": [], "letters": [], "answers": [{"id": "way-round", "answer": answer}]}
            page = book.Edition("e", Path("."), pages={"2": Path("x")}, pictures=[row])
            return [(f.rule, f.grade) for f in picture.check(b, None, page, {"2": {"panels": [panel]}})]
        self.assertEqual(found("over the stream"), [])
        self.assertEqual(found("round the end of the stream"), [("NO-WAY-ROUND", "BREAKS")])

    def test_one_name_without_a_list(self):
        self.change("books/long-candle/good/state.toml", 'at = "2"', 'at = "2"\nquestions = "way-round"')
        self.assertEqual(self.asked(), ["2"])
        self.change("bible/props.toml", 'against = "nib"', 'against = "nib"\nquestions = "way-round"')
        self.assertEqual(self.asked(), ["1", "2", "3", "4", "5"])

    def test_question_and_questions_are_not_taken_for_each_other(self):
        self.change("bible/props.toml", 'against = "nib"', 'against = "nib"\nquestions = [{ id = "way-round" }]')
        self.change("bible/places.toml", 'one_way = true', 'one_way = true\nquestion = ["way-round"]')
        with self.assertRaises(bible.BibleError) as e:
            bible.load(self.root)
        self.assertEqual([p.split(";")[0] for p in e.exception.problems],
                         ["prop candle: questions names questions of questions.toml by id", "place way-home: question holds whole questions"])
        self.change("books/long-candle/good/state.toml", 'at = "2"', 'at = "2"\nquestion = ["way-round"]')
        with self.assertRaisesRegex(book.BookError, "2: question holds whole questions; to name one"):
            book.load(self.root, "long-candle")

    def test_wrong_names_are_told(self):
        self.change("books/long-candle/good/state.toml", 'at = "2"', 'at = "2"\nquestions = ["way-around"]')
        self.assertIn("way-around is not a question in the bible", cli("-s", self.root, "run", "long-candle/good", "--dry-run")[1])
        self.change("bible/props.toml", 'against = "nib"', 'against = "nib"\nquestions = ["way-around"]')
        self.change("bible/questions.toml", 'expect = ["over the stream", ', 'expect = ["under the stream", ')
        with self.assertRaises(bible.BibleError) as e:
            bible.load(self.root)
        self.assertEqual(e.exception.problems, ["question way-round: expects 'under the stream', which is not one of its options",
                                                "prop candle: asks way-around, which is not a question"])


class Drawn(unittest.TestCase):
    """What a real agent saw on the drawn pages and read in the texts, compared with the table. The answers are kept in looks/."""

    def results(self):
        root = copy_of(self, "drawn")
        _, out, _ = cli("-s", root, "--json", "run")
        got = json.loads(out)
        self.assertEqual(got["due"], [], "a question changed: run story-check -s tests/fixtures/drawn run --eyes")
        return got["findings"]

    def test_the_good_edition_has_nothing_open_but_a_readers_small_remark(self):
        # it had been declined, which nobody can do any more with what a reader stumbled over
        self.assertEqual([(f["checker"], f["grade"]) for f in self.results() if f["book"] == "long-candle" and f["edition"] in ("", "good")], [("reader", "SMALL")])

    def test_every_planted_fault_is_found_by_its_checker(self):
        found = {(f["book"], f["edition"], f["checker"], f["at"], f["kind"]) for f in self.results()}
        for fault in json.loads((FIXTURES / "drawn/planted.json").read_text()):
            self.assertIn(tuple(fault[k] for k in ("book", "edition", "checker", "at", "kind")), found, fault["fault"])


class Lettering(unittest.TestCase):
    def found(self, words, *writing, volume=None):
        b = bible.load(FIXTURES / "drawn")
        b.series["volumes"]["print"] = [{"page": "back", "text": "Vol. {number}: {title}"}]
        page = book.Edition("e", Path("."), volume=volume, pages={"back": Path("x")}, pictures=[{"at": "back", "words": words}])
        answer = {"writing": [{"text": t, "where": "balloon"} for t in writing]}
        return [(f.kind, f.grade) for f in lettering.check(b, None, page, {"back": answer})]

    def test_case_punctuation_and_line_breaks_do_not_count(self):
        self.assertEqual(self.found(["Are you a lamp?", "No."], "ARE YOU A LAMP", "no"), [])
        self.assertEqual(self.found("Nib sat. He slept.", "Nib sat.", "He slept."), [])
        self.assertEqual(self.found(["Nib sat.", "He slept."], "Nib sat. He slept."), [])

    def test_a_text_of_signs_alone_is_not_asked_for(self):
        self.assertEqual(self.found(["?!", "Nib sat."], "Nib sat."), [])
        self.assertEqual(self.found(["?!", "Nib sat."], "?!", "Nib sat."), [])

    def test_a_misprint_a_gap_and_too_much(self):
        self.assertEqual(self.found("Three stairs up to it", "Tree stairs up to it"), [("differs", "DISTRACTS")])
        self.assertEqual(self.found(["Nib sat.", "Good night, moon."], "Nib sat."), [("missing", "BREAKS")])
        self.assertEqual(self.found("Nib sat.", "Nib sat.", "Good night."), [("extra", "DISTRACTS")])

    def test_the_back_names_the_volume(self):
        self.assertEqual(self.found("Nib sat.", "Nib sat.", "Vol. 1: The Small Year", volume=1), [])
        self.assertEqual(self.found("Nib sat.", "Nib sat.", volume=1), [("missing", "DISTRACTS")])
        self.assertEqual(self.found("Nib sat.", "Nib sat.", "Vol. 1: The Small Year", volume=2)[0][0], "missing")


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


class SideBySide(unittest.TestCase):
    """Two characters with their feet on one line are measured against each other."""

    def found(self, nib, odd, stage="size = { rule = { id = \"NIB-SIZE\", source = \"owner\", date = 2026-01-06 } }", take=None, **row):
        root = copy_of(self, "drawn")
        people = root / "bible/characters.toml"
        text = people.read_text().replace('look = "a small hedgehog', f'height = 0.6\nsitting = 0.5\n{stage}\nlook = "a small hedgehog')
        people.write_text(text + "sitting = 1.0\n")
        def one(who, box, pose="sitting", whole=True):
            return {"who": who, "box": box, "whole": whole, "facing": "left", "pose": pose, "wet": False, "holds": []}
        panel = {"panel": 1, "characters": [one("nib", *nib), one("odd", *odd)], "things": [], "others": [], "letters": []}
        page = book.Edition("e", Path("."), pages={"2": Path("x")}, pictures=[{"at": "2", "who": {"nib": {}, "odd": {}}, **row}])
        got = picture.check(bible.load(root), book.load(root, "long-candle"), page, {"2": {"panels": [panel]}})
        return [getattr(f, take) if take else (f.rule, f.wrong) for f in got if f.kind == "height"]

    def test_too_big_and_too_small(self):
        odd = [[200, 0, 300, 200]]
        self.assertEqual(self.found([[0, 100, 80, 200]], odd), [])
        self.assertEqual(self.found([[0, 82, 80, 200]], odd), [])       # a box drawn by eye is not exact
        self.assertEqual(self.found([[0, 40, 80, 200]], odd), [("NIB-SIZE", "nib, sitting, measures 0.8 beside odd, sitting; the bible says 0.5")])
        self.assertEqual(self.found([[0, 40, 80, 200]], odd, stage="")[0][0], "NIB-SMALL")
        self.assertEqual(len(self.found([[0, 160, 80, 200]], odd)), 1)

    def test_the_rule_gives_the_grade(self):
        rule = 'size = { rule = { id = "NIB-SIZE", source = "owner", date = 2026-01-06, grade = "BREAKS" } }'
        self.assertEqual(self.found([[0, 40, 80, 200]], [[200, 0, 300, 200]], stage=rule, take="grade"), ["BREAKS"])

    def test_only_what_can_be_compared(self):
        big, odd = [0, 40, 80, 200], [200, 0, 300, 200]
        self.assertEqual(self.found([[0, 80, 80, 240]], [odd]), [])         # nearer to us
        self.assertEqual(self.found([big, "sitting", False], [odd]), [])
        self.assertEqual(self.found([big, "running"], [odd]), [])
        self.assertEqual(self.found([[0, 140, 80, 200], "standing"], [odd]), [])    # its head may be down
        self.assertEqual(self.found([big], [odd, "standing"]), [])          # the bible has no standing size for odd
        self.assertEqual(self.found([big], [odd], aside=True), [])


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
