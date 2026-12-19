"""Bringing in the Apple Photos library, with its albums and favourites.

The photographs and videos are copied, originals untouched, into an
``Apple Photos`` folder of the library (year/month), by Ninaivu.app's own
executable (``--photos-import``, in installers/macos/ninaivu_intents.swift):
the permission to read Apple Photos is the app's, asked for once by macOS.
Copying is incremental: a second run copies only what is new.

The app writes a record of what it copied (``apple-photos.jsonl`` in the
state folder): each item's files, albums, whether it is a favourite and
whether Apple Photos hides it. Once the scan has indexed the copies,
:func:`file_record` makes the albums, marks the favourites and keeps the
hidden ones to administrators, as they were in Photos.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from . import spotlight

log = logging.getLogger(__name__)

FOLDER = "Apple Photos"
RECORD = "apple-photos.jsonl"
#: Where in the record the last filing stopped, so filing is incremental too.
FILED = "apple_photos_filed"

_lock = threading.Lock()
_state: dict[str, Any] = {"running": False, "copied": 0, "failed": 0, "message": "",
                          "finished_at": 0.0}


def status() -> dict[str, Any]:
    with _lock:
        state = dict(_state)
    state["available"] = spotlight.app_executable() is not None
    return state


def _say(**values: Any) -> None:
    with _lock:
        _state.update(values)


def run(root: str | Path, state_dir: str | Path, *, executable: Path | None = None,
        then: Any = None) -> dict[str, Any]:
    """Copy what is new from Apple Photos into *root*/Apple Photos. *then* is
    called afterwards (the scan). Returns the final state."""
    executable = executable or spotlight.app_executable()
    if executable is None:
        _say(message="Ninaivu.app is needed to read Apple Photos.")
        return status()
    with _lock:
        if _state["running"]:
            return dict(_state)
        _state.update(running=True, copied=0, failed=0, message="Copying from Apple Photos…")
    target = Path(root) / FOLDER
    target.mkdir(parents=True, exist_ok=True)
    record = Path(state_dir) / RECORD
    try:
        done = subprocess.run([str(executable), "--photos-import", str(target), str(record)],
                              capture_output=True, text=True, timeout=24 * 3600, check=False)
        if done.returncode == 3:
            _say(message="Allow Ninaivu in System Settings › Privacy & Security › Photos, then try again.")
        elif done.returncode != 0:
            _say(message=(done.stderr or "Apple Photos could not be read.").strip().splitlines()[-1][:200])
        else:
            try:
                counts = json.loads(done.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                counts = {}
            _say(copied=int(counts.get("copied") or 0), failed=int(counts.get("failed") or 0),
                 message=f"Copied {int(counts.get('copied') or 0):,} new items from Apple Photos.")
            if then is not None:
                then()
    except (OSError, subprocess.SubprocessError) as exc:
        _say(message=f"Apple Photos could not be read: {exc}")
    finally:
        _say(running=False, finished_at=time.time())
    return status()


def file_record(conn: sqlite3.Connection, state_dir: str | Path) -> int:
    """Albums, favourites and hidden items from the record, for the copies
    the scan has indexed. Returns how many items were filed."""
    from ..storage import db                                    # noqa: PLC0415
    record = Path(state_dir) / RECORD
    if not record.exists():
        return 0
    start = int(db.get_meta(conn, FILED) or 0)
    lines = record.read_text(encoding="utf-8", errors="replace").splitlines()
    filed = 0
    position = start
    for position in range(start, len(lines)):
        try:
            row = json.loads(lines[position])
        except ValueError:
            continue
        ids: list[int] = []
        for item in row.get("files") or []:
            found = _asset_for(conn, str(item.get("path") or ""))
            if found is None:
                # Not indexed yet: this line and the rest wait for the next scan.
                db.set_meta(conn, FILED, str(position))
                conn.commit()
                return filed
            ids.append(found)
        with db._write_lock:
            if row.get("favourite"):
                # A favourite is each person's own; Apple Photos' are the
                # administrators', who brought the library in.
                conn.executemany(
                    "INSERT INTO user_assets(user_id, asset_id, favorite) VALUES(?,?,1) "
                    "ON CONFLICT(user_id, asset_id) DO UPDATE SET favorite=1",
                    [(user, asset) for user in _administrators(conn) for asset in ids])
            if row.get("hidden"):
                conn.execute(f"UPDATE assets SET visibility=2, vis_source='apple-photos' "
                             f"WHERE id IN ({','.join('?' * len(ids))})", ids)
            conn.commit()
        for name in row.get("albums") or []:
            album = db.create_album(conn, str(name)[:200])
            db.album_add(conn, album, ids)
        filed += 1
    db.set_meta(conn, FILED, str(len(lines)))
    conn.commit()
    return filed


def _administrators(conn: sqlite3.Connection) -> list[int]:
    try:
        return [int(r[0]) for r in conn.execute(
            "SELECT id FROM users WHERE role='admin' AND active=1")]
    except sqlite3.Error:
        return []


def _asset_for(conn: sqlite3.Connection, path: str) -> int | None:
    if not path:
        return None
    file = Path(path)
    for row in conn.execute("SELECT DISTINCT root FROM assets"):
        root = Path(row[0])
        try:
            rel = file.relative_to(root).as_posix()
        except ValueError:
            continue
        found = conn.execute("SELECT id FROM assets WHERE root=? AND rel_path=?",
                             (str(root), rel)).fetchone()
        if found:
            return int(found[0])
    return None
