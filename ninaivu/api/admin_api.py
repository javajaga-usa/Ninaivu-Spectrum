"""Endpoints that exist only on the admin console (port 3000).

Nothing here is mounted on the family app, so these paths are not merely
forbidden there — they are absent. A 404 on the home port is the correct
answer, and it is the one the router gives.
"""

from __future__ import annotations

import logging
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

from flask import Blueprint, abort, current_app, g, has_app_context, jsonify, request, send_file

from .. import COPYRIGHT, LICENCE, __version__
from ..server import auth, features
from ..storage import db, nested_roots
from ..media import media
from ..media.scanner import Scanner
from ..server.config import BROWSER_NATIVE, Config, clean_home_name, house_name
from ..utils import proxies
from ..server.auth import ROLE_LABELS, VIS_NAMES, current_user, require_admin
from ._body import folder_text, json_body, json_object
from ..words import refusal, said


def _components():
    from ..media import components                            # noqa: PLC0415
    return components

log = logging.getLogger(__name__)

admin_bp = Blueprint("admin", __name__)

#: What the console's switch turns the keyframe pass back on to, and the most
#: moments it can be asked for. Both come from the scanner rather than being
#: written down again here: it samples KEYFRAME_POINTS, and a number larger
#: than it has points for would quietly sample that many anyway.
KEYFRAME_POINTS = Scanner.KEYFRAME_POINTS
DEFAULT_VIDEO_KEYFRAMES = Config.video_keyframes

#: Passes a scan can make that a household can turn on and off from the
#: console. All three are off by default and none of them had a switch — only a
#: start-up flag, or config.json by hand — so on the library they were found
#: on, 21,887 photographs with coordinates had never been named and a text
#: reader that had just been installed was never going to be asked to read.
SCAN_PASSES = ("place_names", "ocr_enabled", "faces_enabled")


def _cfg():
    return current_app.config["MV_CONFIG"]


def _conn():
    return db.connect(_cfg().db_path)


def _scanner():
    return current_app.config["MV_SCANNER"]


@admin_bp.get("/api/admin/about")
@require_admin
def about_this_copy():
    """What the About box of the console says: which version this is, where it
    runs and where its folders are, and which AI models are on this computer.

    Everything is read from what Ninaivu already knows; nothing is looked up
    or sent anywhere.
    """
    import platform

    from ..media import model_catalog

    cfg = _cfg()
    models = []
    for model_id, entry in model_catalog.MODELS.items():
        try:
            if not model_catalog.installed(model_id):
                continue
        except Exception:                           # a model must never break this page
            continue
        models.append({"id": model_id, "label": entry.get("label"),
                       "licence": entry.get("licence", "")})
    return jsonify({
        "name": "Ninaivu", "version": __version__, "copyright": COPYRIGHT, "licence": LICENCE,
        "python": platform.python_version(),
        "system": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "state_dir": str(cfg.state_dir),
        "libraries": [str(p) for p in cfg.libraries],
        "models": models,
        "notices": "docs/THIRD_PARTY_NOTICES.md",
    })


@admin_bp.get("/api/admin/date-policy")
@require_admin
def date_policy_get():
    from ..server import date_policy
    return jsonify(date_policy.read(_conn()))


@admin_bp.get("/api/admin/library/relocation")
@require_admin
def library_relocation_get():
    """Library folders that went missing and were found elsewhere by their
    id, waiting for an administrator to say which folder is the library (a
    backup copy carries the same id). See storage/library_id.py."""
    from ..storage import library_id                         # noqa: PLC0415
    return jsonify({"pending": library_id.pending_relocations(_cfg().state_dir)})


@admin_bp.post("/api/admin/library/relocation")
@require_admin
def library_relocation_confirm():
    """``{"old": missing folder, "new": one of the folders found}``. The move
    is made at the next start, when the index can be moved safely."""
    from ..storage import library_id                         # noqa: PLC0415
    data = json_object()
    old, new = data.get("old"), data.get("new")
    if not isinstance(old, str) or not isinstance(new, str):
        return jsonify({"error": "Give the missing folder and the folder to use."}), 400
    if not library_id.confirm_relocation(_cfg().state_dir, old, new):
        return jsonify({"error": "That folder was not one of those found for the library."}), 400
    auth.audit(_conn(), current_user().id, "library_relocation", f"{old} -> {new}")
    return jsonify({"ok": True, "restart_needed": True})


@admin_bp.get("/api/admin/settings/all")
@require_admin
def settings_all():
    """Every setting, in its group, with its meaning and default: the
    console's Advanced page. See server/settings_groups.py."""
    from ..server import settings_groups                     # noqa: PLC0415
    return jsonify(settings_groups.describe(_cfg()))


@admin_bp.post("/api/admin/settings/all")
@require_admin
def settings_all_change():
    """Change any setting by name. Checked before anything is written, so a
    request with one bad value changes nothing at all. Settings that describe
    how this process was started are refused: they are set on the command
    line or in the environment, and this would only pretend to change them."""
    from ..server import settings_groups                     # noqa: PLC0415
    cfg = _cfg()
    data = json_object()
    changes = data.get("settings") if isinstance(data.get("settings"), dict) else data
    try:
        changed = settings_groups.apply(cfg, changes)
    except settings_groups.BadValue as exc:
        return jsonify({"error": str(exc)}), 400
    if changed:
        cfg.save()
        auth.audit(_conn(), current_user().id, "settings", ", ".join(changed))
        # What the dedicated pages do after the same change.
        if any(name.startswith(("notify_", "digest_")) for name in changed):
            current_app.config["MV_NOTIFY"] = None          # rebuilt on next use
        if "hide_screens" in changed:
            threading.Thread(target=_scanner().apply_screen_rule,
                             name="ninaivu-screens", daemon=True).start()
        if "digest_enabled" in changed and (keeper := _digest_keeper()) is not None:
            # As the digest page does: on now, not at the next restart.
            keeper.start() if cfg.digest_enabled else keeper.stop(timeout=1.0)
        if set(changed) & {"cloud_kinds", "cloud_max_mb", "cloud_approval_mb",
                           "cloud_skip_folders", "cloud_skip_words"}:
            # As Cloud backup's page does: set aside what the rules now hold, and
            # release what they no longer do, now rather than file by file.
            current_app.config["MV_SERVICES"].cloud.apply_rules()
        if "backup_every_hours" in changed and (
                backups := current_app.config.get("MV_BACKUPS")) is not None:
            # Off to on: the keeper never started its loop, so start it now
            # (a no-op when it is running; it reads the interval each round).
            backups.start()
        if "change_journal" in changed:
            # The journal's triggers go in or come out now: nothing that
            # changes from here on is missed, or written down once it is off.
            from ..storage import journal                       # noqa: PLC0415
            journal.switch(_conn(), journal.enabled(cfg))
        if "face_model" in changed:
            # The other recogniser's embeddings are not comparable: every
            # photograph is looked at again by the new pair at the next scan
            # (names already confirmed are kept by position).
            db.reset_face_pass(_conn())
            # And the kept indexers go, so the next scan and the Faces page
            # build the chosen pair rather than carry on with the old one.
            current_app.config.pop("MV_FACES", None)
            if (scanner := current_app.config.get("MV_SCANNER")) is not None:
                scanner._faces = None                           # noqa: SLF001
        if {"ai_runtime", "speech_languages"} & set(changed):
            services = current_app.config["MV_SERVICES"]
            if features.on(cfg, "ai_runtime"):
                # On now: the voice stories and the photographs are looked at
                # straight away.
                services.transcriber.wake()
                services.describer.wake()
            else:
                # Off: the model process and its memory go now, not when idle.
                services.close_model_host()
    restart = set(changed) & RESTART_SETTINGS
    if "ai_runtime" in changed and _search_engine_changes(cfg):
        # Search is the one part of the engine chosen at start-up: the image
        # model is loaded then, on PyTorch or in the engine.
        restart.add("ai_runtime")
    return jsonify({"ok": True, "changed": changed, "restart": sorted(restart)})


def _search_engine_changes(cfg) -> bool:  # noqa: ANN001
    """Whether switching the on-device engine moves search to another engine
    at the next start: on and ready while another engine runs, or off while
    the engine's is running."""
    from .. import ai                                    # noqa: PLC0415
    running = getattr(ai.get_engine(), "name", "")
    try:
        ready = ai.onnx_search_ready(cfg)
    except Exception:                                    # noqa: BLE001
        ready = False
    return running in ("clip", "onnx") and (running == "onnx") != ready


#: Settings a running server does not pick up until it starts again.
RESTART_SETTINGS = frozenset({
    "workers", "thumb_sizes", "thumb_format", "network_access", "tailnet_https",
    "ai_engine", "clip_model", "clip_pretrained", "ai_gpu", "ai_image_device", "ai_models_dir",
    "extensions", "proxy_cache_mb", "hardware_tier", "ai_enabled", "allowed_hosts",
    # Read when the console's address is chosen at start-up (__main__.py).
    "console_on_network",
})


def _image_model_state() -> dict[str, Any]:
    from ..media import components                            # noqa: PLC0415
    try:
        described = components.describe("image-model")
    except Exception:                                           # noqa: BLE001
        return {"present": False, "installing": False}
    return {"present": bool(described.get("present")),
            "installing": bool(described.get("installing"))}


@admin_bp.get("/api/admin/first-day")
@require_admin
def first_day():
    """Where the first-day walk-through stands, so the console knows whether
    to open it and what each step can already tick off."""
    cfg = _cfg()
    conn = _conn()
    roots = cfg.libraries or ([cfg.active_root] if cfg.active_root else [])
    people = conn.execute("SELECT COUNT(*) FROM users WHERE role != 'admin' AND active=1").fetchone()[0]
    from ..media import model_catalog                     # noqa: PLC0415
    return jsonify({
        "done": bool(cfg.first_day_done),
        "library": {"chosen": bool(roots), "root": roots[0] if roots else ""},
        "people": int(people),
        "ai": {key: bool(getattr(cfg, key, False)) for key in ("faces_enabled", "place_names", "ocr_enabled")},
        "faces_model": model_catalog.installed("faces"),
        # Search by description: offered here rather than installed by the
        # launcher at the first start (see launcher/start.py --ai).
        "image_model": _image_model_state(),
        "backup": {"enabled": bool(getattr(cfg, "cloud_enabled", False))},
    })


@admin_bp.post("/api/admin/first-day")
@require_admin
def first_day_done():
    """Finished, or skipped: either way it does not open again."""
    cfg = _cfg()
    cfg.first_day_done = True
    cfg.save()
    return jsonify({"done": True})


#: How long the count of unnamed groups of faces is reused. It reads every
#: face in the library (650 ms at 300,000 of them) for a number on the
#: Overview that the page asks for every ten seconds, and that only moves when
#: somebody names faces — which here makes it count again at once.
UNNAMED_FRESH_FOR = 60.0
#: A group of unnamed faces is counted as waiting only once it is in this
#: many photographs. Every group of three or more was counted before, and a
#: library of 270,000 faces always had hundreds of them, mostly strangers in
#: the background: the Faces tab said "99+" for good, which says nothing.
#: Somebody seen in this many photographs is somebody worth naming; the
#: Faces page still lists every group.
FACES_WORTH_NAMING = 25
_unnamed_seen: dict[tuple, tuple[float, int, int]] = {}
_unnamed_lock = threading.Lock()


def _unnamed_groups(conn, roots, max_visibility: int) -> int:
    key = (str(_cfg().db_path), tuple(roots), int(max_visibility))
    now, edits = time.monotonic(), db.face_edits()
    with _unnamed_lock:
        held = _unnamed_seen.get(key)
    if held is not None and held[1] == edits and now - held[0] < UNNAMED_FRESH_FOR:
        return held[2]
    groups = db.count_unnamed_clusters(conn, roots, max_visibility=max_visibility,
                                       min_size=3, limit=100,
                                       min_photos=FACES_WORTH_NAMING)
    with _unnamed_lock:
        if len(_unnamed_seen) >= 64:                 # one per index and viewer, bounded (C-51)
            _unnamed_seen.clear()
        _unnamed_seen[key] = (now, edits, groups)
    return groups


#: How many recent warnings and errors are counted, wherever they are counted.
PROBLEMS_COUNTED = 50


def _in_one_place_only(conn, roots) -> bool:
    """Whether the library has photographs and nothing that copies them: no
    second copy on another disk, no Secondary, no off-site copy and no Drive
    copy is switched on (the destinations of ninaivu/copies/). The first thing
    the Overview says then, since nothing else that is waiting matters as
    much. Never in the way: anything that cannot be read counts as not so."""
    from .. import copies                                     # noqa: PLC0415
    try:
        services = current_app.config.get("MV_SERVICES")
        if services is None or not roots:
            return False
        marks = ",".join("?" * len(roots))
        if conn.execute(f"SELECT 1 FROM assets WHERE trashed=0 AND root IN ({marks}) LIMIT 1",
                        [str(r) for r in roots]).fetchone() is None:
            return False
        return not any(d.status().get("on") for d in copies.destinations(services))
    except Exception:                                         # noqa: BLE001 - a notice, never a failure
        log.debug("could not tell whether anything copies the library", exc_info=True)
        return False


@admin_bp.get("/api/admin/attention")
@require_admin
def attention():
    """What is waiting for a person, counted, for the top of the Overview.

    One request for the four queues the console keeps, so the first screen can
    say "3 uploads, 2 groups of faces, nothing else" instead of asking the
    administrator to open each page to find out. Each count links to its page.
    """
    from ..utils import logs
    conn = _conn()
    user = current_user()

    def count(sql, *params):
        try:
            return int(conn.execute(sql, params).fetchone()[0])
        except sqlite3.Error:
            return 0

    uploads = count("SELECT COUNT(*) FROM pending_uploads WHERE status='pending'")
    turns = count("SELECT COUNT(*) FROM orientation_proposals WHERE status='pending'")
    cfg = _cfg()
    roots = cfg.libraries or ([cfg.active_root] if cfg.active_root else [])
    try:
        groups = _unnamed_groups(conn, roots, user.max_visibility) if roots else 0
    except sqlite3.Error:
        groups = 0
    problems = len(logs.recent(PROBLEMS_COUNTED))
    # "Forgot password?" on the sign-in screen lands here (accounts_api.forgot).
    help_asked = count("SELECT COUNT(*) FROM users WHERE help_asked_at IS NOT NULL AND active=1")
    # Items family members sent to be screened (features/screening/routes.py).
    from ..features.screening import storage as screening                           # noqa: PLC0415
    try:
        screen_asks = screening.open_count(conn)
    except sqlite3.Error:
        screen_asks = 0
    items = [
        {"key": "one_place", "count": 1 if _in_one_place_only(conn, roots) else 0, "page": "cloud",
         "title": said("Your photographs are in one place only"),
         "detail": said("Nothing copies them anywhere else yet: a failing disk would take them all. Set up a second copy on another disk, or a copy outside the house.")},  # noqa: E501
        {"key": "signin_help", "count": help_asked, "page": "people",
         "title": said("Asked for help signing in"),
         "detail": said("Someone forgot their password or PIN. Give them a temporary one on the People page.")},
        {"key": "uploads", "count": uploads, "page": "uploads",
         "title": said("Uploads awaiting approval"),
         "detail": said("Photographs the family sent, waiting to be filed or refused.")},
        {"key": "screening", "count": screen_asks, "page": "screening",
         "title": said("Sent for screening"),
         "detail": said("Items family members asked you to look at: ignore, hide, mark explicit or delete.")},
        {"key": "faces", "count": groups, "page": "faces",
         "title": said("Faces seen often, without a name"),
         "detail": said("Name one face and the rest of its group follow.")},
        {"key": "straighten", "count": turns, "page": "straighten",
         "title": said("Photographs that may be on their side"),
         "detail": said("Suggested quarter turns, strongest first; approve or dismiss.")},
        {"key": "problems", "count": problems, "page": "health",
         "title": said("Things that went wrong since the last start"),
         "detail": said("Warnings and errors from the log, newest first.")},
    ]
    # The handover plan, gently: never written, not looked at for six months,
    # or the backups changed since (features/handover/routes.py).
    from ..features.handover.routes import current_nudges                  # noqa: PLC0415
    try:
        nudges = current_nudges(conn)
    except sqlite3.Error:
        nudges = []
    items.append({
        "key": "handover", "count": 1 if nudges else 0, "page": "handover",
        "title": said("The handover plan wants a look"),
        "detail": (said("Nobody has written down yet who looks after the library if you cannot.")
                   if "none" in nudges else
                   said("The backups have changed since the plan was last reviewed.")
                   if "backups" in nudges else
                   said("It has not been reviewed for six months.")),
        "nudges": nudges})
    return jsonify(items=items, total=sum(i["count"] for i in items))


