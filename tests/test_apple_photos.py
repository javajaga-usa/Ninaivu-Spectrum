"""Apple Photos brought in: the copies filed into albums and favourites."""
from __future__ import annotations

import json
from pathlib import Path

from ninaivu.runtime import apple_photos
from ninaivu.storage import db


def _record(state_dir: Path, rows: list[dict]) -> None:
    (Path(state_dir) / apple_photos.RECORD).write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_albums_and_favourites_come_across(scanned):
    from ninaivu.server import auth

    cfg, conn, _ = scanned
    auth.bootstrap_admin(conn, "dad", "correcthorse1", "Dad")
    dad = conn.execute("SELECT id FROM users WHERE username='dad'").fetchone()[0]
    rows = conn.execute("SELECT id, root, rel_path FROM assets ORDER BY id LIMIT 3").fetchall()
    path = lambda r: str(Path(r["root"]) / r["rel_path"])           # noqa: E731
    _record(cfg.state_dir, [
        {"id": "A", "files": [{"path": path(rows[0])}], "favourite": True, "hidden": False,
         "albums": ["Goa 2019"]},
        {"id": "B", "files": [{"path": path(rows[1])}], "favourite": False, "hidden": True,
         "albums": ["Goa 2019", "Amma"]},
    ])
    assert apple_photos.file_record(conn, cfg.state_dir) == 2
    assert conn.execute("SELECT favorite FROM user_assets WHERE user_id=? AND asset_id=?",
                        (dad, rows[0]["id"])).fetchone()[0] == 1
    assert db.get_asset(conn, rows[1]["id"])["visibility"] == 2
    albums = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM albums")}
    assert set(db.album_asset_ids(conn, albums["Goa 2019"])) == {rows[0]["id"], rows[1]["id"]}
    assert db.album_asset_ids(conn, albums["Amma"]) == [rows[1]["id"]]
    # Filed once: a second pass has nothing new.
    assert apple_photos.file_record(conn, cfg.state_dir) == 0


def test_a_copy_not_indexed_yet_waits_for_the_next_scan(scanned, tmp_path):
    cfg, conn, _ = scanned
    row = conn.execute("SELECT root, rel_path FROM assets ORDER BY id LIMIT 1").fetchone()
    _record(cfg.state_dir, [
        {"id": "A", "files": [{"path": str(Path(row["root"]) / row["rel_path"])}], "albums": ["One"]},
        {"id": "B", "files": [{"path": str(tmp_path / "not-yet.jpg")}], "albums": ["Two"]},
    ])
    assert apple_photos.file_record(conn, cfg.state_dir) == 1
    assert db.get_meta(conn, apple_photos.FILED) == "1"


def test_without_the_app_nothing_is_tried(monkeypatch, tmp_path):
    monkeypatch.setattr(apple_photos.spotlight, "app_executable", lambda: None)
    state = apple_photos.run(tmp_path, tmp_path)
    assert not state["running"]
    assert "Ninaivu.app" in state["message"]
