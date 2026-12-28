"""A book: its text, and for each edition the state table and the finished pages."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .bible import questions_mixed_up
from .store import FORMAT, known, write_json

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


class BookError(Exception):
    """The book cannot be read as it is."""


@dataclass
class Edition:
    id: str
    folder: Path
    kind: str = "storybook"
    volume: int | None = None
    pages: dict = field(default_factory=dict)       # page id -> image file
    pictures: list = field(default_factory=list)    # the rows of the state table, in reading order
    info: dict = field(default_factory=dict)
    retired: dict = field(default_factory=dict)     # by whom, when and why it was replaced; empty while it is in use

    def retire(self, by, reason, today=None):
        if not by.strip() or not reason.strip():
            raise BookError("retiring an edition needs a name and a reason")
        self.retired = {"by": by, "reason": reason, "date": str(today or dt.date.today())}
        write_json(self.folder / "retired.json", {"format": FORMAT, **self.retired})


@dataclass
class Book:
    id: str
    folder: Path
    story: str                                      # the story's id in the timeline
    text: str = ""
    editions: dict = field(default_factory=dict)
    info: dict = field(default_factory=dict)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _toml(path):
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        raise BookError(f"{path}: no such file") from None
    except tomllib.TOMLDecodeError as e:
        raise BookError(f"{path}: not valid TOML: {e}") from None


def section(text, title):
    """The part of a Markdown text under the heading `title`, up to the next heading of the same or a higher level."""
    out, level = [], None
    for line in text.splitlines():
        m = HEADING.match(line)
        if level is None:
            if m and m.group(2) == title:
                level = len(m.group(1))
        elif m and len(m.group(1)) <= level:
            break
        else:
            out.append(line)
    if level is None:
        raise BookError(f"no heading {title!r}")
    return "\n".join(out).strip()


def read_text(folder, ref):
    """`story.md`, or `texts.md#A Heading` for one story in a file of several."""
    name, _, title = ref.partition("#")
    path = folder / name
    if not path.is_file():
        raise BookError(f"{path}: no such file")
    text = path.read_text()
    return section(text, title) if title else text


def load_edition(folder):
    data = _toml(folder / "state.toml")
    info = data.get("edition", {})
    rows = data.get("picture", [])
    seen = set()
    for i, row in enumerate(rows):
        at = row.get("at")
        if not isinstance(at, str) or not at:
            raise BookError(f"{folder}/state.toml: picture {i + 1} has no `at` such as \"4.2\"")
        if at in seen:
            raise BookError(f"{folder}/state.toml: {at} appears twice")
        seen.add(at)
        if wrong := questions_mixed_up(row):
            raise BookError(f"{folder}/state.toml: {at}: {wrong}")
        # what no picture of the edition may show, unless the row lists it or says otherwise
        row.setdefault("absent", [a for a in info.get("absent", []) if a not in row.get("props", {}) and a not in row.get("who", {})])
    pages = {}
    for page, name in info.get("pages", {}).items():
        path = (folder / Path(name).expanduser()).absolute()
        if ".." in path.parts:
            path = path.resolve()
        if not path.is_file():
            raise BookError(f"{folder}/state.toml: page {page}: {path} does not exist")
        pages[page] = path
    path = folder / "retired.json"
    retired = known(json.loads(path.read_text()), path) if path.is_file() else {}
    return Edition(folder.name, folder, info.get("kind", "storybook"), info.get("volume"), pages, rows, info, retired)


def load(series_root, book_id):
    folder = Path(series_root) / "books" / book_id
    info = _toml(folder / "book.toml")
    book = Book(book_id, folder, info.get("story", book_id), info=info)
    if info.get("text"):
        book.text = read_text(folder, info["text"])
    for path in sorted(folder.glob("*/state.toml")):
        book.editions[path.parent.name] = load_edition(path.parent)
    return book


def ids(series_root):
    return sorted(p.parent.name for p in (Path(series_root) / "books").glob("*/book.toml"))
