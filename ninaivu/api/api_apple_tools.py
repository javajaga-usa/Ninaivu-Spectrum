"""What Apple's Vision does with one photograph on request: lift the people
out of it.

Split out of api.py like the others: the routes are on the family app's
blueprint, behind the same gate as the photograph itself.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from flask import abort, jsonify, request, send_file

from ..runtime import apple
from ..server.auth import current_user
from .api import _asset_file, _cfg, _conn, _gate, bp
from ..storage import db

def _cutouts() -> Path:
    folder = Path(_cfg().state_dir) / "cutouts"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@bp.get("/api/cutout/<int:asset_id>")
def cutout(asset_id: int):
    """The people and things in front of this photograph, on transparency,
    as a PNG: for a sticker, a card or a page of a book. Made once and kept,
    named by the photograph and its file, so an edited file makes it anew."""
    row = _gate(db.get_asset(_conn(), asset_id))
    if not current_user().can_download:
        abort(403, description="Guests cannot save cut-outs.")
    if (row.get("kind") or "") != "picture":
        abort(400, description="Only a photograph can be cut out.")
    if not apple.can("lift"):
        abort(409, description="This Mac cannot lift people out of photographs.")
    path = _asset_file(row, viewing=True)
    name = hashlib.sha256(f"{row['id']}:{row.get('size')}:{row.get('mtime')}".encode()).hexdigest()[:24]
    out = _cutouts() / f"{name}.png"
    if not out.exists():
        found = apple.lift(path, out)
        if found is None:
            abort(502, description="Vision could not read this photograph.")
        if not found:
            return jsonify({"found": False, "message": "Nobody stands out from this photograph."}), 404
    download = request.args.get("download") == "1"
    stem = Path(row.get("filename") or "photo").stem
    return send_file(out, mimetype="image/png", as_attachment=download,
                     download_name=f"{stem} cut out.png", max_age=86400)
