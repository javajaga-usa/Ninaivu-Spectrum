"""The console's Siri & Shortcuts page: make the four Shortcuts with one
press, and fetch them on the phone by a QR code, with no Terminal.

Making them makes a new Shortcut key (intents_api.make_key), as ``ninaivu
shortcuts`` does: the Shortcuts made before stop working. The files are kept
for :data:`KEEP_SECONDS` under a random name that only the console's page
and its QR code know, and only from the home network or Tailscale, as the
key itself is.
"""
from __future__ import annotations

import secrets
import shutil
import tempfile
import threading
import time
from pathlib import Path

from flask import abort, jsonify, request, send_file

from ..cli import shortcuts
from ..runtime import apple
from ..server.auth import require_admin
from .admin_api import _cfg, admin_bp

#: How long a made set may be fetched.
KEEP_SECONDS = 15 * 60

_lock = threading.Lock()
_made: dict[str, tuple[float, Path]] = {}


def _tidy() -> None:
    now = time.time()
    for token, (made, folder) in list(_made.items()):
        if now - made > KEEP_SECONDS:
            shutil.rmtree(folder, ignore_errors=True)
            _made.pop(token, None)


def _console_url() -> str:
    """The console's address as the phone will reach it: the one this page
    was opened at, when that is a name, else the usual .local name."""
    host = request.host_url.rstrip("/")
    return host if "localhost" not in host and "127.0.0.1" not in host else shortcuts.CONSOLE_URL


@admin_bp.post("/api/admin/shortcuts")
@require_admin
def shortcuts_make():
    from .intents_api import make_key                          # noqa: PLC0415
    cfg = _cfg()
    key = make_key(Path(cfg.state_dir))
    folder = Path(tempfile.mkdtemp(prefix="ninaivu-shortcuts-", dir=cfg.state_dir))
    written = shortcuts.write(folder, shortcuts.FAMILY_URL, _console_url(), key)
    token = secrets.token_urlsafe(18)
    with _lock:
        _tidy()
        _made[token] = (time.time(), folder)
    base = f"{_console_url()}/api/shortcuts/{token}"
    items = [{"name": path.stem, "signed": signed, "url": f"{base}/{path.name}"}
             for path, signed in written]
    page = f"{base}/"
    qr = None
    if apple.can("qr"):
        target = folder / "qr.png"
        if apple.qr(page, target):
            qr = f"/api/admin/shortcuts/{token}/qr.png"
    return jsonify({"items": items, "page": page, "qr": qr,
                    "expires_in": KEEP_SECONDS})


@admin_bp.get("/api/admin/shortcuts/<token>/qr.png")
@require_admin
def shortcuts_qr(token: str):
    with _lock:
        made = _made.get(token)
    if made is None or not (made[1] / "qr.png").is_file():
        abort(404)
    return send_file(made[1] / "qr.png", mimetype="image/png", max_age=0)


def _held(token: str) -> Path:
    """The made set's folder, for a request from the home network."""
    from .intents_api import _from_home                         # noqa: PLC0415
    if not _from_home((request.remote_addr or "").strip()):
        abort(404)
    with _lock:
        _tidy()
        made = _made.get(token)
    if made is None:
        abort(404)
    return made[1]


@admin_bp.get("/api/shortcuts/<token>/")
def shortcuts_page(token: str):
    """What the QR code opens on the phone: a plain list of the four, each a
    tap away from the Shortcuts app."""
    folder = _held(token)
    links = "".join(
        f'<li><a href="{path.name}">{path.stem}</a></li>'
        for path in sorted(folder.glob("*.shortcut")))
    page = ("<!DOCTYPE html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
            "<title>Ninaivu Shortcuts</title><h1>Ninaivu Shortcuts</h1>"
            f"<p>Tap each to add it to Shortcuts. Then say “Hey Siri” and its name.</p><ul>{links}</ul>")
    return page, 200, {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store",
                       "Referrer-Policy": "no-referrer"}


@admin_bp.get("/api/shortcuts/<token>/<name>")
def shortcuts_file(token: str, name: str):
    folder = _held(token)
    path = folder / name
    if path.suffix != ".shortcut" or path.parent != folder or not path.is_file():
        abort(404)
    response = send_file(path, mimetype="application/octet-stream", as_attachment=True,
                         download_name=name, max_age=0)
    response.headers["Cache-Control"] = "no-store"
    return response