@admin_bp.get("/api/admin/uploads")
@require_admin
def pending_uploads():
    import json
    rows = _conn().execute(
        "SELECT p.*, u.display_name uploader FROM pending_uploads p "
        "LEFT JOIN users u ON u.id=p.uploaded_by WHERE p.status='pending' ORDER BY p.id DESC"
    ).fetchall()
    items = []
    for row in rows:
        record = json.loads(row["record"])
        # A derivative knows its folder already; an ordinary upload is filed by
        # date. Say which, and say where, rather than leaving the queue to guess.
        place = record.get("_place")
        destination = f"{row['root']}/{place}" if place is not None else (
            f"{row['root']}{'/' + row['scope'] if row['scope'] else ''}/year/month/day")
        items.append({"id": row["id"], "filename": row["filename"],
                      "uploader": row["uploader"] or "Former family member",
                      "uploaded_at": row["uploaded_at"], "creation_date": record.get("date_key"),
                      "date_source": record.get("date_source"), "kind": record["kind"],
                      "size": record["size"], "has_thumb": bool(record.get("thumb")),
                      "scope": row["scope"], "library": row["root"],
                      "edited_from": record.get("_edited_from"),
                      "files_by_date": place is None, "destination": destination})
    return jsonify(items=items, total=len(items))


@admin_bp.get("/api/admin/uploads/<int:upload_id>/preview")
@require_admin
def pending_upload_preview(upload_id):
    import json
    import mimetypes
    from ..media import upload_review
    from .api import INLINE_TYPES, download_name
    upload = upload_review.get(_conn(), upload_id)
    if not upload or upload["status"] != "pending":
        abort(404)
    cfg = _cfg()
    record = json.loads(upload["record"])
    if request.args.get("thumb") and record.get("thumb"):
        path = cfg.thumbs_dir / media.thumb_file(record["thumb"], cfg.thumb_sizes[0], cfg.thumb_format)
    else:
        path = upload_review.source_path(cfg, upload)
    if not path.is_file():
        abort(404)
    mime = mimetypes.guess_type(path.name)[0]
    response = send_file(path, mimetype=mime if mime in INLINE_TYPES else "application/octet-stream",
                         as_attachment=mime not in INLINE_TYPES, conditional=True,
                         download_name=None if mime in INLINE_TYPES else download_name(path.name))
    response.headers["Cache-Control"] = "private, no-store"
    return response


@admin_bp.post("/api/admin/uploads/<int:upload_id>/approve")
@require_admin
def approve_upload(upload_id):
    from ..media import date_edit, upload_review
    data = json_body()
    if not isinstance(data, dict) or set(data) - {"creation_date"}:
        return jsonify(error="Provide an optional creation_date in YYYY-MM-DD format."), 400
    if "creation_date" in data:
        try:
            date_edit.parse_date(data["creation_date"])
        except (ValueError, TypeError):
            return jsonify(error="Use a creation date in YYYY-MM-DD format."), 400
    scanner = _scanner()
    landed = []
    with date_edit.edit_lock:
        if _moving_files(scanner):
            return jsonify(error="Wait for the current library operation to finish."), 409
        # An approval adds one file and its row and moves nothing already in
        # the library: a scan that has walked the library carries on, making
        # thumbnails or analysing (Scanner.defer). A scan still walking is
        # stopped and waited for, as before.
        stopped = scanner.defer("approving a family upload", indexing_may_continue=True)
        if stopped:
            scanner.stop(join=True, watching=True)
        try:
            if stopped and scanner.running:
                return jsonify(error="The scanner is still stopping. Try again shortly."), 409
            item = upload_review.approve(_conn(), _cfg(), upload_id, current_user().id,
                                         data.get("creation_date"))
            landed.append(str(Path(item["root"], item["rel_path"]).parent)
                          if item.get("rel_path") else item.get("root"))
            auth.audit(_conn(), current_user().id, "approve_upload", f"upload {upload_id} -> asset {item['id']}")
            return jsonify(ok=True, item=item)
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except OSError as exc:
            return jsonify(error=str(exc)), 409
        finally:
            resume_after(scanner, "approving a family upload", landed)


@admin_bp.post("/api/admin/uploads/<int:upload_id>/reject")
@require_admin
def reject_upload(upload_id):
    """Refuse an upload: it is not filed, and the uploaded file is deleted."""
    from ..media import date_edit, upload_review
    # The approval's lock: refusing an upload being approved at that moment
    # would delete the file under it.
    with date_edit.edit_lock:
        try:
            done = upload_review.reject(_conn(), _cfg(), upload_id, current_user().id)
        except LookupError:
            abort(404)
        except ValueError as exc:
            return jsonify(error=str(exc)), 409
    auth.audit(_conn(), current_user().id, "reject_upload",
               f"upload {upload_id} ({done['filename']}) deleted, not filed")
    return jsonify(ok=True, **done)


def resume_after(scanner, reason: str, roots=()) -> None:
    """Let the indexer carry on after a change that stood it down.

    A scan the change interrupted carries on. Otherwise only the folders the
    change wrote into are read — *roots* may name library folders or folders
    inside them: every library folder used to be scanned, and on a USB drive
    that was four minutes to index the one photograph just approved; then the
    whole of the one it was filed in, 200,000 files on the Mac mini. Every
    folder is watched afterwards either way (Scanner.start watches even when
    another job still holds the indexer and the scan is only queued).
    """
    if scanner.resume(reason) or not _cfg().watch:
        return
    wanted = sorted({str(root) for root in roots if root})
    libraries = [Path(root) for root in _cfg().libraries]
    inside = [folder for folder in wanted
              if any(Path(folder) != library and Path(folder).is_relative_to(library)
                     for library in libraries)]
    whole = [folder for folder in wanted if folder not in inside]
    if inside:
        scanner.start(folders=inside)
    if whole:
        scanner.start(whole)
    if not wanted:
        scanner.watch()


def _moving_files(scanner) -> bool:
    """Whether something that moves files around the library is under way.

    A consolidation or another approval is: approving now would move files
    under it. A straightening pass or a storage check also holds the indexer
    down, but only reads — an approval does not have to wait hours for one.
    """
    from ..media.scanner import CLAIM_IMPORT, READ_ONLY_CLAIMS   # noqa: PLC0415
    # An import only adds new files, as an approval does, so the two do not
    # get in each other's way: a phone backup finished during an import of a
    # Takeout used to wait for all of it, hours, for nothing.
    beside = READ_ONLY_CLAIMS | {CLAIM_IMPORT}
    held = scanner.deferred or ""
    return bool(held) and not all(claim in beside for claim in held.split("; "))


@admin_bp.post("/api/admin/date-policy")
@require_admin
def date_policy_save():
    import json
    from ..server import date_policy
    try:
        policy = date_policy.validate(json_body())
    except (ValueError, TypeError):
        return jsonify(error="Use a YYYY-MM-DD cutoff and before, after or all for every role."), 400
    db.set_meta(_conn(), date_policy.KEY, json.dumps(policy))
    auth.audit(_conn(), current_user().id, "date_policy", json.dumps(policy))
    return jsonify(policy)


@admin_bp.patch("/api/admin/assets/<int:asset_id>/creation-date")
@require_admin
def change_creation_date(asset_id):
    from ..media import date_edit
    data = json_body()
    try:
        if not isinstance(data, dict) or set(data) != {"creation_date"}:
            raise ValueError("Provide a creation_date in YYYY-MM-DD format.")
        when = date_edit.parse_date(data["creation_date"])
    except (ValueError, TypeError) as exc:
        return jsonify(error=str(exc)), 400
    # Changing the date moves the file to that day's folder, which a read-only
    # library — an NTFS drive on a Mac — cannot do. Say so before trying.
    from ..storage import new_files
    asset = before = db.get_asset(_conn(), asset_id)
    if asset and (why := new_files.read_only_reason(asset["root"])):
        return jsonify(error=why), 409
    scanner = _scanner()
    landed = []
    with date_edit.edit_lock:
        if _moving_files(scanner):
            return jsonify(error="Wait for the current library operation to finish."), 409
        scanner.defer("updating a file creation date")
        scanner.stop(join=True)
        try:
            if scanner.running:
                return jsonify(error="The scanner is still stopping. Try again shortly."), 409
            cfg = _cfg()
            asset = date_edit.relocate(_conn(), asset_id, when,
                                      cfg.libraries or [cfg.active_root],
                                      archive_path=cfg.state_dir / "archive.db")
            # The folder it left and the one it went to, and nothing else:
            # the whole library folder used to be read for one photograph.
            for moved in (before, asset):
                if moved and moved.get("rel_path"):
                    landed.append(str(Path(moved["root"], moved["rel_path"]).parent))
                elif moved:
                    landed.append(moved.get("root"))
            auth.audit(_conn(), current_user().id, "creation_date",
                       f"asset {asset_id}: {asset['date_key']} -> {asset['rel_path']}")
            return jsonify(ok=True, item=asset)
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except OSError as exc:
            return jsonify(error=str(exc)), 409
        finally:
            resume_after(scanner, "updating a file creation date", landed)


# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------

def _recipe() -> str:
    """The thumbnail settings token, cached on the app.

    The gallery puts the same token in its URLs, so both faces of the app name
    the same picture the same way and share one cached copy of it.
    """
    cached = current_app.config.get("NINAIVU_THUMB_RECIPE")
    if not cached:
        cfg = _cfg()
        cached = media.thumb_recipe(cfg.thumb_sizes, cfg.thumb_format,
                                    cfg.thumb_quality)
        current_app.config["NINAIVU_THUMB_RECIPE"] = cached
    return cached


@admin_bp.get("/api/admin/backups")
@require_admin
def backups():
    """What has been kept of the index, and when."""
    keeper = current_app.config.get("MV_BACKUPS")
    if keeper is None:
        return jsonify({"enabled": False})
    state = keeper.state()
    state["enabled"] = state["every_hours"] > 0
    return jsonify(state)


@admin_bp.post("/api/admin/backups/now")
@require_admin
def backup_now():
    """Make one immediately. The schedule keeps running either way."""
    keeper = current_app.config.get("MV_BACKUPS")
    if keeper is None:
        return jsonify({"error": "Backups are not configured."}), 400
    made = keeper.run()
    if made is None:
        return jsonify({"error": keeper.last_error
                        or "A backup is already being written."}), 409
    return jsonify({"ok": True, **keeper.state()})


@admin_bp.post("/api/admin/backups/verify")
@require_admin
def verify_backup():
    """Rehearse restoring the newest bundle, now, without touching live state."""
    keeper = current_app.config.get("MV_BACKUPS")
    if keeper is None:
        return jsonify({"error": "Backups are not configured."}), 400
    result = keeper.verify_latest()
    if result is None:
        return jsonify({"error": "A backup is being written. Check again when it finishes."}), 409
    return jsonify({"ok": True, "verified": result, **keeper.state()})


@admin_bp.get("/api/admin/problems")
@require_admin
def problems():
    """The last warnings and errors this run has produced.

    In memory, not from the file: what belongs on a screen is what has gone
    wrong since the machine was last started, and reading a rotating log back
    to answer that would be a worse answer more slowly.
    """
    from ..utils import logs                                  # noqa: PLC0415

    limit = max(1, min(50, request.args.get("limit", 12, type=int) or 12))
    return jsonify({
        "problems": logs.recent(limit),
        # Counted the way /api/admin/attention counts them, so the Health
        # tab, its pill and Needs you give one number.
        "total": len(logs.recent(PROBLEMS_COUNTED)),
        "file": str(logs.folder(_cfg().state_dir) / logs.LOG_NAME),
    })


@admin_bp.post("/api/admin/problems/clear")
@require_admin
def clear_problems():
    """Acknowledge them. The file keeps everything; this is the screen."""
    from ..utils import logs                                  # noqa: PLC0415

    logs.forget()
    return jsonify({"ok": True})


@admin_bp.get("/api/admin/overview")
@require_admin
def overview():
    """Everything the console's landing page shows, in one request."""
    cfg = _cfg()
    conn = _conn()
    engine = current_app.config.get("MV_ENGINE")

    people = auth.list_users(conn)
    by_role: dict[str, int] = {}
    for person in people:
        if person.active:
            by_role[person.role] = by_role.get(person.role, 0) + 1

    scheme = current_app.config.get("MV_SCHEME") or ("https" if cfg.port == 443 else "http")
    hostnames = current_app.config.get("MV_HOSTNAMES", {})
    family_host = hostnames.get("family") or _display_host(cfg)
    default_port = 443 if scheme == "https" else 80
    suffix = "" if cfg.port == default_port else f":{cfg.port}"
    home_url = f"{scheme}://{family_host}{suffix}"

    payload: dict[str, Any] = {
        "app": {
            "version": __version__,
            "copyright": COPYRIGHT,
            "licence": LICENCE,
            "home_url": home_url,
            # The port matters more than the URL: bound to 0.0.0.0 the server
            # cannot know which of its addresses this browser used, so the page
            # composes the link from its own hostname and this.
            "home_port": cfg.port,
            "admin_port": cfg.admin_port,
            "scheme": scheme,
            "hostnames": hostnames,
            "open_browsing": cfg.open_browsing,
            "nsfw_filter": cfg.nsfw_filter,
            "hide_screens": cfg.hide_screens,
            "watch": cfg.watch,
            "video_keyframes": cfg.video_keyframes,
            **{key: getattr(cfg, key) for key in SCAN_PASSES},
            "house_name": cfg.house_name,
            "house_name_effective": house_name(cfg),
            "remote_access": cfg.remote_access,
            "remote_networks": list(cfg.remote_networks or []),
            "remote_hostname": cfg.remote_hostname,
            "outside_ai_for_family": bool(getattr(cfg, "outside_ai_for_family", False)),
            "easy_view": bool(cfg.easy_view),
        },
        "library": {
            "root": cfg.active_root,
            "roots": cfg.roots,
            "folders": _library_summaries(conn, cfg),
            "locked": cfg.lock_roots,
        },
        "scan": _scanner().progress.snapshot(),
        "ai": engine.info if engine is not None else {"engine": "loading"},
        "capabilities": {
            "ffmpeg": _components().ffmpeg_available(),
            "heif": media.HEIF_OK,
            "opencv": media.cv2 is not None,
        },
        "people": {
            "total": len([p for p in people if p.active]),
            "by_role": {role: by_role.get(role, 0) for role in auth.ROLES},
            "disabled": len([p for p in people if not p.active]),
            # People, not sessions. Every phone, tablet and browser tab that
            # signed in keeps its own session, so counting sessions said
            # "20 signed in" in a house with four profiles. The anonymous
            # "just looking" visitor has no session row at all, so it is
            # neither counted here nor needs excluding.
            "signed_in": conn.execute(
                "SELECT COUNT(DISTINCT user_id) n FROM sessions WHERE expires_at > ?",
                (time.time(),),
            ).fetchone()["n"],
            # Kept for anything that still reads it: how many sessions are open.
            "sessions": conn.execute(
                "SELECT COUNT(*) n FROM sessions WHERE expires_at > ?",
                (time.time(),),
            ).fetchone()["n"],
        },
    }

    if cfg.active_root:
        payload["stats"] = db.library_stats(
            conn, cfg.active_root, viewer_id=current_user().id,
            max_visibility=auth.VIS_HIDDEN, scope=None,
        )
        payload["rules"] = [
            {**rule, "visibility_name": VIS_NAMES[int(rule["visibility"])]}
            for rule in db.folder_rules(conn, cfg.active_root)
        ]
    return jsonify(payload)


def _assigned_within(assignment: str | None, root: str) -> bool:
    """Whether a profile's assignment is *root* itself or a folder inside it.

    Compared on path components, never as a string prefix: ``/data/kids`` does
    not contain ``/data/kids-private``.
    """
    if not assignment:
        return False
    return bool(auth.resolve_library(assignment, [root])[0])


def _library_summaries(conn, cfg) -> list[dict[str, Any]]:
    """Each configured library folder, with what is indexed inside it."""
    out = []
    for root in cfg.roots:
        path = Path(root)
        exists = False
        try:
            exists = path.is_dir()
        except OSError:
            pass
        # Unchanged until the library is, and the Overview asks on every visit.
        row = db.cached_aggregate(conn, ("library_summary", root), lambda root=root: dict(
            conn.execute(
                "SELECT COUNT(*) n, COALESCE(SUM(size),0) bytes FROM assets "
                "WHERE root=? AND trashed=0", (root,),
            ).fetchone()))
        assigned = sum(
            1 for user in conn.execute(
                "SELECT library FROM users WHERE active=1 AND library IS NOT NULL")
            if _assigned_within(user["library"], root))
        out.append({
            "path": root,
            "name": path.name or root,
            "exists": exists,
            "count": row["n"] or 0,
            "bytes": row["bytes"] or 0,
            "assigned": assigned,
            "active": root == cfg.active_root,
        })
    return out


