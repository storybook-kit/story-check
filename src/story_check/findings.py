"""Findings: what a checker reports, and the file that keeps each one open until it is repaired or declined."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .bible import GRADES
from .store import write_json

OPEN, REPAIRED, DECLINED = "open", "repaired", "declined"


@dataclass
class Finding:
    checker: str
    at: str             # "4.2" is page 4, panel 2; "" is the whole book
    about: str          # the character, prop or thing it concerns
    kind: str           # a fixed word per check, so the same fault keeps the same key between runs
    wrong: str
    grade: str
    believes: str = ""  # what a reader would believe
    repair: str = ""
    rule: str = ""
    also: list = field(default_factory=list)    # other pictures it concerns
    basis: dict = field(default_factory=dict)   # page -> hash of its picture, for a check with eyes; empty for one that never misses

    def __post_init__(self):
        if self.grade not in GRADES:
            raise ValueError(f"grade {self.grade!r} is not one of {', '.join(GRADES)}")

    @property
    def key(self):
        text = "|".join((self.checker, self.at, self.about, self.kind, self.rule))
        return hashlib.sha256(text.encode()).hexdigest()[:10]


def page_of(at):
    """The page of "4.2", and of "8 (2)", the second moment of one picture."""
    return at.split(" ")[0].split(".")[0]


def place_key(at):
    """Sorts "4.2" before "10.1", and names such as "cover" before numbers."""
    return [(1, int(p), "") if p.isdigit() else (0, 0, p) for p in at.replace(" (", ".").rstrip(")").split(".")]


def ranked(records):
    return sorted(records, key=lambda r: (GRADES.index(r["grade"]), place_key(r["at"]), r["checker"]))


class Ledger:
    """The findings of one edition, kept in findings.json."""

    def __init__(self, path):
        self.path = Path(path)
        self.read()

    def read(self):
        """Take in the file as it is now: somebody may have declined a finding while an agent was looking."""
        self.records = {}
        if self.path.is_file():
            self.records = {r["key"]: r for r in json.loads(self.path.read_text())["findings"]}

    def merge(self, found, covered, today=None):
        """Take in a run. `covered` maps each (checker, page) the run looked at to the picture's hash, "" for a check without eyes.

        An open finding that a run no longer reports is repaired. When its checker has eyes, that also needs a changed
        picture, there or in one of the others it concerns: an agent that looks at the same picture twice and misses the fault once has not repaired it.
        """
        today = str(today or dt.date.today())
        keys = {f.key for f in found}
        for f in found:
            old = self.records.get(f.key)
            rec = {"key": f.key, **asdict(f), "status": OPEN, "first_seen": today, "last_seen": today}
            if old:
                rec["first_seen"] = old["first_seen"]
                if old["status"] == DECLINED:
                    rec["status"], rec["declined"] = DECLINED, old["declined"]
                if "decided" in old:
                    rec["decided"] = old["decided"]
            self.records[f.key] = rec
        for key, rec in self.records.items():
            if rec["status"] != OPEN or key in keys:
                continue
            pair = (rec["checker"], page_of(rec["at"]))
            if pair not in covered:
                continue
            if rec["basis"] and all(covered.get((rec["checker"], p)) == h for p, h in rec["basis"].items()):
                continue
            rec["status"], rec["repaired_on"] = REPAIRED, today

    def decline(self, key, by, reason, today=None):
        if key not in self.records:
            raise KeyError(f"no finding {key}")
        if not by.strip() or not reason.strip():
            raise ValueError("declining a finding needs a name and a reason")
        rec = self.records[key]
        rec["status"] = DECLINED
        rec["declined"] = {"by": by, "reason": reason, "date": str(today or dt.date.today())}

    def decide(self, key, by, repair, today=None):
        """Write down which repair will be made. The finding stays open until the repair is seen."""
        if key not in self.records:
            raise KeyError(f"no finding {key}")
        if not by.strip() or not repair.strip():
            raise ValueError("a decision needs a name and the repair")
        if self.records[key]["status"] != OPEN:
            raise ValueError(f"{key} is {self.records[key]['status']}, not open")
        self.records[key]["decided"] = {"by": by, "repair": repair, "date": str(today or dt.date.today())}

    def with_status(self, status):
        return ranked(r for r in self.records.values() if r["status"] == status)

    def save(self):
        write_json(self.path, {"findings": ranked(self.records.values())})
