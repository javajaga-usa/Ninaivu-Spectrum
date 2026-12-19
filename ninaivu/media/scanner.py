"""Incremental, parallel library scanner.

Design notes
------------
* A scan is *incremental*: files whose ``(mtime, size)`` signature is unchanged
  are skipped entirely, so a rescan of a 100k-item library costs one
  ``os.scandir`` walk.
* Derivative work (decode, thumbnail, hash) runs on a thread pool; Pillow and
  ffmpeg both release the GIL, so this scales with cores.
* Progress is published on a lock-free snapshot dict the API polls, and the
  worker checks a stop event between items so switching library roots is
  instant.
* The AI pass runs *after* indexing, so the gallery is usable within seconds
  while tagging catches up in the background.
"""

from __future__ import annotations

import itertools
import json
import logging
import os
import sqlite3
import tempfile
import threading
import time
import unicodedata
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

import numpy as np
from PIL import Image

from . import audio_art, media, revealing, screens, upright
from ..models.faces import engine as faces_mod
from .. import engine as jobs
from ..archive import dates as capture_dates
from ..storage import db, fingerprints, journal, locations
from ..server.auth import VIS_FAMILY, VIS_HIDDEN
from ..server.config import RAW_EXTS, Config, media_kind, media_kind_named

log = logging.getLogger(__name__)

AI_VERSION = 2  # bump to force re-tagging
#: Set when the light engine tagged pictures beside an index that holds search
#: vectors: they are tagged again once the image model is here (Scanner._vectors_owed).
VECTORS_OWED_KEY = "ai_vectors_owed"
#: Bump to re-sample videos. Separate from :data:`AI_VERSION` because the
#: sampling — how many moments, and where in the clip — changes independently
#: of the model doing the describing.
#:
#: 2: clips are also read for the explicit check, many moments across their
#: whole length (:func:`explicit_points`), not only the five that describe
#: them; and every clip is read again, because a change of search model had
#: left most of them judged by their poster frame alone.
KEYFRAME_VERSION = 2

#: The explicit check reads a moment of a clip about this often, in seconds…
EXPLICIT_EVERY = 10.0
#: …but never fewer moments than this, however short the clip…
EXPLICIT_FEWEST = 8
#: …nor more than this, however long. A film of an hour is read once every
#: two and a half minutes; that catches a scene, not a single shot.
EXPLICIT_MOST = 24


def explicit_points(duration: float) -> tuple[float, ...]:
    """Where in a clip of *duration* seconds the explicit check looks, as
    fractions of its length: evenly across the whole of it, the middle of
    each stretch, so neither the first nor the last frame (a fade, more
    often than not) is one of them.

    Five moments were enough to describe a clip and not enough to judge it.
    An explicit scene of a minute in a clip of fifteen fell between them,
    and the clip was shown to the family.
    """
    count = int(min(EXPLICIT_MOST, max(EXPLICIT_FEWEST,
                                       round(max(duration, 0.0) / EXPLICIT_EVERY))))
    return tuple(round((index + 0.5) / count, 4) for index in range(count))

# ---------------------------------------------------------------------------
# Progress
# ---------------------------------------------------------------------------

#: Phases whose progress is the count of items finished (``tagged`` out of
#: ``tag_total``) rather than the count of files walked.
ITEM_PHASES = frozenset({"tagging", "videos", "naming", "reading", "faces", "covers"})


@dataclass
class ScanProgress:
    root: str = ""
    status: str = "idle"  # idle | walking | indexing | tagging | done | error
    total: int = 0
    processed: int = 0
    added: int = 0
    updated: int = 0
    removed: int = 0
    errors: int = 0
    tagged: int = 0
    tag_total: int = 0
    #: When the pass now running set its own count. The rate has to be measured
    #: from here rather than from the start of the scan: by the time a scan
    #: reaches the video pass it may have been walking and tagging for an hour,
    #: and dividing that hour by the videos described so far would put the
    #: finish a day out.
    phase_started_at: float = 0.0
    message: str = ""
    #: The folder the walk is in *right now*, relative to the library root and
    #: shortened for a status line. Empty whenever nothing is walking — a scan
    #: that has stopped is not "in" anywhere, and leaving the last folder on
    #: screen would make a finished scan read as one frozen mid-walk.
    folder: str = ""
    #: Set when a scan finished but deliberately did not do something.
    warning: str = ""
    #: Why the scan is waiting for the household right now, or "". See
    #: ninaivu/server/workload.py.
    held: str = ""
    #: Seconds the pass now running has spent waiting for its turn (see
    #: :attr:`held`), not counting a wait still going on.
    held_seconds: float = 0.0
    started_at: float = 0.0
    ended_at: float = 0.0
    _held_since: float = field(default=0.0, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            data = {
                k: v for k, v in self.__dict__.items() if not k.startswith("_")
            }
        done = data["status"] in {"idle", "done", "error"}
        total = data["total"] or 1
        data["percent"] = 100 if done else min(99, int(data["processed"] * 100 / total))
        # The passes after indexing measure themselves in items, not in files
        # walked: by then `processed` has already reached `total` and a bar
        # drawn from it sits at 99% for however long tagging, naming, reading
        # or the face pass takes — which on a first scan is most of the wait,
        # and looks exactly like a scan that has hung.
        if not done and data["status"] in ITEM_PHASES and data["tag_total"]:
            data["percent"] = min(
                99, int(data["tagged"] * 100 / data["tag_total"]))
        if self._held_since:
            data["held_seconds"] = data["held_seconds"] + max(0.0, time.time() - self._held_since)
        data["running"] = not done
        data["elapsed"] = round(
            (data["ended_at"] or time.time()) - data["started_at"], 1
        ) if data["started_at"] else 0.0
        data["eta"] = self._eta(data, done)
        return data

    #: Items a pass must have finished before it is allowed to say how long it
    #: has left. The first few are unrepresentative — a model still loading, a
    #: drive still spinning up — and a wrong answer early is worse than none,
    #: because the household believes the first number they are shown.
    ETA_AFTER = 25

    @staticmethod
    def _eta(data: dict[str, Any], done: bool) -> float | None:
        """Seconds until this pass finishes, or None when it cannot be said.

        A count that ticks tells a working scan from a hung one, but it does
        not answer the question people actually have. "Describing 1,452 /
        17,685" is fourteen hours, and the household is entitled to know that
        before they decide whether to leave the machine on.
        """
        if done or data["status"] not in ITEM_PHASES:
            return None
        tagged, total = data["tagged"], data["tag_total"]
        if tagged < ScanProgress.ETA_AFTER or not total or tagged >= total:
            return None
        started = data.get("phase_started_at") or 0.0
        if not started:
            return None
        # Less the time it waited for its turn: in overnight mode a pass
        # reaches its phase in the day and waits for the night, and those
        # hours divided by its first 25 items put the finish days out.
        spent = time.time() - started - float(data.get("held_seconds") or 0.0)
        if spent <= 0:
            return None
        return round(spent / tagged * (total - tagged), 1)

    def update(self, **fields: Any) -> None:
        with self._lock:
            # A pass's clock starts when the scan moves on to it — when the
            # phase changes — and not whenever a total arrives. The face pass
            # sends its total with every progress report, every ten
            # photographs, so a clock restarted on each one measured the last
            # ten only and divided that by every photograph done so far. On
            # 141,148 faces still to find it said three minutes, then five,
            # then two, for a pass that had about seventeen hours to run.
            new_status = fields.get("status")
            now = time.time()
            if new_status is not None and new_status != self.status:
                self.phase_started_at = now
                self.held_seconds = 0.0
                self._held_since = now if self._held_since else 0.0
            if "held" in fields:
                if fields["held"] and not self._held_since:
                    self._held_since = now
                elif not fields["held"] and self._held_since:
                    self.held_seconds += max(0.0, now - self._held_since)
                    self._held_since = 0.0
            for key, value in fields.items():
                setattr(self, key, value)

    def bump(self, **fields: int) -> None:
        with self._lock:
            for key, value in fields.items():
                setattr(self, key, getattr(self, key) + value)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

#: How many trailing folder names a status line can carry before it stops
#: being a status line. The end of a path is always the informative part.
FOLDER_LINE_PARTS = 3


#: Rows written per transaction by the linking passes (_write_batched).
LINK_BATCH = 2000


def _write_batched(conn, writes: list[tuple[str, tuple]]) -> None:
    """Apply *writes* (statement, parameters) in short transactions, each under
    the in-process write lock, in the order given.

    The linking passes wrote as they read, so their write transaction stayed
    open from the first change to the end of the pass (0.6 to 1.9 seconds at
    208,000 rows) without the lock every other writer takes, and each of
    those waited on SQLite meanwhile.
    """
    for start in range(0, len(writes), LINK_BATCH):
        chunk = writes[start:start + LINK_BATCH]
        with db._write_lock:
            for sql, params in chunk:
                conn.execute(sql, params)
            conn.commit()


def took(started: float) -> str:
    """How long something has been going, for a log line."""
    seconds = max(0.0, time.time() - started)
    if seconds < 60:
        return f"{seconds:.1f}s"
    if seconds < 3600:
        return f"{seconds / 60:.1f}m"
    return f"{seconds / 3600:.2f}h"


def short_folder(path: str | Path, root: str | Path) -> str:
    """Where the scan is, phrased for one line under a progress bar.

    Relative to the library root, because "2019/07/Cornwall" is what somebody
    recognises and ``D:\\Photos\\2019\\07\\Cornwall`` is what they have to read
    past. A path fifteen levels down keeps its tail; anything that cannot be
    made relative — a root that moved, a symlink out of the tree — falls back
    to the same tail treatment rather than throwing or going blank, because a
    status line that disappears is worse than one that is slightly odd.
    """
    text = str(path).replace("\\", "/").rstrip("/")
    base = str(root).replace("\\", "/").rstrip("/")

    if text == base:
        return "the top folder"
    if base and text.startswith(base + "/"):
        text = text[len(base) + 1:]

    parts = [p for p in text.split("/") if p and p != ".."]
    if not parts:
        return "the top folder"
    if len(parts) <= FOLDER_LINE_PARTS:
        return "/".join(parts)
    return "…/" + "/".join(parts[-FOLDER_LINE_PARTS:])


def date_from_path(rel_path: str) -> tuple[float | None, str]:
    """A capture date named by a dated filename or ``YYYY/MM/DD`` folders.

    The filename is the more specific of the two, so it is asked first. A
    folder that names only a month or a year gives its first day.
    """
    when = capture_dates.filename_date(rel_path)
    if when is None:
        period = capture_dates.folder_period(rel_path.replace("\\", "/"))
        when = period[0] if period else None
    if when is None:
        return None, ""
    return capture_dates.to_timestamp(when), when.strftime("%Y-%m-%d")


def takeout_date(abs_path: Path) -> float | None:
    """A capture time from a Google Takeout sidecar, or None.

    Google Photos strips EXIF from a lot of what it exports and puts the
    real capture time in a companion ``<name>.json`` instead — without this,
    a whole Takeout import lands under the day it was downloaded rather than
    the years the photos were actually taken.
    """
    when = capture_dates.takeout_date(abs_path)
    return capture_dates.to_timestamp(when) if when else None


#: Windows marks a file hidden with an attribute, not a leading dot. Both
#: conventions have to count, because a folder copied from a Mac onto an NTFS
#: drive carries the dot and a folder hidden in Explorer carries the bit.
_FILE_ATTRIBUTE_HIDDEN = 0x2
_FILE_ATTRIBUTE_SYSTEM = 0x4


def _stat_quiet(entry: Any) -> os.stat_result | None:
    """``entry.stat()`` that returns None rather than raising on a bad entry."""
    try:
        return entry.stat(follow_symlinks=False)
    except OSError:
        return None


@lru_cache(maxsize=8192)
def _dir_is_hidden(path: str) -> bool:
    """Is this directory hidden? Memoised — a library asks about the same
    folder once per file in it, and on Windows the answer costs a stat."""
    drive, rest = os.path.splitdrive(path)
    if rest in ("\\", "/", ""):
        return False
    name = os.path.basename(path.rstrip(os.sep))
    if not name:
        return False
    if name.startswith("."):
        return True
    try:
        return is_hidden(name, os.stat(path))
    except OSError:
        return False


def path_is_hidden(root: Path | str, rel_path: str,
                   st: os.stat_result | None = None) -> bool:
    """Whether a file, or any folder on the way down to it, is hidden.

    A photograph inside ``.private/`` is hidden whatever its own name says, so
    the whole chain has to be checked — and on Windows "hidden" is an attribute
    on each directory, not something the relative path can reveal.
    """
    if is_hidden(os.path.basename(rel_path), st):
        return True
    parts = rel_path.replace("\\", "/").split("/")[:-1]
    current = str(root)
    for part in parts:
        if part.startswith("."):
            return True
        current = os.path.join(current, part)
        if _dir_is_hidden(current):
            return True
    return False


def is_hidden(name: str, st: os.stat_result | None = None) -> bool:
    """Whether this entry was deliberately put out of sight.

    Dot-prefixed on every platform, plus the Windows hidden and system
    attributes when the stat result carries them. ``os.stat_result`` only has
    ``st_file_attributes`` on Windows, so the getattr is doing real work.
    """
    if name.startswith("."):
        return True
    attributes = getattr(st, "st_file_attributes", 0) if st is not None else 0
    return bool(attributes & (_FILE_ATTRIBUTE_HIDDEN | _FILE_ATTRIBUTE_SYSTEM))


class WalkReport:
    """Whether a walk actually saw the whole tree.

    A walk that swallows errors and a walk that found nothing look identical
    from the outside, and the difference decides whether it is safe to delete
    rows for the files that were not seen. Recording it is what stops an
    unreadable folder — or an unplugged drive whose mountpoint survives — from
    being read as "these photos are gone".
    """

    __slots__ = ("complete", "unreadable", "root_readable")

    def __init__(self) -> None:
        self.complete = True
        self.unreadable: list[str] = []
        self.root_readable = True

    def failed(self, path: Path | str, exc: BaseException) -> None:
        self.complete = False
        if len(self.unreadable) < 50:        # enough to diagnose, not a flood
            self.unreadable.append(f"{path}: {exc}")

    def __bool__(self) -> bool:
        return self.complete


class FileSignature:
    """The four stat fields indexing reads, and nothing else.

    A first scan holds one of these per new file until indexing reaches it. A
    full ``os.stat_result`` is a few hundred bytes; at a million files the list
    of them alone was most of a gigabyte. Attribute names match ``stat_result``
    so everything that reads a stat reads this unchanged.
    """

    __slots__ = ("st_size", "st_mtime", "st_ctime", "st_birthtime")

    def __init__(self, st: Any) -> None:
        self.st_size = st.st_size
        self.st_mtime = st.st_mtime
        self.st_ctime = getattr(st, "st_ctime", None)
        self.st_birthtime = getattr(st, "st_birthtime", None)


def walk_media(root: Path, cfg: Config,
               report: "WalkReport | None" = None,
               ) -> Iterator[tuple[str, os.stat_result]]:
    """Yield ``(rel_path, stat)`` for every supported media file under *root*.

    Pass a :class:`WalkReport` to learn whether anything was skipped. Without
    one the behaviour is unchanged, so existing callers that only want the
    files are unaffected.

    Hidden files and folders are yielded like any other when
    ``cfg.index_hidden`` is on; it is :func:`build_record` that turns that into
    a visibility. The names in ``cfg.ignore_dirs`` are skipped regardless —
    those are caches and recycle bins, not somebody's photographs.
    """
    pending_root = (Path(cfg.state_dir) / "pending-uploads").resolve()
    private_roots = (pending_root, cfg.thumbs_dir.resolve())
    here = root.resolve()
    if any(here.is_relative_to(private) for private in private_roots):
        return
    # Resolving a folder so it can be compared with those two costs a system
    # call, and the walk would pay it for every folder in the library. It can
    # only ever match when one of them is *inside* this library — or when a link
    # in the library could lead into one — so when neither is true the check is
    # skipped rather than answered.
    guarded = tuple(private for private in private_roots
                    if cfg.follow_symlinks or private.is_relative_to(here))
    # Each folder carries its path relative to *root*, "/"-separated, so a
    # file's relative path is that plus its name. ``os.path.relpath`` worked
    # it out again for every file, both paths made absolute and compared part
    # by part: a fifth of a rescan that found nothing new.
    stack = [(root, "", False)]
    first = True
    while stack:
        current, rel_dir, inherited_hidden = stack.pop()
        try:
            entries = list(os.scandir(current))
        except (PermissionError, OSError) as exc:
            if report is not None:
                report.failed(current, exc)
                if first:
                    # The root itself could not be listed. Everything below it
                    # is unknown, not absent.
                    report.root_readable = False
            first = False
            continue
        first = False
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=cfg.follow_symlinks):
                    # Pending uploads are private, even when state lives below
                    # a library root and hidden-file indexing is enabled.
                    if guarded:
                        resolved = Path(entry.path).resolve()
                        if any(resolved.is_relative_to(private)
                               for private in guarded):
                            continue
                    # Caches, recycle bins and version-control directories are
                    # never anybody's media, hidden or not.
                    if entry.name in cfg.ignore_dirs:
                        continue
                    hidden_dir = is_hidden(entry.name, _stat_quiet(entry))
                    if hidden_dir and not cfg.index_hidden:
                        continue
                    stack.append((Path(entry.path), f"{rel_dir}{entry.name}/",
                                  inherited_hidden or hidden_dir))
                elif entry.is_file(follow_symlinks=cfg.follow_symlinks):
                    # entry.path, not entry.name: the ambiguous extensions are
                    # settled by reading the first bytes, which needs a real path.
                    if media_kind_named(entry.name, entry.path) == "unknown":
                        continue
                    st = entry.stat()
                    if (not cfg.index_hidden
                            and (inherited_hidden or is_hidden(entry.name, st))):
                        continue
                    # Icons, sprites, signatures and other software's leftover
                    # thumbnails are all technically images. None of them are
                    # anybody's photographs, and letting them in pads the
                    # library with noise nobody wants to scroll past.
                    if st.st_size < cfg.min_media_bytes:
                        continue
                    yield (rel_dir + entry.name).replace("\\", "/"), st
            except (PermissionError, OSError) as exc:
                if report is not None:
                    report.failed(entry.path, exc)
                continue


# ---------------------------------------------------------------------------
# Per-file processing
# ---------------------------------------------------------------------------

#: A live photo's clip runs about three seconds; longer is a video somebody
#: filmed, even if it shares a name with a photograph.
LIVE_CLIP_MAX_SECONDS = 6.0
#: How far apart a still and its clip filed in different folders may be: an
#: iPhone dates the clip in UTC and the still in local time, and no time zone
#: is more than fourteen hours from UTC.
MAX_ZONE_SECONDS = 14 * 3600 + 60
#: The give either side of a whole number of quarter hours.
SAME_MOMENT_SECONDS = 3.0
#: How far apart a RAW and its JPEG may say they were taken: one press of
#: the shutter, written twice.
SAME_SHOT_SECONDS = 2.0


def same_shot(jpeg_at: Any, raw_at: Any, jpeg_camera: Any, raw_camera: Any) -> bool:
    """Whether a JPEG and a RAW of the same name are one shot.

    Only what both files say is compared (the times only as their own EXIF
    gives them, never a file's date): a RAW whose time or camera could not be
    read still pairs by name, as it always did. The camera names need only
    overlap, because a RAW reader and a JPEG reader do not always spell the
    maker the same way ("Canon EOS R6" and "EOS R6").
    """
    if jpeg_at is not None and raw_at is not None:
        if abs(float(jpeg_at) - float(raw_at)) > SAME_SHOT_SECONDS:
            return False
    if jpeg_camera and raw_camera:
        one, other = str(jpeg_camera).strip().lower(), str(raw_camera).strip().lower()
        if one and other and one not in other and other not in one:
            return False
    return True


#: RAW extensions as the index stores them, without the dot.
RAW_EXT_NAMES = tuple(sorted(e.lstrip(".") for e in RAW_EXTS))

#: Lowercased clip name -> the name as the folder actually spells it.
#:
#: Cached per folder because a live photo asks about its neighbours once per
#: still, and a holiday folder holds hundreds of them; one listing answers for
#: all of them. Small on purpose: a scan works through a library folder by
#: folder, so a handful of entries covers the whole walk, and a listing that
#: goes stale mid-scan is picked up by the watcher like any other change.
@lru_cache(maxsize=64)
def _clips_beside(folder: str) -> dict[str, str]:
    found: dict[str, str] = {}
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                name = entry.name
                if name[-4:].lower() in (".mov", ".mp4") and entry.is_file():
                    found[name.lower()] = name
    except OSError:
        pass
    return found


def _rule_reaches_inside(rule_folder: str, folder: str, root: Path | str) -> bool:
    """Was this rule set at or below the hidden boundary it is overruling?

    The boundary is the highest hidden folder on the way down. A rule set on or
    inside it is an admin deliberately opening that folder up; a rule set above
    it is not.
    """
    parts = folder.replace("\\", "/").split("/") if folder else []
    current = str(root)
    boundary = None
    for index, part in enumerate(parts):
        current = os.path.join(current, part)
        if part.startswith(".") or _dir_is_hidden(current):
            boundary = "/".join(parts[: index + 1])
            break
    if boundary is None:
        return True                       # only the file itself is hidden
    return rule_folder == boundary or rule_folder.startswith(f"{boundary}/")