def _display_host(cfg) -> str:
    return "localhost" if cfg.host in ("0.0.0.0", "127.0.0.1", "::") else cfg.host


# ---------------------------------------------------------------------------
# Folder tree with visibility
# ---------------------------------------------------------------------------

_MATERIALIZED = "MATERIALIZED " if sqlite3.sqlite_version_info >= (3, 35, 0) else ""

#: What the Folders screen can narrow to: everything, one kind, the
#: screenshots and documents (media/screens.py), what only admins can see, or
#: what was flagged as explicit (by the model or by hand).
FOLDER_FILTERS = ("all", "picture", "video", "audio", "screen", "hidden", "explicit")

#: The filters that are a test on the row rather than its kind.
_FOLDER_TESTS = {"hidden": "visibility=2", "explicit": "nsfw=1"}

#: Files shown a page at a time. A folder of a few thousand used to stop at
#: 600 with nothing saying the rest were there.
FOLDER_PAGE = 200


@admin_bp.get("/api/admin/folder")
@require_admin
def folder_detail():
    """One folder: what is directly inside it, and what is hidden in there.

    The tree view answers "how is the library arranged". This answers the
    question an admin actually arrives with — *what is in this folder, and
    which of it is private* — which needs the items themselves, not counts.
    """
    cfg = _cfg()
    conn = _conn()
    root = cfg.active_root
    if not root:
        return jsonify({"folder": "", "children": [], "items": [], "counts": {},
                        "kinds": {}, "show": "all"})

    folder = (request.args.get("folder") or "").strip().strip("/")
    prefix = f"{folder}/" if folder else ""
    show = request.args.get("show") or "all"
    if show not in FOLDER_FILTERS:
        show = "all"
    # Everything beneath the folder, not only what sits directly in it: the
    # way to see every hidden or explicit file in a year at once.
    deep = request.args.get("deep") in ("1", "true", "yes")
    try:
        # At most SQLite's largest integer: a longer number was a 500.
        offset = max(0, min(2 ** 63 - 1, int(request.args.get("offset") or 0)))
    except ValueError:
        offset = 0

    # What the filter keeps, and what counts as a screenshot or document, for
    # every row once. The same expressions give the chips their numbers, so
    # counting all five kinds costs no more passes over the table than one.
    screen_sql, screen_params = db.screen_clause(conn)
    if show == "screen":
        keep_sql, keep_params = screen_sql, screen_params
        row_keep, row_keep_params = "screen", []
    elif show == "all":
        keep_sql, keep_params = "1", []
        row_keep, row_keep_params = "1", []
    elif show in _FOLDER_TESTS:
        keep_sql, keep_params = _FOLDER_TESTS[show], []
        row_keep, row_keep_params = _FOLDER_TESTS[show], []
    else:
        keep_sql, keep_params = "kind=?", [show]
        row_keep, row_keep_params = "kind=?", [show]

    # The subfolders, their counts and covers: a pass over everything beneath
    # this folder, nearly half a second at the root of a 200,000-file library.
    # Remembered until the library or a thumbnail changes. The screenshot test
    # also reads the search model's scores, which no counter follows, so it is
    # worked out again after five minutes whatever happens.
    recipe = _recipe()
    children, here, kinds = db.cached_aggregate(
        conn, ("admin_folder", root, folder, show, screen_sql, tuple(screen_params), recipe),
        lambda: _folder_children(conn, root, folder, prefix, screen_sql, screen_params,
                                 keep_sql, keep_params, row_keep, row_keep_params, recipe),
        also=(db.LAYOUT_GENERATION_KEY,), max_age=300.0)

    if deep and folder:
        place_sql, place_params = db.folder_clause("folder", folder)
    elif deep:
        place_sql, place_params = "1", []
    else:
        place_sql, place_params = "folder=?", [folder]
    where = f"root=? AND trashed=0 AND {place_sql} AND ({keep_sql})"
    where_params = (root, *place_params, *keep_params)
    items_total = conn.execute(
        f"SELECT COUNT(*) FROM assets WHERE {where}", where_params).fetchone()[0]
    items = [dict(r) for r in conn.execute(
        "SELECT id, filename, folder, ext, rel_path, kind, visibility, vis_source, nsfw, "
        "nsfw_source, private_to, size, captured_at, "
        "date_key, thumb, width, height, duration, indexed_at, rotation "
        f"FROM assets WHERE {where} "
        "ORDER BY captured_at DESC, filename LIMIT ? OFFSET ?",
        (*where_params, FOLDER_PAGE, offset)).fetchall()]
    for item in items:
        # `is None`, not `or`: public is 0, and `0 or 1` called it "family".
        level = 1 if item["visibility"] is None else int(item["visibility"])
        item["visibility_name"] = VIS_NAMES.get(level, "family")
        item["explicit"] = bool(item.pop("nsfw", 0))
        item["explicit_by_hand"] = item.pop("nsfw_source", "") == "manual"
        # Whose it is stays theirs; that somebody keeps it to themselves is
        # what an admin needs to know before trying to show it.
        item["private"] = item.pop("private_to", None) is not None
        # How the viewer plays it: the file itself when a browser can, a
        # converted copy when it cannot (3GP, MKV, AVI, WMV and the like).
        ext = str(item.pop("ext", "") or "").lower().lstrip(".")
        item["playable"] = f".{ext}" in BROWSER_NATIVE
        item["needs_proxy"] = proxies.needs_proxy(ext, item.get("kind") or "")
        # Where it is on disk, for the person at the Ninaivu computer.
        item["path"] = str(Path(root) / item.pop("rel_path"))
        # The thumbnail's version. Same shape as api._thumb_version, and for
        # the same reason: content is the file plus the turn applied to it.
        item["thumb_v"] = media.thumb_version(item, _recipe())
        item.pop("indexed_at", None)

    rules = db.folder_rules(conn, root)
    rule = db.folder_rule_for(rules, folder)
    own_rules = {r["folder"]: int(r["visibility"]) for r in rules}
    for child in children.values():
        level = own_rules.get(child["path"])
        child["rule"] = VIS_NAMES.get(level) if level is not None else None
    parts = [p for p in folder.split("/") if p]
    trail = [{"name": Path(root).name or root, "path": ""}]
    for depth, part in enumerate(parts):
        trail.append({"name": part, "path": "/".join(parts[:depth + 1])})

    return jsonify({
        "root": root,
        "folder": folder,
        "trail": trail,
        "children": sorted(children.values(), key=lambda c: c["name"].lower()),
        "items": items,
        "items_total": items_total,
        "offset": offset,
        "page": FOLDER_PAGE,
        "deep": deep,
        "counts": here,
        "rule": {"visibility": rule[0], "at": rule[1]} if rule else None,
        "total_hidden": sum(c["hidden"] for c in children.values()) + here["hidden"],
        "total_explicit": sum(c["explicit"] for c in children.values()) + here["explicit"],
        # This folder and everything beneath it, whatever the filter.
        "kinds": kinds,
        "show": show,
        # Whether "Show in Finder" can work: only at the Ninaivu computer.
        "local": from_this_computer(),
        # The folder on disk, which that person can be shown.
        "path": str(Path(root) / folder) if folder else str(root),
    })


def _folder_children(conn, root: str, folder: str, prefix: str, screen_sql: str,
                     screen_params: list, keep_sql: str, keep_params: list, row_keep: str,
                     row_keep_params: list, recipe: str) -> tuple[dict, dict, dict]:
    """The subfolders of *folder* with their counts and covers, the counts of
    what is directly in it, and of each kind beneath it (folder_detail)."""
    # Immediate subfolders, each with the counts for everything beneath it, so
    # a folder whose contents are all private says so before it is opened.
    within, within_params = db.folder_clause("folder", folder) if folder else ("1=1", [])
    # MATERIALIZED, so each row is judged once. Left to itself SQLite folds
    # the inner query into the outer one and copies the screenshot test into
    # every SUM that reads it — six times per row, seconds at the library root.
    # SQLite before 3.35 does not know the word; the answer is the same there.
    rows = conn.execute(
        f"WITH marked AS {_MATERIALIZED}(SELECT folder, kind, visibility, nsfw, size, "
        f"captured_at, ({screen_sql}) screen FROM assets "
        f"WHERE root=? AND trashed=0 AND {within}) "
        "SELECT folder, SUM(keep) n, SUM(keep AND visibility=0) public, "
        "SUM(keep AND visibility=1) family, SUM(keep AND visibility=2) hidden, "
        "SUM(keep AND nsfw=1) explicit, "
        "COALESCE(SUM(CASE WHEN keep THEN size END),0) bytes, "
        "MAX(CASE WHEN keep THEN captured_at END) newest, "
        "COUNT(*) k_all, SUM(kind='picture') k_picture, SUM(kind='video') k_video, "
        "SUM(kind='audio') k_audio, SUM(screen) k_screen, "
        "SUM(visibility=2) k_hidden, SUM(nsfw=1) k_explicit "
        f"FROM (SELECT *, ({row_keep}) keep FROM marked) GROUP BY folder",
        (*screen_params, root, *within_params, *row_keep_params),
    ).fetchall()

    children: dict[str, dict[str, Any]] = {}
    here = {"n": 0, "public": 0, "family": 0, "hidden": 0, "explicit": 0, "bytes": 0}
    kinds = {key: 0 for key in FOLDER_FILTERS}
    for row in rows:
        for key in FOLDER_FILTERS:
            kinds[key] += int(row[f"k_{key}"] or 0)
        rest = (row["folder"] or "")[len(prefix):] if prefix else (row["folder"] or "")
        if not rest:
            for key in ("n", "public", "family", "hidden", "explicit"):
                here[key] += int(row[key] or 0)
            here["bytes"] += int(row["bytes"] or 0)
            continue
        if not row["n"]:
            continue                 # nothing of this kind in there
        name = rest.split("/", 1)[0]
        node = children.setdefault(name, {
            "name": name, "path": f"{prefix}{name}",
            "n": 0, "public": 0, "family": 0, "hidden": 0, "explicit": 0, "bytes": 0,
            "newest": None, "cover": None,
        })
        for key in ("n", "public", "family", "hidden", "explicit"):
            node[key] += int(row[key] or 0)
        node["bytes"] += int(row["bytes"] or 0)
        if row["newest"] and (node["newest"] is None or row["newest"] > node["newest"]):
            node["newest"] = row["newest"]

    # A picture for each subfolder, preferring one anybody may see so the
    # screen does not become a wall of private photographs.
    for node in children.values():
        beneath, beneath_params = db.folder_clause("folder", node["path"])
        cover = conn.execute(
            "SELECT id, indexed_at, rotation FROM assets WHERE root=? AND trashed=0 "
            f"AND thumb IS NOT NULL AND {beneath} AND ({keep_sql}) "
            "ORDER BY visibility ASC, captured_at DESC LIMIT 1",
            (root, *beneath_params, *keep_params)).fetchone()
        node["cover"] = cover["id"] if cover else None
        # The cover's thumbnail version, for the same cache reason as
        # everywhere else a thumbnail URL is built.
        node["cover_v"] = media.thumb_version(cover, recipe) if cover else ""
    return children, here, kinds


# -- locations filled in --------------------------------------------------------
#
# Photographs without a location that were taken within an hour or so of one
# with, given its location, in the index only (storage/geo.py).

def _location_libraries() -> list[str]:
    cfg = _cfg()
    return cfg.libraries or ([cfg.active_root] if cfg.active_root else [])


def _location_window(value: Any) -> float:
    from ..storage import geo

    try:
        hours = float(value)
    except (TypeError, ValueError):
        abort(400, description="Choose how close in time: half an hour, an hour or two hours")
    if hours not in geo.WINDOWS:
        abort(400, description="Choose how close in time: half an hour, an hour or two hours")
    return hours


@admin_bp.get("/api/admin/locations")
@require_admin
def location_suggestions():
    from ..storage import geo

    hours = _location_window(request.args.get("hours", 1))
    conn = _conn()
    libraries = _location_libraries()
    # Every photograph without a place read against every one with: over a
    # second on each open at 210,000 items. Kept until a place or a time
    # changes (filling them in moves the places counter), and for a few
    # minutes at most, for a date's source that neither counter follows.
    found = db.cached_aggregate(
        conn, ("location_suggestions", tuple(libraries), hours),
        lambda: geo.location_suggestions(conn, libraries, max_hours=hours),
        also=(db.PLACES_GENERATION_KEY, db.SCAN_GENERATION_KEY), max_age=300)
    return jsonify({"hours": hours, "windows": list(geo.WINDOWS), **found})


@admin_bp.post("/api/admin/locations/apply")
@require_admin
def location_apply():
    """Give the suggested location to all of them, or to the ones listed."""
    from ..storage import geo

    data = json_object()
    hours = _location_window(data.get("hours", 1))
    ids = None
    if not data.get("all"):
        ids = data.get("ids")
        if (not isinstance(ids, list) or not ids or len(ids) > 5000
                or not all(isinstance(i, int) for i in ids)):
            abort(400, description="Say which photographs (up to 5000 at a time), or all of them")
    done = geo.apply_locations(_conn(), _location_libraries(), max_hours=hours, ids=ids)
    auth.audit(_conn(), current_user().id, "locations_filled_in",
               f"{done} photographs, within {hours:g} h of one with a location")
    return jsonify({"ok": True, "applied": done})


@admin_bp.post("/api/admin/locations/undo")
@require_admin
def location_undo():
    """Take back every location Ninaivu filled in."""
    from ..storage import geo

    done = geo.undo_locations(_conn(), _location_libraries())
    auth.audit(_conn(), current_user().id, "locations_undone", f"{done} photographs")
    return jsonify({"ok": True, "undone": done})


@admin_bp.get("/api/admin/folders")
@require_admin
def folders():
    """The library's folder tree, each node with its counts and setting."""
    cfg = _cfg()
    conn = _conn()
    root = cfg.active_root
    if not root:
        return jsonify({"folders": [], "rules": []})

    rows = db.cached_aggregate(conn, ("folder_visibility", root), lambda: [
        dict(row) for row in conn.execute(
            "SELECT folder, COUNT(*) n, SUM(visibility=0) public, "
            "SUM(visibility=1) family, SUM(visibility=2) hidden "
            "FROM assets WHERE root=? AND trashed=0 GROUP BY folder",
            (root,),
        # Only read below: handed over as kept, not copied on every open.
        )], shared=True)

    totals: dict[str, dict[str, int]] = {}
    for row in rows:
        parts = [p for p in (row["folder"] or "").split("/") if p]
        for depth in range(1, len(parts) + 1):
            prefix = "/".join(parts[:depth])
            bucket = totals.setdefault(
                prefix, {"count": 0, "public": 0, "family": 0, "hidden": 0})
            bucket["count"] += row["n"]
            bucket["public"] += row["public"] or 0
            bucket["family"] += row["family"] or 0
            bucket["hidden"] += row["hidden"] or 0

    rules = {r["folder"]: int(r["visibility"]) for r in db.folder_rules(conn, root)}

    return jsonify({
        "folders": [
            {
                "path": path,
                "name": path.split("/")[-1],
                "depth": path.count("/"),
                **counts,
                # The explicit rule on this exact folder, if any …
                "rule": VIS_NAMES.get(rules[path]) if path in rules else None,
                # … and what it actually resolves to, inherited or not.
                "effective": VIS_NAMES.get(
                    db.visibility_for_folder(
                        [{"folder": f, "visibility": v} for f, v in rules.items()],
                        path,
                    ) if rules else None
                ),
            }
            for path, counts in sorted(totals.items())
        ],
        "root_rule": VIS_NAMES.get(rules.get("")) if "" in rules else None,
        "rules": [{"folder": f, "visibility": VIS_NAMES[v]} for f, v in rules.items()],
    })


def _asset_abs_path(asset: dict[str, Any]) -> Path | None:
    """An asset's real file on disk, refusing anything outside its root."""
    try:
        root = Path(asset["root"]).resolve()
        path = (root / asset["rel_path"]).resolve()
    except (KeyError, OSError, ValueError):
        return None
    try:
        same_root = os.path.commonpath([path, root]) == str(root)
    except ValueError:
        same_root = False
    if not same_root or not path.is_file():
        return None
    return path


