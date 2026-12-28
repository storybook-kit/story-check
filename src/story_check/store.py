"""How the tool writes its own files: whole or not at all, and with paths that hold on another computer."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

FORMAT = 1      # of releases, picture records and kept answers; raised when a reader has to tell an old file from a new one


def write_json(path, data, new=False):
    """Write JSON so that a crash leaves the old file or the new one. With `new`, refuse (FileExistsError) to replace a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(data, indent=1, ensure_ascii=False, default=str) + "\n")
        os.chmod(tmp, 0o644)
        if new:
            path.open("x").close()      # claims the name on every kind of disk; a hard link would not work on all
        try:
            os.replace(tmp, path)
        except OSError:
            if new:
                path.unlink(missing_ok=True)
            raise
    finally:
        Path(tmp).unlink(missing_ok=True)


def known(data, path):
    """The data of one of the tool's own files; a ValueError when a newer story-check wrote it in a format this one cannot read."""
    if isinstance(data, dict) and data.get("format", FORMAT) > FORMAT:
        raise ValueError(f"{path} is of format {data['format']} and this story-check reads up to {FORMAT}: update story-check")
    return data


def series_of(folder):
    """The series' folder that a book's or an edition's folder lies in."""
    return next(p.parent for p in Path(folder).resolve().parents if p.name == "books")


def portable(path, root):
    """A file's name as it is stored: from the series' folder when it lies in it, else from the home folder."""
    path, root = Path(path).expanduser().resolve(), Path(root).resolve()
    if path.is_relative_to(root):
        return path.relative_to(root).as_posix()
    home = Path.home().resolve()
    return f"~/{path.relative_to(home).as_posix()}" if path.is_relative_to(home) else str(path)


def located(name, root):
    """The file a stored name means here."""
    return Path(root).resolve() / Path(name).expanduser()
