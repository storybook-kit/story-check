"""Findings: what a checker reports, and the file that keeps each one open until it is repaired or declined."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .bible import GRADES
from .store import FORMAT, known, write_json

OPEN, REPAIRED, DECLINED = "open", "repaired", "declined"
READER = "reader"       # what somebody stumbled over who knew nothing: nobody who knows the plan may argue it away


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
            self.records = {r["key"]: r for r in known(json.loads(self.path.read_text()), self.path)["findings"]}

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
                if old["status"] == DECLINED and f.checker != READER:
                    rec["status"], rec["declined"] = DECLINED, old["declined"]
                rec.update({k: old[k] for k in ("decided", "seen", "was_declined") if k in old})
                if old["status"] == DECLINED and f.checker == READER:
                    rec["was_declined"] = old["declined"]
                if "regraded" in old:
                    rec["regraded"], rec["grade"] = old["regraded"], old["regraded"]["grade"]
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

    def _known(self, key):
        if key not in self.records:
            raise KeyError(f"no finding {key}")
        return self.records[key]

    def _arguable(self, key):
        rec = self._known(key)
        if rec["checker"] == READER:
            raise ValueError(f"{key} is what a reader stumbled over. Nobody can close or grade it: change the picture, and let a new reader read the book")
        return rec

    def withdraw(self):
        """Open again whatever was declined, and keep who declined it and why. Returns how many there were."""
        some = self.with_status(DECLINED)
        for rec in some:
            rec["status"], rec["was_declined"] = OPEN, rec.pop("declined")
        return len(some)

    def decline(self, key, by, reason, today=None):
        rec = self._arguable(key)
        if not by.strip() or not reason.strip():
            raise ValueError("declining a finding needs a name and a reason")
        rec["status"] = DECLINED
        rec["declined"] = {"by": by, "reason": reason, "date": str(today or dt.date.today())}

    def decide(self, key, by, repair, today=None):
        """Write down which repair will be made. The finding stays open until the repair is seen."""
        rec = self._known(key)
        if not by.strip() or not repair.strip():
            raise ValueError("a decision needs a name and the repair")
        if rec["status"] != OPEN:
            raise ValueError(f"{key} is {rec['status']}, not open")
        rec["decided"] = {"by": by, "repair": repair, "date": str(today or dt.date.today())}

    def seen(self, key, by, what, today=None):
        """Somebody saw the repair with their own eyes. A later run that reports the fault again opens it again.

        One that was declined may be mended after all: who declined it, and why, is kept as `was_declined`.
        """
        rec = self._arguable(key)
        if not by.strip() or not what.strip():
            raise ValueError("a repair that was seen needs a name and what was seen")
        if rec["status"] == REPAIRED:
            raise ValueError(f"{key} is repaired already")
        if rec["status"] == DECLINED:
            rec["was_declined"] = rec.pop("declined")
        rec["status"], rec["repaired_on"] = REPAIRED, str(today or dt.date.today())
        rec["seen"] = {"by": by, "what": what, "date": rec["repaired_on"]}

    def regrade(self, key, by, grade, reason, today=None):
        """A person's grade stands, whatever grade a later run gives the same finding."""
        rec = self._arguable(key)
        if grade not in GRADES:
            raise ValueError(f"grade {grade!r} is not one of {', '.join(GRADES)}")
        if not by.strip() or not reason.strip():
            raise ValueError("a new grade needs a name and a reason")
        rec["regraded"] = {"by": by, "grade": grade, "reason": reason, "date": str(today or dt.date.today())}
        rec["grade"] = grade

    def left(self):
        """What a reader of the book will still meet: every finding that is open or was declined."""
        return ranked(r for r in self.records.values() if r["status"] in (OPEN, DECLINED))

    def with_status(self, status):
        return ranked(r for r in self.records.values() if r["status"] == status)

    def save(self):
        write_json(self.path, {"format": FORMAT, "findings": ranked(self.records.values())})
