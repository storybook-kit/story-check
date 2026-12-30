"""The bible: a series' rules as TOML files, loaded, cross-checked and indexed by rule id.

A rule is the `rule` table of any entry: `id`, `source` and `date`, with optional `words` (the rule as its
author said it), `grade`, and `may_bend = true` for a rule that a picture may break on purpose, with its reason
kept. The entry around it is what the rule says in data.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

GRADES = ("BREAKS", "DISTRACTS", "SMALL")
VOLUMES_BY = ("story-time", "release", "none")
SIZE_WAYS = ("only-shrinks", "only-grows", "constant", "any")
# file name -> the array of tables it holds
LISTS = {
    "characters": "character",
    "places": "place",
    "props": "prop",
    "timeline": "story",
    "style": "edition",
    "facts": "fact",
    "questions": "question",
}


class BibleError(Exception):
    """The bible cannot be used. `problems` lists everything that is wrong, not only the first thing."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


@dataclass(frozen=True)
class Rule:
    id: str
    source: str
    date: dt.date
    words: str
    grade: str | None
    may_bend: bool
    where: str
    digest: str     # changes when the rule or the entry it belongs to changes


@dataclass
class Bible:
    root: Path
    name: str = ""
    series: dict = field(default_factory=dict)
    characters: dict = field(default_factory=dict)
    places: dict = field(default_factory=dict)
    props: dict = field(default_factory=dict)
    stories: dict = field(default_factory=dict)
    editions: dict = field(default_factory=dict)
    facts: dict = field(default_factory=dict)
    questions: dict = field(default_factory=dict)
    watches: list = field(default_factory=list)
    volumes: list = field(default_factory=list)
    rules: dict = field(default_factory=dict)

    @property
    def volumes_by(self):
        return self.series.get("volumes", {}).get("by", "none")

    def stage_on(self, character, date):
        """The stage a character is in on a date, or None when the bible gives none for it."""
        for stage in self.characters[character].get("stage", []):
            if within(date, stage):
                return stage
        return None

    def rule_id(self, entry, fallback=""):
        return entry.get("rule", {}).get("id", fallback)


def digest(value):
    """A stable hash of any TOML or JSON value."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def within(date, span):
    """Whether a date lies in an entry's from/until; a missing end is open."""
    return not (("from" in span and date < span["from"]) or ("until" in span and date > span["until"]))


def _read(path, problems):
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        return {}
    except tomllib.TOMLDecodeError as e:
        problems.append(f"{path.name}: not valid TOML: {e}")
        return {}


def _collect_rules(entry, where, bible, problems):
    """Index every `rule` table inside an entry, at any depth."""
    if isinstance(entry, list):
        for i, item in enumerate(entry):
            name = item.get("id", i + 1) if isinstance(item, dict) else i + 1
            _collect_rules(item, f"{where} {name}", bible, problems)
        return
    if not isinstance(entry, dict):
        return
    rule = entry.get("rule")
    if rule is not None:
        missing = [k for k in ("id", "source", "date") if not rule.get(k)]
        if missing:
            problems.append(f"{where}: its rule has no {' and no '.join(missing)}")
        elif type(rule["date"]) is not dt.date:
            problems.append(f"{where}: rule {rule['id']}: date is not a plain date such as 2026-01-31")
        elif rule.get("grade") not in (None, *GRADES):
            problems.append(f"{where}: rule {rule['id']}: grade is not one of {', '.join(GRADES)}")
        elif rule["id"] in bible.rules:
            problems.append(f"{where}: rule id {rule['id']} is already used by {bible.rules[rule['id']].where}")
        else:
            bible.rules[rule["id"]] = Rule(rule["id"], rule["source"], rule["date"], rule.get("words", ""),
                                           rule.get("grade"), bool(rule.get("may_bend")), where, digest(entry))
    for key, value in entry.items():
        if key != "rule":
            _collect_rules(value, f"{where} {key}" if isinstance(value, list) else where, bible, problems)


def _by_id(items, where, problems):
    out = {}
    for i, item in enumerate(items):
        if not item.get("id"):
            problems.append(f"{where} {i + 1}: no id")
        elif item["id"] in out:
            problems.append(f"{where}: id {item['id']} is used twice")
        else:
            out[item["id"]] = item
    return out