@admin_bp.post("/api/admin/reveal/<int:asset_id>")
@require_admin
def reveal(asset_id: int):
    """Open the operating system's own file manager, with this file selected.

    Only meaningful when the browser and the server are the same computer —
    Ninaivu is often a NAS in a closet nobody is sitting in front of — so this
    is loopback-only on top of the admin session the console already
    requires, the same guard :func:`shutdown` uses below. Anywhere else the
    honest answer is "can't", not a server reaching for a window nobody can
    see.
    """
    if not from_this_computer():
        return jsonify({"error": "Ninaivu's file browser only opens on the "
                                  "computer the server is running on."}), 409

    conn = _conn()
    asset = db.get_asset(conn, asset_id)
    if not asset:
        return jsonify({"error": "not found"}), 404
    path = _asset_abs_path(asset)
    if path is None:
        return jsonify({"error": "that file is not on disk any more"}), 404

    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
        else:
            # No file manager verb for "select this one file" is universal
            # across other desktops, so the containing folder is the honest
            # fallback.
            subprocess.Popen(["xdg-open", str(path.parent)])
    except OSError as exc:
        # No file manager here (a server with no desktop): not a fault.
        return jsonify({**refusal("could not open a file manager: {exc}", exc=exc)}), 503

    return jsonify({"ok": True})


@admin_bp.post("/api/admin/reveal-folder")
@require_admin
def reveal_folder():
    """Open a library folder in the operating system's file manager.

    The Folders screen's way to the real folder on disk, for the person at
    the Ninaivu computer. The same guard as :func:`reveal`, and only a folder
    inside the library: the path is the library folder joined with the one
    asked for, and refused if it resolves anywhere else.
    """
    if not from_this_computer():
        return jsonify({"error": "Ninaivu's file browser only opens on the "
                                  "computer the server is running on."}), 409
    root = _cfg().active_root
    if not root:
        return jsonify({"error": "not found"}), 404
    data = json_object()
    folder = str(data.get("folder") or "").strip().strip("/")
    try:
        base = Path(root).resolve()
        path = (base / folder).resolve() if folder else base
        inside = os.path.commonpath([path, base]) == str(base)
    except (OSError, ValueError):
        inside = False
    if not inside or not path.is_dir():
        return jsonify({"error": "that folder is not on disk any more"}), 404
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except OSError as exc:
        # No file manager here (a server with no desktop): not a fault.
        return jsonify({**refusal("could not open a file manager: {exc}", exc=exc)}), 503
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Where the space goes
# ---------------------------------------------------------------------------
#
# The Large files page lists files; this says where the bulk is — a year of
# camcorder tapes, one folder of films — which is what a household deciding
# what to leave out of the backup wants, and the index can answer it in one pass.

#: Rows shown for the breakdowns that have a long tail.
STORAGE_TOP = 12


@admin_bp.get("/api/admin/storage-report")
@require_admin
def storage_report():
    """The library's size by year, kind, camera and folder, and how much of
    each is in the cloud backup."""
    cfg = _cfg()
    conn = _conn()
    from ..cloud import store                               # noqa: PLC0415
    store.init_schema(conn)
    db.ensure_copies_counter(conn)
    roots = cfg.roots or ([cfg.active_root] if cfg.active_root else [])
    empty = {"files": 0, "bytes": 0, "backed_up_bytes": 0, "by_kind": [], "by_year": [],
             "by_camera": [], "by_folder": [], "by_type": []}
    if not roots:
        return jsonify(empty)
    # Five reads of the whole library, half a second at 200,000 files:
    # remembered until the library or the record of uploads changes.
    return jsonify(db.cached_aggregate(
        conn, ("storage_report", tuple(roots)), lambda: _storage_report(conn, roots),
        also=(db.COPIES_GENERATION_KEY,)))


def _storage_report(conn, roots: list[str]) -> dict[str, Any]:
    marks = ",".join("?" * len(roots))
    # One read of the index, joined to the record of uploads, grouped five
    # ways below. `up` is the file's size when it has gone up, else 0.
    base = (f"FROM assets a LEFT JOIN cloud_uploads c ON c.root = a.root "
            f"AND c.rel_path = a.rel_path AND c.state = 'done' "
            f"WHERE a.trashed = 0 AND a.root IN ({marks})")

    def grouped(expression: str, limit: int | None = None,
                order: str = "bytes DESC") -> list[dict[str, Any]]:
        rows = conn.execute(
            f"SELECT {expression} AS label, COUNT(*) AS files, "
            f"COALESCE(SUM(a.size), 0) AS bytes, "
            f"COALESCE(SUM(CASE WHEN c.id IS NULL THEN 0 ELSE a.size END), 0) AS backed_up_bytes "
            f"{base} GROUP BY label ORDER BY {order}", roots).fetchall()
        out = [{"label": str(r["label"] or ""), "files": int(r["files"]),
                "bytes": int(r["bytes"]), "backed_up_bytes": int(r["backed_up_bytes"])}
               for r in rows]
        if limit and len(out) > limit:
            rest = out[limit:]
            out = out[:limit] + [{
                "label": f"{len(rest):,} others", "rest": True,
                "files": sum(r["files"] for r in rest),
                "bytes": sum(r["bytes"] for r in rest),
                "backed_up_bytes": sum(r["backed_up_bytes"] for r in rest)}]
        return out

    by_kind = grouped("a.kind")
    return {
        "files": sum(r["files"] for r in by_kind),
        "bytes": sum(r["bytes"] for r in by_kind),
        "backed_up_bytes": sum(r["backed_up_bytes"] for r in by_kind),
        "by_kind": by_kind,
        "by_year": grouped("substr(a.date_key, 1, 4)", order="label DESC"),
        "by_camera": grouped("COALESCE(NULLIF(a.camera, ''), '')", STORAGE_TOP),
        # The first folder of the path inside the library.
        "by_folder": grouped(
            "CASE WHEN instr(a.rel_path, '/') > 0 "
            "THEN substr(a.rel_path, 1, instr(a.rel_path, '/') - 1) ELSE '' END", STORAGE_TOP),
        "by_type": grouped("LOWER(a.ext)", STORAGE_TOP),
    }


# ---------------------------------------------------------------------------
# Largest files — a worklist, not a verdict
# ---------------------------------------------------------------------------
#
# Size alone is only a proxy for "this doesn't belong in a personal library" —
# a long family video is large too. `no_camera` narrows the guess using
# metadata Ninaivu already extracts (nothing new is detected here): no EXIF
# camera, and for video, a runtime well past what a phone clip usually is.
# It is a badge, never a filter, for the same reason an automatic face match
# is "suggested" rather than "decided" — the human still looks at each row.

#: Below this, "largest files" stops being a useful worklist and starts being
#: noise — most personal libraries have plenty of ordinary photos and short
#: clips well under this line.
DEFAULT_LARGE_FILE_FLOOR = 500 * 1024 * 1024

#: A video this long is not a phone clip, whatever else is true about it.
LONG_VIDEO_SECONDS = 15 * 60


def _not_camera_shaped(row: dict[str, Any]) -> bool:
    if row.get("camera") or row.get("date_source") != "mtime":
        return False
    if row.get("kind") == "video":
        return bool(row.get("duration") and float(row["duration"]) >= LONG_VIDEO_SECONDS)
    return True


def _damaged_video(row: dict[str, Any]) -> bool:
    """Whether a listed video is damaged at its source (see
    media/video_damage.py). Only a video the scan could not read a length
    or a picture size from is looked at, so the list stays quick."""
    if row.get("kind") != "video" or (row.get("duration") and row.get("width")):
        return False
    from ..media import video_damage                         # noqa: PLC0415
    return video_damage.damaged(Path(row["root"]) / row["rel_path"])