def build_record(root: Path, rel_path: str, st: os.stat_result, cfg: Config,
                 rules: list[dict[str, Any]] | None = None,
                 engine: Any | None = None,
                 manual_turn: int | None = None,
                 fingerprint: bool = False) -> dict[str, Any]:
    """Probe one file and produce its database record (plus derivatives).

    *manual_turn* is a turn somebody set by hand for this file. The index
    keeps it over a rescan (``db.upsert_asset``); it is applied here as well,
    in place of what the scan would decide, so the thumbnails and the
    width and height written now agree with it instead of quietly undoing it.

    With *fingerprint* (the scan, with content fingerprints kept), the
    record also carries ``"fingerprint"``, ``(algo, digest)``, taken once the
    file has been read for its thumbnails, so the bytes come from memory
    (fingerprints.at_index). The scan writes it beside the row
    (fingerprints.keep_from_index); the other callers leave it to the scan.
    """
    abs_path = root / rel_path
    kind = media_kind(abs_path)
    name = os.path.basename(rel_path)
    folder = os.path.dirname(rel_path)

    record: dict[str, Any] = {
        "root": str(root),
        "rel_path": rel_path,
        "filename": name,
        "folder": folder,
        "ext": os.path.splitext(name)[1].lower().lstrip("."),
        "kind": kind,
        "size": st.st_size,
        "mtime": st.st_mtime,
        "orientation": 1,
        "tags": [],
        "ai_version": 0,
        "indexed_at": time.time(),
    }

    # A folder the admin already marked public or hidden passes that decision
    # on to anything new that lands inside it. Failing that, something the
    # household deliberately hid on disk stays hidden here: an explicit rule an
    # admin set in the console outranks the filesystem, but nothing else does,
    # so a private folder cannot become visible merely by being scanned.
    found = db.folder_rule_for(rules or [], folder)
    hidden = cfg.index_hidden and path_is_hidden(root, rel_path, st)

    if found is not None and (not hidden or _rule_reaches_inside(found[1], folder, root)):
        # An admin's rule wins — but only one they set on the hidden folder
        # itself or below it. A rule set on an ordinary parent long ago was not
        # a decision about the private folder that appeared inside it later,
        # and treating it as one would publish exactly what was hidden.
        record["visibility"] = found[0]
        record["vis_source"] = "folder"
    elif hidden:
        record["visibility"] = VIS_HIDDEN
        record["vis_source"] = "hidden"
    else:
        record["visibility"] = VIS_FAMILY
        record["vis_source"] = "default"

    # Audio is administrator-only, and no folder rule lifts that. A media
    # library swept up from old drives and phone backups is full of voice
    # notes, voicemail and recordings nobody chose to put in a gallery; a
    # photograph is looked at on purpose, a sound file plays the moment it is
    # tapped, in a room with other people in it. The read path enforces this
    # regardless of what is stored — writing it here as well means the console
    # shows the truth rather than a level that is silently overridden.
    if record.get("kind") in db.ADMIN_ONLY_KINDS:
        record["visibility"] = VIS_HIDDEN
        record["vis_source"] = "kind"

    # A screenshot is hidden from the moment it is indexed, by its name. What
    # the picture looks like is judged later, once the search model has seen
    # it (Scanner._judge_screens). Only new rows take this: a rescan keeps
    # whatever level an item already has.
    if (getattr(cfg, "hide_screens", False) and kind == "picture"
            and record["vis_source"] in screens.REPLACEABLE_SOURCES
            and record["visibility"] < VIS_HIDDEN
            and screens.named_like_screenshot(rel_path)):
        record["visibility"] = VIS_HIDDEN
        record["vis_source"] = screens.SOURCE

    base = media.thumb_name(str(root), rel_path, cfg.state_dir)
    source = None

    try:
        if kind == "picture":
            # Decoded no larger than the largest thing made from it: the
            # thumbnails, or the working copy orientation detection shrinks to.
            source, full_size = media.open_for_index(
                abs_path, max(max(cfg.thumb_sizes), upright.WORK_SIZE))
            # The EXIF was read by open_for_index from the file as it is —
            # before the picture was stood upright, which removes the tag —
            # so the file is not opened a second time for it (for a RAW, a
            # second extraction of its preview).
            exif_info: dict[str, Any] = source.info.get(media.INDEX_EXIF) or {}
            record.update(exif_info)

            # Which way up does this go?
            #
            # exif_transpose above has already honoured the camera's tag, so
            # this only ever has something to say about a file that carried
            # none — a scanned print, a photograph a messaging app stripped.
            # The turn is baked into the thumbnails below and recorded so the
            # browser can show the untouched original the same way up.
            #
            # The tag is read from what the file actually held, not from
            # `record`: the record carries a *default* orientation of 1, which
            # is indistinguishable from a camera saying "this one is upright" —
            # and treating that default as a real tag switched detection off
            # for every photograph with no EXIF at all, which is exactly the
            # set this exists for.
            if manual_turn is not None:
                if manual_turn % 360:
                    source = upright.apply(source, manual_turn % 360)
                record["rotation"] = manual_turn % 360
                record["rot_source"] = "manual"
            verdict = None if manual_turn is not None else upright.decide(
                source,
                exif_orientation=exif_info.get("orientation"),
                # CLIP is only consulted when the faces found nothing, and only
                # when asked for: scoring four rotations of every landscape in
                # a fifty-thousand-photograph library is minutes of GPU time
                # spent on pictures it has little to say about.
                engine=engine if cfg.orientation_ai else None,
                enabled=cfg.detect_orientation,
            )
            if verdict is not None and verdict.source in ("model", "faces", "ai") \
                    and verdict.turns:
                source = upright.apply(source, verdict.rotation)
                record["rotation"] = verdict.rotation
                record["rot_source"] = verdict.source
            # The photograph's size, not the decoded image's: that can be a
            # quarter of it, and the low-resolution check and the viewer's
            # layout both read these.
            if record.get("rotation", 0) % 180 == 90:
                full_size = full_size[::-1]
            record["width"], record["height"] = full_size

            # Live Photo & Motion Photo detection
            #
            # `is_live` is only ever set when there's an actual playable
            # companion clip: an iPhone-style pairing (a same-stem
            # .mov/.mp4 beside this file) is the only case that qualifies
            # today. A Google Motion Photo muxes its video *inside* the
            # JPEG/HEIC itself -- `media.detect_motion_photo()` can tell one
            # is there, but nothing extracts it, so there is no companion to
            # serve. Setting `is_live` for that case used to show a LIVE
            # badge that failed silently on tap (`/api/live-video/<id>` 404s
            # with no `live_video_path`). Not setting it means these simply
            # don't show as live yet, which is honest. `media.detect_motion_
            # photo()` is still there and still cheap (a header/tail byte
            # scan), so a future session that adds real embedded-clip
            # extraction only has to call it here and wire the result back
            # into `is_live`/`live_video_path`.
            # Matched against what is actually in the folder rather than by
            # guessing at the spelling. Trying ``.mov`` and then ``.MOV``
            # against Path.exists() answers yes to either on Windows, so what
            # got written down was the guess rather than the file — and on the
            # library this was found on, all 5,869 of them were wrong. NTFS
            # does not care; a case-sensitive filesystem would 404 every one.
            stem = abs_path.stem.lower()
            siblings = _clips_beside(str(abs_path.parent))
            for vext in (".mov", ".mp4"):
                real = siblings.get(f"{stem}{vext}")
                if real:
                    candidate = abs_path.parent / real
                    rel_video = os.path.relpath(candidate, root).replace("\\", "/")
                    record["is_live"] = 1
                    record["live_video_path"] = rel_video
                    break
        elif kind == "video":
            record.update(media.probe_video(abs_path))
            source = media.extract_video_frame(abs_path, cfg.video_thumb_offset)
            if source and not record.get("width"):
                record["width"], record["height"] = source.size
        elif kind == "audio":
            info = media.probe_audio(abs_path)
            record["duration"] = info.get("duration")
            if info.get("caption"):
                record["caption"] = info["caption"]
            if info.get("tags"):
                record["tags"] = info["tags"]
            # Its cover, or a tile that says what it is: a blank square in a
            # grid of pictures reads as something broken.
            source = audio_art.picture_for(abs_path, rel_path,
                                           duration=record["duration"])
    except Exception as exc:  # noqa: BLE001 - one bad file must not stop a scan
        record["error"] = str(exc)

    if source is not None:
        try:
            # The placeholder and the grid colour are averages of the whole
            # picture; the smallest thumbnail gives the same answer at a
            # thousandth of the pixels. The duplicate fingerprint and the
            # focus measure stay on the decoded picture: both are compared
            # against values already in the index.
            smallest = media.write_thumbnails(
                source, cfg.thumbs_dir, base, cfg.thumb_sizes,
                cfg.thumb_format, cfg.thumb_quality, return_smallest=True,
            )
            record["thumb"] = base
            record["blurhash"] = media.blurhash_encode(smallest)
            record["color"] = media.dominant_color(smallest)
            grey = None
            # Not for sound files: their tiles are drawn, and an album's tracks
            # look alike by design — they would be offered as duplicates.
            if kind != "audio":
                grey = source.convert("L")
                record["phash"] = media.perceptual_hash(grey)
            if kind == "picture":
                stats = media.quality_stats(grey if grey is not None else source)
                record["sharpness"] = stats.get("sharpness")
                record["brightness"] = stats.get("brightness")
                record["quality"] = media.quality_flags(
                    stats, record.get("width"), record.get("height"),
                    blur_below=cfg.blur_threshold,
                    dark_below=cfg.dark_threshold,
                    bright_above=cfg.bright_threshold,
                    clip_above=cfg.highlight_clip_threshold,
                    min_pixels=cfg.low_res_pixels,
                )
                record["quality_version"] = media.QUALITY_VERSION
        except Exception as exc:  # noqa: BLE001
            record["error"] = str(exc)
        finally:
            try:
                source.close()
            except Exception as exc:
                # Not fatal, but not nothing: a library that quietly fails on a
                # thousand photographs looks exactly like one that read them.
                log.debug("%s: %s", __name__, exc)

    record.update(capture_date_fields(abs_path, kind, st, record.get("captured_at")))
    # A Google Takeout sidecar beside the file: the export strips the location
    # from a lot of what it holds and keeps it only there, along with the
    # description typed under the photograph. The file's own EXIF wins when it
    # has either; the sidecar only fills what is missing.
    if kind in ("picture", "video") and (record.get("gps_lat") is None or not record.get("caption")):
        try:
            from ..archive import takeout                # noqa: PLC0415
            extra = takeout.extras(abs_path)
        except Exception:                                # noqa: BLE001 — never the file's fault
            extra = {}
        if extra:
            if record.get("gps_lat") is None and "lat" in extra:
                record["gps_lat"], record["gps_lon"] = extra["lat"], extra["lon"]
            if not record.get("caption") and extra.get("description"):
                record["caption"] = extra["description"]
    if fingerprint:
        taken = fingerprints.at_index(abs_path, st)
        if taken is not None:
            record["fingerprint"] = taken
    return record


def capture_date_fields(abs_path: Path, kind: str, st: Any,
                        read: float | None) -> dict[str, Any]:
    """``captured_at``, ``date_key`` and ``date_source`` for one file.

    The same chain the Archive tab files by (``ninaivu.archive.dates``), so a
    photograph is shown under the day its archive folder says: EXIF >
    recording date inside the video > Google Takeout sidecar > date in the
    filename > dated folder weighed against the file's timestamp > the
    timestamp > undated.

    ``read`` is what probing the file already found: EXIF for a picture, or
    ffprobe's reading for a video, which stands in for containers the shared
    parser cannot read (MKV, WMV, MTS).

    Not ``st.st_mtime`` alone. A file that was edited, re-saved, copied off a
    card or restored from a backup has a modification time that says when that
    happened, not when the photograph was taken — measured across one library,
    the ones that carry both are a median of ten years apart.
    """
    if kind == "picture" and read:
        when = capture_dates.from_timestamp(read)
        return {"captured_at": read, "date_source": "exif",
                "date_key": when.strftime("%Y-%m-%d")}

    probed = capture_dates.from_timestamp(read) if read else None
    when, found = capture_dates.fallback_date(abs_path, st=st, container=probed)
    if when is None:
        # No believable date at all. Undated is honest; the gallery groups these
        # under "Undated" rather than inventing a day from a dead clock.
        return {"captured_at": None, "date_source": "none", "date_key": ""}
    if found == "filesystem":
        # The raw timestamp, not a round trip through local time, which is
        # ambiguous for the hour clocks go back.
        captured = capture_dates.file_timestamp(st)
        return {"captured_at": captured,
                "date_source": "created" if captured < st.st_mtime else "mtime",
                "date_key": when.strftime("%Y-%m-%d")}
    return {"captured_at": capture_dates.to_timestamp(when),
            "date_source": "path" if found == "folder" else found,
            "date_key": when.strftime("%Y-%m-%d")}


# ---------------------------------------------------------------------------
# Near-duplicate grouping
# ---------------------------------------------------------------------------

#: Bits in a perceptual hash (:func:`media.perceptual_hash` returns 16 hex
#: characters).
PHASH_BITS = 64

#: Roughly how many hashes a candidate bucket should hold. Comparing a bucket
#: is quadratic in its size, so this — not the number of buckets — is what
#: decides whether grouping a large library costs seconds or minutes.
DUP_BUCKET_TARGET = 32

try:
    _popcount = int.bit_count                            # Python 3.10+
except AttributeError:                                   # pragma: no cover
    def _popcount(value: int) -> int:
        return bin(value).count("1")


