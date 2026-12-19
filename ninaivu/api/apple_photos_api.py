"""The console's Apple Photos import: start it, and see how it is going.

The copying itself is runtime/apple_photos.py, done by Ninaivu.app; when it
ends, the new folder is scanned, and the scan files the albums and
favourites.
"""
from __future__ import annotations

import threading
from pathlib import Path

from flask import jsonify

from ..runtime import apple_photos
from ..server.auth import require_admin
from .admin_api import _cfg, _scanner, admin_bp


@admin_bp.get("/api/admin/apple-photos")
@require_admin
def apple_photos_status():
    return jsonify(apple_photos.status())


@admin_bp.post("/api/admin/apple-photos")
@require_admin
def apple_photos_start():
    cfg = _cfg()
    if apple_photos.status()["running"]:
        return jsonify(apple_photos.status()), 202
    root = Path(cfg.active_root)
    if not root.is_dir():
        return jsonify({"error": "The library folder is not available."}), 409
    scanner = _scanner()

    def scan() -> None:
        scanner.start(folders=[str(root / apple_photos.FOLDER)])

    threading.Thread(target=apple_photos.run, args=(root, cfg.state_dir),
                     kwargs={"then": scan}, name="apple-photos", daemon=True).start()
    return jsonify({**apple_photos.status(), "running": True}), 202