@admin_bp.get("/api/admin/large-files")
@require_admin
def large_files():
    """The biggest files in the library nobody has said "keep" to yet."""
    cfg = _cfg()
    conn = _conn()
    libraries = cfg.libraries or ([cfg.active_root] if cfg.active_root else [])
    if not libraries:
        return jsonify({"items": [], "total": 0, "floor_mb": DEFAULT_LARGE_FILE_FLOOR // (1024 * 1024)})

    try:
        floor = int(float(request.args.get("min_mb", 0)) * 1024 * 1024)
    except (TypeError, ValueError, OverflowError):     # "inf" floats, then overflows
        floor = 0
    if floor <= 0:
        floor = DEFAULT_LARGE_FILE_FLOOR
    # SQLite's integers are 64-bit; a floor past that was a 500, not "nothing".
    floor = min(floor, 2 ** 63 - 1)
    limit = max(1, min(500, request.args.get("limit", 200, type=int) or 200))

    rows, total = db.query_assets(
        conn, libraries, max_visibility=2, min_size=floor,
        exclude_reviewed_large=True, sort="size_desc", limit=limit)

    items = []
    for row in rows:
        items.append({
            "damaged": _damaged_video(row),
            "id": row["id"],
            "filename": row["filename"],
            "folder": row["folder"],
            "kind": row["kind"],
            "ext": row.get("ext"),
            "size": row["size"],
            "duration": row["duration"],
            "captured_at": row["captured_at"],
            "camera": row["camera"],
            "thumb": bool(row.get("thumb")),
            "thumb_v": media.thumb_version(row, _recipe()) if row.get("thumb") else "",
            "no_camera": _not_camera_shaped(row),
        })
    return jsonify({
        "items": items,
        "total": total,
        "floor_mb": floor // (1024 * 1024),
    })


@admin_bp.post("/api/admin/large-files/keep")
@require_admin
def keep_large_files():
    """Stop asking about these on the largest-files screen.

    Nothing about the files themselves changes — see
    :func:`db.mark_large_files_reviewed`. Deleting instead is the ordinary
    ``/api/delete`` (password, moved to the bin, not erased) — this route
    only ever dismisses.
    """
    data = json_object()
    ids = data.get("ids")
    if (not isinstance(ids, list) or not ids or len(ids) > 5000
            or not all(isinstance(i, int) and not isinstance(i, bool)
                       and 0 < i < 2 ** 63 for i in ids)):
        return jsonify({"error": "Send a list of up to 5000 item ids."}), 400
    conn = _conn()
    kept = db.mark_large_files_reviewed(conn, ids)
    return jsonify({"kept": kept})


# ---------------------------------------------------------------------------
# Role preview — "show me what a guest sees"
# ---------------------------------------------------------------------------

@admin_bp.get("/api/admin/preview")
@require_admin
def preview():
    """Count and sample what a given role (or profile) would actually see.

    This is the check an admin wants before handing out a login: not "what did
    I configure" but "what will they get".
    """
    from .api import _as_id
    cfg = _cfg()
    conn = _conn()
    libraries = cfg.libraries or ([cfg.active_root] if cfg.active_root else [])
    if not libraries:
        return jsonify({"total": 0, "items": []})

    person_id = _as_id(request.args.get("person"))
    if person_id is not None:
        person = auth.get_user(conn, person_id)
        if person is None:
            return jsonify({"error": "No such profile."}), 404
        role = person.role
        label = person.display_name
        # Resolve exactly as a real request would: their assigned folder wins,
        # the legacy scope column is the fallback, admins see everything.
        if person.is_admin:
            roots, scope = libraries, None
        else:
            roots, scope = auth.resolve_library(person.assigned_library, libraries)
            scope = scope or (person.effective_scope or None)
        assignment = person.assigned_library
    else:
        role = request.args.get("role", auth.ROLE_GUEST)
        if role not in auth.ROLES:
            return jsonify({"error": "Unknown role."}), 400
        label = ROLE_LABELS[role]
        assignment = request.args.get("library") or None
        roots, scope = auth.resolve_library(assignment, libraries)
        scope = scope or auth.normalise_scope(request.args.get("scope"))

    limits = {
        "viewer_id": 0,
        "max_visibility": auth.max_visibility_for(role),
        "scope": scope,
    }
    g.date_preview_role = role
    try:
        rows, total = db.query_assets(conn, roots, limit=24, offset=0, **limits)
        stats = db.library_stats(conn, roots, **limits)
    finally:
        g.pop("date_preview_role", None)
    return jsonify({
        "as": label,
        "role": role,
        "role_label": ROLE_LABELS[role],
        "scope": scope,
        "library": assignment,
        "folders": roots,
        "total": total,
        "stats": stats,
        "items": [
            {
                "id": row["id"],
                "name": row["filename"],
                "kind": row["kind"],
                "folder": row["folder"],
                "has_thumb": bool(row["thumb"]),
                # Thumbnails are cached `immutable`; this is what changes when
                # one is rewritten. See _thumb_version in api.py.
                "thumb_v": media.thumb_version(row, _recipe()),
                "visibility": VIS_NAMES[int(row["visibility"])],
            }
            for row in rows
        ],
    })


# ---------------------------------------------------------------------------
# Library folders
# ---------------------------------------------------------------------------

@admin_bp.get("/api/admin/libraries")
@require_admin
def libraries():
    cfg = _cfg()
    return jsonify({"folders": _library_summaries(_conn(), cfg)})


@admin_bp.delete("/api/admin/libraries")
@require_admin
def remove_library():
    """Stop indexing a library folder. Files on disk are never touched."""
    cfg = _cfg()
    conn = _conn()
    path = folder_text(request.args.get("path", ""))
    if not path:
        return jsonify({"error": "Which folder?"}), 400

    others = [root for root in cfg.roots
              if root != path and str(Path(root)) != str(Path(path))]
    # Originals let go of to free space by a two-computer pair this library
    # once had (older Ninaivu) are not on this Mac: removing the folder
    # forgets their rows. A folder folded into another is refused (below).
    away = sum(nested_roots.let_go_in(conn, root) for root in cfg.roots
               if root not in others and not any(nested_roots.relation(root, others)))
    if away and not request.args.get("let_go"):
        return jsonify({
            **refusal("{count} originals in {name} are not on this Mac: an older two-computer "
                      "setup kept them on the other computer. Removing the folder forgets them. "
                      "Copy them back into the folder first to keep them.",
                      count=away, name=Path(path).name or path),
            "let_go": away,
        }), 409

    assigned = [row for row in conn.execute(
        "SELECT id, display_name, library FROM users "
        "WHERE active=1 AND library IS NOT NULL").fetchall()
        if _assigned_within(row["library"], path)
        # Still inside another library folder (one this folder holds, or one
        # holding it), they go on seeing the same photographs.
        and not auth.resolve_library(row["library"], others)[0]]
    if assigned and not request.args.get("force"):
        names = ", ".join(r["display_name"] for r in assigned[:5])
        return jsonify({
            **(refusal("{names} is assigned to that folder. Reassign them first, or confirm to "
                      "remove it anyway: they will see nothing until they are reassigned.",
                      names=names) if len(assigned) == 1 else
               refusal("{names} are assigned to that folder. Reassign them first, or confirm to "
                       "remove it anyway: they will see nothing until they are reassigned.",
                       names=names)),
            "assigned": [r["display_name"] for r in assigned],
        }), 409

    # What the family did with the photographs only this folder holds goes
    # with it: one click took every name, album place, favourite, caption and
    # capsule place, and re-adding the folder brought none of it back (audit
    # C-07). Say how many photographs that is and ask; a copy of the index is
    # taken before anything goes.
    losing = sum(_losing_with(conn, root, others) for root in cfg.roots
                 if root not in others)
    if losing and not request.args.get("force"):
        name = Path(path).name or path
        return jsonify({
            **refusal("{count} photographs in {name} have voice stories, albums, favourites, "
                      "names, captions or privacy settings. Removing the folder forgets them, "
                      "and hidden or private photographs would be shown to the family if it "
                      "is added again; a copy of the index is kept first, and your files are "
                      "not touched.",
                      count=losing, name=name),
            "losing": losing,
            "assigned": [r["display_name"] for r in assigned],
        }), 409

    listed = list(cfg.roots)
    # Folding a nested folder merges and deletes rows too: the copy is taken
    # for it as well, though nothing is lost on purpose (audit D-08).
    folding = any(any(nested_roots.relation(root, others))
                  for root in cfg.roots if root not in others)
    if folding:
        # A let-go original (from an older two-computer setup) cannot follow
        # its row into the other folder, so nothing is folded while any is
        # recorded (nested_roots.bring_back_first).
        held = sum(nested_roots.bring_back_first(cfg, conn, root) for root in cfg.roots
                   if root not in others and any(nested_roots.relation(root, others)))
        if held:
            return jsonify({
                **refusal("{count} originals in this folder are not on this Mac: an older "
                          "two-computer setup kept them on the other computer, so nothing was "
                          "removed. Copy them back into the folder first.", count=held),
                "held": held}), 409
    if losing or folding:
        from ..storage import backup                            # noqa: PLC0415
        try:
            backup.snapshot(cfg.state_dir, Path(cfg.state_dir) / BEFORE_REMOVE,
                            note={"before_remove": {"folder": path, "at": time.time()}})
        except Exception:                                       # noqa: BLE001
            current_app.logger.exception("no copy of the index before removing %s", path)
            return jsonify({"error": "A copy of the index could not be made first, so "
                                     "nothing was removed."}), 500
    if not cfg.remove_library(path):
        return jsonify({"error": "That folder is not in the library."}), 404
    # The index knows a folder by the name it was listed under, which need not
    # be the name asked for ("/photos/" for "/photos", or a link to it):
    # deleting by the request's spelling left every row of the folder behind.
    removed = [root for root in listed if root not in cfg.roots]

    # A folder inside another library folder, or holding one, had every file
    # the two share indexed twice, and people's names, albums, favourites and
    # stories are on both rows. Those rows are folded into the folder that
    # stays rather than deleted with this one (storage/nested_roots.py).
    kept_rows = 0
    for root in removed:
        around, within = nested_roots.relation(root, cfg.roots)
        for kept in within + sorted(around, key=len, reverse=True)[:1]:
            folded = nested_roots.fold(conn, root, kept)
            kept_rows += folded["merged"] + folded["moved"]
            nested_roots.tidy_thumbnails(cfg, folded)

    # Assignments inside the removed folder are deliberately left in place.
    # An assignment that matches no library resolves to *nothing*
    # (auth.resolve_library), whereas clearing it would mean "every library" —
    # removing a child's folder must never hand them the whole house.
    conn.executemany("DELETE FROM assets WHERE root=?", [(root,) for root in removed])
    conn.commit()
    cfg.save()
    auth.audit(conn, current_user().id, "remove_library", path)
    return jsonify({"ok": True, "folders": _library_summaries(conn, cfg),
                    "kept": kept_rows})


#: Under the state folder: the copy of the index taken before a library
#: folder whose photographs carry the family's work is removed.
BEFORE_REMOVE = Path("backups") / "before-remove"


def _losing_with(conn, path: str, others: list[str]) -> int:  # noqa: ANN001
    """How many photographs in the library folder *path* carry something
    people made (a story, an album place, a favourite, a confirmed name, a
    caption, a capsule place, a photograph hidden or made private) and are not also under a folder that stays,
    where storage/nested_roots.py carries them over."""
    around, within = nested_roots.relation(path, others)
    if around:
        return 0                     # all of it is under a folder that stays
    tables = db._tables(conn)                                   # noqa: SLF001
    # Privacy decided photograph by photograph is people's work too: forgotten,
    # the photographs come back at the family's level when the folder is added
    # again (audit D-02). Folder and kind rules outlive the rows; they stay out.
    marks = ["COALESCE(a.caption, '') <> ''", "a.private_to IS NOT NULL",
             "(a.visibility >= 2 AND a.vis_source IN ('manual', 'item', 'private'))"]
    for table, extra in (("stories", ""), ("album_items", ""), ("capsule_items", ""),
                         ("user_assets", " AND x.favorite=1"),
                         ("faces", " AND x.source='confirmed'")):
        if table in tables:
            marks.append(f"EXISTS (SELECT 1 FROM {table} x WHERE x.asset_id=a.id{extra})")
    rows = conn.execute(
        f"SELECT a.rel_path FROM assets a WHERE a.root=? AND ({' OR '.join(marks)})",
        (path,)).fetchall()
    if not within:
        return len(rows)
    return sum(1 for (rel,) in rows
               if not any(nested_roots.inside(str(Path(path) / rel), inner) is not None
                          for inner in within))


@admin_bp.post("/api/admin/libraries/active")
@require_admin
def set_active_library():
    """Choose which folder the console's Visibility tab operates on."""
    cfg = _cfg()
    data = json_object()
    path = folder_text(data.get("path", ""))
    if path not in cfg.roots:
        return jsonify({"error": "That folder is not in the library."}), 404
    cfg.active_root = path
    cfg.save()
    return jsonify({"ok": True, "root": cfg.active_root})


@admin_bp.get("/api/admin/assignable")
@require_admin
def assignable():
    """Folders an admin can hand to a profile: every library folder, plus
    every indexed folder inside one, as absolute paths."""
    cfg = _cfg()
    conn = _conn()
    out: list[dict[str, Any]] = []
    for root in cfg.roots:
        total, rows = db.folder_counts(conn, root)
        out.append({
            "path": root,
            "label": Path(root).name or root,
            "depth": 0,
            "count": total,
            "is_root": True,
        })
        totals: dict[str, int] = {}
        for entry in rows:
            parts = [p for p in entry["folder"].split("/") if p]
            for depth in range(1, len(parts) + 1):
                prefix = "/".join(parts[:depth])
                totals[prefix] = totals.get(prefix, 0) + entry["n"]
        for prefix, count in sorted(totals.items()):
            out.append({
                "path": f"{root}/{prefix}".replace("//", "/"),
                "label": prefix.split("/")[-1],
                "depth": prefix.count("/") + 1,
                "count": count,
                "is_root": False,
            })
    return jsonify({"folders": out})


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

@admin_bp.post("/api/admin/settings")
@require_admin
def settings():
    cfg = _cfg()
    data = json_object()
    changed = []

    # A switch in the console, a number everywhere else. Sampling a clip at
    # several moments is the most expensive pass a scan has — five decodes and
    # five passes through the model per file, which on a processor is hours for
    # a few thousand videos — so a household has to be able to say no to it
    # without hand-editing config.json. Off does not mean videos go untagged:
    # the tagging pass reads their poster frame like any other thumbnail. It
    # means one moment instead of five.
    #
    # Read before anything is written, so a number that makes no sense leaves
    # the whole request alone rather than saving the switches sent with it.
    keyframes = None
    if "video_keyframes" in data:
        wanted = data["video_keyframes"]
        if isinstance(wanted, bool):
            wanted = DEFAULT_VIDEO_KEYFRAMES if wanted else 0
        try:
            keyframes = max(0, min(len(KEYFRAME_POINTS), int(wanted)))
        except (TypeError, ValueError, OverflowError):   # Infinity, 1e400
            return jsonify({"error": "video_keyframes must be a number"}), 400

    # The remote-access fields are checked here too, before any switch is
    # set. They used to be checked after the switches had already been
    # changed on the running server: a mistyped host name answered 400 while
    # open_browsing, say, was already on, unsaved, and the next save of any
    # setting wrote it to disk.
    remote_access = remote_networks = remote_hostname = None
    if "remote_access" in data:
        from ..server import remote                          # noqa: PLC0415
        remote_access = str(data["remote_access"] or "auto").strip().lower()
        if remote_access not in remote.PROVIDERS:
            return jsonify({"error": "remote_access must be one of "
                                     + ", ".join(remote.PROVIDERS)}), 400
    if "remote_networks" in data:
        import ipaddress                                     # noqa: PLC0415
        nets = data["remote_networks"]
        if isinstance(nets, str):
            nets = [n for n in (p.strip() for p in nets.split(",")) if n]
        if not isinstance(nets, list) or not all(isinstance(n, str) for n in nets):
            return jsonify({"error": "remote_networks is a list of address ranges"}), 400
        remote_networks = []
        for n in nets:
            try:
                remote_networks.append(str(ipaddress.ip_network(n.strip(), strict=False)))
            except ValueError:
                return jsonify({"error": "remote_networks: not an address range: "
                                         + n.strip()[:64]}), 400
    if "remote_hostname" in data:
        remote_hostname = str(data["remote_hostname"] or "").strip().lower()
        if remote_hostname and (len(remote_hostname) > 253 or any(
                c.isspace() or c in "/\\@:" for c in remote_hostname)):
            return jsonify({"error": "remote_hostname is a host name"}), 400

    passes_before = {key: bool(getattr(cfg, key, False)) for key in ("ai_enabled", *SCAN_PASSES)}
    for key in ("open_browsing", "nsfw_filter", "hide_screens", "watch", "ai_enabled",
                "ai_gpu", "straighten_auto", "straighten_auto_apply",
                "straighten_requires_face",
                "outside_ai_for_family",
                *SCAN_PASSES):
        if key in data:
            setattr(cfg, key, bool(data[key]))
            changed.append(key)
    if any(getattr(cfg, key, False) and not was for key, was in passes_before.items()):
        # A pass switched on did nothing until the next scan, which on a
        # library nobody adds to could be days. Its work starts now, with
        # nothing read again: only the analysis is carried on (Scanner._run).
        scanner = current_app.config.get("MV_SCANNER")
        if scanner is not None and not scanner.running:
            scanner.start(scopes={Path(root): frozenset() for root in cfg.libraries})
    if "hide_screens" in changed:
        # Hiding a few thousand rows, or scoring vectors tagging already made,
        # is seconds rather than instant; the switch answers straight away.
        threading.Thread(target=_scanner().apply_screen_rule,
                         name="ninaivu-screens", daemon=True).start()
    if keyframes is not None:
        cfg.video_keyframes = keyframes
        changed.append("video_keyframes")
    if "house_name" in data:
        # The name everyone starts with. Family members may keep their own
        # instead, so this is a default rather than a decree.
        cfg.house_name = clean_home_name(data["house_name"])
        changed.append("house_name")
    # Remote access (server/remote.py): which provider, and what it needs.
    if remote_access is not None:
        cfg.remote_access = remote_access
        changed.append("remote_access")
    if remote_networks is not None:
        cfg.remote_networks = remote_networks
        changed.append("remote_networks")
    if remote_hostname is not None:
        cfg.remote_hostname = remote_hostname
        changed.append("remote_hostname")
    if changed:
        cfg.save()
        auth.audit(_conn(), current_user().id, "settings", ", ".join(changed))
    return jsonify({
        "ok": True,
        "changed": changed,
        "settings": {
            "open_browsing": cfg.open_browsing,
            "nsfw_filter": cfg.nsfw_filter,
            "hide_screens": cfg.hide_screens,
            "watch": cfg.watch,
            "ai_enabled": cfg.ai_enabled,
            "ai_gpu": cfg.ai_gpu,
            "video_keyframes": cfg.video_keyframes,
            **{key: getattr(cfg, key) for key in SCAN_PASSES},
            "house_name": cfg.house_name,
            "house_name_effective": house_name(cfg),
            "remote_access": cfg.remote_access,
            "remote_networks": list(cfg.remote_networks or []),
            "remote_hostname": cfg.remote_hostname,
        },
    })


# ---------------------------------------------------------------------------
# Extensions
# ---------------------------------------------------------------------------
#
# The optional pieces outside the core's promise (ninaivu/extensions.py).
# Every one is off until an administrator turns it on here, and the answer
# says, for each, whether anything leaves this computer when it is on and
# where it goes. A change takes effect at the next start.

@admin_bp.get("/api/admin/extensions")
@require_admin
def extensions_listing():
    from .. import extensions
    return jsonify(extensions=extensions.listing(_cfg()),
                   active=[e.name for e in extensions.active(_cfg())])


@admin_bp.post("/api/admin/extensions")
@require_admin
def extensions_switch():
    from .. import extensions
    data = json_object()
    name = data.get("name")
    on = data.get("enabled")
    if not isinstance(name, str) or not name.strip() or not isinstance(on, bool):
        return jsonify(error="Send the extension's name and whether it is on."), 400
    name = name.strip()
    if on and name not in extensions.discover():
        return jsonify(error=f"{name} is not installed on this machine."), 404
    cfg = _cfg()
    extensions.set_enabled(cfg, name, on)
    cfg.save()
    auth.audit(_conn(), current_user().id, "settings",
               f"turned the {name} extension {'on' if on else 'off'}")
    return jsonify(extensions=extensions.listing(cfg),
                   active=[e.name for e in extensions.active(cfg)],
                   restart_needed=True)


# ---------------------------------------------------------------------------
# Ninaivu 5.0: Bitrot & Integrity Scrubber
# ---------------------------------------------------------------------------

import hashlib

_SCRUBBER_RUNNING = False
_SCRUBBER_LOCK = threading.Lock()
_SCRUBBER_PROGRESS = {"total": 0, "processed": 0, "running": False,
                      **{state: 0 for state in db.BITROT_STATES}}
#: Set to end the running check between two files (stop_scrubber).
_SCRUBBER_STOP = threading.Event()
#: The thread the running check is on, so a stop can wait for it.
_SCRUBBER_THREAD: threading.Thread | None = None

def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1048576):
            digest.update(chunk)
    return digest.hexdigest()


def _classify(previous: dict | None, actual_hash: str,
              stat_result) -> tuple[str, str | None]:
    """Decide what this file's new fingerprint means.

    Returns the status and the hash it was compared against.

    The whole value of the scrubber is in this function, and specifically in
    the middle case. A changed hash on its own says nothing: an edit and bit
    rot look identical if you only look at the bytes. What separates them is
    the file's modification time and size — the user's photo editor moves
    both, and decay on disk moves neither. So a different hash beside an
    untouched mtime and size is the one thing nothing legitimate produces,
    and that is what gets reported.
    """
    if previous is None or not previous.get("actual_hash"):
        return "baseline", None

    expected = str(previous["actual_hash"])
    if actual_hash == expected:
        return "verified", expected

    # The bytes differ. Was the file touched?
    old_mtime = previous.get("file_mtime")
    old_size = previous.get("file_size")
    if old_mtime is None or old_size is None:
        # Recorded before Ninaivu kept the file's shape, so the question cannot
        # be answered. Re-baseline rather than raise an alarm we cannot stand
        # behind; the next pass has what it needs.
        return "baseline", expected

    touched = (abs(float(old_mtime) - stat_result.st_mtime) > 0.001
               or int(old_size) != int(stat_result.st_size))
    return ("changed" if touched else "corrupt"), expected


def notifier():
    """The process's notifier, rebuilt whenever the settings change."""
    from ..utils import notify  # noqa: PLC0415

    existing = current_app.config.get("MV_NOTIFY")
    if existing is None:
        existing = notify.from_config(_cfg())
        current_app.config["MV_NOTIFY"] = existing
    return existing


def notify_event(event: str, summary: str, detail: str = "") -> None:
    """Report something, from anywhere, without ever raising.

    The caller is normally a background thread in the middle of doing the
    thing being reported, so a broken webhook must not become a broken
    scrubber.
    """
    try:
        notifier().send(event, summary, detail)
    except Exception as exc:  # noqa: BLE001
        # Never raised to the caller, but not swallowed either: otherwise a
        # broken webhook stays broken, unnoticed, for as long as nobody wonders
        # why the notifications stopped.
        import logging
        logging.getLogger(__name__).warning(
            "notification %r could not be sent: %s: %s", event, type(exc).__name__, exc)


def _notification_settings() -> dict[str, Any]:
    """The notifier's state, and what the console's form was saved with.

    The form used to open empty and send every field when saved, so changing
    one tick box wiped the webhook address and the whole email setup — and
    with them the warnings about failing backups and disks. The password is
    never sent back: only whether one is saved. Nor is the webhook address,
    which is a password too (whoever has a Slack, Discord or ntfy address can
    post to it, or read from it): only its scheme and host, as a hint, which
    sent back unchanged keeps the saved one.
    """
    from ..server import settings_groups  # noqa: PLC0415

    cfg = _cfg()
    webhook = getattr(cfg, "notify_webhook", "") or ""
    return {**notifier().snapshot(), "form": {
        "webhook": settings_groups.masked_url(webhook),
        "webhook_saved": bool(webhook),
        "smtp_host": getattr(cfg, "notify_smtp_host", "") or "",
        "smtp_port": int(getattr(cfg, "notify_smtp_port", 587) or 587),
        "smtp_user": getattr(cfg, "notify_smtp_user", "") or "",
        "smtp_to": getattr(cfg, "notify_smtp_to", "") or "",
        "smtp_password_saved": bool(getattr(cfg, "notify_smtp_password", "")),
    }}


@admin_bp.get("/api/admin/notifications")
@require_admin
def notification_settings():
    return jsonify(_notification_settings())


@admin_bp.post("/api/admin/notifications")
@require_admin
def save_notification_settings():
    from ..utils import notify  # noqa: PLC0415

    cfg = _cfg()
    data = json_object()
    # Check the numbers before changing anything, so a typo is a 400 rather
    # than a 500 that has already half-applied the other settings.
    try:
        if "smtp_port" in data:
            port = int(data["smtp_port"] or 587)
            if not 0 < port < 65536:
                raise ValueError
        if "quiet_hours" in data:
            quiet = max(0, int(float(data["quiet_hours"] or 0) * 3600))
    except (TypeError, ValueError, OverflowError):
        return jsonify({"error": "The SMTP port and quiet hours must be numbers."}), 400
    events = data.get("events") or []
    if not isinstance(events, list):
        return jsonify({"error": "events must be a list."}), 400
    # The same rules the Advanced page applies to these two (an http(s) address,
    # one of the known formats), so the two pages cannot save different things.
    from ..server import settings_groups  # noqa: PLC0415
    saved_webhook = getattr(cfg, "notify_webhook", "") or ""
    if ("webhook" in data and saved_webhook
            and str(data["webhook"]).strip() == settings_groups.masked_url(saved_webhook)):
        # The hint the form was filled with, sent back unchanged: keep the
        # saved address. A field emptied on purpose still removes it, as it
        # always has, and so does webhook_clear.
        data = {k: v for k, v in data.items() if k != "webhook"}
    if data.get("webhook_clear") is True:
        data = {**data, "webhook": ""}
    for short in ("webhook", "webhook_format"):
        if short in data and str(data[short]).strip():
            try:
                settings_groups.coerce(f"notify_{short}", str(data[short]).strip())
            except settings_groups.BadValue as exc:
                return jsonify({"error": str(exc)}), 400
    fields = {
        "notify_webhook": str,
        "notify_webhook_format": str,
        "notify_smtp_host": str,
        "notify_smtp_user": str,
        "notify_smtp_password": str,
        "notify_smtp_to": str,
    }
    changed = []
    for key, cast in fields.items():
        short = key.replace("notify_", "")
        if short in data:
            value = cast(data[short]).strip()
            if key == "notify_smtp_password" and not value:
                continue                    # left blank: keep the saved one
            setattr(cfg, key, value)
            changed.append(short)
    if "smtp_port" in data:
        cfg.notify_smtp_port = port
        changed.append("smtp_port")
    if "smtp_tls" in data:
        cfg.notify_smtp_tls = bool(data["smtp_tls"])
        changed.append("smtp_tls")
    if "events" in data:
        wanted = [e for e in events if isinstance(e, str) and e in notify.EVENTS]
        cfg.notify_events = wanted
        changed.append("events")
    if "quiet_hours" in data:
        cfg.notify_quiet_seconds = quiet
        changed.append("quiet_hours")

    if changed:
        cfg.save()
        current_app.config["MV_NOTIFY"] = None      # rebuilt on next use
        auth.audit(_conn(), current_user().id, "notifications", ", ".join(changed))
    return jsonify({"ok": True, "changed": changed,
                    "settings": _notification_settings()})


@admin_bp.post("/api/admin/notifications/test")
@require_admin
def test_notification():
    """Prove it reaches somebody, ignoring the quiet window."""
    result = notifier().test()
    return jsonify(result)


# ---------------------------------------------------------------------------
# The weekly photograph
#
# Deliberately not folded into the notification settings above. Those go to
# whoever looks after the machine and promise never to contain a photograph,
# a path or a name; this goes to the household and is a photograph of them.
# The mail server is shared because nobody should type it twice.
# ---------------------------------------------------------------------------

def _digest_keeper():
    services = current_app.config.get("MV_SERVICES")
    return getattr(services, "digest", None) if services else None


def _digest_settings() -> dict[str, Any]:
    from ..utils import digest as digest_kit                # noqa: PLC0415

    cfg = _cfg()
    keeper = _digest_keeper()
    sender = digest_kit.from_config(cfg)
    return {
        "enabled": bool(getattr(cfg, "digest_enabled", False)),
        "to": getattr(cfg, "digest_to", "") or "",
        "weekday": int(getattr(cfg, "digest_weekday", digest_kit.DEFAULT_WEEKDAY)),
        "hour": int(getattr(cfg, "digest_hour", digest_kit.DEFAULT_HOUR)),
        "link": getattr(cfg, "digest_link", "") or "",
        # Without a mail server there is nothing to turn on, and saying so is
        # better than a switch that silently does nothing.
        "has_mail_server": bool(getattr(cfg, "notify_smtp_host", "")),
        "ready": sender.configured,
        "last_sent": db.get_meta(_conn(), digest_kit.ALREADY_SENT_KEY) or "",
        "last_error": getattr(keeper, "last_error", None) if keeper else None,
    }


@admin_bp.get("/api/admin/digest")
@require_admin
def digest_settings():
    return jsonify(_digest_settings())


@admin_bp.post("/api/admin/digest")
@require_admin
def save_digest_settings():
    cfg = _cfg()
    data = json_object()
    try:
        weekday = int(data.get("weekday", cfg.digest_weekday))
        hour = int(data.get("hour", cfg.digest_hour))
        if not 0 <= weekday <= 6 or not 0 <= hour <= 23:
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        return jsonify({"error": "The day must be 0–6 and the hour 0–23."}), 400

    changed = []
    for key in ("to", "link"):
        if key in data:
            setattr(cfg, f"digest_{key}", str(data[key] or "").strip())
            changed.append(key)
    if "enabled" in data:
        cfg.digest_enabled = bool(data["enabled"])
        changed.append("enabled")
    if "weekday" in data:
        cfg.digest_weekday = weekday
        changed.append("weekday")
    if "hour" in data:
        cfg.digest_hour = hour
        changed.append("hour")
    if changed:
        cfg.save()
        auth.audit(_conn(), current_user().id, "digest", ", ".join(changed))
        keeper = _digest_keeper()
        if keeper is not None:
            # Turning it on should not wait for the next restart.
            keeper.start() if cfg.digest_enabled else keeper.stop(timeout=1.0)
    return jsonify({"ok": True, "changed": changed, "settings": _digest_settings()})


@admin_bp.get("/api/admin/digest/preview")
@require_admin
def digest_preview():
    """What would go out today, without sending it.

    "Untestable until Sunday" is how a weekly thing ships broken.
    """
    from ..utils import digest as digest_kit                # noqa: PLC0415

    cfg = _cfg()
    roots = cfg.roots or ([cfg.active_root] if cfg.active_root else [])
    built = digest_kit.build(cfg, _conn(), roots)
    if not built["ready"]:
        return jsonify({"ready": False, "reason": built["reason"]})
    item = built["item"]
    return jsonify({
        "ready": True,
        "subject": built["subject"],
        "asset_id": item.get("id"),
        "year": item.get("year"),
        "faces": item.get("face_count"),
        "others": built["others"],
        "has_picture": built["has_picture"],
    })


@admin_bp.post("/api/admin/digest/send")
@require_admin
def digest_send_now():
    """Send one now, whatever day it is. Still refuses an empty day."""
    keeper = _digest_keeper()
    if keeper is None:
        return jsonify({"error": "The digest is not running on this server."}), 503
    result = keeper.run(force=True)
    auth.audit(_conn(), current_user().id, "digest_sent",
               result.get("subject") or result.get("reason") or "")
    return jsonify(result)


#: How a storage check is remembered across a restart (storage/resume.py).
SCRUBBER_RESUME = "scrubber"
#: Files checked between notes of how far the check has got.
SCRUBBER_CHECKPOINT = 200
#: The counts a check carries across a restart or a Stop, so the alert at the
#: end is about the whole pass rather than only the part after the restart.
SCRUBBER_FOUND = ("verified", "corrupt", "missing", "baseline", "changed",
                  "unreadable", "unavailable")

#: What happens after a check reaches the end, per library index: the repair
#: hand-off (Repairer.after_check), registered by the app when it builds its
#: Repairer (:func:`after_every_check`). Keyed by the index's path so two apps
#: in one process (the tests make many) never hand each other's checks over.
_AFTER_CHECK: dict[str, Callable[[], None]] = {}


def after_every_check(db_path: Path | str, on_done: Callable[[], None] | None) -> None:
    """Make *on_done* what every check of *db_path* does when it finishes.

    The repair hand-off used to be passed in by the one caller that knew
    about it, the nightly schedule. A check carried on after a restart was
    started by start-up, which did not, so a check interrupted by a reboot
    ran to the end and nothing repaired what it found until the next
    scheduled check, a week later. Registered once here, every way a check
    can start (the schedule, start-up, the Start button) ends the same way.
    """
    key = str(db_path)
    if on_done is None:
        _AFTER_CHECK.pop(key, None)
    else:
        _AFTER_CHECK[key] = on_done


def start_scrubber_job(db_path: Path | str, after_id: int = 0,
                       scanner=None, notify=None,
                       on_done: Callable[[], None] | None = None) -> bool:
    """Start the storage check in the background. False if one is running.

    *after_id* carries a check on from the last file it had reached, which is
    how start-up picks up one a restart interrupted. *on_done* is called when
    a check reaches the end (ninaivu/storage/repair.py repairs what it found);
    left out, it is whatever :func:`after_every_check` registered for this
    index, so a check carried on after a restart hands over to repair too.

    *notify(event, summary, detail)* is how the findings are reported. The
    check runs on a thread of its own, outside any request, where
    ``notify_event`` cannot see the app's settings; so a start from a request
    carries the app along, and start-up passes its own notifier.
    """
    global _SCRUBBER_RUNNING
    if notify is None and has_app_context():
        app = current_app._get_current_object()

        def notify(event: str, summary: str, detail: str = "") -> None:
            with app.app_context():
                notify_event(event, summary, detail)
    global _SCRUBBER_THREAD
    with _SCRUBBER_LOCK:
        if _SCRUBBER_RUNNING:
            return False
        _SCRUBBER_RUNNING = True
        _SCRUBBER_STOP.clear()
    if on_done is None:
        on_done = _AFTER_CHECK.get(str(db_path))

    def run() -> None:
        if scanner is None:
            finished = _run_scrubber(db_path, int(after_id or 0), notify=notify)
        else:
            from ..media.scanner import CLAIM_STORAGE_CHECK    # noqa: PLC0415
            # Whether the check holds the indexer now. It lets go while it
            # only waits for its turn (overnight mode, somebody watching a
            # video): it used to hold it through the wait, so a check carried
            # on after an afternoon restart stood the indexer down until
            # night, and photographs copied in meanwhile were not in the
            # library all day. Taken back the moment the check may read.
            # Each let-go is matched by one take-back, and the last word is
            # always a let-go.
            holding = [True]
            # The check only reads. On a library whose disks are all
            # solid-state, a scan that has finished walking carries on beside
            # it, thumbnails and analysis both (Scanner.defer): only the walk
            # waits. It used to stop the analysis for the whole check, and the
            # two took turns for hours.
            beside = _beside_a_reader(scanner)

            def aside(waiting: bool) -> None:
                if waiting and holding[0]:
                    holding[0] = False
                    scanner.resume(CLAIM_STORAGE_CHECK)
                elif not waiting and not holding[0]:
                    holding[0] = True
                    scanner.defer(CLAIM_STORAGE_CHECK, **beside)

            scanner.defer(CLAIM_STORAGE_CHECK, **beside)
            try:
                finished = _run_scrubber(
                    db_path, int(after_id or 0),
                    workload=getattr(scanner, "workload", None), notify=notify,
                    between=_letting_the_indexer_through(
                        scanner, CLAIM_STORAGE_CHECK, beside),
                    aside=aside)
            finally:
                if holding[0]:
                    scanner.resume(CLAIM_STORAGE_CHECK)
        if finished and on_done is not None:
            try:
                on_done()
            except Exception:                                # noqa: BLE001
                import logging
                logging.getLogger(__name__).exception("after the storage check")

    thread = threading.Thread(target=run, name="ninaivu-scrubber", daemon=True)
    _SCRUBBER_THREAD = thread
    thread.start()
    return True


#: How long the storage check waits for a scan it let through to begin.
STEP_ASIDE_START_SECONDS = 5.0


def _beside_a_reader(scanner) -> dict[str, bool]:
    """How a job that only reads the library holds the indexer: the keywords
    for :meth:`Scanner.defer`, empty where the scan has to stop for it."""
    try:
        from ..media.straighten import library_on_solid_state  # noqa: PLC0415
        cfg = getattr(scanner, "cfg", None)
        if cfg is not None and library_on_solid_state(cfg):
            return {"indexing_may_continue": True}
    except Exception:                                    # noqa: BLE001
        pass
    return {}


def _letting_the_indexer_through(scanner, claim: str,
                                 beside: dict[str, bool] | None = None
                                 ) -> Callable[[], None]:
    """What the storage check does between files while it holds the indexer.

    A check reads the whole library and takes hours on a Pi, and it used to
    hold the indexer for all of them: photographs copied in at breakfast were
    not in the library until the check ended in the evening. When a scan has
    been asked for since the check last looked, the check lets go, waits
    while that scan reads and indexes the new files, and takes the indexer
    back as the scan moves on to analysis, which carries on after the check
    (or beside it, with *beside* from :func:`_beside_a_reader`).
    """
    from ..media.scanner import HAND_OVER_AFTER          # noqa: PLC0415
    seen: list[int | None] = [None]

    def between() -> None:
        asked = getattr(scanner, "queued_requests", None)
        if asked is None or not getattr(scanner, "waiting", False) or asked == seen[0]:
            return
        seen[0] = asked
        if not scanner.resume(claim):
            # Somebody else holds the indexer too: nothing was started.
            scanner.defer(claim, **(beside or {}))
            return
        _SCRUBBER_PROGRESS["held"] = "letting new files be indexed"
        try:
            began = time.monotonic()
            while not _SCRUBBER_STOP.is_set():
                status = scanner.progress.snapshot().get("status")
                if scanner.running and status not in ("paused", *HAND_OVER_AFTER):
                    break
                if (not scanner.running
                        and time.monotonic() - began > STEP_ASIDE_START_SECONDS):
                    break
                time.sleep(0.2)
        finally:
            scanner.defer(claim, **(beside or {}))
            seen[0] = scanner.queued_requests
            _SCRUBBER_PROGRESS["held"] = ""

    return between


def stop_scrubber(timeout: float | None = None) -> bool:
    """Ask the running storage check to end after the file it is reading.

    True if one was running. With *timeout*, waits up to that long for it to
    let go. A stopped check is not picked up again after a restart; Start
    carries on from the file it had reached.
    """
    with _SCRUBBER_LOCK:
        running = _SCRUBBER_RUNNING
        if running:
            _SCRUBBER_STOP.set()
        thread = _SCRUBBER_THREAD
    if running and timeout is not None and thread is not None \
            and thread is not threading.current_thread():
        thread.join(timeout)
    return running


def _run_scrubber(db_path: Path | str, after_id: int = 0, workload=None, notify=None,
                  between: Callable[[], None] | None = None,
                  aside: Callable[[bool], None] | None = None) -> bool:
    """Read every file and compare it with its fingerprint. True when it
    reached the end, rather than stopping early.

    *workload* (ninaivu/server/workload.py) is asked before each file, so a
    check that reads the whole library makes way for somebody watching a
    video from it. *between* is called at each checkpoint (see
    _letting_the_indexer_through). *aside(True)* is called when the check
    starts waiting for its turn and *aside(False)* when it may go on (see
    start_scrubber_job). :func:`stop_scrubber` ends it between two files, and
    while it waits for its turn.
    """
    global _SCRUBBER_RUNNING
    from ..storage import resume                          # noqa: PLC0415

    # Everything from the first line is under the ``try``: the running flag was
    # set by the caller, and only the ``finally`` clears it. When the set-up
    # below raised — "database is locked" while a scan wrote, the realistic
    # case — the thread died with the flag still up, and every later Start
    # answered "already running" until Ninaivu was restarted.
    try:
        conn = db.connect(db_path)
        # In id order, so "how far it got" is one number. A check started again
        # after a restart reads the whole library afresh and would otherwise take
        # every file again from the first.
        rows = conn.execute(
            "SELECT id, root, rel_path, size FROM assets WHERE trashed=0 AND id > ? "
            # An original let go of, kept on the Secondary, is not here to read.
            "AND NOT EXISTS (SELECT 1 FROM mugil_let_go g WHERE g.root=assets.root "
            "AND g.rel_path=assets.rel_path) ORDER BY id", (after_id,)).fetchall()
        already = conn.execute(
            "SELECT COUNT(*) FROM assets WHERE trashed=0 AND id <= ?",
            (after_id,)).fetchone()[0] if after_id else 0
        total = len(rows) + int(already)
        found = _found_so_far(conn, after_id)
        _SCRUBBER_PROGRESS.update(
            total=total, processed=int(already), running=True, held="",
            stopped_at=0, **found)
        # A library whose drive is away is not a library whose files are gone.
        # Under a ``nofail`` mount the folder is still there, empty, and every
        # file in it was marked missing, which automatic repair then "fixed" by
        # copying the library onto the system disk. Its files are counted as
        # unavailable and their last result is left as it was.
        from ..storage import roots as roots_kit          # noqa: PLC0415
        present: dict[str, bool] = {}
        resume.want(conn, SCRUBBER_RESUME, {"after_id": after_id, "found": found})

        def say(reason):
            _SCRUBBER_PROGRESS["held"] = reason or ""
            if aside is not None:
                aside(bool(reason))

        # Written about once a second rather than once per file: on a library
        # of small photographs the commit, not the hashing, was most of each
        # file's cost. Gathered here and written in one go (db.record_bitrot_checks),
        # so no transaction stays open while the next file is read.
        pending: list[tuple] = []
        last_write = time.monotonic()
        reached = after_id
        for index, r in enumerate(rows, start=1):
            stopped = _SCRUBBER_STOP.is_set()
            if not stopped and workload is not None:
                # With the stop, so Stop is heard while the check waits: in
                # overnight mode a check started (or carried on after a
                # restart) in the afternoon waited here until night, and
                # Stop did nothing for all those hours. A wait the stop
                # ended (False) ends the check here, before the file.
                stopped = workload.wait_turn(
                    "check", stop=_SCRUBBER_STOP, on_hold=say) is False
            if stopped:
                # Asked to stop: what was read is kept, and a restart does
                # not bring the check back. Start carries on from here.
                db.record_bitrot_checks(conn, pending)
                resume.done(conn, SCRUBBER_RESUME)
                _SCRUBBER_PROGRESS["stopped_at"] = reached
                return False
            asset_id = int(r["id"])
            root = r["root"]
            rel_path = r["rel_path"]
            full_path = Path(root) / rel_path
            if root not in present:
                present[root] = roots_kit.root_present(root)
            elif present[root] and not full_path.is_file():
                # Asked again when a file is missing: the drive may have
                # dropped off part-way through the check.
                present[root] = roots_kit.root_present(root)
            if not present[root]:
                _SCRUBBER_PROGRESS["unavailable"] += 1
                _SCRUBBER_PROGRESS["processed"] += 1
                continue
            previous = db.last_bitrot_fingerprint(conn, asset_id)

            if not full_path.is_file():
                pending.append((asset_id, root, rel_path,
                                previous.get("actual_hash") if previous else None,
                                None, "missing", None, None))
                _SCRUBBER_PROGRESS["missing"] += 1
            else:
                try:
                    stat_result = full_path.stat()
                    actual_hash = _hash_file(full_path)
                except OSError:
                    pending.append((asset_id, root, rel_path,
                                    previous.get("actual_hash") if previous else None,
                                    None, "unreadable", None, None))
                    _SCRUBBER_PROGRESS["unreadable"] += 1
                else:
                    status, expected = _classify(previous, actual_hash, stat_result)
                    pending.append((asset_id, root, rel_path, expected, actual_hash,
                                    status, stat_result.st_mtime, stat_result.st_size))
                    _SCRUBBER_PROGRESS[status] = _SCRUBBER_PROGRESS.get(status, 0) + 1
            _SCRUBBER_PROGRESS["processed"] += 1
            reached = asset_id
            checkpoint = index % SCRUBBER_CHECKPOINT == 0
            if checkpoint or time.monotonic() - last_write > 1.0:
                db.record_bitrot_checks(conn, pending)
                pending = []
                last_write = time.monotonic()
            if checkpoint:
                resume.want(conn, SCRUBBER_RESUME, {
                    "after_id": asset_id,
                    "found": {k: int(_SCRUBBER_PROGRESS.get(k) or 0)
                              for k in SCRUBBER_FOUND}})
                if between is not None:
                    between()
        db.record_bitrot_checks(conn, pending)
        resume.done(conn, SCRUBBER_RESUME)
        _report_scrubber_findings(notify)
        return True
    except Exception:                                    # noqa: BLE001
        import logging
        logging.getLogger(__name__).exception("the storage check stopped early")
        return False
    finally:
        with _SCRUBBER_LOCK:
            _SCRUBBER_RUNNING = False
            _SCRUBBER_PROGRESS["running"] = False


def _found_so_far(conn, after_id: int) -> dict[str, int]:
    """What the pass being carried on from *after_id* had already found.

    The counts used to start again from nought whenever a check carried on,
    after a restart or a Stop and Start. The alert at the end is built from
    them, so a check that found three damaged files before a reboot and none
    after it ended by saying nothing at all: "0 files changed on disk" is not
    sent. They are written into the check's resume record at every
    checkpoint, beside the file it had reached, and read back here when that
    is where the check carries on from. A Stop crosses the record off, so a
    check stopped from the Storage page carries on with the counts it was
    left showing instead, when it carries on from where it stopped.
    """
    from ..storage import resume                          # noqa: PLC0415
    found = {k: 0 for k in SCRUBBER_FOUND}
    if not after_id:
        return found
    saved: Any = None
    try:
        record = resume.wanted(conn).get(SCRUBBER_RESUME) or {}
    except sqlite3.Error:
        record = {}
    if int(record.get("after_id") or 0) == int(after_id):
        saved = record.get("found")
    elif int(_SCRUBBER_PROGRESS.get("stopped_at") or 0) == int(after_id):
        saved = {k: _SCRUBBER_PROGRESS.get(k) for k in SCRUBBER_FOUND}
    if isinstance(saved, dict):
        for k in SCRUBBER_FOUND:
            try:
                found[k] = max(0, int(saved.get(k) or 0))
            except (TypeError, ValueError):
                pass
    return found


def _report_scrubber_findings(notify=None) -> None:
    """Tell somebody if the pass found anything worth acting on.

    Only the states that mean something is wrong, and only when there are any.
    A pass that verifies everything is the normal case and sends nothing —
    a notification that arrives every night is one nobody reads.
    """
    notify = notify or notify_event
    corrupt = _SCRUBBER_PROGRESS.get("corrupt", 0)
    missing = _SCRUBBER_PROGRESS.get("missing", 0)
    unreadable = _SCRUBBER_PROGRESS.get("unreadable", 0)

    if corrupt:
        notify(
            "integrity",
            f"{corrupt} file(s) changed on disk",
            f"An integrity pass found {corrupt} file(s) whose contents differ "
            "from the last check while the file itself was not edited. That is "
            "what bit rot looks like. Check the Storage integrity panel, and "
            "restore those files from a backup.")
    if missing or unreadable:
        notify(
            "missing",
            f"{missing + unreadable} file(s) could not be read",
            f"{missing} indexed file(s) are no longer at their path and "
            f"{unreadable} could not be opened. A disconnected drive explains "
            "both, and so does a deletion outside Ninaivu.")


@admin_bp.post("/api/admin/scrubber/start")
@require_admin
def start_scrubber():
    # A check stopped from here carries on from the file it had reached.
    after = int(_SCRUBBER_PROGRESS.get("stopped_at") or 0)
    if not start_scrubber_job(_cfg().db_path, after, scanner=_scanner()):
        return jsonify({"ok": False, "message": "Scrubber is already running", "progress": _SCRUBBER_PROGRESS})
    return jsonify({"ok": True, "message": "Scrubber started", "progress": _SCRUBBER_PROGRESS})


@admin_bp.post("/api/admin/scrubber/stop")
@require_admin
def stop_scrubber_route():
    if not stop_scrubber():
        return jsonify({"ok": False, "message": "No storage check is running",
                        "progress": _SCRUBBER_PROGRESS})
    return jsonify({"ok": True, "message": "The storage check stops after the file it is reading",
                    "progress": _SCRUBBER_PROGRESS})


#: How long the totals are reused while a check runs. The page asks every two
#: seconds, and working them out reads the whole record of every pass; what
#: moves second by second is the progress, which is not part of this.
SCRUBBER_FRESH_FOR = 10.0
_scrubber_seen: dict[str, Any] = {"at": 0.0, "key": None, "summary": None, "issues": None}
_scrubber_seen_lock = threading.Lock()


@admin_bp.get("/api/admin/scrubber/status")
@require_admin
def scrubber_status():
    conn = _conn()
    # A problem found is shown at once; the same totals otherwise wait their
    # turn. Idle, nothing is written, so there is nothing to wait for.
    key = (str(_cfg().db_path), *(int(_SCRUBBER_PROGRESS.get(state, 0) or 0)
                                  for state in ("corrupt", "missing", "unreadable")))
    now = time.monotonic()
    with _scrubber_seen_lock:
        seen = dict(_scrubber_seen)
    if (_SCRUBBER_PROGRESS.get("running") and seen["summary"] is not None
            and seen["key"] == key and now - seen["at"] < SCRUBBER_FRESH_FOR):
        summary, issues = dict(seen["summary"]), list(seen["issues"])
    else:
        summary = db.get_bitrot_summary(conn)
        # The latest check of each file: one since repaired is not listed still.
        issues = db.current_bitrot_issues(conn, limit=60)
        with _scrubber_seen_lock:
            _scrubber_seen.update(at=now, key=key, summary=dict(summary), issues=list(issues))
    summary["progress"] = _SCRUBBER_PROGRESS
    summary["recent_issues"] = issues
    return jsonify(summary)


@admin_bp.post("/api/admin/scrubber/removed")
@require_admin
def scrubber_removed():
    """The files the storage check could not find were removed on purpose,
    in Finder or another program: recorded as deleted, as the bin records
    it, and forgotten, so they are no longer listed as missing and nothing
    puts them back (storage/on_purpose.py). ``ids``: some of them; left out,
    all of them."""
    from ..storage import on_purpose                      # noqa: PLC0415
    data = json_object()
    ids = data.get("ids")
    if ids is not None and (not isinstance(ids, list)
                            or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids)):
        return jsonify({"error": "ids must be a list of numbers", "status": 400}), 400
    cfg = _cfg()
    conn = _conn()
    result = on_purpose.mark_removed(conn, ids, roots=cfg.library_roots)
    for base in result.pop("thumbs"):
        media.remove_thumbnails(cfg.thumbs_dir, base, cfg.thumb_sizes, cfg.thumb_format)
    with _scrubber_seen_lock:
        _scrubber_seen.update(at=0.0, summary=None, issues=None)
    if result["removed"]:
        auth.audit(conn, current_user().id, "removed_on_purpose",
                   f"{result['removed']} not found by the storage check")
    return jsonify(result)