def dup_bands(threshold: int, count: int) -> list[tuple[int, int]]:
    """``(shift, mask)`` for each slice of the hash a bucket key is cut from.

    Two hashes within *threshold* bits of each other differ in at most
    *threshold* places, so if the hash is cut into ``threshold + 1``
    non-overlapping bands then at least one band must be **identical** — which
    makes bucketing by each band in turn a candidate search that cannot miss a
    pair. Bucketing by a single prefix, as this used to, misses most of them:
    at the default distance of six bits, roughly seven pairs in ten differ
    somewhere in the prefix and so were never compared at all.

    The guarantee needs narrow bands, and narrow bands mean few distinct keys,
    so on a large library every bucket would end up holding thousands of hashes
    to compare pairwise. Rather than let that happen the bands are widened until
    a bucket is expected to hold about :data:`DUP_BUCKET_TARGET` hashes, and
    however many of them still fit are used. A big library therefore keeps the
    guarantee for close duplicates and loses it gradually for distant ones —
    and is still both faster and more thorough than one prefix was.

    The bands need not cover all 64 bits. A bit in none of them is simply a bit
    no bucket key depends on, which can only put *more* pairs together.
    """
    wanted = max(1, int(threshold) + 1)
    width = PHASH_BITS // wanted
    # Enough bits that `count` hashes spread into buckets of about the target
    # size, i.e. 2**width >= count / target.
    spread = max(1, (max(0, count) // DUP_BUCKET_TARGET).bit_length())
    width = min(PHASH_BITS, max(width, spread))
    mask = (1 << width) - 1
    return [(index * width, mask)
            for index in range(min(wanted, PHASH_BITS // width))]


class _Merged:
    """Disjoint sets of hashes, so a chain of near-duplicates is one group.

    A burst of shots links up a pair at a time — the first to the second, the
    second to the third — and the group they belong to is only right if every
    one of those findings is folded into the same set. Pairing them off without
    this left photographs that belong together in two half-groups, and which
    half a photograph landed in depended on the order the pairs were found.

    A set is named by its smallest member, so the group key a scan writes does
    not depend on the order the library was read in, and a rescan that finds the
    same duplicates has nothing to write.
    """

    __slots__ = ("parent",)

    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def root(self, item: str) -> str:
        parent = self.parent
        found = item
        while parent.setdefault(found, found) != found:
            found = parent[found]
        while parent[item] != found:                     # flatten the path
            parent[item], item = found, parent[item]
        return found

    def merge(self, one: str, other: str) -> None:
        first, second = self.root(one), self.root(other)
        if first == second:
            return
        if second < first:
            first, second = second, first
        self.parent[second] = first


def group_duplicates(rows: Iterable[tuple[int, str]],
                     threshold: int) -> dict[int, str]:
    """``asset id -> group key`` for every picture that has a near-twin.

    Takes ``(id, phash)`` pairs. Identical hashes are collapsed before any
    comparing happens: a library swept up from old drives and phone backups
    holds the same file many times over, and those copies are the one case that
    needs no distance at all. It also keeps the quadratic part of the work
    proportional to how many *different* pictures there are rather than to how
    many files.
    """
    by_hash: dict[str, list[int]] = {}
    for asset_id, phash in rows:
        if phash:
            by_hash.setdefault(phash, []).append(int(asset_id))
    if not by_hash:
        return {}

    values: dict[str, int] = {}
    for phash in by_hash:
        try:
            values[phash] = int(phash, 16)
        except (TypeError, ValueError):
            continue          # not a hash this scanner wrote; it stands alone

    merged = _Merged()
    threshold = max(0, int(threshold))
    if threshold and len(values) > 1:
        for shift, mask in dup_bands(threshold, len(values)):
            buckets: dict[int, list[str]] = {}
            for phash, value in values.items():
                buckets.setdefault((value >> shift) & mask, []).append(phash)
            for bucket in buckets.values():
                if len(bucket) < 2:
                    continue
                for index, one in enumerate(bucket):
                    first = values[one]
                    for other in bucket[index + 1:]:
                        # Compared as integers: parsing the hex once per
                        # picture rather than once per comparison is the
                        # difference between a few thousand conversions and a
                        # few million.
                        if _popcount(first ^ values[other]) <= threshold:
                            merged.merge(one, other)

    groups: dict[str, list[int]] = {}
    for phash, ids in by_hash.items():
        groups.setdefault(merged.root(phash), []).extend(ids)
    return {asset_id: key for key, ids in groups.items() if len(ids) > 1
            for asset_id in ids}


#: How close two of Vision's fingerprints must be (cosine) for two pictures
#: taken on the same day to count as the same shot. Copies sit at 0.99 and
#: more; a burst of one moment above 0.97; two scenes of the same afternoon
#: below. Measured on the Mac Studio.
PRINT_TWIN = 0.97


def join_by_prints(groups: dict[int, str], rows: Iterable[tuple[int, str | None]],
                   prints: dict[int, bytes], *, twin: float = PRINT_TWIN) -> dict[int, str]:
    """*groups* (``asset id -> group key``, from the picture hash) with the
    pictures Vision's fingerprints find to be the same shot joined to them.

    Only pictures of the same day are compared, so the work is the size of a
    day, not of the library, and two similar sunsets years apart are never
    called duplicates. A picture with no fingerprint, or no day, keeps what
    the hash said. The hash's groups are never split: this only joins.
    """
    by_day: dict[str, list[int]] = {}
    for asset_id, day in rows:
        if day and int(asset_id) in prints:
            by_day.setdefault(str(day)[:10], []).append(int(asset_id))
    merged = _Merged()
    for ids in by_day.values():
        if len(ids) < 2:
            continue
        widths = {len(prints[i]) for i in ids}
        if len(widths) != 1:
            continue
        matrix = np.frombuffer(b"".join(prints[i] for i in ids),
                               dtype=np.float32).reshape(len(ids), -1)
        close = np.argwhere(np.triu(matrix @ matrix.T, 1) >= twin)
        for one, other in close:
            merged.merge(ids[int(one)], ids[int(other)])
    if not merged.parent:
        return groups
    # The hash's own groups are one set each, so a print joining any member
    # joins the whole group.
    members: dict[str, list[int]] = {}
    for asset_id, key in groups.items():
        members.setdefault(key, []).append(asset_id)
    for ids in members.values():
        for other in ids[1:]:
            merged.merge(ids[0], other)
    out = dict(groups)
    sets: dict[Any, list[int]] = {}
    for asset_id in merged.parent:
        sets.setdefault(merged.root(asset_id), []).append(asset_id)
    for ids in sets.values():
        if len(ids) < 2:
            continue
        # The hash's key where one of them had one, so a group that only grew
        # keeps its name; otherwise one made from the smallest id.
        key = next((groups[i] for i in sorted(ids) if i in groups), f"print-{min(ids)}")
        for asset_id in ids:
            out[asset_id] = key
    return out


# ---------------------------------------------------------------------------
# Scanner service
# ---------------------------------------------------------------------------

#: How recent a file's modification time must be for a "modified" event to
#: count as a change to it.
WATCH_FRESH_SECONDS = 600.0

#: How many unreadable files one scan names in the log before only counting.
FAILED_FILES_NAMED = 50


def is_denied(why: object) -> bool:
    """Whether a file could not be read because this user may not read it."""
    return isinstance(why, PermissionError) or "Permission denied" in str(why) \
        or "[Errno 13]" in str(why) or "[WinError 5]" in str(why)


def permission_advice(root: Path | str, count: int) -> str:
    """What to do about files this computer's user may not read.

    Named per file, they read as damaged photographs; they are not. A library
    copied from a Mac keeps the Mac's owner and, for some files (Photos
    exports among them), a mode only that owner may read.
    """
    fix = f'run: sudo chmod -R a+rX "{root}"'
    return (f"{count:,} files in {root} could not be opened because this computer's "
            f"user is not allowed to read them (Permission denied). They are not "
            f"damaged. To have them indexed, {fix} — the next scan reads them.")

#: How long starting a scan waits for the previous one to notice its stop.
STOP_WAIT_SECONDS = 10.0
#: A scan asked for while the running one is in these phases waits for it to
#: finish rather than stopping it: it is still reading files, and starting
#: over would throw that reading away.
HAND_OVER_AFTER = ("walking", "indexing")
#: How many folders a scan of part of a library folder may be asked to read
#: before it reads the whole library folder instead.
SCOPE_MAX_FOLDERS = 64
#: How long a watcher runs before it is stopped, at least: long enough for a
#: native watcher's own thread to have finished starting (see _stop_watch).
WATCH_SETTLE_SECONDS = 0.25

#: Jobs that hold the indexer down while they read the whole library. Each
#: reads every original once, from the same disk the indexer walks, and on a
#: processor with no GPU each wants every core: run beside a scan, both take
#: twice as long. They only read, so an approval does not have to wait on
#: them the way it waits on a consolidation.
CLAIM_STRAIGHTEN = "straightening photographs"
CLAIM_STORAGE_CHECK = "checking the library's storage"
CLAIM_IMPORT = "an import is copying into the library"

#: How long reading one moment of a clip took when it came back with nothing
#: because ffmpeg gave up in time (media.extract_video_frame waits 45 s),
#: rather than because the clip has nothing to give.
FRAME_GAVE_UP_AFTER = 40.0

#: Meta key: what the last complete tagging pass of a library folder could
#: not tag, as "count:highest id".
TAG_LEFT = "tag_left:{root}"

#: Meta key: what the last finished place-naming, text-reading or face pass
#: of a library folder could not do, as "count:highest id" (see :func:`owed`).
LEFT = "{kind}_left:{root}"

#: What each of those passes still owes in a library folder, as SQL over
#: ``assets``, with the version it is owed at as the one parameter.
_OWED = {
    "places": "gps_lat IS NOT NULL AND gps_lon IS NOT NULL AND place_version < ?",
    "text": f"kind='picture' AND thumb IS NOT NULL AND ocr_version < ? AND {db.AI_MAY_READ}",
    "faces": f"kind='picture' AND face_version < ? AND {db.AI_MAY_READ}",
    "fingerprints": f"NOT {fingerprints.UP_TO_DATE}",
}


def _owed_version(kind: str) -> int | str:
    if kind == "fingerprints":
        return fingerprints.ALGO
    if kind == "places":
        from ..utils import places                         # noqa: PLC0415
        return int(places.PLACE_VERSION)
    if kind == "text":
        from . import ocr                                  # noqa: PLC0415
        return int(ocr.version())
    return int(faces_mod.FACE_VERSION)


def owed(conn, root: str, kind: str) -> str:
    """How much place-naming ("places"), text reading ("text"), face
    finding ("faces") or fingerprinting ("fingerprints") is still to do in
    *root*, as "count:highest id"."""
    row = conn.execute(
        f"SELECT COUNT(*), COALESCE(MAX(id), 0) FROM assets WHERE root=? "
        f"AND trashed=0 AND {_OWED[kind]}", (str(root), _owed_version(kind))).fetchone()
    return f"{row[0]}:{row[1]}"


def still_owed(conn, root: str, kind: str) -> bool:
    """Whether *kind* has work in *root* that its last finished pass did not
    leave behind: a pass that waited for its turn, or new photographs.

    Start-up reads this when it skips the walk of a library. A pass that was
    waiting for the night, or for a video to finish playing, ends without
    the scan being stopped, so the scan says "done"; and start-up used to
    take that at its word, leaving the faces, text and places it owed until
    somebody pressed Rescan.
    """
    shape = owed(conn, root, kind)
    return not shape.startswith("0:") and db.get_meta(
        conn, LEFT.format(kind=kind, root=root)) != shape


#: Files a scan must have to index before the job engine indexes them in
#: worker processes: below it, threads have finished before processes start.
PROCESSES_FROM = jobs.PROCESSES_FROM

#: Faces in the index from which grouping them is worked out on a worker
#: process (Scanner._plan_faces_on_a_worker) rather than in the server.
FACES_ON_A_WORKER_FROM = 2000

#: When the place-name list was last fetched for, and how often to try again.
PLACES_TRIED = "places_fetch_tried"
PLACES_RETRY_SECONDS = 24 * 3600
READ_ONLY_CLAIMS = frozenset({CLAIM_STRAIGHTEN, CLAIM_STORAGE_CHECK})


def _worth_a_rescan(event) -> bool:  # noqa: ANN001
    """Whether a watcher event means the library changed, not that it was read.

    Windows reports a last-access update as "modified", and watchdog asks for
    those. Every photograph the cloud upload sent, every video the keyframe
    pass sampled, every file the storage check hashed came back as a change —
    and each one scheduled a full rescan, whose own reads scheduled the next:
    1,071 scans in one day on a library where nothing had changed. A real
    edit moves the modification time to now; a read leaves it where it was.
    """
    kind = getattr(event, "event_type", "")
    if kind in ("opened", "closed_no_write"):
        return False
    if kind != "modified":
        return True
    try:
        mtime = os.stat(getattr(event, "src_path", "")).st_mtime
    except OSError:
        return True                  # gone already: that is a change
    return mtime >= time.time() - WATCH_FRESH_SECONDS


#: Which folders of each library folder a request for a scan wants read. A
#: library folder that is asked for but has no entry here is wanted whole; one
#: whose entry is empty wants nothing read, only the analysis carried on.
Scopes = dict[Path, frozenset[str]]


def _merge_scopes(one: tuple[list[Path], Scopes],
                  other: tuple[list[Path], Scopes]) -> Scopes:
    """What two requests for a scan want read, folder by folder.

    Each request is its library folders and the scopes it has for them. Whole
    wins: a few folders and a few more are both sets of folders, but a few
    folders and the whole library folder are the whole library folder. Past
    :data:`SCOPE_MAX_FOLDERS` the whole folder is read, which by then is
    hardly more work and is never wrong.
    """
    merged: Scopes = {}
    for root in dict.fromkeys([*one[0], *other[0]]):
        parts: list[frozenset[str]] = []
        whole = False
        for roots, scopes in (one, other):
            if root not in roots:
                continue
            if root in scopes:
                parts.append(scopes[root])
            else:
                whole = True
        if whole:
            continue
        folders = frozenset().union(*parts)
        if len(folders) <= SCOPE_MAX_FOLDERS:
            merged[root] = folders
    return merged


def _relative_folder(root: Path | str, folder: Path | str) -> str | None:
    """*folder* relative to *root*, "/"-separated: "" for *root* itself and
    ``None`` for a folder outside it. Compared as spelled first, then resolved,
    because a library folder is keyed as the configuration spells it."""
    for base, here in ((str(root), str(folder)), (None, None)):
        if base is None:
            try:
                base = str(Path(root).expanduser().resolve())
                here = str(Path(folder).expanduser().resolve())
            except OSError:
                return None
        try:
            rel = os.path.relpath(here, base).replace("\\", "/")
        except ValueError:                   # another drive, on Windows
            continue
        if rel == ".":
            return ""
        if rel != ".." and not rel.startswith("../"):
            return rel
    return None


def _inside(rel: str, folders: Iterable[str] | None) -> bool:
    """Whether *rel* is in one of *folders*; everything is when there are none."""
    return not folders or any(rel.startswith(f + "/") for f in folders)


#: How large a moment is read out of a clip. The image model looks at 224
#: or 384 pixels and the light engine at 32, so the 4K frame a phone
#: records was being decoded, written out as a PNG, read back and saved
#: again only to be shrunk. This is comfortably above what any of them use.
KEYFRAME_SIDE = 768

#: The JPEG quality a clip's moments are handed to the image model at.
KEYFRAME_QUALITY = 88


def read_keyframes(root: str, rel_path: str, duration: float | None, points,
                   stop: Callable[[], bool] | None = None,
                   explicit: bool = False) -> dict[str, Any]:
    """Read a clip's moments. Touches no database: run on a pool thread, or
    in one of the job engine's worker processes. *explicit* adds the moments
    the explicit check looks at (:func:`explicit_points`) to *points*.

    Returns ``fields`` to store on the clip (a length found by probing),
    and ``frames``: the images read, or None when the clip is to be
    stamped done without being described; ``later`` when it is to be left
    for another scan instead.
    """
    source = Path(root) / rel_path
    if not source.exists():
        from ..storage import roots as roots_kit          # noqa: PLC0415

        if not roots_kit.available(root):
            # Not gone: its drive dropped out from under the pass. It was
            # stamped described with nothing described, for good, so the
            # clips of a drive that came back were never described. Left
            # for the scan after the drive is back.
            return {"fields": {}, "frames": None, "later": True}
        # Gone from a drive that is there: the next scan removes its row,
        # and stamping it spares every scan until then another probe.
        return {"fields": {}, "frames": None}

    fields: dict[str, Any] = {}
    duration = float(duration or 0)
    if duration <= 0:
        # Asked again rather than given up on. A clip with no duration was
        # usually indexed before this machine had ffmpeg, and nothing else
        # ever goes back to look: the length is read when a file is indexed,
        # and an unchanged file is not indexed twice. One probe here is
        # cheap next to the five decodes it unlocks, and the answer is kept
        # so no later pass has to ask again.
        info = media.probe_video(source)
        duration = float(info.get("duration") or 0)
        if duration <= 0:
            # Genuinely unreadable — a truncated download, a container with
            # no index. Stamped so every future scan does not retry it.
            return {"fields": {}, "frames": None}
        fields = {k: v for k, v in info.items()
                  if k in {"duration", "width", "height", "camera"}
                  and v is not None}

    if explicit:
        points = sorted(set(points) | set(explicit_points(duration)))
    frames: list = []
    for fraction in points:
        if stop is not None and stop():
            break
        asked = time.monotonic()
        image = media.extract_video_frame(source, duration * fraction,
                                          max_side=KEYFRAME_SIDE)
        if image is None:
            if not frames and time.monotonic() - asked >= FRAME_GAVE_UP_AFTER:
                # ffmpeg ran out of time rather than finding nothing — a
                # drive asleep, a machine busy with an import. That is not
                # a broken clip, and stamping it described with nothing
                # described kept it out of search for good.
                return {"fields": fields, "frames": None, "later": True}
            # A clip whose container has no index fails at every
            # offset, not just this one. Trying the other four costs
            # four more decoder start-ups and four more complaints
            # for a file that was never going to answer.
            if not frames:
                break
            continue
        frames.append(image)
    return {"fields": fields, "frames": frames or None}


class Scanner:
    """Owns the background scan thread and the optional filesystem watcher."""

    def __init__(self, cfg: Config, ai: Any | None = None) -> None:
        self.cfg = cfg
        self.ai = ai
        # Files this scan could not read for want of permission (is_denied).
        self._denied = 0
        # Worker processes the scan's engine runs hold between them: one
        # budget for the scanner, not one per run (audit C-16).
        self._processes_lock = threading.Lock()
        self._processes_held = 0
        # Scanners are made on the main thread (build_services, the tests) and
        # do their face-based orientation work on pool threads; see there.
        if cfg.detect_orientation:
            upright.prime_on_main_thread()
        #: The progress the passes running beside the image model report
        #: into, on their own thread (see :meth:`_analyse_beside`).
        self._beside = threading.local()
        self.progress = ScanProgress()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        #: One watchdog observer per watched folder, keyed by that folder.
        self._observers: dict[str, Any] = {}
        #: A scan asked for while the last one had not yet let go; the last
        #: one starts it on its way out. See :meth:`start`.
        self._after_stop: tuple[list[Path], bool] | None = None
        #: The quiet-period timer per watched folder, so stopping the watcher
        #: can stop them too. Its own lock: :meth:`stop` cancels them while it
        #: holds ``_lock``.
        self._watch_timers: dict[str, threading.Timer] = {}
        #: The folders the watcher saw change in each watched folder since its
        #: quiet period began; ``None`` when it saw something it cannot place
        #: in a folder, and the whole library folder is read. Under
        #: ``_timer_lock``.
        self._watch_changes: dict[str, set[str] | None] = {}
        self._timer_lock = threading.Lock()
        #: Held while a watcher is started or the watchers are stopped, so a
        #: stop never meets a watcher half started (see _stop_watch).
        self._watch_lock = threading.Lock()
        self._listeners: list[Callable[[dict[str, Any]], None]] = []
        #: Where the drive's record of changes stood when start-up worked out
        #: which folders of a library folder to read (storage/journal.py):
        #: the folders and the mark, kept once a scan has read them.
        self.journal_marks: dict[str, tuple[frozenset[str], dict[str, Any]]] = {}
        #: Everything the indexer is standing down for, in the order asked.
        #: More than one job can hold the disk at once — a consolidation, a
        #: storage check, a straightening pass — and the indexer comes back
        #: only when the last of them lets go. Each is (reason, holder): the
        #: holder is None for a claim made by its reason alone, or the name
        #: of the supervisor job that made it, so two jobs giving the same
        #: reason hold two claims and neither lets go of the other's.
        self._claims: list[tuple[str, str | None]] = []
        self._defer_pending: tuple[list[Path], bool] | None = None
        #: How many scans have been asked for and queued rather than started.
        #: A job holding the indexer for hours (the storage check) watches it
        #: to let a scan through for files that arrived meanwhile.
        self._queued_requests = 0
        #: Set once the image model has loaded, when start-up scans before it
        #: (Services.boot). None: there is no model to wait for.
        self.model_ready: threading.Event | None = None
        #: What the scan thread last started was asked to do — its folders and
        #: whether it was a full rescan — so a scan paused by :meth:`defer`
        #: comes back as the same scan, not as a quick one of everything.
        self._current: tuple[list[Path], bool] | None = None
        #: The folders each of those three asks for, per library folder (see
        #: :data:`Scopes`). Kept beside the tuples rather than in them, so a
        #: request for a whole library folder looks exactly as it always did.
        self._current_scopes: Scopes = {}
        self._after_scopes: Scopes = {}
        self._defer_scopes: Scopes = {}
        #: Set while the scan thread is past reading and indexing and into the
        #: analysis passes, which a short hold (an approval, an import on a
        #: machine with room) can leave running. Changed under ``_lock``.
        self._analysing = False
        #: Set once the scan thread has walked the folder it is scanning and
        #: settled what is gone, and is making thumbnails for what it found:
        #: a hold that only adds files or only reads, on a disk with room for
        #: both, can leave that running too. Changed under ``_lock``.
        self._read_through = False
        #: Set once Ninaivu is shutting down: nothing starts after that.
        self.closed = False
        #: The last prune this scanner declined to carry out, if any. Kept so
        #: the console can say why the index still lists files that are not on
        #: the disk it just read.
        self.skipped_prune: db.PruneRefused | None = None
        #: The household's claim on the machine (ninaivu/server/workload.py),
        #: when this scanner belongs to a running Ninaivu.
        self.workload = None
        #: Opens the job engine's task list once, for the scan and for the
        #: passes beside the image model alike (see :meth:`_jobs`).
        self._engine_lock = threading.Lock()

    # -- yielding to the archive engine -----------------------------------
    #
    # Indexing the library and consolidating drives both walk the disk and hash
    # what they find. Run together on a spinning drive or a USB enclosure and
    # each halves the other's throughput while making both ETAs a lie. Archiving
    # wins, because it is moving real data with a verification step, whereas
    # indexing is cheap to resume: the walk skips anything whose size and mtime
    # already match, so a stopped scan restarts almost where it stopped.

    def defer(self, reason: str, *, analysis_may_continue: bool = False,
              indexing_may_continue: bool = False, holder: str | None = None) -> bool:
        """Stand down until every holder has called :meth:`resume`.

        True if a running scan was stopped. While anything holds the indexer,
        :meth:`start` records what was asked for instead of doing it, so
        nothing is lost — a scan requested mid-consolidation simply happens
        when the consolidation ends.

        Claims are by *reason* and *holder*, and asking twice for the same
        pair is one claim. A caller that gives no holder (every one outside
        the supervisor) shares its claim with anybody else giving that reason
        alone, as before; a supervisor job gives its name, so it holds a claim
        of its own and the console still reads the reason. There used to be a single slot: a job that finished released
        the indexer even while another still had the disk, and approving an
        upload in the middle of a consolidation put the indexer back on the
        drive being written to.

        *analysis_may_continue* is for a hold that only adds files or writes
        rows (an approval, an import on a machine with room for both): a scan
        that has finished reading and indexing and is analysing — describing,
        finding faces, reading text, for hours — carries on, rather than being
        stopped and walking the whole library again afterwards. Nothing new is
        read while the hold lasts; a scan that is still reading is stopped as
        before.

        *indexing_may_continue* goes one step further: a scan that has
        finished walking and is making thumbnails for what it found carries
        on as well. It is for a hold whose writes are small (an approval, a
        phone's backup being filed), and for an import or a storage check on
        a library whose disks are all solid-state. Only the walk is what such a hold has to keep
        out, since it decides what is missing and would meet files half
        copied; the files it already found are not the ones being copied in,
        and a solid-state disk does not slow down for a second reader. Both
        jobs used to wait for each other, hours each on a first scan.
        """
        with self._lock:
            if (reason, holder) not in self._claims:
                self._claims.append((reason, holder))
            was_running = self.running
            past = self._analysing or (indexing_may_continue and self._read_through)
            kept = (was_running and (analysis_may_continue or indexing_may_continue)
                    and past and not self._stop.is_set())
            if was_running and not kept:
                # The scan being stopped, as it was asked for, merged with
                # anything already queued. It used to be replaced with a quick
                # scan of every library, so a full rescan paused for a
                # consolidation came back as an incremental one and never
                # re-read what it had set out to — and a scan queued behind the
                # running one, which stop() drops, was lost with it.
                if self._current:
                    roots, full = self._current
                    scopes = self._current_scopes
                else:
                    roots, full, scopes = [Path(r) for r in self.cfg.libraries], False, {}
                self._defer_pending = self._merge_pending(roots, full, scopes)
                if self._after_stop is not None:
                    self._defer_pending = self._merge_pending(
                        *self._after_stop, self._after_scopes)
        if kept:
            log.info("indexing stood down — %s; the %s under way carries on, "
                     "and nothing new is read until that finishes", reason,
                     "analysis" if self._analysing else "indexing")
            return False
        if was_running:
            reached = self.progress.snapshot()
            self.stop(join=False, watching=True)
            self.progress.update(
                status="paused",
                message=f"Paused — {reason}. Indexing resumes when that finishes.",
            )
            self._notify({"phase": "paused"})
            # Logged on the way down and on the way back up, because the two
            # together are the only record of who had the disk. A consolidation
            # and an indexer that are both running halve each other's speed,
            # and from the outside that looks like one slow disk.
            log.info("indexing stood down — %s; it had reached %s of %s files "
                     "in the %s phase",
                     reason, f"{reached.get('processed', 0):,}",
                     f"{reached.get('total', 0):,}", reached.get("status"))
        else:
            log.info("indexing stood down — %s; nothing was running", reason)
        return was_running

    def resume(self, reason: str | None = None, *, holder: str | None = None) -> bool:
        """Let go of one claim, or all of them. True if a scan was started.

        The claim let go of is *reason* as made by *holder* (see :meth:`defer`).
        The queued scan starts only once nothing holds the indexer.
        """
        with self._lock:
            if reason is None:
                self._claims.clear()
            elif (reason, holder) in self._claims:
                self._claims.remove((reason, holder))
            if self._claims:
                log.debug("released by %s; still held by %s",
                          reason, self.deferred)
                return False
            pending = self._defer_pending
            scopes, self._defer_scopes = self._defer_scopes, {}
            self._defer_pending = None
        if not pending or not pending[0]:
            log.debug("nothing was queued, so there is nothing to resume")
            return False
        if self.closed:
            return False
        log.info("indexing resumed — the disk is free again")
        # The folders that were asked for, not every library: a watcher event
        # queued for one drive used to come back as a walk of all of them.
        self.start(pending[0], full=pending[1], **({"scopes": scopes} if scopes else {}))
        return True

    @contextmanager
    def held(self, reason: str):
        """Hold the indexer down for the length of a ``with`` block."""
        self.defer(reason)
        try:
            yield
        finally:
            self.resume(reason)

    @property
    def deferred(self) -> str | None:
        """Why the indexer is standing down, or ``None`` when it is free."""
        # Each reason once, in the order first asked: two jobs checking the
        # storage read as one reason to the household.
        reasons = list(dict.fromkeys(reason for reason, _ in list(self._claims)))
        return "; ".join(reasons) if reasons else None

    def holding(self) -> list[tuple[str, str | None]]:
        """Every claim as (reason, holder), in the order asked."""
        with self._lock:
            return list(self._claims)

    @property
    def waiting(self) -> bool:
        """True when a scan is queued until the indexer is let go."""
        return self._defer_pending is not None

    @property
    def queued_requests(self) -> int:
        """How many scans have been queued rather than started, ever."""
        return self._queued_requests

    # -- lifecycle --------------------------------------------------------
    def start(self, root: str | Path | Iterable[str | Path] | None = None, *,
              full: bool = False, folders: Iterable[str | Path] | None = None,
              scopes: Scopes | None = None) -> None:
        """Scan one folder, several, or every configured library folder if none
        is given. Every library folder is watched afterwards either way.

        *folders* narrows it to those folders inside them, for a caller that
        knows where the files it wrote went (an import, an approval): reading
        those is seconds where a walk of a 200,000-file library is minutes, and
        what was already indexed elsewhere cannot have changed because of it.
        A folder that is the library folder itself, or outside every library
        folder, reads the whole of it. *scopes* is the same, already worked
        out, for a request that is carried from one queue to the next.
        """
        if self.closed:
            return
        if root is None:
            roots = [Path(r) for r in self.cfg.libraries]
        elif isinstance(root, (str, Path)):
            roots = [Path(root).expanduser().resolve()]
        else:
            # Library folders as the configuration spells them, which is how
            # their rows are keyed and how Rescan passes them.
            roots = [Path(r) for r in root]
        if folders is not None:
            roots, scopes = self._scopes_for(roots, folders)
        scopes = {r: s for r, s in (scopes or {}).items() if r in roots and s is not None}
        if not roots:
            return
        with self._lock:
            # Checked under the same lock as the thread is started with, so a
            # defer() cannot land in between: it would find nothing running to
            # stop, and the scan started a moment later would run straight
            # through the consolidation that had asked for the disk.
            held_by = self.deferred
            if held_by:
                # Queue it rather than refuse it: the caller asked for a scan
                # and will get one — just not while the disk is busy elsewhere.
                self._defer_pending = self._merge_pending(roots, full, scopes)
                self._queued_requests += 1
            elif self.running:
                # A scan is under way. The new one is handed over to without
                # waiting here: this used to stop the running scan and join it
                # for up to ten seconds while holding this lock — which the
                # scan's own way out needs, so the wait always ran its full
                # length, in a web request, with every other start, defer and
                # resume queued behind it.
                self._queue_after(roots, full, scopes)
                self._queued_requests += 1
                status = self.progress.snapshot().get("status")
                if status in HAND_OVER_AFTER and not self._stop.is_set():
                    # Still reading files: it finishes, and the one asked for
                    # follows straight after. Stopping it threw away a walk of
                    # the whole library each time — and a full scan restarted
                    # by every import or upload that finished could never end.
                    log.info("a scan was asked for while one is %s; it follows "
                             "when that one is done", status)
                else:
                    # Analysing, which can wait hours for its turn: the files
                    # just added are indexed now, and the analysis carries on
                    # from where it got to in the next scan.
                    self._stop.set()
                    log.info("a scan was asked for while the last one was %s; "
                             "it takes over as soon as that one lets go",
                             "stopping" if status not in HAND_OVER_AFTER else status)
                return
            else:
                self._begin(roots, full, scopes, name="mv-scan")
        if held_by:
            if not self.running:
                # A scan carrying on beside the hold (see defer) still says
                # what it is doing, rather than "Queued" while it works.
                self.progress.update(
                    status="paused", message=f"Queued — {held_by}.")
            log.info("a scan was asked for and queued rather than started — %s",
                     held_by)
            # Watching all the same: a scan queued behind a hold used to
            # return here with the watchers a stop had taken down still down,
            # so the photographs copied in during a storage check waited for
            # the whole check.
            self.watch()
            return
        self.watch(roots)

    def _begin(self, roots: list[Path], full: bool, scopes: Scopes, *,
               name: str) -> None:
        """Start the scan thread. Called holding ``_lock``, nothing running."""
        self._stop.clear()
        self._current = (list(roots), full)
        self._current_scopes = dict(scopes)
        self._thread = threading.Thread(
            target=self._run_all, args=(roots, full), name=name, daemon=True,
        )
        self._thread.start()

    def _queue_after(self, roots: list[Path], full: bool, scopes: Scopes) -> None:
        """Queue a scan behind the running one. Called holding ``_lock``."""
        queued = self._after_stop
        if queued:
            self._after_scopes = _merge_scopes((queued[0], self._after_scopes),
                                               (roots, scopes))
            self._after_stop = (queued[0] + [r for r in roots if r not in queued[0]],
                                queued[1] or full)
        else:
            self._after_scopes = {r: s for r, s in scopes.items() if r in roots}
            self._after_stop = (list(roots), full)

    def _scopes_for(self, roots: list[Path], folders: Iterable[str | Path]
                    ) -> tuple[list[Path], Scopes]:
        """The library folders *folders* are in, and which of their folders.

        A folder that is a library folder itself, or that no library folder
        holds, asks for the whole of the library folders given — narrowing a
        scan is only ever an optimisation, never a reason to miss a file.
        """
        wanted: dict[Path, set[str] | None] = {}
        for folder in folders:
            for root in roots:
                rel = _relative_folder(root, folder)
                if rel is None:
                    continue
                if rel == "" or wanted.get(root, set()) is None:
                    wanted[root] = None
                else:
                    wanted.setdefault(root, set()).add(rel)
                break
            else:
                return roots, {}
        return list(wanted), {root: frozenset(rels) for root, rels in wanted.items()
                              if rels and len(rels) <= SCOPE_MAX_FOLDERS}

    def watch(self, roots: Iterable[str | Path] = ()) -> None:
        """Watch every library folder, and *roots*, for files arriving.

        Separate from scanning because the two used to be one: only a folder
        that had just been scanned got a watcher. Scanning one library stopped
        the watchers on the others, and a start-up that skipped its scan — the
        library had been walked moments before a restart — watched nothing at
        all, so photographs copied in afterwards waited for somebody to press
        Rescan.
        """
        if self.closed:
            return
        # One watcher per folder, however it is spelled, and the library's own
        # spelling when there is one: a change is rescanned under the path the
        # watcher was given, and the index keys its rows by that path.
        wanted: dict[Path, Path] = {}
        for folder in [*self.cfg.libraries, *roots]:
            try:
                same = Path(folder).expanduser().resolve()
            except OSError:
                same = Path(folder)
            wanted.setdefault(same, Path(folder))
        for path in wanted.values():
            self._start_watch(path)

    def rewatch(self, roots: Iterable[str | Path]) -> None:
        """Watch *roots* afresh: their drive was unplugged and is back.

        The watcher a folder had when its drive went away was still listed,
        so :meth:`watch` saw one and started none; it was looking at a mount
        point that had gone, and nothing copied onto the drive after it came
        back was noticed.
        """
        if self.closed:
            return
        stale = []
        with self._watch_lock:
            for root in list(roots):
                observer = self._observers.pop(str(root), None)
                if observer is not None:
                    stale.append(observer)
        for observer in stale:
            try:
                observer.stop()
            except Exception as exc:                         # noqa: BLE001
                log.debug("%s: %s", __name__, exc)
        self.watch()

    def _run_all(self, roots: list[Path], full: bool) -> None:
        """Scan several library folders in turn, reporting as one job."""
        self._roots_done: list[Path] = []
        scopes = dict(self._current_scopes)
        try:
            self._run_each(roots, full)
        finally:
            with self._lock:
                self._analysing = self._read_through = False
                queued, self._after_stop = self._after_stop, None
                queued_scopes, self._after_scopes = self._after_scopes, {}
                if queued:
                    # Handed over part-way: the folders this scan had not
                    # finished come along with the ones asked for, or they
                    # waited for somebody to press Rescan.
                    unfinished = [r for r in roots if r not in self._roots_done
                                  and r not in queued[0]]
                    queued_scopes = _merge_scopes(
                        (queued[0], queued_scopes),
                        (unfinished, {r: s for r, s in scopes.items() if r in unfinished}))
                    queued = (queued[0] + unfinished, queued[1] or (full and bool(unfinished)))
            if queued:
                self.start(queued[0], full=queued[1],
                           **({"scopes": queued_scopes} if queued_scopes else {}))

    def _run_each(self, roots: list[Path], full: bool) -> None:
        total_added = total_removed = total_errors = 0
        scopes = dict(self._current_scopes)
        for index, root in enumerate(roots, start=1):
            if self._stop.is_set():
                break
            if self._held_before(roots[index - 1:], full, scopes):
                return
            only = scopes.get(root)
            label = (index, len(roots))
            if only is not None:
                self._run(root, full, label=label, only=sorted(only))
            else:
                self._run(root, full, label=label)
            if not self._stop.is_set():
                self._roots_done.append(root)
            total_added += self.progress.added
            total_removed += self.progress.removed
            total_errors += self.progress.errors
        if not self._stop.is_set():
            self.progress.update(
                added=total_added, removed=total_removed, errors=total_errors,
                status="done", ended_at=time.time(),
                message=(f"{len(roots)} library folders up to date"
                         if len(roots) > 1 else "Library up to date"),
            )
            self._notify({"phase": "done"})

    def _held_before(self, rest: list[Path], full: bool, scopes: Scopes) -> bool:
        """Whether something took the indexer while the last folder was being
        analysed; the folders not yet read then wait for it to let go.

        An analysis can carry on through a hold (see :meth:`defer`), but
        reading the next library folder cannot: that is exactly what the hold
        is there to prevent.
        """
        with self._lock:
            self._analysing = self._read_through = False
            if not self._claims:
                return False
            self._defer_pending = self._merge_pending(
                rest, full, {r: s for r, s in scopes.items() if r in rest})
            held_by = self.deferred
        self.progress.update(status="paused", message=f"Queued — {held_by}.")
        log.info("the next library folder waits — %s", held_by)
        return True

    def stop(self, join: bool = False, *, watching: bool = False) -> None:
        """Stop the scan, and the watchers unless *watching*.

        A pause for a hold keeps watching: a change the watcher sees then is
        queued for when the hold lets go (see :meth:`_rescan_quiet`). Taking
        the watchers down with the scan meant one approval during a storage
        check left nothing watching the library until the check had finished.
        """
        self._stop.set()
        # Stopping means stopping: a scan queued behind this one is dropped too.
        self._after_stop = None
        self._after_scopes = {}
        thread = self._thread
        if (join and thread and thread.is_alive()
                and thread is not threading.current_thread()):
            thread.join(timeout=STOP_WAIT_SECONDS)
        if not watching:
            self._stop_watch()

    def close(self) -> None:
        """Stop for good: Ninaivu is shutting down.

        Stopping the other jobs lets go of their holds on the indexer, and
        each let-go started the scan it had queued — a new scan thread and new
        watchers, on a Mac a native FSEvents thread starting while the process
        was on its way out, which is exactly when stopping one can crash it.
        """
        self.closed = True
        self.stop(join=True)
        engine = getattr(self, "_job_engine", None)
        if engine is not None:
            self._job_engine = None
            engine.close()

    @property
    def running(self) -> bool:
        # The scan thread starting the scan queued behind it is on its way out.
        thread = self._thread
        return bool(thread and thread.is_alive()
                    and thread is not threading.current_thread())

    # -- main loop --------------------------------------------------------
    def _run(self, root: Path, full: bool,
             label: tuple[int, int] | None = None,
             only: list[str] | None = None) -> None:
        """Scan one library folder: read it, index what changed, analyse.

        *only* limits the reading to those folders in it (see :meth:`start`);
        everything after the reading is the same as for the whole folder. An
        empty *only* reads nothing and carries on with the analysis: after a
        restart that came once the scan had finished reading, or when a pass
        is switched on, that is all that is owed, and it used to wait behind
        a walk of the whole library.
        """
        cfg = self.cfg
        # A folder that was hidden when the last scan asked about it may not be
        # hidden now. On Windows the answer costs a stat, so it is memoised —
        # but for the length of one scan only, or unhiding a folder in Explorer
        # would take a restart of the server to be noticed.
        _dir_is_hidden.cache_clear()
        analyse_only = only is not None and not only
        only = None if analyse_only else self._usable_scope(root, only)
        prefix = f"[{label[0]}/{label[1]}] " if label and label[1] > 1 else ""
        self.progress = ScanProgress(
            root=str(root), status="walking", started_at=time.time(),
            message=(f"{prefix}Carrying on with the analysis…" if analyse_only
                     else f"{prefix}Reading {self._reading(root, only)}…"),
        )
        self._run_id = None
        #: The passes running beside the image model, while they run.
        alongside: tuple[threading.Thread, ScanProgress, int] | None = None
        try:
            # Inside the try: a full disk or an index busy past its timeout
            # here used to end the thread with the scan still saying
            # "walking", and nothing would start another until a restart.
            cfg.ensure_dirs()
            conn = db.ready_connection(cfg.db_path)
            self._run_id = db.start_scan_run(conn, str(root))
            known: dict[str, tuple[float, int, int]] = {}
            found: list[tuple[str, os.stat_result]] = []
            removed_thumbs: list[str] = []
            #: Files that moved inside this folder, kept under their new names.
            moved = 0
            #: Where the drive's record of changes stands as this reading
            #: begins: kept once the reading is through (see _keep_mark).
            mark = None if analyse_only else self._mark_for(root, only)
            #: Whether this reading declined to prune. The mark is held back
            #: for this reading alone: kept on ``skipped_prune``, one refusal
            #: stopped the marks of every scan after it until a restart (D-31).
            refused_here = False
            while not analyse_only:
                known = {} if full else db.existing_signatures(conn, str(root), under=only)
                found = []
                present: set[str] = set()

                report = WalkReport()
                # Where the walk is. Reported when it changes folder rather than
                # every N files: it is exactly the moment the answer is new, it
                # costs one string compare per file, and on a folder holding forty
                # thousand photographs the line stays put instead of flickering.
                here = ""
                for rel, st in self._walk(root, report, only):
                    if self._stop.is_set():
                        return self._finish("idle", "Cancelled")
                    present.add(rel)

                    folder = rel.replace("\\", "/").rsplit("/", 1)[0] if "/" in rel else ""
                    if folder != here:
                        here = folder
                        self.progress.update(
                            folder=short_folder(f"{root}/{folder}" if folder else root,
                                                root))

                    sig = known.get(rel)
                    if sig is not None:
                        if abs(sig[0] - st.st_mtime) < 1e-6 and sig[1] == st.st_size:
                            continue
                    found.append((rel, FileSignature(st)))
                    if len(present) % 500 == 0:
                        self.progress.update(
                            total=len(found), message=f"Found {len(present):,} files…"
                        )

                # A cancelled walk has not seen the whole tree either, so it must
                # never be the evidence for a deletion.
                if self._stop.is_set():
                    return self._finish("idle", "Cancelled")

                # Every file the index held here was seen again: nothing is
                # missing, so there is nothing to respell and nothing to
                # remove, and the two reads of the whole folder's rows that
                # would have said so are skipped. A row written since the
                # index was read is left for the next scan to judge: this
                # never removes anything the full check would have kept.
                nothing_missing = not full and known.keys() <= present

                # Before anything is called missing: a file still here under its
                # name spelled in another Unicode form is the same file.
                if not nothing_missing:
                    self._respell_moved_names(conn, str(root), present, found, under=only)
                    moved += self._follow_moves(conn, str(root), present, found, under=only)
                self._retry_unread(conn, str(root), present, found)
                if nothing_missing:
                    removed_thumbs = []
                    break

                try:
                    removed_thumbs = db.delete_missing(
                        conn, str(root), present, complete=report.complete, under=only)
                except db.PruneRefused as refusal:
                    if only:
                        # Reading only some folders cannot settle what is
                        # gone when its evidence is weak — a folder emptied
                        # all at once reads exactly like one that could not
                        # be read. The whole library folder can: it is
                        # judged the way every scan always judged it.
                        log.info("a scan of %d folders in %s could not settle "
                                 "what is gone (%s); reading all of it",
                                 len(only), root, refusal.reason)
                        only = None
                        self.progress.update(message=f"{prefix}Reading {root.name or root}…")
                        continue
                    removed_thumbs = []
                    self.skipped_prune = refusal
                    refused_here = True
                    for line in report.unreadable[:5]:
                        log.warning("unreadable during scan of %s — %s", root, line)
                    log.warning(
                        "kept %d index entries for %s: %s",
                        refusal.stale, root, refusal.reason)
                    self.progress.update(
                        warning=f"Nothing was removed from the index — {refusal.reason}.")
                break
            with self._lock:
                self._read_through = not self._stop.is_set()
            # The drive's change mark is kept only once what the walk found is
            # in the index: kept here, a scan stopped while indexing left the
            # files it found out, and the next start-up asked the drive what
            # changed since, heard nothing, and read nothing (audit D-04).
            keep_mark = mark is not None and not self._stop.is_set() and not refused_here
            for base in removed_thumbs:
                media.remove_thumbnails(
                    cfg.thumbs_dir, base, cfg.thumb_sizes, cfg.thumb_format
                )
            self.progress.update(
                removed=len(removed_thumbs), total=len(found), status="indexing",
                message=f"{prefix}Indexing {len(found):,} new or changed files…",
            )

            # Whether the library changed since the duplicates and live photos
            # were last linked. A scan that found nothing new rebuilt both over
            # the whole library anyway: seconds on a computer, half a minute
            # on a Pi, every time a single photograph arrived somewhere else.
            # Told by what the scan found and by the folder's count and newest
            # id, so items deleted or put back from the bin between scans, and
            # a scan stopped before linking, still leave the linking owed.
            if found:
                self._index(conn, root, found, known)
            if self._stop.is_set():
                return self._finish("idle", "Cancelled")
            if keep_mark:
                journal.remember_mark(conn, str(root), mark, whole=only is None)
            # The version in the key makes the first scan after an upgrade
            # link again: 2 is when split live photos and RAW+JPEG pairs
            # began to be joined, 3 when a pair had to be the same moment and
            # a pair's halves stopped being each other's duplicates; a library
            # that changed nothing since would otherwise never be looked at.
            linked_key = f"linked3:{root}"
            shape = conn.execute(
                "SELECT COUNT(*), COALESCE(MAX(id), 0) FROM assets WHERE root=? AND trashed=0",
                (str(root),)).fetchone()
            shape = f"{shape[0]}:{shape[1]}"
            # A move changes no count and no id, but live photos and RAW pairs
            # are joined by path, so they are linked again.
            owed = bool(found or removed_thumbs or moved) or db.get_meta(conn, linked_key) != shape
            if owed:
                # A first scan takes the table from empty to its full size, so
                # the statistics gathered at start-up describe a library that no
                # longer exists. Refreshed here rather than at the end: AI
                # tagging can run for hours after this, and the gallery is in
                # use the whole time.
                try:
                    db.refresh_statistics(conn)
                except sqlite3.Error as exc:
                    log.warning("could not refresh query statistics: %s", exc)

            self._rescore_quality(conn, str(root))
            if owed:
                self.progress.update(message=f"{prefix}Matching duplicates and live photos…")
                self._link_live_photos(conn, str(root))
                self._link_raw_pairs(conn, str(root))
                self._link_duplicates(conn, str(root))
                if not self._stop.is_set():
                    db.set_meta(conn, linked_key, shape)
                    conn.commit()
            # Every scan, not only when something was linked: hiding, flagging
            # and folder rules change one half of a pair without the other,
            # and none of them changes the library's shape.
            self._align_pairs(conn, str(root))
            self._group_occasions(conn, str(root))
            self._notify({"phase": "indexed"})

            # Before tagging, which on a processor can take hours: screenshots
            # found by name, and everything already tagged judged from the
            # vectors it has, are hidden now rather than when tagging ends.
            self._judge_screens(conn, str(root))
            # And whatever an earlier release, or a pass before the item was
            # hidden, made of an administrator-only item is taken back now.
            forgotten = db.forget_ai_reading(conn, root=str(root))
            if forgotten:
                log.info("hidden items: AI tags, text and faces removed from %s",
                         f"{forgotten:,}")

            # Each pass returns early when the scan is stopped, and this used to
            # carry straight on to _finish("done") regardless. A restart in the
            # middle of analysis was recorded as a scan that had finished, so
            # start-up skipped the scan that would have carried the analysis on.
            #
            # Naming places goes early, ahead of the passes that take hours.
            #
            # It is a local lookup against a list on disk — twenty thousand
            # photographs in about a minute — and it used to run *after*
            # describing videos, which on a library with seventeen thousand
            # clips in it is most of a day. A household that started a scan in
            # the morning got searchable locations the following morning,
            # stuck behind a pass with nothing to do with them.
            #
            # The three slow passes keep the order they had. Which of them is
            # longest depends on the library — videos cost five decodes each
            # but there are fewer of them; text and faces are cheaper each and
            # run over every photograph — so there is no ordering among them
            # that is right for everybody, and guessing would be worse than
            # leaving them where households already expect them.
            with self._lock:
                # Files the watcher saw arrive while this scan was reading — in
                # a folder it had already passed — were queued behind it, and
                # the analysis is hours long (or waits for the night): they
                # were not in the library until all of it was done. The scan
                # asked for reads just those folders, and the analysis carries
                # on after it from where it is now.
                handing_over = self._after_stop is not None and not self._stop.is_set()
                if handing_over:
                    self._stop.set()
                    done = getattr(self, "_roots_done", None)
                    if done is not None and root not in done:
                        done.append(root)       # read in full; only analysis is left
                else:
                    self._analysing = True
            if not handing_over and self._run_id:
                # Where a restart may pick up from: this scan read the folder
                # through, and only analysis is left (see Services.boot).
                db.set_meta(conn, f"read_through:{root}", str(self._run_id))
                conn.commit()
            if handing_over:
                log.info("files arrived while %s was being read; they are read "
                         "before the analysis carries on", root)
                return self._finish("idle", "Reading the files that just arrived…")
            self._wait_for_the_model()
            # Ahead of tagging too, which in overnight mode waits for the night:
            # place names and sound-file tiles waited all day behind it.
            passes = [self._name_places, self._draw_audio_art]
            if self.ai is not None and self.cfg.ai_enabled:
                passes.append(self._tag)
                passes.append(self._tag_video_keyframes)
            # Text and faces as one list of tasks, side by side on worker
            # processes (ninaivu/engine).
            passes.append(self._derive)
            # Last: it reads every byte once, and nothing a family member
            # sees waits for it.
            passes.append(self._fingerprint)
            beside = self._passes_beside(passes)
            if beside:
                passes = [p for p in passes if p not in beside]
                shown = self._progress
                with shown._lock:
                    copied = ScanProgress(**{k: v for k, v in shown.__dict__.items()
                                             if not k.startswith("_")})
                thread = threading.Thread(
                    target=self._analyse_beside, args=(str(root), beside, copied),
                    name="ninaivu-analysis-beside", daemon=True)
                log.info("text and faces beside the image model")
                thread.start()
                alongside = (thread, copied, shown.errors)
            for run_pass in passes:
                if self._stop.is_set():
                    break
                # Each pass says what it is doing once it knows it has work.
                # Without this, one that returns straight away — no videos to
                # describe, place names off, no face models — left the pass
                # before it on screen: "Analysing 512 / 512" at 100% for as
                # long as the rest of the scan took.
                self.progress.update(status="finishing", message="Finishing up…",
                                     tagged=0, tag_total=0)
                self._notify({"phase": "finishing"})
                run_pass(conn, str(root))
            if alongside is not None:
                # The model's passes are done; what runs beside them is what
                # the scan is doing now, and is shown, with the errors so far.
                thread, copied, errors_then = alongside
                copied.bump(errors=self._progress.errors - errors_then)
                self.progress = copied
                thread.join()
                alongside = None
            if self._stop.is_set():
                return self._finish("idle", "Cancelled")

            self._file_apple_photos(conn)
            self._update_spotlight(conn)
            self._finish("done", "Library up to date")
        except Exception as exc:  # noqa: BLE001
            self.progress.update(message=f"Scan failed: {exc}", errors=1)
            self._finish("error", f"Scan failed: {exc}")
        finally:
            # Never a scan said to be over with a pass of it still running:
            # the next scan would start beside it.
            if alongside is not None:
                alongside[0].join()

    @property
    def progress(self) -> ScanProgress:
        """Where the scan has got to: what the console shows. A pass running
        beside the image model reports into its own (:meth:`_analyse_beside`)
        until the model's passes are done, so the two do not write over each
        other's counts."""
        beside = getattr(getattr(self, "_beside", None), "progress", None)
        return beside if beside is not None else self._progress

    @progress.setter
    def progress(self, value: ScanProgress) -> None:
        self._progress = value

    def _passes_beside(self, passes: list[Callable[..., None]]) -> list[Callable[..., None]]:
        """The passes that may run beside the image model rather than after it.

        With the model on a graphics processor, describing a library is hours
        of the graphics processor working and the processor all but idle; the
        text and face passes, which are the processor's work, waited for all
        of it before they began. On a machine with twenty cores that was most
        of the machine doing nothing for most of a first scan. They run beside
        it there, on their own thread and their own connection, and nothing
        else changes: the same passes, on the same photographs, each writing
        what it always wrote. On the processor alone the model already has
        every core the tuning gave it, so they still wait their turn.
        """
        if self.ai is None or not self.cfg.ai_enabled \
                or getattr(self.ai, "reads_ahead", False) is not True:
            return []
        return [p for p in passes
                if getattr(p, "__name__", "") == "_derive"]

    def _analyse_beside(self, root: str, passes: list[Callable[..., None]],
                        progress: ScanProgress) -> None:
        """Run *passes* on this thread, reporting into *progress*."""
        self._beside.progress = progress
        try:
            conn = db.ready_connection(self.cfg.db_path)
            for run_pass in passes:
                if self._stop.is_set():
                    break
                progress.update(status="finishing", message="Finishing up…",
                                tagged=0, tag_total=0)
                run_pass(conn, root)
        except Exception:  # noqa: BLE001
            # As a pass failing after the model's would: the library is
            # indexed, and the scan carries on to its end.
            log.exception("the analysis beside the image model failed on %s", root)
            progress.bump(errors=1)
        finally:
            self._beside.progress = None
            db.close_all()

    def _usable_scope(self, root: Path, only: Iterable[str] | None) -> list[str] | None:
        """The folders of *root* a scan asked to read only these can read, or
        ``None`` to read all of it.

        A folder gone since it was asked for (a folder deleted, or renamed and
        seen from its old name) is read from the nearest folder above it that
        is still there, so the rows for what was in it are settled. Folders
        inside another are read once, with it. Folders a scan steps over, or
        hidden ones when hidden files are not indexed, have nothing to read.
        Anything not plainly a folder below *root* reads the whole of it.
        """
        if not only:
            return None
        cfg = self.cfg
        usable: set[str] = set()
        for folder in only:
            folder = str(folder).replace("\\", "/").strip("/")
            parts = folder.split("/")
            if not folder or any(part in ("", ".", "..") for part in parts):
                return None
            if any(part in cfg.ignore_dirs for part in parts):
                continue
            if not cfg.index_hidden and any(
                    part.startswith(".")
                    or _dir_is_hidden(os.path.join(str(root), *parts[:index + 1]))
                    for index, part in enumerate(parts)):
                continue
            while folder and not (root / folder).is_dir():
                folder = folder.rsplit("/", 1)[0] if "/" in folder else ""
            if not folder:
                return None
            usable.add(folder)
        kept: list[str] = []
        for folder in sorted(usable):              # a folder sorts before its own
            if not any(folder.startswith(other + "/") for other in kept):
                kept.append(folder)
        return kept or None

    @staticmethod
    def _reading(root: Path, only: list[str] | None) -> str:
        """What the walk says it is reading."""
        if not only:
            return root.name or str(root)
        if len(only) == 1:
            return only[0]
        return f"{len(only)} folders in {root.name or root}"

    def _walk(self, root: Path, report: WalkReport, only: list[str] | None
              ) -> Iterator[tuple[str, os.stat_result]]:
        """:func:`walk_media` over *root*, or over only those folders in it,
        with every path relative to *root* either way."""
        if not only:
            yield from walk_media(root, self.cfg, report)
            return
        for folder in only:
            for rel, st in walk_media(root / folder, self.cfg, report):
                yield f"{folder}/{rel}", st

    def _wait_for_the_model(self) -> None:
        """Wait, saying so, until the image model start-up is loading is there.

        Start-up walks and indexes before the model has loaded; only what
        uses the model waits for it, here.
        """
        ready = self.model_ready
        if ready is None or ready.is_set():
            return
        self.progress.update(message="Waiting for the image model to load…")
        while not ready.wait(0.5):
            if self._stop.is_set():
                return

    def _finish(self, status: str, message: str) -> None:
        # Close the run row, if this scan opened one. A row without an
        # `ended_at` is a scan that died, and the next start can tell.
        run_id = getattr(self, "_run_id", None)
        if run_id:
            self._run_id = None
            try:
                db.finish_scan_run(
                    db.connect(self.cfg.db_path), run_id, status=status,
                    total=self.progress.total, processed=self.progress.processed,
                    added=self.progress.added, updated=self.progress.updated,
                    removed=self.progress.removed, errors=self.progress.errors)
            except Exception as exc:                    # noqa: BLE001
                log.debug("could not close the scan run: %s", exc)

        # Clear the folder: a scan that has stopped is not *in* anywhere, and
        # leaving the last one it touched on screen makes a finished scan read
        # as one frozen mid-walk — the exact confusion this reporting exists
        # to remove.
        shown, says = status, message
        held_by = self.deferred
        if status == "idle" and held_by:
            # Stopped because something took the indexer: it is paused, and
            # says for what. The stop landed after defer() said so and wrote
            # "Cancelled" over it, so the console's activity strip lost the
            # line saying indexing waits for the consolidation or the check.
            shown = "paused"
            says = f"Paused — {held_by}. Indexing resumes when that finishes."
        self.progress.update(status=shown, message=says, folder="",
                             ended_at=time.time())
        if status == "done":
            # Switched off too: what was written stays, a year of it (D-31).
            try:
                journal.trim(db.connect(self.cfg.db_path))
            except Exception as exc:                    # noqa: BLE001 - next time
                log.debug("could not trim the change journal: %s", exc)
        done = self.progress.snapshot()
        # One line per scan. Before this the only record was a database row, so
        # a scan cut short — by a consolidation taking the disk, by a restart,
        # by an error — left nothing anybody could read afterwards, and a
        # library that was not finishing looked the same as one that was.
        log.info("scan of %s: %s after %ss — %s of %s files indexed "
                 "(%s added, %s updated), %s removed, %s errors",
                 done.get("root") or "the library", status,
                 done.get("elapsed", 0.0), f"{done.get('processed', 0):,}",
                 f"{done.get('total', 0):,}", f"{done.get('added', 0):,}",
                 f"{done.get('updated', 0):,}", f"{done.get('removed', 0):,}",
                 f"{done.get('errors', 0):,}")
        self._notify({"phase": status})

    # -- indexing ---------------------------------------------------------
    def _index(self, conn, root: Path, found: list[tuple[str, Any]],
               known: dict[str, tuple[float, int, int]]) -> None:
        cfg = self.cfg
        rules = db.folder_rules(conn, str(root))
        # Turns set by hand, so a rescan makes the thumbnails with them.
        manual_turns = {
            row[0]: int(row[1] or 0) for row in conn.execute(
                "SELECT rel_path, rotation FROM assets "
                "WHERE root=? AND rot_source='manual'", (str(root),))}
        # And turns the straightening pass applied, while the file is the one
        # it turned. Worked out again here, they were lost silently: a full
        # rescan put every photograph the survey had turned — reviewed, often
        # by hand — back the way the camera wrote it, and the survey did not
        # look at them again. A file that has changed since is judged afresh.
        applied = self._applied_turns(conn, root, found)
        manual_turns.update(applied)
        batch: list[dict[str, Any]] = []
        batch_size = 64

        # Indexing is the long half of a first scan — reading every file and
        # building its thumbnails — so it has to say where it is too. Work
        # finishes out of order across the pool, so reporting the folder of
        # whichever file happened to land would jump backwards several times a
        # second. Reporting the *furthest* file finished so far never does:
        # it is monotonic, it is true ("we have got as far as here"), and it
        # costs one integer compare. Each file's position travels with its
        # future rather than in a dictionary of every path, which at a million
        # files was another hundred megabytes held for all of indexing.
        furthest = -1
        here = None

        # Files go to the pool a few at a time rather than all at once. A first
        # scan of a million files submitted up front holds a million futures
        # before the first thumbnail is written, and a cancel has to walk them.
        workers = max(1, cfg.workers)
        started = time.time()
        log.info("indexing %s new or changed files on %d workers",
                 f"{len(found):,}", workers)
        queue = iter(enumerate(found))
        if cfg.orientation_ai:
            self._wait_for_the_model()
        engine = getattr(self.ai, "engine", self.ai)
        # Taken while each file's bytes are still in memory (4.0, proposal 3),
        # so the last pass has nothing left to read for the files indexed now.
        fingerprint = fingerprints.enabled(cfg)
        futures: dict[Any, tuple[int, str, Any, int, bool]] = {}
        failed = 0

        # On the job engine, in worker processes: building a record is mostly
        # Python (metadata, dates, paths), which threads run one at a time.
        # Not with the orientation model on: it lives in this process; and
        # not for a handful of files (the watcher's rescan of a folder a
        # photograph landed in), which threads index before processes start.
        processes = not cfg.orientation_ai and len(found) >= PROCESSES_FROM
        if processes:
            pool_here: Any = jobs.worker_pool(cfg, len(found))
            workers = pool_here.size
            sent_cfg = jobs.portable_config(cfg)
            log.info("indexing on %d worker processes (job engine)", workers)
        else:
            pool_here = ThreadPoolExecutor(max_workers=workers)
            sent_cfg = cfg
        #: Files sent again after a worker process died with them in flight,
        #: one at a time, so the file that brought it down is told apart.
        again: deque[tuple[int, tuple[str, Any]]] = deque()

        pool = pool_here
        try:
            while not self._stop.is_set():
                if not self._take_turn("index"):
                    break
                if again:
                    if not futures:
                        position, (rel, st) = again.popleft()
                        sent = pool.submit(build_record, root, rel, st, sent_cfg, rules,
                                           None, manual_turns.get(rel), fingerprint)
                        futures[sent] = (position, rel, st, pool.restarts, True)
                else:
                    for position, (rel, st) in itertools.islice(
                            queue, workers * 4 - len(futures)):
                        sent = pool.submit(build_record, root, rel, st, sent_cfg, rules,
                                           None if processes else engine,
                                           manual_turns.get(rel), fingerprint)
                        futures[sent] = (position, rel, st,
                                         getattr(pool, "restarts", 0), False)
                if not futures:
                    break
                # Not for ever: a build that hangs (a damaged clip OpenCV
                # cannot time out) held the loop here, and a Stop pressed
                # meanwhile was never noticed (audit C-14).
                done, _ = wait(futures, timeout=0.5, return_when=FIRST_COMPLETED)
                for future in done:
                    if self._stop.is_set():
                        break
                    position, rel, st, sent_in, alone = futures.pop(future)

                    if position > furthest:
                        furthest = position
                        folder = rel.replace("\\", "/").rsplit("/", 1)[0] if "/" in rel else ""
                        if folder != here:
                            here = folder
                            self.progress.update(
                                folder=short_folder(
                                    f"{root}/{folder}" if folder else root, root))

                    try:
                        record = future.result()
                    except jobs.BrokenProcessPool as exc:
                        # A worker process died (a file that crashes a
                        # decoder, the computer out of memory); in 1.12 that
                        # was the whole server. What it may have had is read
                        # again one file at a time; a file that brings one
                        # down on its own is named and skipped.
                        if sent_in == pool.restarts:
                            log.warning("a worker process stopped while indexing %s", root)
                            pool.restart()
                        if not alone:
                            again.append((position, (rel, st)))
                            continue
                        self.progress.bump(errors=1, processed=1)
                        failed = self._failed_file(root, rel, exc, failed)
                        continue
                    except Exception as exc:  # noqa: BLE001
                        self.progress.bump(errors=1, processed=1)
                        failed = self._failed_file(root, rel, exc, failed)
                        continue

                    problem = record.pop("error", None)
                    if problem:
                        self.progress.bump(errors=1)
                        failed = self._failed_file(root, rel, problem, failed)
                    if rel in applied and record.get("rot_source") == "manual":
                        record["rot_source"] = "model"      # as the survey left it
                    batch.append(record)
                    self.progress.bump(processed=1)
                    self.progress.bump(**{"updated" if rel in known else "added": 1})

                    if len(batch) >= batch_size:
                        self._write_batch(conn, root, batch)
                        batch.clear()
                        rules = self._rules_now(conn, root, rules)
                        self._notify({"phase": "progress"})
                if self._stop.is_set():
                    for pending in futures:
                        pending.cancel()
                    break
        finally:
            self._end_index_pool(pool, processes)

        if batch:
            self._write_batch(conn, root, batch)
        self._rules_now(conn, root, rules)
        if failed > FAILED_FILES_NAMED:
            log.warning("%s more files in %s could not be fully read; the first "
                        "%d are named above", f"{failed - FAILED_FILES_NAMED:,}",
                        root, FAILED_FILES_NAMED)
        denied, self._denied = self._denied, 0
        if denied:
            log.warning("%s", permission_advice(root, denied))

        # The rate, not just the count: "slow" is only answerable against a
        # number, and this is the phase people mean when they say indexing.
        indexed = self.progress.processed
        elapsed = max(0.001, time.time() - started)
        log.info("indexed %s files in %s (%.1f a second), %s errors",
                 f"{indexed:,}", took(started), indexed / elapsed,
                 f"{self.progress.errors:,}")

    @staticmethod
    def _write_batch(conn, root: Path, batch: list[dict[str, Any]]) -> None:
        """Write a batch of records, then the fingerprints taken with them.

        Two commits: a stop between them leaves the fingerprints owed, and
        the last pass takes them, as it took every one before 4.0.
        """
        db.bulk_upsert(conn, batch)
        fingerprints.keep_from_index(conn, str(root), batch)

    def _end_index_pool(self, pool: Any, processes: bool) -> None:
        """Close the indexing pool. After a stop, without waiting for a
        build still running: leaving ``with pool`` waited for a hung one (a
        damaged clip OpenCV cannot time out), and the next scan and the
        server's exit queued behind it (audit D-21, the rest of C-14). Worker
        processes are ended; a thread cannot be, and is left to finish on its
        own while the scan goes on."""
        if not self._stop.is_set():
            pool.shutdown(wait=True)
        elif processes:
            pool.terminate()
        else:
            pool.shutdown(wait=False, cancel_futures=True)

    @staticmethod
    def _applied_turns(conn, root: Path, found: list[tuple[str, Any]]) -> dict[str, int]:
        """``rel_path -> rotation`` for the files about to be indexed again
        that the straightening pass turned and that have not changed since."""
        try:
            rows = conn.execute(
                "SELECT a.rel_path, a.rotation, a.mtime, a.size "
                "FROM orientation_proposals p JOIN assets a ON a.id = p.asset_id "
                "WHERE a.root=? AND p.status='applied' AND a.rot_source<>'manual'",
                (str(root),)).fetchall()
        except sqlite3.Error:                  # never surveyed: no table yet
            return {}
        if not rows:
            return {}
        signatures = {row[0]: (int(row[1] or 0), row[2], row[3]) for row in rows}
        kept: dict[str, int] = {}
        for rel, st in found:
            sig = signatures.get(rel)
            if (sig is not None and sig[2] == st.st_size
                    and sig[1] is not None and abs(sig[1] - st.st_mtime) < 1e-6):
                kept[rel] = sig[0]
        return kept

    @staticmethod
    def _rules_now(conn, root: Path, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The folder rules as they stand, after each batch is written.

        Indexing a first library takes hours, and the rules were read once at
        its start. A folder an administrator hid in the meantime went on
        taking new files at the family level, and since an upsert keeps a
        row's visibility, no later scan put that right. Files written before
        the change was seen are brought under it here.
        """
        now = db.folder_rules(conn, str(root))
        if now != rules:
            moved = db.apply_folder_rules_to_new(conn, str(root), now)
            if moved:
                log.info("%d files indexed while a folder's visibility was being "
                         "changed now follow its new setting", moved)
        return now

    def _failed_file(self, root: Path, rel: str, why: object, failed: int) -> int:
        """Name a file indexing could not read, up to a point. Returns the count.

        These went to ``print``, which a server started by the control panel
        has nowhere to send, so a scan summary could say "12 errors" with no
        way to find out which twelve. A library with thousands of damaged
        files names the first few dozen and counts the rest, so it cannot
        rotate the rest of the log away.
        """
        if failed < FAILED_FILES_NAMED:
            log.warning("could not fully read %s in %s: %s", rel, root, why)
        if is_denied(why):
            self._denied = getattr(self, "_denied", 0) + 1
        return failed + 1

    def _held_now(self, job: str) -> bool:
        """Whether *job* is to make way right now, without waiting: the job
        engine ends its workers before a hold (audit D-20, D-36)."""
        workload = self.workload
        return workload is not None and bool(workload.hold(job))

    def _room(self, job: str | None) -> Callable[[int], int] | None:
        """How many of the job engine's workers the analysis may keep busy
        now (server/pressure.py), or None to keep them all busy: indexing,
        which makes the photographs appear, is never slowed here."""
        workload = self.workload
        if job != "analysis" or workload is None or not hasattr(workload, "room"):
            return None
        return lambda size: workload.room(job, size)

    def _take_turn(self, job: str) -> bool:
        """Wait while the household comes first. False if the scan was stopped.

        Asked between pieces of work — a batch of files, a photograph, a clip
        — so a video somebody starts watching gets the disk back within one of
        them. See ninaivu/server/workload.py for when that is.
        """
        workload = self.workload
        if workload is None:
            return not self._stop.is_set()

        def say(reason: str | None) -> None:
            self.progress.update(held=reason or "")
            if reason:
                log.info("%s is making way: %s", job, reason)
            self._notify({"phase": "held" if reason else "resumed"})

        return workload.wait_turn(job, self._stop, on_hold=say)

    # -- names spelled differently on another computer ---------------------
    def _mark_for(self, root: Path, only: list[str] | None) -> dict[str, Any] | None:
        """Where the drive's record of changes to *root* stands, for a reading
        that will leave nothing changed before it unread: all of *root*, or
        the folders start-up asked the drive about (Services._scoped_by_the_drive).
        ``None`` for any other reading, a computer with no such record, or the
        change journal switched off."""
        if not journal.enabled(self.cfg):
            return None
        planned = self.journal_marks.pop(str(root), None)
        if only is None:
            return journal.take_mark(root)
        if planned is not None:
            folders, mark = planned
            if all(any(folder == o or folder.startswith(o + "/") for o in only)
                   for folder in folders):
                return mark
            self.journal_marks[str(root)] = planned       # for the reading that covers them
        return None

    def _respell_moved_names(self, conn, root: str, present: set[str],
                             found: list, under: list[str] | None = None) -> None:
        """Index rows whose file is here under another Unicode spelling.

        Windows keeps a name as it was typed, often with é as one character;
        a Mac can list the same file with the e and its accent apart, and on
        an NTFS drive cannot open it by the old spelling at all. After a move
        the index held 126 such names from Windows, each looking missing,
        and the first scan on the Mac had indexed every one again as new:
        126 pairs, one with the history and one without. The spellings are
        compared in one Unicode form, and the row that has the history takes
        the name the disk uses (db.respell_asset).
        """
        # Only rows in the folders that were read: a scan of a few folders
        # has not looked anywhere else, so everything else is not missing.
        stale = [rel for rel in db.live_paths(conn, root, under=under) if rel not in present]
        if not stale:
            return
        wanted = {unicodedata.normalize("NFC", rel): rel for rel in stale}
        here: dict[str, str] = {}
        for rel in present:
            key = unicodedata.normalize("NFC", rel)
            if key in wanted and rel != wanted[key]:
                here.setdefault(key, rel)
        if not here:
            return
        respelled = set()
        for key, now in here.items():
            gone = db.respell_asset(conn, root, wanted[key], now)
            if gone:
                media.remove_thumbnails(self.cfg.thumbs_dir, gone, self.cfg.thumb_sizes,
                                        self.cfg.thumb_format)
            self._rethumb_moved(conn, root, now)
            respelled.add(now)
        # Already indexed under the old spelling: nothing to read again.
        found[:] = [item for item in found if item[0] not in respelled]
        log.info("%d files in %s are indexed under the spelling of their names "
                 "this computer uses", len(respelled), root)

    def _follow_moves(self, conn, root: str, present: set[str], found: list,
                      under: list[str] | None = None) -> int:
        """Keep the rows of files that moved, under their new names.

        A photograph dragged to another day's folder, or a folder renamed, read
        to a scan as one file gone and one file new, and the row that held its
        faces, story, albums and edits was deleted with the file that was
        "gone". With fingerprints kept (storage/fingerprints.py), a new file
        with exactly the bytes of a gone one is that file: its row takes the
        new name (db.respell_asset, as for a name respelled by another
        computer) and it is not indexed again. Only new files the size of a
        gone, fingerprinted one are read. Returns how many moved.

        The pairing still reads ``content_fingerprints`` (fingerprints.
        fingerprinted), not ``locations`` (4.0, migration 2): the two give the
        same answer (tests/test_locations.py), and the table the triggers
        copy from stays the one a move is judged by. The row's move carries
        its place in ``locations`` with it, fingerprint and all.
        """
        if not fingerprints.enabled(self.cfg):
            return 0
        indexed = db.live_paths(conn, root, under=under)
        gone = [rel for rel in indexed if rel not in present]
        if gone:
            # Let go to free space, kept on the other computer of two
            # (mugil/free.py): not gone. An exact copy of one turning up in
            # another folder took its row, and the record of where the
            # original is pointed at a path nothing was at any more.
            let_go = locations.let_go_paths(conn, root)
            gone = [rel for rel in gone if rel not in let_go]
        if not gone:
            return 0
        arrived = [(rel, st) for rel, st in found if rel not in indexed]
        if not arrived:
            return 0
        self.progress.update(message="Looking for files that moved…")
        pairs = fingerprints.match_moves(conn, root, gone, arrived, stop=self._stop.is_set)
        if not pairs:
            return 0
        stats = dict(arrived)
        for old, new in pairs:
            db.respell_asset(conn, root, old, new)
            self._rethumb_moved(conn, root, new)
            self._redate_moved(conn, root, new, stats[new])
        settled = {new for _, new in pairs}
        found[:] = [item for item in found if item[0] not in settled]
        log.info("%d files in %s moved; they keep everything done with them "
                 "under their new names", len(pairs), root)
        return len(pairs)

    def _rethumb_moved(self, conn, root: str, rel: str) -> None:
        """Give a moved file's thumbnails the name its new path makes.

        A thumbnail is named from the file's path (media.thumb_base). Kept
        under the old path's name, it was overwritten by the thumbnails of the
        next file to arrive at that path, and the moved photograph showed
        someone else's picture."""
        row = conn.execute("SELECT id, thumb FROM assets WHERE root=? AND rel_path=?",
                           (root, rel)).fetchone()
        if row is None or not row["thumb"]:
            return
        old, new = row["thumb"], media.thumb_name(root, rel, self.cfg.state_dir)
        if old == new:
            return
        thumbs = Path(self.cfg.thumbs_dir)
        old_dir, _, old_digest = old.rpartition("/")
        new_dir, _, new_digest = new.rpartition("/")
        try:
            names = [n for n in os.listdir(thumbs / old_dir) if n.startswith(old_digest + "_")]
        except OSError:
            names = []
        if names:
            (thumbs / new_dir).mkdir(parents=True, exist_ok=True)
        for name in names:
            try:
                os.replace(thumbs / old_dir / name,
                           thumbs / new_dir / f"{new_digest}_{name.partition('_')[2]}")
            except OSError as exc:
                log.warning("could not rename the thumbnail %s: %s", name, exc)
                return
        with db._write_lock:
            conn.execute("UPDATE assets SET thumb=? WHERE id=?", (new, row["id"]))
            conn.commit()

    def _redate_moved(self, conn, root: str, rel: str, st: Any) -> None:
        """Work out the date again for a moved file whose date came from its
        folder or its name: a photograph moved to another day's folder is
        filed under that day, as it would be if it had arrived there."""
        row = conn.execute("SELECT id, kind, date_source FROM assets WHERE root=? "
                           "AND rel_path=?", (root, rel)).fetchone()
        if row is None or row["date_source"] in ("exif", "container", "manual", "estimated"):
            return
        try:
            fields_ = capture_date_fields(Path(root) / rel, row["kind"], st, None)
        except Exception as exc:  # noqa: BLE001 - keep the date it had
            log.debug("could not date %s again after its move: %s", rel, exc)
            return
        with db._write_lock:
            conn.execute("UPDATE assets SET captured_at=?, date_key=?, date_source=? "
                         "WHERE id=?", (fields_["captured_at"], fields_["date_key"],
                                        fields_["date_source"], row["id"]))
            conn.commit()

    def _fingerprint(self, conn, root: str) -> None:
        """Fingerprint the files that owe one (storage/fingerprints.py)."""
        if not fingerprints.enabled(self.cfg):
            return
        report = self._engine_run(
            conn, root, jobs.Context(cfg=self.cfg, root=root), ["fingerprints"],
            status="fingerprinting", turn="analysis", name="fingerprints",
            says=lambda total, size: f"Fingerprinting {total:,} files…",
            # Turned off on the console: stops now, not at the next scan.
            off=lambda: not fingerprints.enabled(self.cfg))
        if self._ran_through(report):
            self._leave(conn, root, "fingerprints")

    def _retry_unread(self, conn, root: str, present: set[str], found: list) -> None:
        """Read again, once, the files the indexer never managed to read that
        claim a thumbnail they do not have.

        A photograph too damaged to open has no thumbnail and no size. The
        move from Windows gave 156 of them thumbnail names all the same (see
        storage/reroot.py), and with a name each one was put to the image model
        on every scan and passed over, and the gallery asked for its picture.
        Read again, a file that still cannot be read is written back with no
        thumbnail — so it is not asked about again — and one that can be read
        now gets its picture.
        """
        rows = conn.execute(
            "SELECT rel_path, thumb FROM assets WHERE root=? AND trashed=0 "
            "AND thumb IS NOT NULL AND width IS NULL AND kind IN ('picture', 'video')",
            (root,)).fetchall()
        queued = {rel for rel, _ in found}
        size, fmt = max(self.cfg.thumb_sizes), self.cfg.thumb_format
        retried = 0
        for row in rows:
            rel = row["rel_path"]
            if rel in queued or rel not in present:
                continue
            if (self.cfg.thumbs_dir / media.thumb_file(row["thumb"], size, fmt)).is_file():
                continue
            try:
                st = os.stat(Path(root) / rel)
            except OSError:
                continue
            found.append((rel, FileSignature(st)))
            retried += 1
        if retried:
            log.info("reading %d files again that were never read and claim a "
                     "thumbnail they do not have", retried)

    # -- Apple Photos -----------------------------------------------------------
    def _file_apple_photos(self, conn) -> None:
        """Albums, favourites and hidden items for what was copied from
        Apple Photos and is now indexed (runtime/apple_photos.py)."""
        try:
            from ..runtime import apple_photos                  # noqa: PLC0415
            filed = apple_photos.file_record(conn, self.cfg.state_dir)
            if filed:
                log.info("Apple Photos: %s items filed into albums and favourites", f"{filed:,}")
        except Exception as exc:  # noqa: BLE001 - filing is a nicety
            log.info("Apple Photos not filed: %s", exc)

    # -- Spotlight ------------------------------------------------------------
    def _update_spotlight(self, conn) -> None:
        """What is new given to the Mac's Spotlight (runtime/spotlight.py), or
        everything taken out when the setting is off. Never fails a scan."""
        try:
            from ..runtime import spotlight                     # noqa: PLC0415
            given = spotlight.update(conn, bool(getattr(self.cfg, "spotlight", False)))
            if given:
                log.info("Spotlight: %s photographs given", f"{given:,}")
        except Exception as exc:  # noqa: BLE001 - Spotlight is a nicety
            log.info("Spotlight not updated: %s", exc)

    # -- duplicates -------------------------------------------------------
    def _link_duplicates(self, conn, root: str) -> None:
        """Group the pictures that are the same shot, writing only what moved.

        Clearing every row's group and putting the survivors back was one write
        per picture in the library on every scan — and because the search index
        is rebuilt row by row from a trigger on ``assets``, it was a full
        rewrite of that index too, for a library where usually nothing has
        changed. Working the groups out first and writing the differences costs
        one read, and on a rescan that finds what the last scan found, no writes
        at all.
        """
        started = time.time()
        rows = conn.execute(
            "SELECT id, phash, dup_group, live_clip, raw_twin, date_key FROM assets "
            "WHERE root=? AND phash IS NOT NULL AND trashed=0",
            (root,),
        ).fetchall()
        if not rows:
            return

        # The other half of a pair is not a duplicate of its photograph: a
        # RAW's preview hashes like its JPEG, and grouped with it, "Keep only
        # the best" chose the bigger RAW and sent the JPEG to the bin, which
        # took its RAW along: the whole shot gone. Companions belong to no
        # group (so this runs after the pairs are linked).
        wanted = group_duplicates(
            ((row["id"], row["phash"]) for row in rows
             if not (row["live_clip"] or row["raw_twin"])),
            self.cfg.duplicate_distance,
        )
        wanted = join_by_prints(
            wanted,
            [(row["id"], row["date_key"]) for row in rows
             if not (row["live_clip"] or row["raw_twin"])],
            dict(conn.execute(
                "SELECT p.asset_id, p.vector FROM picture_prints p "
                "JOIN assets a ON a.id = p.asset_id WHERE a.root=? AND a.trashed=0",
                (root,)).fetchall()))
        # Rows that have *left* a group are in here too, with ``None``: a
        # picture whose only twin was deleted is no longer a duplicate.
        changed = [(wanted.get(row["id"]), row["id"]) for row in rows
                   if wanted.get(row["id"]) != row["dup_group"]]
        if not changed:
            log.info("duplicates: %s hashes, no group changed",
                     f"{len(rows):,}")
            return
        with db._write_lock:
            conn.executemany(
                "UPDATE assets SET dup_group=? WHERE id=?", changed)
            conn.commit()
        log.info("duplicates: %s hashes compared, %s pictures in %s groups, "
                 "%s rows rewritten in %s", f"{len(rows):,}", f"{len(wanted):,}",
                 f"{len(set(wanted.values())):,}", f"{len(changed):,}",
                 took(started))

    # -- live photos -------------------------------------------------------
    def _link_live_photos(self, conn, root: str) -> None:
        """Join each live photo to its clip, and mark the clip as the clip.

        A live photo is one thing the household took and two files on disk: a
        still, and a short clip beside it with the same stem. Both were indexed
        as ordinary items, so the pair counted once as a photograph and again
        as a video — 5,674 of 19,636 "videos" on the library this was found on.

        This also repairs the join itself. The still's ``live_video_path`` was
        built by trying ``.mov`` and then ``.MOV`` against
        :meth:`Path.exists`, which on Windows answers yes to either — so the
        path written down was the one that had been *guessed*, not the one on
        disk, and on that library every single one of them was wrong. NTFS does
        not care and the clips played anyway; a case-sensitive filesystem
        would have 404ed all of them, and the one query that matches on this
        column (``date_edit``) missed them everywhere, because SQLite compares
        text exactly even where the filesystem does not.
        """
        started = time.time()
        # Binned rows too, each paired only with a half in the same state, as
        # RAW pairs are (see _link_raw_pairs): binned together through the
        # API, the clip was released at the next scan and stayed in the bin
        # when its still came out.
        clips: dict[str, tuple[int, str, bool]] = {}
        for row in conn.execute(
            "SELECT id, rel_path, duration, trashed FROM assets "
            "WHERE root=? AND kind='video'", (root,),
        ):
            # A film that shares a name with a photograph (a camera's poster
            # frame, VID_0001.MP4 beside VID_0001.JPG) is not a live photo's
            # clip: paired, it left the gallery and the Videos view and only
            # played as a hover on the photograph.
            if row["duration"] is not None and float(row["duration"]) > LIVE_CLIP_MAX_SECONDS:
                continue
            clips[row["rel_path"].lower()] = (int(row["id"]), row["rel_path"],
                                              bool(row["trashed"]))

        paired: set[int] = set()
        repaired = 0
        writes: list[tuple[str, tuple]] = []
        for row in conn.execute(
            "SELECT id, live_video_path, trashed FROM assets "
            "WHERE root=? AND is_live=1 "
            "AND COALESCE(live_video_path,'')<>''", (root,),
        ).fetchall():
            stored = row["live_video_path"]
            found = clips.get(stored.lower())
            if found and found[2] != bool(row["trashed"]):
                found = None
            if not found:
                # The clip has gone, or is a film of its own. Left as it was,
                # the still went on promising one, and the viewer's Live badge
                # played nothing.
                writes.append(("UPDATE assets SET is_live=0, live_video_path=NULL "
                               "WHERE id=?", (int(row["id"]),)))
                continue
            clip_id, real, _ = found
            paired.add(clip_id)
            if real != stored:
                writes.append(("UPDATE assets SET live_video_path=? WHERE id=?",
                               (real, int(row["id"]))))
                repaired += 1

        # Written before the stills elsewhere are looked for: one released
        # above may be the still a clip in another folder belongs to.
        _write_batched(conn, writes)
        writes = []
        rejoined = self._rejoin_split_live_photos(conn, root, paired, writes)

        # Written as a difference so a clip whose still has since been removed
        # goes back to being an ordinary video, rather than staying hidden from
        # the count for ever.
        marked = {int(r["id"]) for r in conn.execute(
            "SELECT id FROM assets WHERE root=? AND live_clip=1", (root,))}
        writes += [("UPDATE assets SET live_clip=1 WHERE id=?", (clip_id,))
                   for clip_id in paired - marked]
        writes += [("UPDATE assets SET live_clip=0 WHERE id=?", (clip_id,))
                   for clip_id in marked - paired]
        _write_batched(conn, writes)

        if paired or repaired:
            log.info("live photos: %s clips paired (%s newly, %s released, "
                     "%s found in another folder), %s paths repaired in %s",
                     f"{len(paired):,}", f"{len(paired - marked):,}",
                     f"{len(marked - paired):,}", f"{rejoined:,}",
                     f"{repaired:,}", took(started))

    def _rejoin_split_live_photos(self, conn, root: str, paired: set[int],
                                  writes: list[tuple[str, tuple]]) -> int:
        """Pair live photos whose still and clip were filed in different folders.

        The scan pairs a still with the clip of the same name beside it. A
        library filed by date splits a good share of them: each half went to
        the folder of its own date, and an iPhone writes the clip's date in
        UTC and the still's in local time, so an evening's photographs have
        their clips in the next day's folder. Neither half had the other, and
        the clip sat in the grid as a three-second video of its own.

        A clip is joined to a still elsewhere only when the two are the same
        moment: the same name, and capture times that differ by a whole
        number of quarter hours (a time zone; zero included) give or take a
        few seconds, at most fourteen hours apart, and kept the same way
        (hidden or flagged alike). Two phones' IMG_1234 on neighbouring days
        are not the same moment to the second. Nothing on disk moves.
        """
        stills: dict[str, list[tuple[int, str, float, tuple[int, int]]]] = {}
        for row in conn.execute(
            "SELECT id, filename, captured_at, visibility, nsfw FROM assets "
            "WHERE root=? AND kind='picture' AND trashed=0 AND is_live=0 "
            "AND raw_twin=0 AND captured_at IS NOT NULL "
            # Only a time the camera wrote: one guessed from the file's own
            # date lines up with a stranger's to the quarter hour far too
            # easily, and the clip then vanished into somebody else's still.
            "AND date_source IN ('exif','container') "
            "AND lower(ext) IN ('heic','heif','jpg','jpeg')", (root,),
        ):
            stem = os.path.splitext(row["filename"])[0].lower()
            stills.setdefault(stem, []).append(
                (int(row["id"]), row["filename"], float(row["captured_at"]),
                 (int(row["visibility"] or 0), int(row["nsfw"] or 0))))
        if not stills:
            return 0

        # Every possible pairing first, then the closest ones taken first, so
        # a still with two candidate clips gets the one nearer its moment.
        options: list[tuple[float, int, str, int]] = []
        for clip in conn.execute(
            "SELECT id, rel_path, filename, captured_at, visibility, nsfw FROM assets "
            "WHERE root=? AND kind='video' AND trashed=0 "
            "AND lower(ext) IN ('mov','mp4') AND captured_at IS NOT NULL "
            "AND date_source IN ('exif','container') "
            "AND duration IS NOT NULL AND duration <= ?",
            (root, LIVE_CLIP_MAX_SECONDS),
        ):
            if int(clip["id"]) in paired:
                continue
            stem = os.path.splitext(clip["filename"])[0].lower()
            # Folders far apart can be kept differently: a clip hidden or
            # flagged in a private folder is not handed to whoever may see a
            # photograph of the same name elsewhere.
            state = (int(clip["visibility"] or 0), int(clip["nsfw"] or 0))
            for still_id, _name, still_at, still_state in stills.get(stem, ()):
                if still_state != state:
                    continue
                gap = abs(float(clip["captured_at"]) - still_at)
                off = gap % 900
                if gap <= MAX_ZONE_SECONDS and min(off, 900 - off) <= SAME_MOMENT_SECONDS:
                    options.append((gap, int(clip["id"]), clip["rel_path"], still_id))

        joined = 0
        taken: set[int] = set()
        for _gap, clip_id, clip_rel, still_id in sorted(options):
            if still_id in taken or clip_id in paired:
                continue
            taken.add(still_id)
            paired.add(clip_id)
            writes.append(("UPDATE assets SET is_live=1, live_video_path=? WHERE id=?",
                           (clip_rel, still_id)))
            joined += 1
        return joined

    # -- RAW + JPEG ----------------------------------------------------------
    def _link_raw_pairs(self, conn, root: str) -> None:
        """Join each RAW to the JPEG or HEIC the camera wrote with it.

        A camera set to RAW+JPEG writes IMG_0001.CR2 and IMG_0001.JPG for one
        press of the shutter, and both were indexed as photographs: every shot
        twice in the grid and twice in the count. The JPEG is what is shown;
        the RAW is marked as its twin and kept, to download or to edit from.
        Same folder and same name, and the same moment from the same camera
        where both say: an iPhone's IMG_0042.JPG and a Canon's IMG_0042.CR2
        taken months apart in one event folder are two photographs.
        """
        started = time.time()
        raws: dict[tuple[str, str], tuple[int, str, Any, Any]] = {}
        marks = ",".join("?" * len(RAW_EXT_NAMES))
        # Binned rows too, each paired only with a half in the same state: a
        # pair binned together through the API stays a pair, so taking the
        # JPEG out of the bin takes its RAW with it. Released at the scan
        # between, the RAW stayed binned and unpaired for good. One half
        # binned on its own is still a half that has gone.
        for row in conn.execute(
            f"SELECT id, folder, filename, rel_path, camera, trashed, "
            f"CASE WHEN date_source='exif' THEN captured_at END captured_at FROM assets "
            f"WHERE root=? AND kind='picture' "
            f"AND lower(ext) IN ({marks})", (root, *RAW_EXT_NAMES),
        ):
            stem = os.path.splitext(row["filename"])[0].lower()
            raws[(row["folder"].lower(), stem, bool(row["trashed"]))] = (
                int(row["id"]), row["rel_path"], row["captured_at"], row["camera"])

        paired: set[int] = set()
        linked: set[int] = set()        # the JPEGs given a RAW above
        writes: list[tuple[str, tuple]] = []
        if raws:
            for row in conn.execute(
                "SELECT id, folder, filename, raw_path, camera, trashed, "
                "CASE WHEN date_source='exif' THEN captured_at END captured_at FROM assets "
                "WHERE root=? AND kind='picture' "
                "AND lower(ext) IN ('jpg','jpeg','heic','heif')", (root,),
            ).fetchall():
                stem = os.path.splitext(row["filename"])[0].lower()
                found = raws.get((row["folder"].lower(), stem, bool(row["trashed"])))
                if not found or found[0] in paired:
                    continue
                raw_id, raw_rel, raw_at, raw_camera = found
                if not same_shot(row["captured_at"], raw_at, row["camera"], raw_camera):
                    continue
                paired.add(raw_id)
                linked.add(int(row["id"]))
                if row["raw_path"] != raw_rel:
                    writes.append(("UPDATE assets SET raw_path=? WHERE id=?",
                                   (raw_rel, int(row["id"]))))

        # A JPEG whose RAW has gone loses the link, and a RAW whose JPEG has
        # gone becomes an ordinary photograph again rather than staying hidden.
        live_paths = {rel.lower() for raw_id, rel, *_ in raws.values() if raw_id in paired}
        for row in conn.execute(
            "SELECT id, raw_path FROM assets WHERE root=? AND "
            "COALESCE(raw_path,'')<>''", (root,),
        ).fetchall():
            if int(row["id"]) not in linked and row["raw_path"].lower() not in live_paths:
                writes.append(("UPDATE assets SET raw_path=NULL WHERE id=?",
                               (int(row["id"]),)))
        marked = {int(r["id"]) for r in conn.execute(
            "SELECT id FROM assets WHERE root=? AND raw_twin=1", (root,))}
        writes += [("UPDATE assets SET raw_twin=1 WHERE id=?", (raw_id,))
                   for raw_id in paired - marked]
        writes += [("UPDATE assets SET raw_twin=0 WHERE id=?", (raw_id,))
                   for raw_id in marked - paired]
        _write_batched(conn, writes)
        if paired or marked:
            log.info("RAW+JPEG: %s pairs (%s newly, %s released) in %s",
                     f"{len(paired):,}", f"{len(paired - marked):,}",
                     f"{len(marked - paired):,}", took(started))

    def _align_pairs(self, conn, root: str) -> None:
        """Give both halves of every pair the stricter of their two states.

        Before pairs were joined, hiding or flagging a JPEG never touched its
        RAW, and a still and its clip filed apart were hidden apart. Joined as
        they were, a hidden JPEG's RAW stayed visible to the family by its id
        (the next one along), and a visible JPEG offered "Download RAW" for a
        RAW nobody but an administrator may see. Hidden or flagged on either
        side now means hidden or flagged on both.
        """
        pairs = conn.execute(
            "SELECT s.id sid, c.id cid, s.visibility sv, c.visibility cv, "
            "s.nsfw sn, c.nsfw cn FROM assets s JOIN assets c "
            "ON c.root = s.root AND c.rel_path = s.live_video_path "
            "WHERE s.root=? AND s.is_live=1 AND c.live_clip=1 "
            "AND (s.visibility IS NOT c.visibility OR s.nsfw IS NOT c.nsfw) "
            "UNION ALL "
            "SELECT s.id, c.id, s.visibility, c.visibility, s.nsfw, c.nsfw "
            "FROM assets s JOIN assets c ON c.root = s.root AND c.rel_path = s.raw_path "
            "WHERE s.root=? AND COALESCE(s.raw_path,'')<>'' AND c.raw_twin=1 "
            "AND (s.visibility IS NOT c.visibility OR s.nsfw IS NOT c.nsfw)",
            (root, root)).fetchall()
        _write_batched(conn, [
            ("UPDATE assets SET visibility=?, nsfw=? WHERE id IN (?, ?)",
             (max(int(row["sv"] or 0), int(row["cv"] or 0)),
              max(int(row["sn"] or 0), int(row["cn"] or 0)),
              int(row["sid"]), int(row["cid"])))
            for row in pairs])
        # An album that holds a pair's other half (put there when it was a
        # tile of its own) holds the photograph it belongs to as well: the
        # album lists only the photograph, and would otherwise lose the shot.
        # Committed whatever it added: adding nothing still opened a write
        # transaction, and left open it held the database into the next pass.
        with db._write_lock:
            added = conn.execute(
                "INSERT OR IGNORE INTO album_items (album_id, asset_id, added_at) "
                # CROSS JOIN keeps this order: each photograph once, its other
                # half by the (root, rel_path) index, its albums by asset.
                "SELECT ai.album_id, s.id, ai.added_at FROM assets s "
                "CROSS JOIN assets c ON c.root = s.root AND c.rel_path = s.live_video_path "
                "CROSS JOIN album_items ai ON ai.asset_id = c.id "
                "WHERE s.root = ? AND s.is_live = 1 AND c.live_clip = 1 "
                "UNION ALL "
                "SELECT ai.album_id, s.id, ai.added_at FROM assets s "
                "CROSS JOIN assets c ON c.root = s.root AND c.rel_path = s.raw_path "
                "CROSS JOIN album_items ai ON ai.asset_id = c.id "
                "WHERE s.root = ? AND COALESCE(s.raw_path, '') <> '' AND c.raw_twin = 1",
                (root, root)).rowcount
            conn.commit()
        if pairs or added > 0:
            log.info("pairs: %s made alike (hidden or flagged on one side), "
                     "%s albums given the photograph of a clip or RAW they held",
                     f"{len(pairs):,}", f"{max(added, 0):,}")

    # -- picture quality ---------------------------------------------------
    def _rescore_quality(self, conn, root: str) -> None:
        """Re-measure photographs scored by an older version of the rules.

        A threshold that moves is worth nothing if it only ever reaches
        photographs indexed afterwards — a library would end up with two
        vocabularies and no way to tell which frame was judged by which.

        This measures the largest thumbnail rather than the original. The
        measurement normalises to :data:`media.QUALITY_EDGE` regardless of
        what it is handed, so a thumbnail lands within the same tolerance as
        the resolution independence the measure already relies on — and it
        costs one small decode instead of re-reading forty megapixels.
        """
        rows = conn.execute(
            "SELECT id, thumb, width, height FROM assets "
            "WHERE root=? AND kind='picture' AND trashed=0 "
            "AND thumb IS NOT NULL AND quality_version < ?",
            (root, media.QUALITY_VERSION),
        ).fetchall()
        if not rows:
            return

        log.info("re-measuring quality for %s photographs scored by older "
                 "rules", f"{len(rows):,}")
        thumb_ext = "webp" if self.cfg.thumb_format.upper() == "WEBP" else "jpg"
        preview = max(self.cfg.thumb_sizes)
        updates: list[tuple] = []
        for row in rows:
            if self._stop.is_set():
                return
            path = self.cfg.thumbs_dir / f"{row['thumb']}_{preview}.{thumb_ext}"
            if not path.exists():
                continue
            try:
                with Image.open(path) as img:
                    stats = media.quality_stats(img)
            except Exception as exc:  # noqa: BLE001 - one unreadable thumb
                log.debug("%s: %s", path, exc)
                continue
            flags = media.quality_flags(
                stats, row["width"], row["height"],
                blur_below=self.cfg.blur_threshold,
                dark_below=self.cfg.dark_threshold,
                bright_above=self.cfg.bright_threshold,
                clip_above=self.cfg.highlight_clip_threshold,
                min_pixels=self.cfg.low_res_pixels,
            )
            updates.append((stats.get("sharpness"), stats.get("brightness"),
                            json.dumps(flags), media.QUALITY_VERSION,
                            int(row["id"])))

        if updates:
            with db._write_lock:
                conn.executemany(
                    "UPDATE assets SET sharpness=?, brightness=?, quality=?, "
                    "quality_version=? WHERE id=?", updates)
                conn.commit()

    @staticmethod
    def _as_left(conn, *inputs: Any) -> str | None:
        """What a whole-library check depends on, as one string.

        The scan's counter (db.SCAN_GENERATION_KEY), read before the check,
        and the check's own *inputs*: settings, versions, other counters. A
        check that finds this string where it stored it last time has
        nothing new to look at. None when the counter is missing, and the
        check then always runs.
        """
        counter = db.meta_counter(conn, db.SCAN_GENERATION_KEY)
        if counter is None:
            return None
        return repr((counter, *inputs))

    # -- occasions --------------------------------------------------------
    def _group_occasions(self, conn, root: str) -> None:
        """Rebuild the auto-albums for this root.

        Never fatal: an occasion that failed to group is a missing convenience,
        not a missing photograph, and a scan that indexed the whole library
        must not report failure over it.
        """
        try:
            settings = dict(
                gap_seconds=float(self.cfg.occasion_gap_hours) * 3600.0,
                radius_km=float(self.cfg.occasion_radius_km),
                min_items=int(self.cfg.occasion_min_items),
            )
            # Every scan ended with a rebuild over the whole library, most of
            # a second on 200,000 photographs even when the scan found
            # nothing. It is skipped when nothing it reads has changed: the
            # photographs grouped, their times, places and towns, the
            # settings, and the occasions themselves (their counter moves
            # when anything else changes them).
            key = f"occasions_built:{root}"

            def made() -> str:
                return str(db.get_meta(conn, db.OCCASIONS_GENERATION_KEY, ""))

            # Reading the inputs is itself a pass over every photograph.
            # When nothing they come from has changed since they last matched,
            # it is not made at all (see db.SCAN_GENERATION_KEY).
            seen_key = f"occasions_seen:{root}"
            seen = self._as_left(conn, sorted(settings.items()), made())
            if seen is not None and db.get_meta(conn, seen_key) == seen:
                return

            # The inputs are read before the rebuild, so a photograph that
            # changes while it runs leaves the next scan a rebuild to do.
            inputs = repr(sorted(settings.items())) + "|" + db.occasion_inputs(conn, root)
            if db.get_meta(conn, key) != f"{inputs}|{made()}":
                db.rebuild_occasions(conn, root, **settings)
                db.set_meta(conn, key, f"{inputs}|{made()}")
            if seen is not None:
                db.set_meta(conn, seen_key, seen)
            conn.commit()
        except Exception as exc:  # noqa: BLE001
            log.warning("could not group occasions for %s: %s", root, exc)

    # -- AI ---------------------------------------------------------------
    def _nsfw_threshold(self) -> float:
        """The engine's own line when its scores are on a different scale (SigLIP)."""
        from .. import ai as ai_mod                       # noqa: PLC0415
        return ai_mod.explicit_line(self.cfg, self.ai)

    def _retag_if_the_model_changed(self, conn) -> None:
        """A different search model means every vector has to be made again.

        Vectors from two models cannot be compared — they are not even the
        same width (ViT-B-32 512, SigLIP 2 768) — so switching models clears
        the old ones and marks the library for tagging, which then runs in
        the background as it does for new photos. An install whose vectors
        already came from this model is left alone.
        """
        model_id = getattr(self.ai, "model_id", "")
        if not model_id or not getattr(self.ai, "semantic", False):
            return
        previous = db.get_meta(conn, "ai_model_id", "") or ""
        stale = conn.execute("SELECT 1 FROM embeddings WHERE model != ? LIMIT 1",
                             (model_id,)).fetchone()
        if previous == model_id or (not previous and not stale):
            if previous != model_id:
                with db._write_lock:
                    db.set_meta(conn, "ai_model_id", model_id)
                    conn.commit()
            return
        log.info("search model changed (%s -> %s): re-indexing the library for search",
                 previous or "earlier model", model_id)
        with db._write_lock:
            conn.execute("DELETE FROM embeddings WHERE model != ?", (model_id,))
            # The screen scores were read off those vectors, on that model's
            # scale; they are made again with the new ones.
            conn.execute("UPDATE assets SET ai_version = 0, screen_version = 0")
            # And every clip's moments: the tagging pass judges a clip by its
            # poster frame alone, and left at that, the new model's verdict on
            # one frame replaced the old one's on every moment of it. Every
            # explicit clip whose first second is not explicit was shown to
            # the family again.
            conn.execute("UPDATE assets SET keyframe_version = 0 WHERE kind = 'video'")
            db.set_meta(conn, "ai_model_id", model_id)
            conn.commit()
        db.forget_embeddings()

    def _vectors_owed(self, conn, tagging: bool) -> None:
        """Pictures tagged without a search vector are given one later.

        An index brought to a computer without the search model is tagged by
        the light engine meanwhile, and a tagged picture is not looked at
        again: those would never get a vector, and never be found by
        description, once the model is back. So the light engine notes that
        it tagged beside vectors (*tagging*), and the image model, when it
        is here again, tags just those pictures once more.
        """
        if not getattr(self.ai, "semantic", False):
            if tagging and db.get_meta(conn, VECTORS_OWED_KEY) != "1" and conn.execute(
                    "SELECT 1 FROM embeddings LIMIT 1").fetchone():
                with db._write_lock:
                    db.set_meta(conn, VECTORS_OWED_KEY, "1")
                    conn.commit()
            return
        if db.get_meta(conn, VECTORS_OWED_KEY) != "1":
            return
        with db._write_lock:
            owed = conn.execute(
                "UPDATE assets SET ai_version = 0 WHERE ai_version > 0 AND kind != 'audio' "
                "AND thumb IS NOT NULL AND trashed = 0 "
                f"AND {db.AI_MAY_READ} "
                "AND NOT EXISTS (SELECT 1 FROM embeddings e WHERE e.asset_id = assets.id)"
            ).rowcount
            db.set_meta(conn, VECTORS_OWED_KEY, "0")
            conn.commit()
        if owed:
            log.info("%s items tagged without the image model are tagged again for search",
                     f"{owed:,}")

    def _tag(self, conn, root: str) -> None:
        self._retag_if_the_model_changed(conn)
        self._vectors_owed(conn, tagging=False)
        rows = conn.execute(
            "SELECT id, rel_path, thumb, kind FROM assets "
            "WHERE root=? AND trashed=0 AND thumb IS NOT NULL AND ai_version < ? "
            # A sound file's picture is a cover or a drawn tile. Described as
            # a photograph, "green" and "phone" would find its colour and sign.
            "AND kind != 'audio' "
            # Nothing at the administrator-only level is analysed; see
            # db.AI_MAY_READ.
            f"AND {db.AI_MAY_READ} "
            "ORDER BY COALESCE(captured_at, mtime) DESC",
            (root, AI_VERSION),
        ).fetchall()
        if not rows:
            # Not "done": the passes after this one are still to come, and
            # saying the library is up to date takes the progress strip away
            # while the scan is still working.
            return
        self._vectors_owed(conn, tagging=True)

        self.progress.update(
            status="tagging", tag_total=len(rows), tagged=0,
            message=f"Analysing {len(rows):,} items with {self.ai.name}…",
        )
        # The phase that dominates a first scan, and the one nobody can see
        # into. On a processor-only install this is hours where indexing was
        # minutes, so the count belongs in the log where it can be believed.
        tagging_started = time.time()
        log.info("tagging %s items with %s (%s)", f"{len(rows):,}",
                 self.ai.name, getattr(self.ai, "device", "") or "unknown device")
        thumb_ext = "webp" if self.cfg.thumb_format.upper() == "WEBP" else "jpg"
        preview_size = max(self.cfg.thumb_sizes)

        def thumb_path(row) -> Path:
            return self.cfg.thumbs_dir / f"{row['thumb']}_{preview_size}.{thumb_ext}"

        # With the model on a graphics processor, the next batch is opened on
        # one helper thread while this one is with the model (see
        # ClipEngine.reads_ahead). One batch ahead at most; the results are
        # still written here, on this thread, in order.
        ahead = (ThreadPoolExecutor(max_workers=1, thread_name_prefix="ninaivu-tag-ahead")
                 if getattr(self.ai, "reads_ahead", False) is True else None)
        waiting: tuple[list[tuple[int, Path]], Any] | None = None

        def hand_over(full: list[tuple[int, Path]]) -> None:
            nonlocal waiting
            opened = (ahead.submit(self.ai.prepare, [p for _, p in full])
                      if ahead is not None else None)
            if waiting is not None:
                self._tag_and_judge(conn, root, *waiting)
            waiting = (full, opened)

        batch: list[tuple[int, Path]] = []
        try:
            for row in rows:
                if self._stop.is_set():
                    return
                path = thumb_path(row)
                if path.exists():
                    batch.append((int(row["id"]), path))
                if len(batch) >= self.cfg.clip_batch_size:
                    if not self._take_turn("analysis"):
                        return
                    hand_over(batch)
                    batch = []
                    self._notify({"phase": "tagging"})
            if batch:
                hand_over(batch)
            if waiting is not None and not self._stop.is_set():
                self._tag_and_judge(conn, root, *waiting)
        finally:
            if ahead is not None:
                ahead.shutdown(wait=True, cancel_futures=True)
        log.info("tagged %s of %s items in %s",
                 f"{self.progress.tagged:,}", f"{len(rows):,}",
                 took(tagging_started))
        if self._stop.is_set():
            return
        # What this whole pass could not tag — a thumbnail gone from the
        # cache, a batch the model refused — written down, so start-up does
        # not take the same few items for analysis still owed and walk the
        # whole library to try them again on every restart (Services
        # ._analysis_owed). Anything new owed changes the count or the id.
        left = conn.execute(
            "SELECT COUNT(*), COALESCE(MAX(id), 0) FROM assets WHERE root=? AND trashed=0 "
            "AND thumb IS NOT NULL AND ai_version < ? AND kind != 'audio' "
            f"AND {db.AI_MAY_READ}", (root, AI_VERSION)).fetchone()
        db.set_meta(conn, TAG_LEFT.format(root=root), f"{left[0]}:{left[1]}")
        conn.commit()
        if left[0]:
            log.info("%s items could not be tagged (no thumbnail, or the model "
                     "refused them); they are tried again at the next scan",
                     f"{left[0]:,}")

    def _tag_and_judge(self, conn, root: str, batch: list[tuple[int, Path]],
                       opened: Any = None) -> None:
        self._tag_batch(conn, batch, opened)
        self._judge_screens(conn, root, ids=[i for i, _ in batch])

    def _tag_batch(self, conn, batch: list[tuple[int, Path]], opened: Any = None) -> None:
        try:
            paths = [p for _, p in batch]
            results = (self.ai.analyse(paths, prepared=opened.result())
                       if opened is not None else self.ai.analyse(paths))
        except Exception as exc:  # noqa: BLE001
            log.warning("could not analyse %d items (the first is %s): %s",
                        len(batch), batch[0][1], exc)
            self.progress.bump(errors=1, tagged=len(batch))
            return

        for (asset_id, _), result in zip(batch, results):
            fields: dict[str, Any] = {"ai_version": AI_VERSION}
            if result.get("tags"):
                fields["tags"] = result["tags"]
            if result.get("caption"):
                fields["caption"] = result["caption"]
            if self.cfg.nsfw_filter and result.get("nsfw_score") is not None:
                fields["nsfw_score"] = result["nsfw_score"]
                fields["nsfw"] = int(result["nsfw_score"] >= self._nsfw_threshold())
            # Not update_asset: that marks what it writes as an admin's own
            # choice. This keeps an admin's tags, caption and content flag
            # instead of replacing them — a model change re-tags the whole
            # library, and it must not undo what somebody set by hand.
            db.store_ai_fields(conn, asset_id, **fields)
            if (vector := result.get("embedding")) is not None:
                db.store_embedding(
                    conn, asset_id, self.ai.model_id, len(vector) // 4, vector
                )
            if (print_ := result.get("print")) is not None:
                db.store_print(conn, asset_id, print_)
        # A clip was just judged by its poster frame alone. Its moments are
        # read again after this (_tag_video_keyframes), so that verdict does
        # not stand in for the one on every moment of it.
        ids = [asset_id for asset_id, _ in batch]
        with db._write_lock:
            conn.execute(
                f"UPDATE assets SET keyframe_version=0 WHERE kind='video' "
                f"AND keyframe_version>0 AND id IN ({','.join('?' * len(ids))})", ids)
            conn.commit()
        self.progress.bump(tagged=len(batch))

    # -- screenshots and documents ----------------------------------------
    #: Vectors read, judged and written per transaction.
    SCREEN_BATCH = 1000

    def apply_screen_rule(self) -> None:
        """Bring every library folder in line with the setting, now.

        For the console's switch, and for a start-up that does not scan: on,
        it judges whatever has a vector and no score and hides what matches;
        off, it puts back everything the rule hid.
        """
        conn = db.connect(self.cfg.db_path)
        if not getattr(self.cfg, "hide_screens", False):
            restored = db.restore_screens(conn)
            log.info("screenshots and documents: %s items shown again", f"{restored:,}")
            return
        for root in self.cfg.libraries:
            self._judge_screens(conn, str(root), stoppable=False)

    def _judge_screens(self, conn, root: str, ids: list[int] | None = None,
                       *, stoppable: bool = True) -> None:
        """Score pictures that have a vector but no screen score, then hide.

        Reads the vectors tagging already stored, so no image is opened. With
        *ids* it looks only at those items, which is how tagging hands over
        each batch as it finishes; without, it catches up on the whole folder.
        """
        # Explicit is adult content only: a screenshot or document the
        # content check flagged is hidden instead, with the rule on or off.
        moved = db.screens_not_explicit(conn, root, ids=ids)
        if moved:
            log.info("screenshots and documents: %s no longer called explicit, "
                     "hidden instead", f"{moved:,}")
        # The same vectors say whether people are in only their underwear.
        self._judge_revealing(conn, root, ids, stoppable=stoppable)
        # And every score already at the explicit line is flagged, not only
        # those the tagger writes from now on: a line lowered since (a
        # family member sees only clean content) reaches what was scored.
        if getattr(self.cfg, "nsfw_filter", False) and getattr(self.ai, "semantic", False):
            line = self._nsfw_threshold()
            flagged = db.flag_explicit_scores(conn, root, line, ids=ids)
            # And a line raised since takes back what the lower one flagged.
            unflagged = (db.unflag_explicit_scores(conn, root, line, revealing.line(self.cfg))
                         if ids is None else 0)
            if flagged:
                # A live photo's clip and a RAW's twin go with their photograph.
                self._align_pairs(conn, root)
            if (flagged or unflagged) and ids is None:
                log.info("explicit content: %s more flagged and %s no longer at the "
                         "line of %s", f"{flagged:,}", f"{unflagged:,}", line)
        if not getattr(self.cfg, "hide_screens", False):
            return
        scorer = None
        try:
            scorer = screens.scorer_for(self.ai)
        except Exception as exc:                          # noqa: BLE001
            log.warning("could not prepare the screenshot check: %s", exc)
        # The whole folder's catch-up — scoring what has a vector and no
        # score, then hiding by name and by score — is skipped when nothing
        # it reads has moved since it last ran to the end: no row, name,
        # level, score or vector, no model or threshold, no rule.
        left = left_key = None
        if ids is None:
            left_key = f"screens_judged:{root}"
            left = self._as_left(
                conn, db.meta_counter(conn, db.EMBEDDINGS_GENERATION_KEY),
                scorer.model_id if scorer is not None else None,
                scorer.threshold if scorer is not None else None,
                screens.SCREEN_VERSION, screens.NAME_LIKE, screens.REPLACEABLE_SOURCES)
            if left is not None and db.get_meta(conn, left_key) == left:
                return
        started = time.time()
        judged = 0
        if scorer is not None:
            where = "a.root=? AND a.kind='picture'"
            params: list[Any] = [root]
            if ids is not None:
                # Just tagged, so just given a new vector: judged again even if
                # an older one was scored — the file may have changed.
                if not ids:
                    return
                where += f" AND a.id IN ({','.join('?' * len(ids))})"
                params += [int(i) for i in ids]
            else:
                where += " AND a.screen_version < ?"
                params.append(screens.SCREEN_VERSION)
            while not (stoppable and self._stop.is_set()):
                rows = conn.execute(
                    "SELECT a.id, e.vector FROM assets a JOIN embeddings e "
                    "ON e.asset_id=a.id AND e.model=? "
                    f"WHERE {where} LIMIT ?",
                    [scorer.model_id, *params, self.SCREEN_BATCH]).fetchall()
                if not rows:
                    break
                vectors = np.frombuffer(b"".join(r["vector"] for r in rows),
                                        dtype=np.float32)
                scores = scorer.score(vectors)
                db.store_screen_scores(
                    conn, [(int(r["id"]), float(s)) for r, s in zip(rows, scores)])
                judged += len(rows)
                if ids is not None:
                    break
        hidden = db.hide_screens(
            conn, root, ids=ids,
            threshold=scorer.threshold if scorer is not None else None)
        # Again, now that the pictures just scored have their scores.
        hidden += db.screens_not_explicit(conn, root, ids=ids)
        if ids is None:
            log.info("screenshots and documents: %s judged by picture, %s hidden "
                     "in %s", f"{judged:,}", f"{hidden:,}", took(started))
            if left is not None and not (stoppable and self._stop.is_set()):
                db.set_meta(conn, left_key, left)
                conn.commit()

    def _judge_revealing(self, conn, root: str, ids: list[int] | None = None,
                         *, stoppable: bool = True) -> None:
        """Score pictures for people in only their underwear (media/revealing.py).

        From the vectors tagging stored, as the screenshot check reads them:
        *ids* just tagged, or the whole folder's pictures not yet judged by
        this version. Those at the household's line or over are then flagged
        explicit. Only while the explicit check is on.
        """
        if not getattr(self.cfg, "nsfw_filter", False):
            return
        try:
            scorer = revealing.scorer_for(self.ai)
        except Exception as exc:                          # noqa: BLE001
            log.warning("could not prepare the underwear check: %s", exc)
            return
        if scorer is None:
            return
        # A video by the frame its vector was made from (the middle one).
        where = "a.root=? AND a.kind IN ('picture', 'video')"
        params: list[Any] = [root]
        if ids is not None:
            if not ids:
                return
            where += f" AND a.id IN ({','.join('?' * len(ids))})"
            params += [int(i) for i in ids]
        else:
            where += " AND a.revealing_version < ?"
            params.append(revealing.VERSION)
        # The whole folder's catch-up is skipped when no row or vector has
        # moved since it last ran to the end, as the screenshot check's is.
        left = left_key = None
        if ids is None:
            left_key = f"revealing_judged:{root}"
            left = self._as_left(
                conn, db.meta_counter(conn, db.EMBEDDINGS_GENERATION_KEY),
                scorer.model_id, revealing.VERSION, revealing.line(self.cfg))
            if left is not None and db.get_meta(conn, left_key) == left:
                return
        started = time.time()
        judged = 0
        while not (stoppable and self._stop.is_set()):
            rows = conn.execute(
                "SELECT a.id, e.vector FROM assets a JOIN embeddings e "
                "ON e.asset_id=a.id AND e.model=? "
                f"WHERE {where} LIMIT ?",
                [scorer.model_id, *params, self.SCREEN_BATCH]).fetchall()
            if not rows:
                break
            vectors = np.frombuffer(b"".join(r["vector"] for r in rows), dtype=np.float32)
            scores = scorer.score(vectors)
            db.store_revealing_scores(
                conn, [(int(r["id"]), float(v)) for r, v in zip(rows, scores)])
            judged += len(rows)
            if ids is not None:
                break
        # Every score at the line, not only those just made: a lower line
        # set since flags what was scored under the old one.
        line = revealing.line(self.cfg)
        flagged = db.flag_revealing(conn, root, line, ids=ids)
        if flagged:
            # A live photo's clip and a RAW's twin go with it, now rather
            # than at the next scan: each is opened by its own id.
            self._align_pairs(conn, root)
        if ids is None:
            # And a higher line set since, or the check turned off, takes
            # back what the old line flagged (the catch-up runs again when
            # the line moves: it is in what it last ran to the end with).
            unflagged = db.unflag_revealing(conn, root, line, self._nsfw_threshold())
            if judged or flagged or unflagged:
                log.info("people in only their underwear: %s pictures judged, %s "
                         "flagged explicit, %s no longer, in %s", f"{judged:,}",
                         f"{flagged:,}", f"{unflagged:,}", took(started))
            if left is not None and not (stoppable and self._stop.is_set()):
                db.set_meta(conn, left_key, left)
                conn.commit()

    # -- place names -------------------------------------------------------
    #: Photographs named per transaction. Looking a coordinate up in the
    #: gazetteer is a dictionary lookup; committing — and rebuilding that row's
    #: entry in the search index, which a trigger on ``assets`` does row by row
    #: — is not. One commit per photograph made the writing, rather than the
    #: naming, almost the whole cost of this pass.
    PLACE_BATCH = 500

    def _name_places(self, conn, root: str) -> None:
        """Fill in where each photograph was taken, from its coordinates.

        Runs before the occasions are grouped, so a run that all happened in
        one town gets that town in its title on the same scan.

        The gazetteer is fetched the first time this runs and never again.
        If that fetch fails — no network, a moved URL — the scan carries on
        without names rather than failing over a convenience.
        """
        if not getattr(self.cfg, "place_names", False):
            return
        from ..utils import places                        # noqa: PLC0415

        try:
            self._name_places_now(conn, root, places)
        finally:
            if not self._stop.is_set():
                self._leave(conn, root, "places")

    def _leave(self, conn, root: str, kind: str) -> None:
        """Write down what a pass that ran to its end could not do (LEFT)."""
        db.set_meta(conn, LEFT.format(kind=kind, root=root), owed(conn, root, kind))
        conn.commit()

    def _name_places_now(self, conn, root: str, places) -> None:  # noqa: ANN001
        if not places.installed(self.cfg.state_dir):
            # Tried at most once a day. Offline, every scan tried again, and
            # each try could hold the rest of the scan for two minutes under
            # a message that never moved.
            tried = float(db.get_meta(conn, PLACES_TRIED, "0") or 0)
            if time.time() - tried < PLACES_RETRY_SECONDS:
                return
            db.set_meta(conn, PLACES_TRIED, str(time.time()))
            conn.commit()
            self.progress.update(status="naming",
                                 message="Fetching the place-name list…")
            try:
                places.install(self.cfg.state_dir)
            except Exception as exc:  # noqa: BLE001 - offline, or a moved file
                log.warning("could not fetch the place-name list: %s", exc)
                return

        book = places.gazetteer(self.cfg.state_dir)
        if book is None:
            return

        rows = conn.execute(
            "SELECT id, gps_lat, gps_lon FROM assets "
            "WHERE root=? AND trashed=0 AND gps_lat IS NOT NULL "
            "AND gps_lon IS NOT NULL AND place_version < ? ORDER BY id",
            (root, places.PLACE_VERSION),
        ).fetchall()
        if not rows:
            return

        self.progress.update(
            status="naming", tag_total=len(rows), tagged=0,
            message=f"Naming where {len(rows):,} photographs were taken…")
        log.info("naming where %s photographs with coordinates were taken",
                 f"{len(rows):,}")
        named = 0
        placed: list[tuple[Any, ...]] = []
        stamped: list[tuple[Any, ...]] = []

        def flush() -> None:
            if not placed and not stamped:
                return
            with db._write_lock:
                if placed:
                    conn.executemany(
                        "UPDATE assets SET city=?, country=?, place_version=? "
                        "WHERE id=?", placed)
                if stamped:
                    # Stamped, but their city left as it was: a gazetteer with
                    # nothing to say about a coordinate is not evidence that a
                    # name already stored against it is wrong.
                    conn.executemany(
                        "UPDATE assets SET place_version=? WHERE id=?", stamped)
                conn.commit()
            self.progress.bump(tagged=len(placed) + len(stamped))
            placed.clear()
            stamped.clear()

        for row in rows:
            if self._stop.is_set():
                break
            found = book.nearest(float(row["gps_lat"]), float(row["gps_lon"]),
                                 max_km=float(self.cfg.place_max_km))
            if found:
                # Only the name: the distance was how it was chosen, not
                # something anybody needs to see afterwards.
                placed.append((found["city"], found["country"],
                               places.PLACE_VERSION, int(row["id"])))
                named += 1
            else:
                stamped.append((places.PLACE_VERSION, int(row["id"])))
            if len(placed) + len(stamped) >= self.PLACE_BATCH:
                # Whatever a stopped scan had already named is kept, so the
                # next one starts from there rather than doing it again.
                flush()
                self._notify({"phase": "naming"})
        flush()
        log.info("named %d of %d photographs that carry coordinates",
                 named, len(rows))

    # -- text in pictures --------------------------------------------------
    def _read_text(self, conn, root: str) -> None:
        """Only the text half of :meth:`_derive`: the words in photographs,
        read from their largest thumbnail and put in the search index."""
        self._derive(conn, root, only="text")

    def _draw_audio_art(self, conn, root: str) -> None:
        """A picture for every sound file that has none yet.

        New files get theirs as they are indexed. This is for the ones indexed
        before sound files had pictures, and for any whose picture has gone.
        Whether one is done is whether its picture is on disk, so there is
        nothing to record: once drawn, a file is not read again. A file on a
        drive that is not plugged in waits for it, rather than being given a
        lesser tile for good.
        """
        rows = conn.execute(
            "SELECT id, rel_path, thumb, duration FROM assets "
            "WHERE root=? AND kind='audio' AND trashed=0 ORDER BY id", (root,),
        ).fetchall()
        sizes, fmt = self.cfg.thumb_sizes, self.cfg.thumb_format
        todo = []
        for row in rows:
            base = row["thumb"] or media.thumb_name(root, row["rel_path"], self.cfg.state_dir)
            if not (self.cfg.thumbs_dir / media.thumb_file(base, max(sizes), fmt)).is_file():
                todo.append((row, base))
        if not todo:
            return
        # On worker processes: each draws its pictures and writes their
        # thumbnails, and what is stored is written in groups. Taking turns as
        # indexing, not analysis: it is making thumbnails, a third of a second
        # a file, and in the overnight mode analysis waits for 23:00.
        self._engine_run(
            conn, root, jobs.Context(cfg=self.cfg, root=root), ["covers"],
            status="covers", turn="index", name="pictures for sound files",
            says=lambda total, size: (f"Drawing pictures for {total:,} sound files "
                                      f"on {size} processes…"))

    # -- video keyframes ---------------------------------------------------
    #: Where in a clip to look, as fractions of its length. Never the very
    #: first or last moment: those are lens caps, fades and black frames far
    #: more often than they are the subject.
    KEYFRAME_POINTS = (0.1, 0.3, 0.5, 0.7, 0.9)

    def _tag_video_keyframes(self, conn, root: str) -> None:
        """Describe a video by several moments instead of its poster frame.

        A holiday clip is a beach, then a restaurant, then a car park. One
        frame at the one-second mark describes none of them, and searching
        for "beach" would miss the video of the beach.

        Cheap in the tier that has no model — the light engine reads
        composition and colour off each frame just the same — and it needs no
        dependency the poster frame did not already need.
        """
        if self.ai is None or not self.cfg.ai_enabled or not self._reads_clips():
            return
        wanted = int(getattr(self.cfg, "video_keyframes", 0) or 0)
        explicit = self._checks_clips()

        # Clips written off for a reason that has since stopped being true.
        #
        # A video indexed on a machine with no ffmpeg has no duration, and this
        # pass used to read that as "nothing to sample here" and stamp it done
        # for ever. Installing ffmpeg afterwards did not rescue it: duration is
        # written when a file is *indexed*, and a file whose size and mtime have
        # not moved is never indexed again. So the stamp is lifted from the ones
        # that were never actually described — they have no duration to this
        # day — and they get another go below, where the probe is retried.
        #
        # Once per decoder, though, not once per scan. A clip that the probe
        # below still cannot read is stamped again, and lifting that stamp
        # every scan re-probed the same 46 broken files every ninety seconds —
        # reads that, until the watcher learned to ignore them, set off the
        # next scan too.
        decoder = "ffmpeg" if media.FFMPEG else ("opencv" if media.cv2 is not None else "")
        lifted_key = f"keyframe_lift:{root}"
        if decoder and db.get_meta(conn, lifted_key, "") != decoder:
            with db._write_lock:
                conn.execute(
                    "UPDATE assets SET keyframe_version=0 "
                    "WHERE root=? AND kind='video' AND trashed=0 "
                    "AND keyframe_version>0 AND COALESCE(duration,0)<=0",
                    (root,),
                )
                db.set_meta(conn, lifted_key, decoder)
                conn.commit()

        points = self.KEYFRAME_POINTS[:wanted] if wanted >= 2 else ()
        self._keyframes_on_engine(conn, root, points, explicit)

    def _checks_clips(self) -> bool:
        """Whether clips are read for the explicit check: the check is on, and
        the engine is one that gives a score (the light engine gives none)."""
        return bool(self.cfg.nsfw_filter and getattr(self.ai, "semantic", False))

    def _reads_clips(self) -> bool:
        """Whether the clip pass has anything to do: moments to describe
        (``video_keyframes`` of two or more), or the explicit check. Turning
        the moments down to one leaves explicit clips to be caught all the
        same; that is the half of this pass a household cannot do without."""
        return (int(getattr(self.cfg, "video_keyframes", 0) or 0) >= 2
                or self._checks_clips())

    def _keyframes_on_engine(self, conn, root: str, points: tuple[float, ...],
                             explicit: bool = False) -> None:
        """Describe the owed videos on the job engine: each clip's moments
        are read on a worker process (ffmpeg's probe and decodes, or
        OpenCV's, which in 1.x could take the server down with a damaged
        clip), the image model describes them here, where it is, and the
        answers are written in groups. A stop or a restart carries on from
        the clip it reached."""
        ctx = jobs.Context(cfg=self.cfg, root=root, keyframe_points=tuple(points),
                           keyframe_explicit=explicit, describe_clip=self._describe_clip)
        self._engine_run(
            conn, root, ctx, ["keyframes"], status="videos", turn="analysis",
            name="videos",
            says=lambda total, size: f"Describing {total:,} videos on {size} processes…",
            # The console's switch takes effect now, as in the 1.x pass.
            off=lambda: not self._reads_clips())

    KEYFRAME_SIDE = KEYFRAME_SIDE

    def _describe_clip(self, jpegs: list[bytes]) -> dict[str, Any]:
        """What the image model makes of a clip's moments, given as JPEGs:
        the fields to store, its ``embedding`` and the ``model_id`` that made it."""
        with tempfile.TemporaryDirectory(prefix="ninaivu-keyframes-") as work:
            frames: list[Path] = []
            for index, data in enumerate(jpegs):
                path = Path(work) / f"{index}.jpg"
                path.write_bytes(data)
                frames.append(path)
            results = self.ai.analyse(frames)
        fields = self._merge_keyframes(results)
        fields["model_id"] = self.ai.model_id
        return fields

    def _merge_keyframes(self, results: list[dict]) -> dict[str, Any]:
        """Fold several frames' verdicts into one description of the clip.

        Tags are unioned and ordered by how many moments agreed, so a subject
        that persists outranks one that flickered past in a single frame.

        The explicit-content score is the *worst* moment, not the average. A
        clip that is unobjectionable for thirty seconds and not for one is
        still a clip a household would want caught, and an average would bury
        exactly that.
        """
        counts: dict[str, int] = {}
        order: list[str] = []
        worst = None
        caption = None
        embedding = None

        for index, result in enumerate(results):
            for tag in result.get("tags") or []:
                if tag not in counts:
                    order.append(tag)
                counts[tag] = counts.get(tag, 0) + 1
            score = result.get("nsfw_score")
            if score is not None:
                worst = score if worst is None else max(worst, score)
            # The middle of a clip represents it better than either end, so
            # its caption and its vector are the ones kept for search.
            if index == len(results) // 2:
                caption = result.get("caption") or caption
                embedding = result.get("embedding")

        ranked = sorted(order, key=lambda t: (-counts[t], order.index(t)))
        fields: dict[str, Any] = {"ai_version": AI_VERSION}
        if ranked:
            fields["tags"] = ranked[:self.cfg.max_tags]
        if caption:
            fields["caption"] = caption
        if self.cfg.nsfw_filter and worst is not None:
            fields["nsfw_score"] = worst
            fields["nsfw"] = int(worst >= self._nsfw_threshold())
        if embedding is not None:
            fields["embedding"] = embedding
        return fields

    # -- faces ------------------------------------------------------------
    def _find_faces(self, conn, root: str) -> None:
        """Only the faces half of :meth:`_derive`: find them, then group
        them into people."""
        self._derive(conn, root, only="faces")

    def _derive(self, conn, root: str, only: str | None = None) -> None:
        """Read text and find faces on the job engine (ninaivu/engine).

        One list of small tasks on worker processes: the two run side by
        side on every core instead of one after the other, what is found is
        written in groups, and a stop or a restart carries on from the task
        it reached. Text is read from each photograph's largest thumbnail; a
        hidden photograph is never read. Grouping the faces into people is
        worked out on a worker process too, and written here
        (:meth:`_plan_faces_on_a_worker`). *only*: ``"text"`` or ``"faces"``.
        """
        cfg = self.cfg
        kinds: list[str] = []
        ctx = jobs.Context(cfg=cfg, root=root)
        if getattr(cfg, "ocr_enabled", False) and only in (None, "text"):
            from . import ocr as ocr_mod                  # noqa: PLC0415
            if ocr_mod.available():
                kinds.append("text")
            else:
                log.info("text reading is on, but the reader is not installed")
                self._leave(conn, root, "text")
        indexer = None
        if getattr(cfg, "faces_enabled", False) and only in (None, "faces"):
            indexer = self._face_indexer()
            if indexer is not None and indexer.engine.available:
                kinds.append("faces")
                ctx.faces_state = str(indexer.engine.state_dir)
            else:
                indexer = None
                self._leave(conn, root, "faces")
        owed_key = f"faces_ungrouped:{root}"
        if kinds:
            def faces_owed(owed: dict[str, int]) -> None:
                if owed.get("faces"):
                    db.set_meta(conn, owed_key, "1")
                    conn.commit()

            says = {"text": "reading text", "faces": "finding faces"}
            report = self._engine_run(
                conn, root, ctx, kinds,
                status="reading" if "text" in kinds else "faces",
                says=lambda total, size: (
                    f"{' and '.join(says[k] for k in kinds).capitalize()} in "
                    f"{total:,} photographs on {size} processes…"),
                turn="analysis",
                # The console's switches, honoured now, as the 1.x passes do.
                off=lambda: (("text" in kinds and not getattr(cfg, "ocr_enabled", False))
                             or ("faces" in kinds and not getattr(cfg, "faces_enabled", False))),
                on_owed=faces_owed, name="text and faces")
            if not self._ran_through(report):
                return
            for kind in kinds:
                self._leave(conn, root, kind)
        if indexer is not None and db.get_meta(conn, owed_key) == "1" \
                and not self._stop.is_set():
            # A few hundred faces are grouped here sooner than a worker
            # process starts.
            many = conn.execute("SELECT COUNT(*) FROM faces").fetchone()[0] \
                >= FACES_ON_A_WORKER_FROM
            try:
                if indexer.regroup(conn, root, should_stop=self._stop.is_set,
                                   planner=self._plan_faces_on_a_worker if many else None
                                   ).get("stopped"):
                    return
            except Exception:  # noqa: BLE001
                log.exception("grouping faces in %s failed", root)
                self.progress.bump(errors=1)
                return
            db.set_meta(conn, owed_key, "0")
            conn.commit()
            self._notify({"phase": "faces-grouped"})

    def _jobs(self) -> "jobs.JobEngine":
        """This scanner's job engine: its task list, opened once."""
        with self._engine_lock:
            engine = getattr(self, "_job_engine", None)
            if engine is None:
                engine = self._job_engine = jobs.JobEngine(self.cfg)
            return engine

    def _ran_through(self, report: "jobs.RunReport | None") -> bool:
        """Whether an engine run worked through all it was given."""
        return (report is not None and not report.stopped and not report.gone
                and not self._stop.is_set())

    def _engine_run(self, conn, root: str, ctx: "jobs.Context", kinds: list[str], *,
                    status: str, says: Callable[[int, int], str], turn: str | None,
                    off: Callable[[], bool] = lambda: False,
                    on_owed: Callable[[dict[str, int]], None] | None = None,
                    name: str = "") -> "jobs.RunReport | None":
        """Fill and work through *kinds* on the job engine, showing it as
        *status* with *says(total, processes)*, taking turns as *turn* (None:
        not at all) and stopping with the scan or when *off* says so.

        Returns the run's report (an empty one when nothing was owed), or
        None when the engine failed: as a 1.x pass failing, the library is
        indexed, and what was owed is carried on at the next scan.
        """
        engine = self._jobs()
        owed = engine.fill(conn, root, kinds)
        if on_owed is not None:
            on_owed(owed)
        total = sum(owed.values())
        if not total:
            return jobs.RunReport()
        # The turn first, then the workers: a pass that waits for the daily
        # catch-up or the night waited with a process per core started, about
        # 350 MB each, all day.
        if turn and not self._take_turn(turn):
            return jobs.RunReport(stopped=True)
        # Text and faces on a side thread while the main thread runs video
        # moments and fingerprints were two full pools, 40 processes on 20
        # cores (audit C-16): a second run takes what the first left, and
        # never less than one.
        with self._processes_lock:
            size = max(1, min(jobs.processes_for(self.cfg) - self._processes_held, total))
            self._processes_held += size
        share = {"size": size}

        def grow(current: int) -> int:
            """More of the budget for this run, as the other gives it back
            (audit D-22): at least half as many again, or all it can use."""
            with self._processes_lock:
                budget = jobs.processes_for(self.cfg)
                room = min(budget - self._processes_held, min(budget, total) - share["size"])
                if room <= 0 or (room < max(2, share["size"] // 2)
                                 and share["size"] + room < min(budget, total)):
                    return share["size"]
                self._processes_held += room
                share["size"] += room
            from ..utils import resources                 # noqa: PLC0415
            ctx.ocr_threads = max(1, resources.compute_threads() // share["size"])
            return share["size"]

        try:
            return self._engine_run_with(conn, root, ctx, kinds, engine, total, size,
                                         status=status, says=says, turn=turn, off=off,
                                         name=name, grow=grow)
        finally:
            with self._processes_lock:
                self._processes_held -= share["size"]

    def _engine_run_with(self, conn, root: str, ctx: "jobs.Context", kinds: list[str],  # noqa: ANN001
                         engine: "jobs.JobEngine", total: int, size: int, *, status: str,
                         says: Callable[[int, int], str], turn: str | None,
                         off: Callable[[], bool], name: str,
                         grow: Callable[[int], int] | None = None) -> "jobs.RunReport | None":
        from ..utils import resources                     # noqa: PLC0415
        pool = jobs.worker_pool(self.cfg, total, size, kinds)
        ctx.ocr_threads = max(1, resources.compute_threads() // pool.size)
        self.progress.update(status=status, tag_total=total, tagged=0,
                             message=says(total, pool.size))
        phase = status

        def on_progress(done: int, all_: int, _report) -> None:  # noqa: ANN001
            self.progress.update(tagged=min(done, all_), tag_total=all_)
            self._notify({"phase": phase})

        started = time.time()
        try:
            report = engine.run(
                conn, ctx, kinds, should_stop=lambda: self._stop.is_set() or off(),
                take_turn=(lambda: self._take_turn(turn)) if turn else (lambda: True),
                holding=(lambda: self._held_now(turn)) if turn else None,
                grow=grow, room=self._room(turn), on_progress=on_progress, pool=pool,
                fill=False)
        except Exception:  # noqa: BLE001
            log.exception("the job engine failed on %s", root)
            self.progress.bump(errors=1)
            return None
        finally:
            pool.shutdown(wait=False)
        log.info("%s on the job engine in %s took %s", name or ", ".join(kinds),
                 root, took(started))
        return report

    def _plan_faces_on_a_worker(self, roots, should_stop: Callable[[], bool]) -> dict[str, Any]:  # noqa: ANN001
        """Work out how the faces group into people on a worker process.

        Matching every loose face against every named person, then grouping
        what is left, is minutes of Python on a large library, and in the
        server it shared one interpreter with every gallery request. Here it
        has a process of its own; what it worked out is written by the
        server. A stop ends the worker at once. A worker that dies is not
        tried again there: the grouping is worked out here instead, as 1.x.
        """
        from concurrent.futures import TimeoutError as Waited  # noqa: PLC0415
        from .faceindex import _Stopped, plan_regroup     # noqa: PLC0415
        if should_stop():
            raise _Stopped
        pool = jobs.WorkerPool(1, jobs.server_setup(self.cfg))
        try:
            future = pool.submit(jobs.work.plan_faces, str(self.cfg.db_path), roots,
                                 getattr(self.cfg, "face_model", "sface"))
            while True:
                try:
                    return future.result(timeout=0.25)
                except Waited:
                    if should_stop():
                        pool.terminate()
                        raise _Stopped from None
                except jobs.BrokenProcessPool:
                    log.warning("the worker grouping faces stopped; grouping them here")
                    break
        finally:
            pool.shutdown(wait=False)
        conn = db.ready_connection(self.cfg.db_path)
        from ..models.faces import engine as faces_mod                  # noqa: PLC0415
        from .faceindex import face_model                 # noqa: PLC0415
        return plan_regroup(conn, roots, should_stop,
                            model_id=faces_mod.model_id_for(face_model(self.cfg)))

    def _face_indexer(self):
        indexer = getattr(self, "_faces", None)
        if indexer is not None and not getattr(indexer, "is_current", lambda: True)():
            indexer = None           # the face model was changed in the console
        if indexer is None:
            try:
                from .faceindex import FaceIndexer  # noqa: PLC0415
                indexer = FaceIndexer(self.cfg)
            except Exception as exc:  # noqa: BLE001
                log.warning("faces cannot be found on this machine: %s", exc)
                return None
            self._faces = indexer
        return indexer

    # -- watcher ----------------------------------------------------------
    def _start_watch(self, root: Path) -> None:
        if not self.cfg.watch:
            return
        with self._watch_lock:
            if str(root) in self._observers:
                return
            self._start_watch_locked(root)

    def _start_watch_locked(self, root: Path) -> None:
        try:
            from watchdog.observers import Observer
            from watchdog.events import FileSystemEventHandler
        except Exception:
            return

        scanner = self

        class Handler(FileSystemEventHandler):
            def on_any_event(self, event) -> None:  # noqa: ANN001
                if not _worth_a_rescan(event):
                    return
                folders = scanner._changed_folders(root, event)
                if folders:
                    scanner._schedule_rescan(root, folders=folders)

        try:
            observer = Observer()
            observer.schedule(Handler(), str(root), recursive=True)
            observer.daemon = True
            observer.start()
            observer.ninaivu_started = time.monotonic()
            self._observers[str(root)] = observer
        except Exception as exc:
            # Not fatal, but not nothing: a library that quietly fails on a
            # thousand photographs looks exactly like one that read them.
            log.warning("not watching %s for new files; they appear after the next scan: %s", root, exc)

    def _changed_folders(self, root: Path, event) -> set[str | None]:  # noqa: ANN001
        """The folders of *root* a watcher event says changed.

        A file's own folder, for a photograph or video arriving, changing or
        going. A folder created, or moved in, is read itself — its files come
        with it and, on Linux and often on a Mac, with no event of their own,
        so a folder of photographs dragged into the library used to wait for
        somebody to press Rescan. A folder deleted or moved away is settled
        from the folder it was in. ``None`` stands for the library folder
        itself. Changes inside the folders a scan steps over (the bin, caches)
        and, unless hidden files are indexed, inside hidden ones, are not
        changes to the library: moving a photograph to the bin used to start
        a walk of the whole library for the copy that landed in ``_deleted``.
        """
        kind = getattr(event, "event_type", "")
        is_dir = bool(getattr(event, "is_directory", False))
        if is_dir and kind not in ("created", "moved", "deleted"):
            return set()
        changed: set[str | None] = set()
        for which, path in (("src", getattr(event, "src_path", "")),
                            ("dest", getattr(event, "dest_path", ""))):
            if not path:
                continue
            path = os.fsdecode(path)
            if not is_dir and media_kind(path) == "unknown":
                continue
            rel = _relative_folder(root, path)
            if rel is None or rel == "":
                continue
            parts = rel.split("/")
            if any(part in self.cfg.ignore_dirs for part in parts):
                continue
            if not self.cfg.index_hidden and any(part.startswith(".") for part in parts):
                continue
            # The folder to read: a folder that arrived is read itself, and
            # anything else from the folder it is (or was) in.
            if is_dir and (kind == "created" or which == "dest"):
                folder = rel
            else:
                folder = rel.rsplit("/", 1)[0] if "/" in rel else ""
            changed.add(folder or None)
        return changed

    def _take_changes(self, root: Path) -> set[str] | None:
        """What the watcher saw change in *root*, forgetting it: a set of
        folders, or ``None`` for the whole library folder."""
        with self._timer_lock:
            return self._watch_changes.pop(str(root), None)

    def _schedule_rescan(self, root: Path, delay: float | None = None, *,
                         folders: Iterable[str | None] | None = None) -> None:
        """Start the quiet period again after a change the watcher noticed.

        *folders* are where it noticed it (see :meth:`_changed_folders`); none
        given, or ``None`` among them, is the whole library folder.
        """
        with self._timer_lock:
            key = str(root)
            seen = self._watch_changes.get(key, set()) if key in self._watch_timers else set()
            if seen is not None:
                folders = list(folders) if folders is not None else [None]
                if None in folders:
                    seen = None
                else:
                    seen = seen | set(folders)
                    if len(seen) > SCOPE_MAX_FOLDERS:
                        seen = None
            self._watch_changes[key] = seen
            waiting = self._watch_timers.pop(key, None)
            if waiting is not None:
                waiting.cancel()
            timer = threading.Timer(self.cfg.watch_debounce if delay is None else delay,
                                    lambda: self._rescan_quiet(root, self._take_changes(root)))
            timer.daemon = True
            self._watch_timers[str(root)] = timer
            timer.start()

    def _cancel_rescans(self) -> None:
        """Drop the quiet-period timers that have not fired yet.

        A timer outlives the watcher that scheduled it, and a couple of seconds
        later starts exactly the scan that stopping the watcher was there to
        prevent. That is how a consolidation came to share the disk — and the
        processor — with the indexer it had just stood down: the archive's own
        writes into the library had armed a timer, and it fired one second after
        the deferral.
        """
        with self._timer_lock:
            for timer in self._watch_timers.values():
                timer.cancel()
            self._watch_timers.clear()
            self._watch_changes.clear()

    def _stop_watch(self) -> None:
        """Stop every watcher, and wait for each to finish stopping.

        On macOS a watcher is an FSEvents stream run by a native thread, and
        a stop could take the whole process down (a segmentation fault in
        watchdog's ``on_thread_stop``) when it came while that thread was
        still starting, or while another thread was starting a watcher for
        the same folder. So: one lock for starting and stopping; a watcher
        younger than WATCH_SETTLE_SECONDS is given that long before it is
        stopped; and each is joined, so nothing is still tearing down after
        the scanner says it has stopped.
        """
        self._cancel_rescans()
        with self._watch_lock:
            observers, self._observers = self._observers, {}
            for observer in observers.values():
                started = getattr(observer, "ninaivu_started", None)
                if started is not None:
                    young = WATCH_SETTLE_SECONDS - (time.monotonic() - started)
                    if young > 0:
                        time.sleep(young)
                try:
                    observer.stop()
                except Exception as exc:
                    # Not fatal, but not nothing: a library that quietly fails on a
                    # thousand photographs looks exactly like one that read them.
                    log.debug("%s: %s", __name__, exc)
            for observer in observers.values():
                if observer is threading.current_thread():
                    continue
                try:
                    observer.join(timeout=STOP_WAIT_SECONDS)
                except Exception as exc:                     # noqa: BLE001
                    log.debug("%s: %s", __name__, exc)

    def _rescan_quiet(self, root: Path, folders: Iterable[str] | None = None) -> None:
        """Scan what the watcher saw change: *folders* of *root*, or all of it.

        Reading only the folders that changed is what makes a photograph
        arriving from a phone, an approval or a copy in the Finder show up in
        seconds: each one used to start a walk of the whole library folder,
        200,000 files on the Mac mini, and stop whatever analysis was under
        way for it.
        """
        if self.closed:
            return
        scopes: Scopes = {}
        if folders:
            folders = frozenset(folders)
            if "" not in folders and len(folders) <= SCOPE_MAX_FOLDERS:
                scopes = {root: folders}
        with self._lock:
            # Under the lock the thread is started with, as in start(): a
            # defer() between the check and the start would otherwise find
            # nothing to stop, and this rescan would run on regardless.
            held_by = self.deferred
            if held_by:
                # Something else has the disk, and this is the watcher noticing
                # *its* writes — a consolidation copying into the library.
                # Indexing them now would put the indexer back on the drive
                # being written to and the processor being hashed on, and
                # nothing would stand it down again: whatever deferred it has
                # already done so once. Queue it the way :meth:`start` does, so
                # the work happens when the disk is free.
                queued = (self._defer_pending is not None
                          and root in self._defer_pending[0])
                self._defer_pending = self._merge_pending([root], False, scopes)
                self._queued_requests += 1
                # Said once. A consolidation writes all day, and this line
                # every few seconds was most of the log while one ran.
                (log.debug if queued else log.info)(
                    "the watcher saw changes under %s while %s — queued rather "
                    "than started", root, held_by)
                return
            if self.running:
                # Not dropped: the walk may already be past the folder that
                # changed. Queued behind the running scan, as start() does —
                # and an analysis waiting for its turn (all day, in overnight
                # mode) is stood down for it: it used to be asked again every
                # half minute until the analysis ended, so files copied in
                # during the day were not indexed until the night was over.
                self._queue_after([root], False, scopes)
                self._queued_requests += 1
                status = self.progress.snapshot().get("status")
                if status not in HAND_OVER_AFTER:
                    self._stop.set()
                return
            self._begin([root], False, scopes, name="mv-rescan")

    def _merge_pending(self, roots: list[Path], full: bool,
                       scopes: Scopes | None = None) -> tuple[list[Path], bool]:
        """Fold another request into the queued one. Called holding ``_lock``.

        Returns the queued roots and full flag; the folders they want read are
        kept in ``_defer_scopes`` alongside.
        """
        scopes = scopes or {}
        if self._defer_pending is None:
            self._defer_scopes = {r: s for r, s in scopes.items() if r in roots}
            return list(roots), full
        queued, queued_full = self._defer_pending
        self._defer_scopes = _merge_scopes((queued, self._defer_scopes), (roots, scopes))
        merged = list(queued)
        merged += [r for r in roots if r not in merged]
        return merged, queued_full or full

    # -- listeners --------------------------------------------------------
    def add_listener(self, fn: Callable[[dict[str, Any]], None]) -> None:
        self._listeners.append(fn)

    def remove_listener(self, fn: Callable[[dict[str, Any]], None]) -> None:
        if fn in self._listeners:
            self._listeners.remove(fn)

    def _notify(self, payload: dict[str, Any]) -> None:
        """Tell the listeners where the scan has got to.

        A scan that has been asked to stop has nothing to announce. It used
        to: `stop()` sets an event, and a walk between two batches carries on
        to the end of whatever it was doing and announces that — so a scanner
        somebody had already stopped went on pushing phases into an event
        stream that had outlived it. That is how a progress-stream test came
        to fail in a full suite and pass on its own: a previous test's
        scanner, stopped but not silent.

        `done` is the exception, and deliberately: a scan that finished is
        allowed to say so even if the stop arrived while it was finishing.
        """
        if self._stop.is_set() and payload.get("phase") not in ("done", "paused"):
            return
        for fn in list(self._listeners):
            try:
                fn({**payload, **self.progress.snapshot()})
            except Exception as exc:
                # Not fatal, but not nothing: a library that quietly fails on a
                # thousand photographs looks exactly like one that read them.
                log.debug("%s: %s", __name__, exc)
