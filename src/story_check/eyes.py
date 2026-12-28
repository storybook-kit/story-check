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

MODEL, EFFORT, TIMEOUT = "opus", "medium", 900


class EyesError(Exception):
    """The agent gave no usable answer. Never read as "nothing wrong"."""


@dataclass
class Question:
    name: str           # the file the answer is kept in, such as "picture-04"
    prompt: str
    images: list        # files, in the order the prompt speaks of them: image-01, image-02, ...
    schema: dict
    pages: list = field(default_factory=list)
    checker: str = ""
    about: str = ""     # the character or place it is about, where a page has several questions of one checker

    def fingerprint(self, model, effort):
        return digest([self.prompt, [sha256(p) for p in self.images], self.schema, model, effort])


def _claude(prompt, folder, schema, model, effort):
    cmd = ["claude", "-p", prompt, "--model", model, "--effort", effort, "--tools", "Read", "--allowedTools", "Read",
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


class Eyes:
    """Asks questions, and keeps the answers in `folder`."""

    def __init__(self, folder, model=MODEL, effort=EFFORT):
        self.folder, self.model, self.effort = Path(folder), model, effort
        self.spent, self.asked = 0.0, 0

    def kept(self, q):
        """The kept answer, or None when there is none for exactly this question and these pictures."""
        path = self.folder / f"{q.name}.json"
        if path.is_file():
            data = json.loads(path.read_text())
            if data["fingerprint"] == q.fingerprint(self.model, self.effort):
                return data["answer"]
        return None

    def past_costs(self):
        costs = (json.loads(p.read_text()).get("cost_usd") for p in self.folder.glob("*.json"))
        return [c for c in costs if c is not None]

    def ask(self, q):
        answer = self.kept(q)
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
        self.folder.mkdir(parents=True, exist_ok=True)
        record = {"question": q.name, "pages": q.pages, "fingerprint": q.fingerprint(self.model, self.effort),
                  "images": {Path(p).name: sha256(p) for p in q.images}, "model": self.model, "effort": self.effort,
                  "date": str(dt.date.today()), "cost_usd": cost, "answer": answer}
        path = self.folder / f"{q.name}.json"
        tmp_path = path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n")
        os.replace(tmp_path, path)
        return answer