# ---------------------------------------------------------------------------
# Stopping, from outside
# ---------------------------------------------------------------------------

#: Addresses a stop request may come from. Loopback and nothing else: this
#: endpoint is for a script running on the same machine, and a server that can
#: be stopped from the network is a server anybody on the network can stop.
LOOPBACK = {"127.0.0.1", "::1", "::ffff:127.0.0.1", "localhost"}

#: Headers a reverse proxy adds. Their presence means the loopback address is
#: the proxy's, not the person's. One list, kept in server/auth.py, because the
#: first-run setup asks the same question (see ``auth.request_is_local``).
_FORWARDING_HEADERS = auth.FORWARDING_HEADERS


def from_this_machine() -> bool:
    """Whether the request really started on this computer.

    Behind Caddy or nginx every request arrives from 127.0.0.1. With
    ``trusted_proxies`` set, ProxyFix has already put the real client address
    in ``remote_addr``; without it, a forwarded request is somebody else's and
    must not pass for local.
    """
    return auth.request_is_local(int(getattr(_cfg(), "trusted_proxies", 0) or 0))


def _own_addresses() -> set[str]:
    """Every address this computer answers on, loopback included.

    The name resolution itself is bounded (:func:`tls.resolve_own_name`):
    this runs on every admin request, and on a network where the machine's
    own name takes the full resolver timeout to resolve, each request would
    otherwise wait it out.
    """
    from ..utils import tls                            # noqa: PLC0415
    return set(LOOPBACK) | set(tls.resolve_own_name())


