"""Ninaivu's photographs in the Mac's Spotlight.

Typing "beach Amma" after ⌘-Space finds the photographs Vision described that
way, or the text read from them, without opening Ninaivu. What goes into
Spotlight is a photograph's title, its description and tags, the text in it,
its place and its date, with the file itself for Spotlight's preview.

Only what everybody in the house may see goes in: Spotlight is the Mac
account's, not a family profile's, so a hidden, "only to me" or explicit
picture is never indexed. Turning ``spotlight`` off takes everything out
again.

The indexing itself is done by Ninaivu.app's own executable (its
``--spotlight`` mode, in installers/macos/ninaivu_intents.swift): Spotlight
files items under the app that gave them, so they must come from the app's
bundle. Without the app (running from a checkout), nothing is indexed.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Iterable

log = logging.getLogger(__name__)

#: Items handed to the app at once.
BATCH = 2000
#: The meta key holding the highest ``indexed_at`` already given to Spotlight.
MARK = "spotlight_mark"


def app_executable() -> Path | None:
    """Ninaivu.app's own executable, when this Python runs inside the app or
    the app is installed; None otherwise."""
    for parent in Path(sys.executable).resolve().parents:
        if parent.suffix == ".app":
            candidate = parent / "Contents" / "MacOS" / "ninaivu"
            if _is_swift(candidate):
                return candidate
    for folder in (Path("/Applications"), Path.home() / "Applications"):
        candidate = folder / "Ninaivu.app" / "Contents" / "MacOS" / "ninaivu"
        if _is_swift(candidate):
            return candidate
    return None


def _is_swift(path: Path) -> bool:
    """The app's executable is the Swift program, not the shell launcher an
    app built without a compiler has: only the former can index."""
    try:
        with path.open("rb") as handle:
            return handle.read(4) in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")
    except OSError:
        return False


_SHOWN = ("trashed=0 AND visibility<=1 AND private_to IS NULL AND COALESCE(nsfw,0)=0 "
          "AND kind IN ('picture','video')")


def items(conn: sqlite3.Connection, since: float = 0.0) -> list[dict[str, Any]]:
    """What Spotlight is given for each photograph indexed after *since*
    that everybody may see."""
    rows = conn.execute(
        "SELECT id, root, rel_path, filename AS name, kind, date_key, caption, tags, ocr_text, city, country, "
        f"indexed_at FROM assets WHERE {_SHOWN} AND indexed_at > ? "
        "ORDER BY indexed_at", (float(since),)).fetchall()
    return [item(dict(row)) for row in rows]


def item(row: dict[str, Any]) -> dict[str, Any]:
    tags = row.get("tags") or ""
    if isinstance(tags, str) and tags.startswith("["):
        try:
            tags = ", ".join(json.loads(tags))
        except ValueError:
            pass
    words = [part for part in (row.get("caption"), tags, row.get("city"),
                               row.get("country")) if part]
    return {
        "id": f"asset-{row['id']}",
        "title": row.get("name") or "",
        "description": " · ".join(str(word) for word in words),
        "text": (row.get("ocr_text") or "")[:4000],
        "keywords": [word.strip() for word in str(tags).split(",") if word.strip()][:20],
        "date": str(row.get("date_key") or "")[:10],
        "path": (str(Path(row["root"]) / row["rel_path"]) if row.get("root") and row.get("rel_path")
                 else row.get("path") or ""),
        "video": row.get("kind") == "video",
        "mark": float(row.get("indexed_at") or 0.0),
    }


def _run(executable: Path, command: str, payload: Iterable[dict[str, Any]] = ()) -> bool:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
        json.dump({"command": command, "items": list(payload)}, handle)
        path = handle.name
    try:
        done = subprocess.run([str(executable), "--spotlight", path],
                              capture_output=True, text=True, timeout=600, check=False)
        if done.returncode != 0:
            log.info("Spotlight: %s", (done.stderr or done.stdout).strip()[:200])
        return done.returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        log.info("Spotlight: %s", exc)
        return False
    finally:
        Path(path).unlink(missing_ok=True)


def update(conn: sqlite3.Connection, enabled: bool, *,
           executable: Path | None = None) -> int:
    """Bring Spotlight up to date: what is new given, or, turned off,
    everything taken out. The number of items given."""
    from ..storage import db                                    # noqa: PLC0415
    executable = executable or app_executable()
    if executable is None:
        return 0
    raw = db.get_meta(conn, MARK)
    if not enabled:
        if raw and _run(executable, "clear"):
            db.set_meta(conn, MARK, "")
            conn.commit()
        return 0
    mark = float(raw or 0.0)
    # What was given before and has since been hidden, made private, flagged
    # or deleted is taken out first: asking to remove an item Spotlight does
    # not hold costs nothing.
    if mark:
        gone = [row[0] for row in conn.execute(
            f"SELECT id FROM assets WHERE NOT ({_SHOWN}) AND indexed_at <= ?", (mark,))]
        for start in range(0, len(gone), BATCH * 5):
            forget(executable, gone[start:start + BATCH * 5])
    found = items(conn, mark)
    given = 0
    for start in range(0, len(found), BATCH):
        chunk = found[start:start + BATCH]
        if not _run(executable, "add", chunk):
            break
        given += len(chunk)
        db.set_meta(conn, MARK, repr(chunk[-1]["mark"]))
        conn.commit()
    return given


def forget(executable: Path | None, ids: Iterable[int]) -> bool:
    """Take these photographs out (hidden, deleted or made private)."""
    executable = executable or app_executable()
    wanted = [{"id": f"asset-{int(i)}"} for i in ids]
    if executable is None or not wanted:
        return False
    return _run(executable, "remove", wanted)
