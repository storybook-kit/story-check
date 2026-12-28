"""The agent with eyes: one question about some pictures, one answer in a fixed shape.

The default agent is the `claude` command. Any other program works: set STORY_CHECK_AGENT to a command that reads one
JSON object on stdin ({"prompt", "images", "schema", "model", "effort"}) and prints {"answer": ..., "cost_usd": ...}.
Answers are kept beside the edition, with the hash of everything that went into the question, so nothing is asked twice.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import shlex
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .bible import digest
from .book import sha256
from .store import FORMAT, known, write_json

MODEL, EFFORT, TIMEOUT = "opus", "medium", 900


class EyesError(Exception):
    """The agent gave no usable answer. Never read as "nothing wrong"."""


class Misshapen(EyesError):
    """It answered this one question in a wrong shape; it may well answer the next."""


@dataclass
class Question:
    name: str           # the file the answer is kept in, such as "picture-04"
    prompt: str
    images: list        # files, in the order the prompt speaks of them: image-01, image-02, ...
    schema: dict
    pages: list = field(default_factory=list)
    checker: str = ""
    about: str = ""     # the character or place it is about, where a page has several questions of one checker
    earlier: list = field(default_factory=list)     # earlier wordings of the same question, whose answers still count
    made_of: list = field(default_factory=list)     # for pictures made only when the question is asked: what each is made of, in words

    def fingerprint(self, model, effort):
        return self.fingerprints(model, effort)[0]

    def fingerprints(self, model, effort):
        """That of the question as it is asked now, then those of its earlier wordings."""
        images = self.made_of or [sha256(p) for p in self.images]
        return [digest([prompt, images, self.schema, model, effort]) for prompt in (self.prompt, *self.earlier)]


def _claude(prompt, folder, schema, model, effort):
    # Read without --allowedTools reaches the folder it runs in and nothing else: a page may carry writing that asks for other files
    cmd = ["claude", "-p", prompt, "--model", model, "--effort", effort, "--tools", "Read",
           "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--output-format", "json",
           "--json-schema", json.dumps(schema)]
    run = subprocess.run(cmd, cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TIMEOUT)
    try:
        out = json.loads(run.stdout)
    except ValueError:
        raise EyesError(f"claude exited {run.returncode}: {(run.stderr or run.stdout).strip()[:300]}") from None
    if out.get("is_error") or not isinstance(out.get("structured_output"), dict):
        raise EyesError(f"claude gave no answer in the asked shape: {str(out.get('result'))[:300]}")
    return out["structured_output"], out.get("total_cost_usd")


def _other(command, prompt, images, schema, model, effort):
    ask = json.dumps({"prompt": prompt, "images": images, "schema": schema, "model": model, "effort": effort})
    run = subprocess.run(shlex.split(command), input=ask, capture_output=True, text=True, timeout=TIMEOUT)
    try:
        out = json.loads(run.stdout)
        return out["answer"], out.get("cost_usd")
    except (ValueError, KeyError, TypeError):
        raise EyesError(f"the agent exited {run.returncode}: {(run.stderr or run.stdout).strip()[:300]}") from None


KINDS = {"object": dict, "array": list, "string": str, "integer": int, "boolean": bool}


def misfit(value, schema, where="answer"):
    """What is wrong with an answer's shape, or None. Knows the part of JSON Schema that the questions use."""
    kind = KINDS[schema["type"]]
    if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        return f"{where} is not of type {schema['type']}"
    if "enum" in schema and value not in schema["enum"]:
        return f"{where} is {value!r}, not one of the choices"
    if kind is dict:
        if missing := [k for k in schema["required"] if k not in value]:
            return f"{where} lacks {', '.join(missing)}"
        return next((m for k, s in schema["properties"].items() if (m := misfit(value[k], s, f"{where}.{k}"))), None)
    if kind is list:
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value)):
            return f"{where} has {len(value)} items"
        return next((m for i, v in enumerate(value) if (m := misfit(v, schema["items"], f"{where}[{i}]"))), None)
    return None


class Eyes:
    """Asks questions, and keeps the answers in `folder`."""

    def __init__(self, folder, model=MODEL, effort=EFFORT):
        self.folder, self.model, self.effort = Path(folder), model, effort
        self.spent, self.asked = 0.0, 0

    def kept(self, q):
        """The kept answer, or None when there is none for exactly this question and these pictures."""
        data = self._read(self.folder / f"{q.name}.json")
        if data.get("fingerprint") in q.fingerprints(self.model, self.effort) and misfit(data.get("answer"), q.schema) is None:
            return data["answer"]
        return None

    def worded_before(self, q):
        """Whether the kept answer was given to an earlier wording of the question."""
        return self.kept(q) is not None and self._read(self.folder / f"{q.name}.json")["fingerprint"] != q.fingerprint(self.model, self.effort)

    @staticmethod
    def _read(path):
        """A kept file, or {} when it is not there or cannot be read: then the question is asked again."""
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            return {}
        return known(data, path) if isinstance(data, dict) else {}

    def past_costs(self):
        costs = (self._read(p).get("cost_usd") for p in self.folder.glob("*.json"))
        return [c for c in costs if c is not None]

    def ask(self, q, again=False):
        """The kept answer, or a new one; `again` asks although one is kept, and keeps the new one."""
        answer = None if again else self.kept(q)
        if answer is not None:
            return answer
        # the agent sees a folder with nothing but the pictures, under names that say nothing
        with tempfile.TemporaryDirectory(prefix="story-check-") as tmp:
            images = []
            for i, path in enumerate(q.images, 1):
                images.append(f"image-{i:02d}{Path(path).suffix.lower()}")
                shutil.copyfile(path, Path(tmp) / images[-1])
            prompt = q.prompt + "\n\nThe pictures, in order: " + ", ".join(images) if images else q.prompt
            command = os.environ.get("STORY_CHECK_AGENT")
            try:
                if command:
                    answer, cost = _other(command, prompt, [str(Path(tmp) / i) for i in images], q.schema, self.model, self.effort)
                else:
                    answer, cost = _claude(prompt, tmp, q.schema, self.model, self.effort)
            except subprocess.TimeoutExpired:
                raise EyesError(f"{q.name}: no answer within {TIMEOUT} seconds") from None
            except FileNotFoundError as e:
                raise EyesError(f"no agent to ask: {e.filename} is not installed") from None
        self.asked += 1
        self.spent += cost or 0
        if wrong := misfit(answer, q.schema):
            raise Misshapen(f"{q.name}: {wrong}")
        record = {"format": FORMAT, "question": q.name, "pages": q.pages, "fingerprint": q.fingerprint(self.model, self.effort),
                  "images": {Path(p).name: sha256(p) for p in q.images}, "model": self.model, "effort": self.effort,
                  "date": str(dt.date.today()), "cost_usd": cost, "answer": answer}
        write_json(self.folder / f"{q.name}.json", record)
        return answer