def from_this_computer() -> bool:
    """Whether the browser is on the computer Ninaivu runs on, however it got here.

    Wider than :func:`from_this_machine`, on purpose. Opening the console as
    ``ninaivu-admin.local`` or by the computer's own network address reaches the
    server from that address, not from loopback, so a person sitting at the
    Ninaivu computer was told the file browser "only opens on the computer the
    server is running on". The address is still one only this computer can
    make a connection from. Stopping the server keeps the loopback-only rule.
    """
    if from_this_machine():
        return True
    proxied = any(request.headers.get(h) for h in _FORWARDING_HEADERS)
    if proxied and not int(getattr(_cfg(), "trusted_proxies", 0) or 0):
        return False
    address = (request.remote_addr or "").strip()
    if address.startswith("::ffff:"):
        address = address[len("::ffff:"):]
    return bool(address) and (address in _own_addresses() or _is_own_address(address))


def _is_own_address(address: str) -> bool:
    """Whether *address* belongs to one of this computer's own interfaces.

    The host name lists only some of them. On a Mac it missed the Tailscale
    address (100.x) and the second network card, so opening the console on
    the Mac by its Tailscale name hid "Show in Finder" from the one person it
    is for. Only an address a network card here holds can be bound to.
    """
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as probe:
            probe.bind((address, 0))
        return True
    except (OSError, ValueError):
        return False


@admin_bp.post("/api/admin/shutdown")
def shutdown():
    """Stop Ninaivu properly, at the request of something on this machine.

    Not behind :func:`require_admin`, and deliberately so — the caller is
    ``stop.bat``, which has no session and no password to offer. It proves
    itself instead with the token from the run file in the state directory,
    which is written readable only by the account Ninaivu runs as. Anybody able
    to read that file can already stop the process by other means; anybody who
    cannot read it gets a 404 from here.

    404, not 403, because a route that answers "wrong token" is a route that
    confirms it exists and invites guessing at the right one.
    """
    if not from_this_machine():
        return jsonify({"error": "not found"}), 404

    stopper = current_app.config.get("MV_SHUTDOWN")
    expected = current_app.config.get("MV_STOP_TOKEN")
    if not stopper or not expected:
        return jsonify({"error": "not found"}), 404

    data = json_body()
    data = data if isinstance(data, dict) else {}       # still 404, never 400
    offered = str(data.get("token") or request.headers.get("X-Ninaivu-Token") or "")
    # Constant time, because the comparison is the whole of the check.
    import hmac

    # As bytes: compare_digest raises on a str with anything but ASCII in it.
    if not hmac.compare_digest(offered.encode("utf-8"), str(expected).encode("utf-8")):
        return jsonify({"error": "not found"}), 404

    conn = _conn()
    user = current_user()
    auth.audit(conn, getattr(user, "id", None), "shutdown",
               "asked to stop from this machine")
    # The answer goes out before anything is taken down, so the caller is told
    # the request was accepted rather than left holding a dropped connection
    # and having to guess whether it worked.
    stopper()
    return jsonify({"stopping": True})


# ---------------------------------------------------------------------------
# Phone backups (ninaivu/media/phone_backup.py)
# ---------------------------------------------------------------------------

@admin_bp.get("/api/admin/phone-backups")
@require_admin
def phone_backups_overview():
    """Who backs up a phone, and how much of it waits for review."""
    from ..media import phone_backup                         # noqa: PLC0415

    conn = _conn()
    phone_backup.init_schema(conn)
    people = [dict(r) for r in conn.execute(
        "SELECT pb.user_id, COALESCE(u.display_name, u.username, 'Former family member') "
        "AS name, COUNT(DISTINCT pb.device_id) AS phones, "
        "SUM(pb.state IN ('staged','done','duplicate')) AS safe, "
        "SUM(pb.state='staged' AND pu.status='pending') AS waiting, "
        "MAX(pb.finished_at) AS last_backup "
        "FROM phone_backups pb LEFT JOIN users u ON u.id = pb.user_id "
        "LEFT JOIN pending_uploads pu ON pu.id = pb.upload_id "
        "GROUP BY pb.user_id ORDER BY last_backup DESC")]
    return jsonify(trusted=bool(_cfg().phone_backup_trusted), people=people)


@admin_bp.get("/api/admin/phone-keys")
@require_admin
def phone_keys_overview():
    """Every phone key in use, with whose it is (media/phone_keys.py)."""
    from ..media import phone_keys                           # noqa: PLC0415

    conn = _conn()
    phone_keys.init_schema(conn)
    return jsonify(keys=phone_keys.listed(conn),
                   max_file_gb=int(getattr(_cfg(), "phone_upload_max_gb", 8) or 8))


@admin_bp.delete("/api/admin/phone-keys/<int:key_id>")
@require_admin
def phone_keys_revoke_any(key_id):
    """Revoke anybody's phone key: a lost phone, or a key nobody remembers."""
    from ..media import phone_keys                           # noqa: PLC0415

    conn = _conn()
    phone_keys.init_schema(conn)
    if not phone_keys.revoke(conn, key_id):
        return jsonify(error="No such phone key."), 404
    auth.audit(conn, current_user().id, "phone_key_revoked", str(key_id))
    return phone_keys_overview()


