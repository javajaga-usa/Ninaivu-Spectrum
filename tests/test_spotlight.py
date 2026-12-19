"""Ninaivu's photographs in the Mac's Spotlight (runtime/spotlight.py).

Only what everybody may see goes in, what was given and is later hidden is
taken out, and turning the setting off clears it all.
"""
from __future__ import annotations

import json

from ninaivu.runtime import spotlight
from ninaivu.storage import db


class FakeApp:
    """Stands in for Ninaivu.app's --spotlight mode: records each request."""

    def __init__(self, monkeypatch):
        self.requests: list[dict] = []

        def run(executable, command, payload=()):
            self.requests.append({"command": command, "items": list(payload)})
            return True

        monkeypatch.setattr(spotlight, "_run", run)

    def given(self) -> set[str]:
        return {i["id"] for r in self.requests if r["command"] == "add" for i in r["items"]}

    def removed(self) -> set[str]:
        return {i["id"] for r in self.requests if r["command"] == "remove" for i in r["items"]}


def test_photographs_everybody_may_see_are_given(scanned, monkeypatch):
    _, conn, _ = scanned
    app = FakeApp(monkeypatch)
    hidden = conn.execute("SELECT id FROM assets ORDER BY id LIMIT 1").fetchone()[0]
    conn.execute("UPDATE assets SET visibility=2 WHERE id=?", (hidden,))
    conn.commit()
    given = spotlight.update(conn, True, executable="app")
    assert given > 0
    assert f"asset-{hidden}" not in app.given()


def test_a_second_update_gives_only_what_is_new(scanned, monkeypatch):
    _, conn, _ = scanned
    app = FakeApp(monkeypatch)
    spotlight.update(conn, True, executable="app")
    app.requests.clear()
    assert spotlight.update(conn, True, executable="app") == 0
    assert not app.given()


def test_a_photograph_hidden_later_is_taken_out(scanned, monkeypatch):
    _, conn, _ = scanned
    app = FakeApp(monkeypatch)
    spotlight.update(conn, True, executable="app")
    first = sorted(app.given())[0]
    conn.execute("UPDATE assets SET private_to=1 WHERE id=?", (int(first.split("-")[1]),))
    conn.commit()
    spotlight.update(conn, True, executable="app")
    assert first in app.removed()


def test_turning_it_off_clears_everything(scanned, monkeypatch):
    _, conn, _ = scanned
    app = FakeApp(monkeypatch)
    spotlight.update(conn, True, executable="app")
    spotlight.update(conn, False, executable="app")
    assert app.requests[-1]["command"] == "clear"
    assert not db.get_meta(conn, spotlight.MARK)


def test_no_app_means_nothing_is_tried(scanned, monkeypatch):
    _, conn, _ = scanned
    app = FakeApp(monkeypatch)
    monkeypatch.setattr(spotlight, "app_executable", lambda: None)
    assert spotlight.update(conn, True) == 0
    assert app.requests == []


def test_an_item_says_what_is_in_the_photograph():
    row = {"id": 7, "path": "/p/a.jpg", "name": "a.jpg", "kind": "image",
           "date_key": "2024-05-06", "caption": "beach, sea", "tags": json.dumps(["beach", "sea"]),
           "ocr_text": "Happy birthday", "city": "Chennai", "country": "India", "indexed_at": 5.0}
    item = spotlight.item(row)
    assert item["id"] == "asset-7"
    assert "Chennai" in item["description"]
    assert item["keywords"] == ["beach", "sea"]
    assert item["text"] == "Happy birthday"
    assert item["date"] == "2024-05-06"


def test_the_shell_launcher_is_not_mistaken_for_the_app(tmp_path):
    script = tmp_path / "ninaivu"
    script.write_text("#!/bin/sh\n")
    assert not spotlight._is_swift(script)