def _check_span(entry, where, problems):
    for key in ("from", "until", "date"):
        if key in entry and type(entry[key]) is not dt.date:
            problems.append(f"{where}: {key} is not a plain date")
            return False
    if "from" in entry and "until" in entry and entry["from"] > entry["until"]:
        problems.append(f"{where}: from is after until")
        return False
    return True


def questions_mixed_up(entry):
    """What is wrong when `question`, which holds whole questions, and `questions`, which names the bible's, are taken for each other."""
    if not all(isinstance(q, dict) for q in _listed(entry.get("question", []))):
        return "question holds whole questions; to name one of questions.toml, write questions = [\"ID\"]"
    if not all(isinstance(q, str) for q in _listed(entry.get("questions", []))):
        return "questions names questions of questions.toml by id; a whole question stands in question"
    return ""


def _listed(value):
    return value if isinstance(value, list) else [value]


def _check_questions(b, problems):
    for q in b.questions.values():
        where = f"question {q['id']}"
        if missing := [k for k in ("ask", "options", "expect") if not q.get(k)]:
            problems.append(f"{where}: no {' and no '.join(missing)}")
            continue
        expect = q["expect"] if isinstance(q["expect"], list) else [q["expect"]]
        problems += [f"{where}: expects {e!r}, which is not one of its options" for e in expect if e not in q["options"]]
    parts = [(f"place {p['id']}: {m.get('id')}", m) for p in b.places.values() for m in p.get("landmark", [])]
    for where, entry in [(f"prop {p['id']}", p) for p in b.props.values()] + parts:
        if wrong := questions_mixed_up(entry):
            problems.append(f"{where}: {wrong}")
            continue
        problems += [f"{where}: asks {name}, which is not a question" for name in _listed(entry.get("questions", [])) if name not in b.questions]
    problems += [f"place {p['id']}: {wrong}" for p in b.places.values() if (wrong := questions_mixed_up(p))]


def _cross_check(b, problems):
    _check_questions(b, problems)
    for c in b.characters.values():
        where, last = f"character {c['id']}", None
        for stage in c.get("stage", []):
            at = f"{where} stage {stage.get('id', '?')}"
            if not stage.get("id"):
                problems.append(f"{where}: a stage has no id")
            if not _check_span(stage, at, problems):
                continue
            if last and ("until" not in last or stage.get("from", dt.date.min) <= last["until"]):
                problems.append(f"{at}: overlaps the stage before it")
            last = stage
    for p in b.places.values():
        _check_span(p, f"place {p['id']}", problems)
        for other in p.get("leads_to", []):
            if other not in b.places:
                problems.append(f"place {p['id']}: leads to {other}, which is not a place")
        if p.get("home") and p["home"] not in b.places:
            problems.append(f"place {p['id']}: home {p['home']} is not a place")
        for part in p.get("landmark", []):
            for other in part.get("joins", []):
                if other not in b.places:
                    problems.append(f"place {p['id']}: {part.get('id')} joins {other}, which is not a place")
    for p in b.props.values():
        _check_span(p, f"prop {p['id']}", problems)
        if p.get("size", "any") not in SIZE_WAYS:
            problems.append(f"prop {p['id']}: size is not one of {', '.join(SIZE_WAYS)}")
        if p.get("against") and p["against"] not in b.characters:
            problems.append(f"prop {p['id']}: measured against {p['against']}, who is not a character")
    if b.volumes_by not in VOLUMES_BY:
        problems.append(f"series: volumes.by is not one of {', '.join(VOLUMES_BY)}")
    numbers = [v.get("number") for v in b.volumes]
    if len(set(numbers)) != len(numbers) or None in numbers:
        problems.append("series: every volume needs its own number")
    for v in b.volumes:
        _check_span(v, f"volume {v.get('number')}", problems)
    for i, line in enumerate(b.series.get("volumes", {}).get("print", []), 1):
        where = f"series: volumes.print {i}"
        if not line.get("page") or not line.get("text"):
            problems.append(f"{where}: needs page and text")
            continue
        try:
            line["text"].format(number=1, title="")
        except (KeyError, IndexError, ValueError, AttributeError):
            problems.append(f"{where}: {line['text']!r} may use {{number}} and {{title}} and no other braces")
    for s in b.stories.values():
        where = f"story {s['id']}"
        if "date" not in s:
            problems.append(f"{where}: no date")
        _check_span(s, where, problems)
        if s.get("home") and s["home"] not in b.places:
            problems.append(f"{where}: home {s['home']} is not a place")
        if s.get("volume") is not None and b.volumes and s["volume"] not in numbers:
            problems.append(f"{where}: volume {s['volume']} is not defined")
        for who, stage in s.get("stage", {}).items():
            if who not in b.characters:
                problems.append(f"{where}: {who} is not a character")
            elif stage not in [x.get("id") for x in b.characters[who].get("stage", [])]:
                problems.append(f"{where}: {who} has no stage {stage}")
    for i, w in enumerate(b.watches):
        if not w.get("words"):
            problems.append(f"watch {i + 1}: no words to watch for")
        if not w.get("rule"):
            problems.append(f"watch {i + 1}: no rule")
        _check_span(w, f"watch {i + 1}", problems)


