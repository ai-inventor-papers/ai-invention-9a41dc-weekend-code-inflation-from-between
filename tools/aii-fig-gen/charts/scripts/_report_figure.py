"""Tell an AI Inventor run about a figure that was just written, so its chat shows it.

:func:`report_figure` leaves two files in the folder ``AII_FIGURE_DROP`` names:
a copy of the picture, and then the record that describes it. Only the runner
of a run's step sets the variable, and it collects both. Anywhere else the
function does nothing. It never raises, so no figure is lost to it.

The picture is copied because a later render may overwrite the file before the
runner reads it.

This file is the same in ``aii-fig-gen/charts`` and ``aii-concept-fig-gen``: a
skill's scripts import only their own folder. ``skills/tests/test_report_figure.py``
fails when the two differ.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import uuid
from pathlib import Path

DROP_ENV = "AII_FIGURE_DROP"
#: The run's own limit on one picture; a larger one is not copied.
_MAX_BYTES = 15 << 20
_MAX_TITLE_CHARS = 200
_MAX_COMMAND_CHARS = 16_000
_PICTURES = frozenset({".png", ".jpg", ".jpeg", ".webp"})
#: ``fig1_v0`` and ``fig1_v0_it2``: the figure, then its version.
_VERSIONED = re.compile(r"(?P<figure>.+?)_(?P<candidate>v\d+(?:_it\d+)?)")


def report_figure(path: str | Path, *, source: str, title: str = "", command: str = "") -> None:
    """Report the picture at ``path``; ``source`` is ``chart`` or ``concept``.

    ``title`` is cut to its first line and falls back to the file's name;
    ``command`` is the prompt or the command line that made the figure.
    """
    drop = os.environ.get(DROP_ENV)
    if not drop:
        return
    with contextlib.suppress(Exception):
        _write(Path(drop), Path(path), source=source, title=title, command=command)


def _write(drop: Path, picture: Path, *, source: str, title: str, command: str) -> None:
    if picture.suffix.lower() not in _PICTURES or picture.stat().st_size > _MAX_BYTES:
        return
    versioned = _VERSIONED.fullmatch(picture.stem)
    lines = title.strip().splitlines()
    record = {
        "name": picture.name,
        "title": (lines[0].strip() if lines else picture.stem)[:_MAX_TITLE_CHARS],
        "source": source,
        "figure_id": versioned["figure"] if versioned else None,
        "candidate": versioned["candidate"] if versioned else None,
        "command": command[:_MAX_COMMAND_CHARS],
    }
    stem = uuid.uuid4().hex
    copy, part = drop / f"{stem}.image", drop / f"{stem}.part"
    try:
        shutil.copyfile(picture, copy)
        part.write_text(json.dumps(record), encoding="utf-8")
        # The record appears whole and last, so whoever sees it has the picture too.
        part.replace(drop / f"{stem}.json")
    except OSError:
        copy.unlink(missing_ok=True)
        part.unlink(missing_ok=True)
