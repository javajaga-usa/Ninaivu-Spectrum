"""The console's Mac tools: the Siri Shortcuts made with one press and
fetched on the phone, the Apple Photos button, and the viewer's cut-out."""
from __future__ import annotations

from pathlib import Path

import pytest

from conftest import ADMIN, login
from ninaivu.api import intents_api, shortcuts_api
from ninaivu.cli import shortcuts


@pytest.fixture()
def console(app, people):
    from ninaivu import create_admin_app

    admin = create_admin_app(app.config["MV_SERVICES"])
    return admin


@pytest.fixture()
def made(console, monkeypatch):
    # No signing tool in the tests: the Shortcuts are written unsigned.
    monkeypatch.setattr(shortcuts, "_sign", lambda unsigned, signed: False)
    client = login(console.test_client(), *ADMIN)
    answer = client.post("/api/admin/shortcuts", environ_base={"REMOTE_ADDR": "127.0.0.1"})
    assert answer.status_code == 200, answer.get_json()
    return answer.get_json()


def test_making_them_gives_four_and_a_new_key(console, made):
    assert len(made["items"]) == 4
    kept = Path(console.config["MV_CONFIG"].state_dir) / intents_api.KEY_FILE
    assert kept.is_file()


def test_the_phone_fetches_them_from_home(console, made):
    path = made["page"].split("://", 1)[1].split("/", 1)[1]
    page = console.test_client().get(f"/{path}", environ_base={"REMOTE_ADDR": "192.168.1.30"})
    assert page.status_code == 200
    assert b".shortcut" in page.data
    item = made["items"][0]["url"].split("://", 1)[1].split("/", 1)[1]
    got = console.test_client().get(f"/{item}", environ_base={"REMOTE_ADDR": "192.168.1.30"})
    assert got.status_code == 200
    assert got.headers["Cache-Control"] == "no-store"


def test_not_from_the_internet_and_not_after_a_wrong_name(console, made):
    path = made["page"].split("://", 1)[1].split("/", 1)[1]
    assert console.test_client().get(
        f"/{path}", environ_base={"REMOTE_ADDR": "8.8.8.8"}).status_code in (403, 404)
    assert console.test_client().get(
        "/api/shortcuts/not-a-name/", environ_base={"REMOTE_ADDR": "192.168.1.30"}).status_code == 404


def test_they_expire(console, made, monkeypatch):
    monkeypatch.setattr(shortcuts_api, "KEEP_SECONDS", -1)
    path = made["page"].split("://", 1)[1].split("/", 1)[1]
    assert console.test_client().get(
        f"/{path}", environ_base={"REMOTE_ADDR": "192.168.1.30"}).status_code == 404


def test_apple_photos_says_what_it_needs(console):
    client = login(console.test_client(), *ADMIN)
    state = client.get("/api/admin/apple-photos", environ_base={"REMOTE_ADDR": "127.0.0.1"}).get_json()
    assert set(state) >= {"running", "available", "message"}


def test_a_cut_out_without_vision_says_so(as_family):
    asset_id = as_family.get("/api/assets?limit=1").get_json()["items"][0]["id"]
    answer = as_family.get(f"/api/cutout/{asset_id}")
    assert answer.status_code == 409


def test_a_guest_cannot_save_a_cut_out(as_guest):
    items = as_guest.get("/api/assets?limit=1").get_json()["items"]
    if items:
        assert as_guest.get(f"/api/cutout/{items[0]['id']}").status_code == 403