def load(root):
    """Load the bible of a series from `<root>/bible`. Raises BibleError naming every problem."""
    root = Path(root)
    folder = root / "bible"
    if not (folder / "series.toml").is_file():
        raise BibleError([f"{folder}/series.toml: no such file"])
    problems = []
    series = _read(folder / "series.toml", problems)
    b = Bible(root=root, name=series.get("name", root.name), series=series)
    b.volumes = series.get("volumes", {}).get("volume", [])
    _collect_rules(series, "series", b, problems)
    found = {}
    for file, key in LISTS.items():
        data = _read(folder / f"{file}.toml", problems)
        if file == "timeline":
            b.watches = data.get("watch", [])
            _collect_rules(b.watches, "watch", b, problems)
        items = data.get(key, [])
        found[file] = _by_id(items, key, problems)
        _collect_rules(items, key, b, problems)
        for name, section in data.items():
            if name != key and not (file == "timeline" and name == "watch"):
                _collect_rules(section, f"{file} {name}", b, problems)
    b.characters, b.places, b.props = found["characters"], found["places"], found["props"]
    b.stories, b.editions, b.facts = found["timeline"], found["style"], found["facts"]
    b.questions = found["questions"]
    _cross_check(b, problems)
    if problems:
        raise BibleError(problems)
    return b


def _git(folder, *args):
    try:
        run = subprocess.run(["git", "-C", str(folder), *args], capture_output=True)
    except OSError as e:
        raise BibleError([f"git: not available ({e.strerror or e})"]) from None
    if run.returncode:
        raise BibleError([f"git {' '.join(args)}: {run.stderr.decode(errors='replace').strip() or 'failed'}"])
    return run.stdout


def _paths(raw):
    return [os.fsdecode(p) for p in raw.split(b"\0") if p]


def differ_from(root, ref):
    """Each file of the series' bible/ that differs from its copy at git `ref`: a list of (file, state), empty when they agree.

    state is "changed", "missing" (at `ref`, not here) or "extra" (here, not at `ref`). One bible is kept on one branch; a checkout on
    another branch reads a copy that can fall behind. Files ignored by git are not compared. Raises BibleError when git cannot tell.
    """
    folder = Path(root) / "bible"
    if not folder.is_dir():
        raise BibleError([f"{folder}: no such folder"])
    prefix = _git(folder, "rev-parse", "--show-prefix").decode().strip()
    try:
        _git(folder, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    except BibleError:
        raise BibleError([f"{ref}: no such commit or branch (fetch first?)"]) from None
    theirs = {p[len(prefix):]: p for p in _paths(_git(folder, "ls-tree", "-r", "-z", "--name-only", "--full-tree", ref, "--", prefix))}
    ours = set(_paths(_git(folder, "ls-files", "-z", "--cached", "--others", "--exclude-standard")))
    differ = []
    for name in sorted(set(theirs) | ours):
        if name not in ours or not (folder / name).is_file():
            differ.append((name, "missing"))
        elif name not in theirs:
            differ.append((name, "extra"))
        elif (folder / name).read_bytes() != _git(folder, "show", f"{ref}:{theirs[name]}"):
            differ.append((name, "changed"))
    return differ