@admin_bp.post("/api/admin/phone-backups/settings")
@require_admin
def phone_backups_settings():
    data = json_body()
    if not isinstance(data, dict) or not isinstance(data.get("trusted"), bool):
        return jsonify(error="Send trusted: true or false."), 400
    cfg = _cfg()
    cfg.phone_backup_trusted = data["trusted"]
    cfg.save()
    auth.audit(_conn(), current_user().id, "phone_backup_trust",
               "on" if cfg.phone_backup_trusted else "off")
    return phone_backups_overview()


@admin_bp.post("/api/admin/phone-backups/<int:user_id>/approve")
@require_admin
def phone_backups_approve(user_id):
    """Approve everything one person's phones have backed up, in one go."""
    from .api_phone_backup import file_now                   # noqa: PLC0415

    conn = _conn()
    result = file_now(conn, _cfg(), user_id, current_user().id)
    if result.get("later"):
        return jsonify(error="Wait for the current library operation to finish."), 409
    auth.audit(conn, current_user().id, "phone_backup_approve",
               f"user {user_id}: {result['approved']} filed")
    return jsonify(result)


def scrubber_running() -> bool:
    return _SCRUBBER_RUNNING


# -- repairing what the check found (ninaivu/storage/repair.py) -----------------

def _repairer():
    return current_app.config["MV_SERVICES"].repairer


@admin_bp.get("/api/admin/repair")
@require_admin
def repair_status():
    return jsonify(_repairer().status())


@admin_bp.post("/api/admin/repair")
@require_admin
def repair_start():
    """Put back what the storage check found damaged, from a copy whose bytes
    match what the file was; with ``missing``, what it could not find too."""
    data = json_object()
    ids = data.get("ids")
    if ids is not None and (not isinstance(ids, list)
                            or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids)):
        return jsonify({"error": "ids must be a list of numbers", "status": 400}), 400
    missing = data.get("missing", False)
    if not isinstance(missing, bool):
        return jsonify({"error": "missing must be true or false", "status": 400}), 400
    try:
        # Missing ones only when asked: they may have been removed on purpose.
        status = _repairer().start(ids or None, missing=missing)
    except ValueError as exc:
        return jsonify({"error": str(exc), "status": 409}), 409
    auth.audit(_conn(), current_user().id, "repair", f"{status['waiting']} waiting")
    return jsonify(status)


@admin_bp.post("/api/admin/repair/stop")
@require_admin
def repair_stop():
    _repairer().stop()
    return jsonify(_repairer().status())


@admin_bp.post("/api/admin/repair/settings")
@require_admin
def repair_settings():
    """How often the storage check runs by itself, and whether it repairs."""
    data = json_object()
    cfg = _cfg()
    # Both checked before either is set, so a refused request changes nothing
    # on the running server either. 1e400 arrives as infinity, which int()
    # refuses with OverflowError.
    if "every_days" in data:
        try:
            days = int(data["every_days"])
        except (TypeError, ValueError, OverflowError):
            return jsonify({"error": "every_days must be a number", "status": 400}), 400
        if not 0 <= days <= 365:
            return jsonify({"error": "Between 0 (never) and 365 days.", "status": 400}), 400
    if "automatic" in data and not isinstance(data["automatic"], bool):
        return jsonify({"error": "automatic must be true or false", "status": 400}), 400
    if "every_days" in data:
        cfg.scrub_every_days = days
    if "automatic" in data:
        cfg.scrub_repair = data["automatic"]
    cfg.save()
    return jsonify(_repairer().status())


# ---------------------------------------------------------------------------
# Location privacy: the home zone (ninaivu/utils/location.py)
# ---------------------------------------------------------------------------

def _privacy() -> dict[str, Any]:
    from ..utils import location                            # noqa: PLC0415
    cfg = _cfg()
    conn = _conn()
    inside = None
    zone = location.home_zone(cfg)
    if zone is not None:
        lat, lon, km = zone
        pad_lat = km / 111.0
        inside = int(conn.execute(
            "SELECT COUNT(*) FROM assets WHERE trashed=0 AND gps_lat BETWEEN ? AND ? "
            "AND gps_lon IS NOT NULL AND ninaivu_km(gps_lat, gps_lon, ?, ?) <= ?",
            (lat - pad_lat, lat + pad_lat, lat, lon, km)).fetchone()[0])
    return {"home_lat": cfg.home_lat, "home_lon": cfg.home_lon,
            "home_radius_m": int(cfg.home_radius_m or 300),
            "strip_location": cfg.strip_location, "inside": inside,
            "suggestion": location.suggest_home(conn, list(cfg.roots or ([cfg.active_root] if cfg.active_root else [])))}


@admin_bp.get("/api/admin/privacy")
@require_admin
def privacy_settings():
    return jsonify(_privacy())


@admin_bp.post("/api/admin/privacy")
@require_admin
def save_privacy_settings():
    from ..utils import location                            # noqa: PLC0415
    data = json_object()
    cfg = _cfg()
    # Everything is checked before anything is set. A bad mode sent with
    # "clear" used to answer 400 with the home zone already gone from the
    # running server, so downloads stopped leaving the home location out.
    if "home_lat" in data or "home_lon" in data:
        try:
            lat, lon = float(data.get("home_lat")), float(data.get("home_lon"))
        except (TypeError, ValueError):
            return jsonify({"error": "Give the latitude and longitude as numbers.", "status": 400}), 400
        # NaN compares false with everything, so it passed the range below.
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or lat != lat or lon != lon:
            return jsonify({"error": "That is not a place on Earth.", "status": 400}), 400
    if "home_radius_m" in data:
        try:
            radius = int(data["home_radius_m"])
        except (TypeError, ValueError, OverflowError):
            return jsonify({"error": "The radius must be a number of metres.", "status": 400}), 400
    if "strip_location" in data and data["strip_location"] not in location.MODES:
        return jsonify({"error": "off, home or all", "status": 400}), 400

    if "clear" in data and data["clear"] is True:
        cfg.home_lat = cfg.home_lon = None
    if "home_lat" in data or "home_lon" in data:
        cfg.home_lat, cfg.home_lon = round(lat, 6), round(lon, 6)
    if "home_radius_m" in data:
        cfg.home_radius_m = max(50, min(radius, 20000))
    if "strip_location" in data:
        cfg.strip_location = data["strip_location"]
    cfg.save()
    auth.audit(_conn(), current_user().id, "privacy",
               f"home zone {'set' if cfg.home_lat is not None else 'cleared'}, "
               f"strip {cfg.strip_location}")
    return jsonify(_privacy())


# ---------------------------------------------------------------------------
# XMP sidecars beside the photographs (ninaivu/storage/xmp.py)
# ---------------------------------------------------------------------------

def _xmp():
    return current_app.config["MV_SERVICES"].xmp


@admin_bp.get("/api/admin/xmp")
@require_admin
def xmp_status():
    return jsonify(_xmp().status())


@admin_bp.post("/api/admin/xmp")
@require_admin
def xmp_settings():
    """Turn the sidecars on or off, or write them now (``force`` rewrites all)."""
    data = json_object()
    writer = _xmp()
    cfg = _cfg()
    if "enabled" in data:
        if not isinstance(data["enabled"], bool):
            return jsonify({"error": "enabled must be true or false", "status": 400}), 400
        cfg.xmp_sidecars = data["enabled"]
        cfg.save()
        auth.audit(_conn(), current_user().id, "xmp",
                   "sidecars on" if cfg.xmp_sidecars else "sidecars off")
    if data.get("write") or (data.get("enabled") is True):
        if not cfg.xmp_sidecars:
            return jsonify({"error": "Turn the sidecars on first.", "status": 409}), 409
        try:
            writer.start(force=bool(data.get("force")))
        except ValueError as exc:
            return jsonify({"error": str(exc), "status": 409}), 409
    return jsonify(writer.status())


# ---------------------------------------------------------------------------
# The family archive on a USB drive (ninaivu/storage/keepsake.py)
# ---------------------------------------------------------------------------

def _keepsake():
    return current_app.config["MV_SERVICES"].keepsake


@admin_bp.get("/api/admin/keepsake")
@require_admin
def keepsake_status():
    return jsonify(_keepsake().status())


@admin_bp.post("/api/admin/keepsake")
@require_admin
def keepsake_start():
    """Make (or bring up to date) the archive in ``folder``; ``stop`` stops it;
    ``letter`` alone saves the letter. ``everything`` puts hidden photographs
    in too; ``small`` copies the photographs at 2048 pixels for a small drive."""
    from ..storage.keepsake import LETTER_MAX               # noqa: PLC0415
    data = json_object()
    keeper = _keepsake()
    letter = data.get("letter")
    if letter is not None and (not isinstance(letter, str) or len(letter) > LETTER_MAX):
        return jsonify({"error": "The letter is text, up to 20,000 characters.", "status": 400}), 400
    for flag in ("everything", "small", "stop"):
        if flag in data and not isinstance(data[flag], bool):
            return jsonify({**refusal("{flag} must be true or false", flag=flag), "status": 400}), 400
    if data.get("stop"):
        keeper.stop()
        return jsonify(keeper.status())
    folder = data.get("folder")
    if folder is None:
        if letter is not None:
            keeper.save_letter(letter)
        return jsonify(keeper.status())
    if not isinstance(folder, str):
        return jsonify({"error": "folder is a path", "status": 400}), 400
    try:
        status = keeper.start(folder, everything=data.get("everything") is True,
                              small=data.get("small") is True, letter=letter)
    except ValueError as exc:
        return jsonify({"error": str(exc), "status": 409}), 409
    auth.audit(_conn(), current_user().id, "keepsake",
               f"into {folder}" + (" with hidden photographs" if data.get("everything") is True else ""))
    return jsonify(status)


@admin_bp.get("/api/admin/exact-copies")
@require_admin
def exact_copies_plan():
    """Each group of exact copies, the copy that stays and the ones that
    would go to the recycle bin (storage/exact_copies.py). Only reads."""
    from ..storage import exact_copies                       # noqa: PLC0415
    cfg = _cfg()
    roots = list(cfg.roots or ([cfg.active_root] if cfg.active_root else []))
    answer = exact_copies.plan(_conn(), roots)
    answer["groups"] = answer["groups"][:_whole("limit", 200, 5000)]
    return jsonify(answer)


@admin_bp.post("/api/admin/exact-copies/set-aside")
@require_admin
def exact_copies_set_aside():
    """Move the spare exact copies to the recycle bin, all of them or one
    group's, with the administrator's password, as any delete asks."""
    from ..storage import exact_copies                       # noqa: PLC0415
    from .accounts_api import reauthenticate_limited         # noqa: PLC0415
    cfg = _cfg()
    data = json_body()
    if not isinstance(data, dict):
        return jsonify({**refusal("Send the password."), "status": 400}), 400
    conn = _conn()
    user = current_user()
    answer = reauthenticate_limited(conn, user.id, str(data.get("password", "")))
    if answer is None:
        return jsonify({**refusal("Too many attempts. Wait a few minutes and try again."),
                        "status": 429}), 429
    if not answer:
        return jsonify({**refusal("That password is not right."), "needs_password": True,
                        "status": 401}), 401
    roots = list(cfg.roots or ([cfg.active_root] if cfg.active_root else []))
    fingerprint = data.get("fingerprint")
    done = exact_copies.set_aside(conn, user_id=user.id, roots=roots,
                                  fingerprint=str(fingerprint) if fingerprint else None)
    auth.audit(conn, user.id, "exact_copies",
               f"{done['deleted']} spare exact copies moved to the recycle bin")
    return jsonify(done)


@admin_bp.get("/api/admin/fingerprints")
@require_admin
def fingerprints_status():
    """How far the content fingerprints have got, and the files that are
    exact copies of each other across every library folder, most space
    first (storage/fingerprints.py). ``?limit=`` caps the groups (500)."""
    from ..storage import fingerprints                        # noqa: PLC0415
    try:
        limit = max(0, min(5000, int(request.args.get("limit", 500))))
    except ValueError:
        return jsonify({"error": "limit is a whole number", "status": 400}), 400
    conn = _conn()
    groups = fingerprints.duplicate_groups(conn, limit=limit) if limit else []
    return jsonify({"enabled": fingerprints.enabled(_cfg()),
                    **fingerprints.summary(conn),
                    "duplicates": groups,
                    "spare_bytes": sum(g["spare_bytes"] for g in groups)})


@admin_bp.get("/api/admin/locations/health")
@require_admin
def locations_health():
    """Where each photograph is (4.0, proposal 3; storage/locations.py):
    photographs, how many have a fingerprint of the file as it is now and how
    many wait for one, and whether ``locations`` agrees with the index. Only
    reads: a disagreement is set right by the index check at the next start."""
    from ..storage import locations                           # noqa: PLC0415
    return jsonify(locations.health(_conn()))


@admin_bp.get("/api/admin/space")
@require_admin
def space_report():
    """Where the bytes are (storage/space.py): the library by kind of file,
    year and folder; exact and near duplicates; Ninaivu's own state folder. Only reads. ``?fresh=1`` walks the state folder again
    instead of using the walk from the last few minutes."""
    from ..storage import space                               # noqa: PLC0415
    cfg = _cfg()
    conn = _conn()
    libraries = tuple(cfg.roots or ([cfg.active_root] if cfg.active_root else []))
    library, duplicates = db.cached_aggregate(
        conn, ("space", libraries),
        lambda: (space.library_report(conn, libraries), space.duplicates_report(conn, libraries)),
        max_age=300)
    state = space.cached_state_report(
        cfg.state_dir,
        elsewhere=(("backups", cfg.backup_dir), ("ai_models", cfg.ai_models_dir)),
        fresh=request.args.get("fresh") in ("1", "true"))
    extra: list = []
    forecast = space.forecast(conn, libraries, steps=space.steps_from(library, duplicates, extra))
    return jsonify({"library": library, "duplicates": duplicates, "state": state,
                    "forecast": forecast})


@admin_bp.get("/api/admin/fit")
@require_admin
def fit_report():
    """Would a copy of the library onto ``?target=`` (default: the second
    copy's folder) keep every file? The kind of disk there, and each file
    whose name, case, Unicode spelling or size it could not keep, with a name
    that would work (storage/fit.py). Only reads the index and asks the
    system what kind of disk the folder is on. ``?limit=`` caps the files
    listed (1000); the counts are always whole."""
    from ..storage import fit                                 # noqa: PLC0415
    cfg = _cfg()
    target = folder_text(request.args.get("target") or cfg.mirror_dir or "")
    if not target:
        return jsonify(refusal("Choose a folder to put the files in.")), 400
    limit = _whole("limit", 1000, 10000)
    roots = cfg.roots or ([cfg.active_root] if cfg.active_root else [])
    return jsonify(fit.check_library(_conn(), roots, target, limit=limit))


def _whole(name: str, default: int, top: int) -> int:
    try:
        return max(0, min(top, int(request.args.get(name, default))))
    except ValueError:
        abort(400, description=f"{name} is a whole number")


@admin_bp.get("/api/admin/journal")
@require_admin
def journal_status():
    """The library's change journal (storage/journal.py): the last ``?days=``
    (30) of changes a line per day, kind and folder, and the moments when
    many files went or were written over at once."""
    from ..storage import journal                              # noqa: PLC0415
    days = _whole("days", 30, 366) or 30
    conn = _conn()
    return jsonify({"enabled": journal.enabled(_cfg()), **journal.counts(conn),
                    "days": journal.summary(conn, days=days),
                    "bursts": journal.bursts(conn, days=days)})


@admin_bp.get("/api/admin/journal/changes")
@require_admin
def journal_changes():
    """The changes after row ``?after=`` (0), oldest first, ``?limit=`` (500)
    at a time, optionally of ``?kind=`` only: a cursor to follow."""
    from ..storage import journal                              # noqa: PLC0415
    after = _whole("after", 0, 2 ** 62)
    limit = _whole("limit", 500, 5000) or 500
    kinds = request.args.getlist("kind") or None
    return jsonify(journal.changes_since(_conn(), after, limit=limit, kinds=kinds))


@admin_bp.get("/api/admin/journal/item/<int:asset_id>")
@require_admin
def journal_item(asset_id: int):
    """What happened to one item, oldest first."""
    from ..storage import journal                              # noqa: PLC0415
    return jsonify({"items": journal.history(_conn(), asset_id)})


# The TV album's console routes, on this same blueprint (console only).
from . import tv_album_api  # noqa: E402,F401

# What Siri and Shortcuts ask, through the App Intents in the app's own
# executable (installers/macos/ninaivu_intents.swift).
from . import intents_api  # noqa: E402,F401
from . import apple_photos_api  # noqa: E402,F401
from . import shortcuts_api  # noqa: E402,F401
