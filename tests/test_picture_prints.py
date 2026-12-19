"""Vision's picture fingerprints: "more like this" and near-duplicates.

The fingerprint compares the pictures themselves, where the search vector
compares the words Vision described them with. "More like this" ranks by it
when the photograph has one, and the duplicate check joins two shots of the
same day that sit close on it, without ever splitting a group the picture
hash made.
"""
from __future__ import annotations

import numpy as np

from ninaivu import ai
from ninaivu.media.scanner import PRINT_TWIN, join_by_prints
from ninaivu.storage import db


def _unit(*values: float) -> bytes:
    vector = np.asarray(values, dtype=np.float32)
    return (vector / np.linalg.norm(vector)).astype(np.float32).tobytes()


# -- the fingerprint ----------------------------------------------------------

def test_a_fingerprint_is_kept_at_unit_length():
    class Vision:
        @staticmethod
        def fingerprint(path):
            return np.asarray([3.0, 4.0], dtype=np.float32).tobytes()

    kept = np.frombuffer(ai.picture_print(Vision, "x.jpg"), dtype=np.float32)
    assert np.allclose(kept, [0.6, 0.8])


def test_no_fingerprint_is_none_not_a_failed_scan():
    class Vision:
        @staticmethod
        def fingerprint(path):
            return None

    assert ai.picture_print(Vision, "x.jpg") is None
    assert ai.picture_print(object(), "x.jpg") is None       # an older helper


# -- near-duplicates ------------------------------------------------------------

def test_two_shots_of_one_moment_are_joined():
    prints = {1: _unit(1, 0, 0), 2: _unit(1, 0.05, 0), 3: _unit(0, 1, 0)}
    rows = [(1, "2026-01-02"), (2, "2026-01-02"), (3, "2026-01-02")]
    joined = join_by_prints({}, rows, prints)
    assert joined[1] == joined[2]
    assert 3 not in joined


def test_the_same_picture_on_another_day_is_not_a_duplicate():
    prints = {1: _unit(1, 0, 0), 2: _unit(1, 0, 0)}
    assert join_by_prints({}, [(1, "2025-01-02"), (2, "2026-01-02")], prints) == {}


def test_a_hash_group_is_joined_whole_and_keeps_its_name():
    groups = {1: "aaaa", 2: "aaaa"}                       # by the picture hash
    prints = {2: _unit(1, 0), 3: _unit(1, 0.01)}           # 1 has no fingerprint
    rows = [(1, "2026-01-02"), (2, "2026-01-02"), (3, "2026-01-02")]
    joined = join_by_prints(groups, rows, prints)
    assert joined == {1: "aaaa", 2: "aaaa", 3: "aaaa"}


def test_nothing_close_changes_nothing():
    groups = {1: "aaaa", 2: "aaaa"}
    prints = {3: _unit(1, 0), 4: _unit(0, 1)}
    rows = [(3, "2026-01-02"), (4, "2026-01-02")]
    assert join_by_prints(groups, rows, prints) == groups


def test_the_line_is_close_not_merely_alike():
    assert 0.9 < PRINT_TWIN < 1.0


# -- "more like this" -------------------------------------------------------------

def test_more_like_this_ranks_by_the_fingerprint(app, scanned):
    from conftest import login
    from ninaivu.server import auth

    _, conn, _ = scanned
    auth.bootstrap_admin(conn, "dad", "correcthorse1", "Dad")
    client = login(app.test_client(), "dad", "correcthorse1")
    ids = [item["id"] for item in client.get("/api/assets?limit=3").get_json()["items"]]
    assert len(ids) == 3
    db.store_print(conn, ids[0], _unit(1, 0, 0))
    db.store_print(conn, ids[1], _unit(0, 1, 0))
    db.store_print(conn, ids[2], _unit(1, 0.1, 0))
    items = client.get(f"/api/similar/{ids[0]}").get_json()["items"]
    order = [item["id"] for item in items]
    assert order[:2] == [ids[2], ids[1]]
    assert ids[0] not in order


# -- each person's clearest face ----------------------------------------------------

def test_apples_capture_quality_decides_between_two_faces():
    from ninaivu.models.faces.engine import apple_face_quality

    # Same size, confidence and sharpness; one has eyes shut in poor light.
    clear, poor = apple_face_quality(0.6, 0.9), apple_face_quality(0.6, 0.2)
    assert clear > poor


def test_without_apples_score_the_own_quality_stands():
    from ninaivu.models.faces.engine import apple_face_quality

    assert apple_face_quality(0.55, None) == 0.55
    assert apple_face_quality(0.55, "nonsense") == 0.55
    assert apple_face_quality(0.55, 3.0) == 0.55
