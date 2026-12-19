"""HTTP API.

Two security choices worth calling out:

* **Nothing is served by user-supplied path.** Originals, downloads and
  thumbnails are all addressed by integer asset id and resolved through the
  index, so path traversal has no surface to attack. Every resolved path is
  still re-checked against the active root before it is opened.
* **Root switching is admin-only, and system folders are refused.** The
  picker is behind an admin sign-in, so it may browse the machine; but a
  system directory can never become the library, and ``--lock-roots``
  confines it to ``--root``/``--allow`` when the console is exposed.
"""

from __future__ import annotations
from ..words import Said, body_for, refusal, said  # noqa: F401 - Said and refusal for the routes below

import hashlib
import json
import logging
import zipfile
import mimetypes
import os
import queue
import re
import secrets
import threading
import time
import weakref
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Sequence


from flask import (
    Blueprint, Response, abort, current_app, g, jsonify, render_template,
    request, send_file, stream_with_context,
)

from PIL import Image

from .. import __version__, about, ai as ai_mod, problems
from ..utils import phrase, proxies, query, tamil_words
from ..ask import question as asked_kit
from ..server import features
from ..server import activity as activity_kit, auth, turn as turn_file
from ..server import visibility
from ..storage import db, new_files, recycle
from ..features.colour_copies import storage as colour_copies
from ..features.stories import storage as stories_mod
from ..storage import descriptions as descriptions_mod
from ..media import components, media, stills, stripped_video, upright
from ..media.scanner import LIVE_CLIP_MAX_SECONDS
from ..server.auth import (
    VIS_HIDDEN, VIS_NAMES, VIS_VALUES, current_user, require_admin, require_family,
)
from ..server.config import (
    BROWSER_NATIVE, VIDEO_EXTS, VIDEO_TYPES, Config, house_name,
)
from ._body import json_body, json_object

log = logging.getLogger(__name__)

#: Routes both faces serve.
bp = Blueprint("api", __name__)


#: Library-level operations. Registered only on the admin console, so on the
#: family app these paths do not exist at all — a 404, not a 403.
admin_only = Blueprint("api_admin", __name__)

#: What an upload may be.
#:
#: The endpoint used to take anything at all: a family member could write an
#: .html or an .exe into the library root and Ninaivu would index it as an
#: asset. Allowing only what the scanner can actually read is both the
#: security fix and the honest description of the feature — this is a photo
#: library, and a file it cannot open is not a photograph it failed to show,
#: it is a file that should never have been accepted.
UPLOAD_EXTENSIONS = frozenset({
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff",
    ".heic", ".heif", ".avif",
    ".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm", ".3gp",
    ".mp3", ".m4a", ".aac", ".flac", ".wav", ".ogg", ".opus",
    ".dng", ".cr2", ".cr3", ".nef", ".arw", ".orf", ".rw2", ".raf", ".srw",
})

#: What ``/api/file`` will name a type as, and nothing else.
#:
#: The original is served inline with a type guessed from its name, so a file
#: called .html came back as text/html from Ninaivu's own origin — a page of
#: somebody else's choosing on the address the household has been taught to
#: trust. Anything not on this list is handed over as a download instead of
#: being rendered.
INLINE_TYPES = frozenset({
    "image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp",
    "image/tiff", "image/heic", "image/heif", "image/avif",
    "video/mp4", "video/quicktime", "video/x-m4v", "video/webm",
    "audio/mpeg", "audio/mp4", "audio/aac", "audio/flac", "audio/wav",
    "audio/ogg", "audio/opus",
})


KIND_CODES = {"picture": 0, "video": 1, "audio": 2}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _cfg() -> Config:
    return current_app.config["MV_CONFIG"]


def _conn():
    return db.connect(_cfg().db_path)


def _scanner():
    return current_app.config["MV_SCANNER"]


def _engine():
    return current_app.config.get("MV_ENGINE")


def _roots() -> list[str]:
    """Library folders the caller may query — never more than they're assigned.

    The visibility gate's (``Viewer.roots``): a 409 when no library folder has
    been set up yet."""
    return visibility.current().roots


def _root() -> str:
    """The single folder the console operates on (admin-facing routes only)."""
    root = _cfg().active_root or (_cfg().libraries or [None])[0]
    if not root:
        abort(409, description="No library folder has been set up yet.")
    return root


def _bool_arg(name: str, default: bool = False) -> bool:
    raw = request.args.get(name)
    if raw is None:
        return default
    return raw.lower() in {"1", "true", "yes", "on"}


def _int_arg(name: str, default: int = 0) -> int:
    try:
        value = int(request.args.get(name, default))
    except (TypeError, ValueError):
        return default
    # SQLite's integers are 64-bit. A larger one was a 500 wherever it reached
    # a query — ``?limit=99999999999999999999`` on the face pages.
    return max(-(2 ** 63), min(2 ** 63 - 1, value))


def _rating(value: Any) -> int:
    """A 0–5 star rating from a request body, or a 400 — never a 500."""
    if value is None or value == "":
        return 0
    try:
        if isinstance(value, bool):
            raise TypeError
        return max(0, min(5, int(value)))
    except (TypeError, ValueError, OverflowError):
        abort(400, description="A rating is a whole number from 0 to 5.")


#: The largest id SQLite can hold. Past it, sqlite3 raises OverflowError on
#: binding, which none of the routes expected from a number.
_MAX_ID = 2 ** 63 - 1


def _as_id(value: Any) -> int | None:
    """*value* as a positive item id, or ``None`` when it is not one.

    ``str.isdigit`` is true for more than ``int`` accepts — "²" and other
    Unicode digits — and for digit strings of any length, which ``int`` takes
    and SQLite then refuses. Either used to be a 500 on every route that reads
    ids, including the two GETs a guest can reach.
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value if 0 < value <= _MAX_ID else None
    text = str(value).strip()
    if not text or len(text) > 19 or not text.isascii() or not text.isdigit():
        return None
    number = int(text)
    return number if 0 < number <= _MAX_ID else None


def _ids_from_csv(raw: str | None, limit: int) -> list[int]:
    """The ids of a comma-separated query argument, at most *limit* of them."""
    if not raw:
        return []
    ids = [i for i in map(_as_id, raw.split(",")) if i is not None]
    return ids[:limit]


def _id_list(data: dict[str, Any], limit: int | None = 5000) -> list[int]:
    """The ``ids`` of a request body — a list of item ids — or a 400.

    Read loosely as ``for i in data.get("ids")``, a string was taken apart one
    character at a time: ``"ids": "12"`` acted on items 1 and 2, on the routes
    that delete, restore and purge among others, and ``null`` was a 500. Ids
    sent as numeric strings are still taken, and entries that are not whole
    numbers are still passed over, as before.
    """
    values = data.get("ids")
    if values is None:
        return []
    if not isinstance(values, list):
        abort(400, description="Send the item ids as a list.")
    ids = [i for i in map(_as_id, values) if i is not None]
    return ids[:limit]


def _float_arg(name: str, default: float = 0.0) -> float:
    try:
        return float(request.args.get(name, default))
    except (TypeError, ValueError):
        return default


def _safe_under(path: Path, root: Path) -> bool:
    try:
        return os.path.commonpath([path.resolve(), root.resolve()]) == str(root.resolve())
    except (ValueError, OSError):
        return False


def _asset_file(asset: dict[str, Any], *, viewing: bool = False) -> Path:
    """Resolve an asset's real path, refusing anything outside its root or
    not on the disk. *viewing* is kept for the callers that say what the file
    is for."""
    root = Path(asset["root"]).resolve()
    path = (root / asset["rel_path"]).resolve()
    if not _safe_under(path, root):
        abort(404)
    if not path.is_file():
        abort(404)
    return path


def _viewer() -> dict[str, Any]:
    """The access limits applied to every read, derived from the caller.

    Never from a request parameter — a guest cannot ask to see more by
    changing the query string. Three limits stack: which library folders they
    were assigned, how deep inside one, and what visibility they may see.
    They are the visibility gate's (``Viewer.limits``): one copy of the rules.
    """
    return visibility.current().limits()


#: A family member's search leaves out what the explicit check scored at this
#: share of its line or over (storage/db.py, search_shield_clause).
NEAR_EXPLICIT_SHARE = visibility.NEAR_EXPLICIT_SHARE


def _search_shield() -> dict[str, Any]:
    """What a search by this caller leaves out beyond their own limits: the
    shields the visibility gate holds (``Viewer.search_shield``)."""
    return visibility.current().search_shield()


def _viewer_limits() -> dict[str, Any]:
    """Just the visibility ceiling and folder scope, for queries that take them."""
    limits = _viewer()
    return {"max_visibility": limits["max_visibility"], "scope": limits["scope"]}


def _guard(asset: dict[str, Any] | None) -> dict[str, Any]:
    """404 unless the caller is allowed to see this asset, as the visibility
    gate decides it (``Viewer.may_see``)."""
    return _gate(asset)


def _gate(asset: dict[str, Any] | None) -> dict[str, Any]:
    """404 unless the caller may see this asset, as the visibility gate
    decides it (server/visibility.py)."""
    if not visibility.current().may_see(asset):
        abort(404)
    return asset  # type: ignore[return-value]


def _may_see(asset: dict[str, Any] | None) -> bool:
    """Whether the caller is allowed to see this asset: :func:`_guard`'s test,
    the visibility gate's (``Viewer.may_see``). Trash and explicit content are
    an administrator's alone, and the item must live in a library folder the
    caller was given."""
    return visibility.current().may_see(asset)


def _dates_from_phrase(text: str) -> tuple[str, str, str]:
    """Read a date range out of the search phrase, if there is one.

    Returns the phrase with the date words removed and the range they meant.
    An explicit ``from``/``to`` in the request always wins: a date picker is
    a decision, a sentence is only a hint.
    """
    g.date_hint = None
    explicit = request.args.get("from", "") or request.args.get("to", "")
    cfg = _cfg()
    if explicit or not text:
        return text, request.args.get("from", ""), request.args.get("to", "")

    # Tamil months, "last year" and a year with its ending glued on
    # ("2019ல்") read as the English the date reader knows (ask/question.py).
    read = asked_kit.tamil_dates(text) if tamil_words.has_tamil(text) else text
    remaining, window = query.parse(
        read, southern=getattr(cfg, "southern_hemisphere", False))
    if window is None:
        return text, "", ""
    g.date_hint = {"matched": window.label, "from": window.date_from,
                   "to": window.date_to}
    return remaining, window.date_from, window.date_to


#: How far "near this photograph" reaches by default, and the furthest a
#: caller may ask for. Five kilometres is a neighbourhood; two hundred is a
#: region, past which "near" stops meaning anything and the map is the better
#: tool anyway.
NEAR_DEFAULT_KM = 5.0
NEAR_MAX_KM = 200.0


def _near_from_request() -> tuple[tuple[float, float] | None, float]:
    """Resolve ``?near=<asset id>`` to the coordinates to search around.

    The anchor is an asset, not a raw latitude and longitude, and it is put
    through the same guard as fetching that asset would be. Otherwise the
    parameter would be a way to ask "what did anyone photograph here", one
    coordinate at a time, from an account that may see almost nothing.
    """
    anchor_id = _int_arg("near")
    # Nor to a guest, who is never told where a photograph was taken: which
    # others were taken near it would say a good part of it.
    if not anchor_id or current_user().is_guest:
        return None, NEAR_DEFAULT_KM
    anchor = _guard(db.get_asset(_conn(), anchor_id))
    lat, lon = anchor.get("gps_lat"), anchor.get("gps_lon")
    if lat is None or lon is None:
        abort(400, description="That photograph has no location recorded")
    radius = _float_arg("km", NEAR_DEFAULT_KM)
    return (float(lat), float(lon)), max(0.01, min(radius, NEAR_MAX_KM))


def _phrase_vocabulary() -> tuple[list[tuple[int, str]], list[str]]:
    """The people and places this viewer can see, for reading a phrase.

    Asked for on every keystroke's search. It used to be kept for a minute and
    then read afresh on whichever keystroke came next — a second's pause on a
    large library. Now it is kept until faces, names or places change (see
    ``db.cached_aggregate``), so it is never a minute stale either.
    """
    user = current_user()
    roots = _roots()
    limits = _viewer_limits()
    conn = _conn()
    # A guest is never told who is in a photograph or where it was taken, so
    # neither may be searched for: the answer would say it.
    if user.is_guest:
        return [], []
    people = [(int(p["id"]), str(p["name"])) for p in
              db.list_people(conn, roots, **limits) if p.get("name")]
    guard, params = db._face_visibility_sql(  # noqa: SLF001
        "a", limits["max_visibility"], limits["scope"], roots)

    def named_places() -> list[str]:
        places: set[str] = set()
        for row in conn.execute(
                f"SELECT DISTINCT a.city, a.country FROM assets a WHERE {guard} "
                "AND a.trashed = 0 AND (a.city IS NOT NULL OR a.country IS NOT NULL)",
                params):
            places.update(v for v in (row["city"], row["country"]) if v)
        return sorted(places)

    places = db.cached_aggregate(conn, ("phrase_places", guard, tuple(params)),
                                 named_places, also=(db.PLACES_GENERATION_KEY,))
    return people, places


def _understand(text: str, kinds: list[str], person: int | None,
                favorites: bool) -> tuple[str, phrase.Understood | None]:
    """Read people, a place, a kind and favourites out of the phrase
    (ninaivu/utils/phrase.py). ``?plain=1`` searches the words as typed."""
    g.understood = None
    if not text or request.args.get("plain") == "1":
        return text, None
    people, places = _phrase_vocabulary()
    # "Amma", "அம்மா" and "Mom" are one person when the family named one
    # person by any of them (utils/tamil_words.py). Read as the name they
    # stand for, so the chip says the name the family gave.
    named = dict(people)
    spelled = tamil_words.aliases(people)
    found = phrase.parse(text, people=[*people, *spelled], places=places,
                         kind_set=bool(kinds), person_set=bool(person),
                         favorites_set=favorites)
    found.people = list(dict.fromkeys((pid, named.get(pid, name)) for pid, name in found.people))
    if tamil_words.has_tamil(text):
        # A name written in Tamil with its ending (அம்மாவுடன், with Amma) and
        # a Tamil place name; the words left keep only what is searched for.
        more, place, used = asked_kit.tamil_mentions(
            found.text, [] if person else [*people, *spelled], places)
        for pid, _name in more:
            if all(pid != p for p, _ in found.people):
                found.people.append((pid, named.get(pid, _name)))
        if place and not found.place:
            found.place = place
        if used:
            left = [w for w in re.findall(r"[\w஀-௿'&+-]+", found.text)
                    if w not in used and w not in asked_kit.TAMIL_ENDINGS]
            found.text = " ".join(left)
        found.text = tamil_words.for_words(found.text)
        if not found.matched:
            return found.text, None
    if not found.matched:
        return text, None
    g.understood = found.chips()
    return found.text, found


def _search_hints() -> dict[str, Any]:
    """What the phrase was read as, for the page to show beside the results."""
    return {"dates": g.get("date_hint"), "understood": g.get("understood")}


def _filters_from_request() -> dict[str, Any]:
    kinds = [k for k in request.args.getlist("kind") if k in KIND_CODES]
    if raw := request.args.get("kinds"):
        kinds += [k for k in raw.split(",") if k in KIND_CODES]
    text, date_from, date_to = _dates_from_phrase(
        request.args.get("q", "").strip())
    person = _int_arg("person") or None
    favorites = _bool_arg("favorites")
    text, found = _understand(text, kinds, person, favorites)
    if found is not None:
        if found.kind:
            kinds = [found.kind]
        favorites = favorites or found.favorites
    near, radius_km = _near_from_request()
    filters = {
        "text": text,
        "kinds": kinds or None,
        "favorites": favorites,
        "min_rating": _int_arg("min_rating"),
        "date_from": date_from,
        "date_to": date_to,
        "folder": request.args.get("folder", ""),
        "tag": request.args.get("tag", ""),
        # Guests are shown no camera anywhere (see _public), so they cannot
        # sort the library by one either.
        "camera": request.args.get("camera", "") if not current_user().is_guest else "",
        "duplicates_only": _bool_arg("duplicates"),
        # Documents and screenshots only (the family app's Documents view).
        # What the viewer may see still decides: a family member is shown
        # none of the hidden ones.
        "screens_only": _bool_arg("screens"),
        # And the other way round: the family app's Memories view.
        "no_screens": _bool_arg("no_screens"),
        "is_live": _bool_arg("is_live"),
        "quality": _quality_arg(),
        "occasion": _int_arg("occasion") or None,
        "album": (_int_arg("album") or None) if not current_user().is_guest else None,
        "near": near,
        "radius_km": radius_km,
        # Filtering by person needs no special access rule of its own: the
        # query still applies this viewer's visibility ceiling and folder
        # scope, so ?person=N can only ever narrow what they could see anyway.
        "person": person,
        "people": [pid for pid, _ in found.people] if found is not None else None,
        "place": found.place if found is not None else "",
        "include_nsfw": _bool_arg("nsfw") and current_user().is_admin,
        "include_trashed": _bool_arg("trashed") and current_user().is_admin,
        "visibility": _visibility_arg(),
        # The viewer's own "Only to me" items, and only those. Nobody can ask
        # for anybody else's: the query matches on the caller's own id.
        "private_mine": _bool_arg("private") and not current_user().is_guest,
        "sort": request.args.get("sort", "date_desc"),
        # Nor search by place or camera, which the words would otherwise reach.
        "guest_search": current_user().is_guest,
    }
    if smart_id := _int_arg("smart"):
        from ..features.smart.routes import apply_rules
        apply_rules(filters, smart_id)
    # Words typed or spoken into the search box, or a tag picked from its
    # suggestions: a search, which for a family member leaves out more. So is
    # a smart album that holds words or a tag: it is a search kept under a
    # name, and its words found there what the search box would leave out.
    if request.args.get("q", "").strip() or filters["text"] or filters["tag"]:
        filters.update(_search_shield())
    return filters


#: The flag vocabulary a browse request may filter on. Fixed rather than
#: free text: the value goes into a LIKE against stored JSON, and an
#: unbounded pattern there is both a needless scan and a needless liberty.
QUALITY_FLAGS = ("blurry", "dark", "bright", "clipped", "lowres")


def _quality_arg() -> str:
    """`?quality=blurry` narrows the view to photographs flagged that way."""
    raw = (request.args.get("quality") or "").strip().lower()
    return raw if raw in QUALITY_FLAGS else ""


def _visibility_arg() -> int | None:
    """`?visibility=hidden` narrows the view; only admins may ask for it."""
    raw = (request.args.get("visibility") or "").strip().lower()
    if not raw or raw not in VIS_VALUES:
        return None
    wanted = VIS_VALUES[raw]
    if wanted > current_user().max_visibility:
        return None
    return wanted


#: Words already turned into a search vector, per engine. A search runs again
#: for each page, each filter and each refinement of the same words, and each
#: encode is a pass through the text model — hundreds of milliseconds on a
#: Raspberry Pi. Held by the engine, so a model unloaded or swapped takes its
#: vectors with it.
_TEXT_VECTORS: "weakref.WeakKeyDictionary[Any, dict]" = weakref.WeakKeyDictionary()
_TEXT_VECTORS_MAX = 64
_text_vectors_lock = threading.Lock()


def _text_vector(engine, text: str):
    """``engine.encode_text(text)``, remembered for the last few phrases."""
    key = (getattr(engine, "model_id", ""), text)
    try:
        with _text_vectors_lock:
            held = _TEXT_VECTORS.setdefault(engine, {})
            if key in held:
                held[key] = held.pop(key)        # most recently used last
                return held[key]
    except TypeError:                            # an engine that cannot be weakly held
        return engine.encode_text(text)
    vector = engine.encode_text(text)
    if vector is None:
        return None
    with _text_vectors_lock:
        held[key] = vector
        while len(held) > _TEXT_VECTORS_MAX:
            held.pop(next(iter(held)))
    return vector


def _semantic_ids(text: str, roots, conn) -> tuple[list[int] | None, dict[int, float]]:
    """Rank the library by CLIP similarity to *text*, if the engine supports it."""
    engine = _engine()
    if not text or engine is None or not getattr(engine, "semantic", False):
        return None, {}
    # The picture model reads "temple" far better than "கோவில்": a Tamil
    # word for what a photograph shows goes to it in English, and stays as
    # typed for the voice stories and descriptions below.
    try:
        vector = _text_vector(engine, tamil_words.for_pictures(text))
    except Exception:                            # noqa: BLE001 - the model went (AI models page)
        # Its model deleted, or its host stopped, while the engine was being
        # loaded again: the search by tags, names and words still answers.
        logging.getLogger(__name__).warning("the picture search could not read the words; "
                                            "searching without it", exc_info=True)
        return None, {}
    if vector is None:
        return None, {}
    ids, buffer, dim, index = db.embedding_store(conn)
    if not ids:
        return None, {}
    # The vectors are shared; which of them this viewer may be told about is
    # not. That question is an id-only query, and the answer picks rows out of
    # the matrix that is already in memory. It reads every vector's row, a
    # quarter of a second on a large library, so it is remembered until the
    # library or the set of vectors changes.
    # *roots* are the caller's own (every caller passes the gate's): the
    # candidates are the gate's, its SQL — folders, ceiling, date limit and
    # sub-folder — the key they are remembered by.
    viewer = visibility.current()
    gate_sql, gate_params = viewer.sql("a")
    visible = db.cached_aggregate(
        conn, ("visible_embeddings", gate_sql, tuple(gate_params), viewer.ranks_every_vector()),
        lambda: tuple(db.visible_embedding_ids(conn, gate=viewer)),
        also=(db.EMBEDDINGS_GENERATION_KEY,), shared=True)
    rows = [index[i] for i in visible if i in index]
    ranked = ai_mod.semantic_search(vector, ids, buffer, dim, top_k=4000, rows=rows,
                                    min_score=getattr(engine, "search_floor", 0.15))
    # Words somebody typed beside a voice story are what the photograph is
    # about in the household's own words: those items first, then the
    # picture search's. They are only candidates — the caller narrows every
    # id to what this viewer may see — and carry no score, being no guess.
    told = stories_mod.matching_asset_ids(conn, text)
    # The on-device engine's description of a photograph having every word
    # is the next best thing (storage/descriptions.py): those of the
    # picture search's answers come before the rest, in its order, and the
    # ones it did not rank follow at the end.
    described = set(descriptions_mod.matching_asset_ids(conn, text))
    if not ranked and not told and not described:
        return None, {}
    first = set(told)
    order = [i for i, _ in ranked if i not in first]
    ranked_ids = set(order)
    order = ([i for i in order if i in described] + [i for i in order if i not in described]
             + sorted(described - first - ranked_ids, reverse=True))
    return [*told, *order], {i: s for i, s in ranked if i not in first}


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

@bp.get("/")
def index() -> str:
    """Each face has its own page: the gallery, or the admin console."""
    return render_template(current_app.config.get("NINAIVU_TEMPLATE", "index.html"))


@bp.get("/sw.js")
def service_worker():
    """The offline shell, served from the root.

    A worker can only control paths at or below its own URL, so one served
    from /static/ could never see /api/thumb/. Serving the same file from the
    root is the usual way round that, and is why this route exists rather than
    letting the static handler do it.
    """
    # The console registers the cache-free copy (/sw.js?console=1). Its plain
    # URL stays 404 there, so the family app's caching copy can never be
    # installed on the console's origin.
    if (current_app.config.get("NINAIVU_FACE") == "admin"
            and "console" not in request.args):
        abort(404)
    path = Path(current_app.static_folder or "") / "sw.js"
    if not path.exists():
        abort(404)
    response = send_file(path, mimetype="application/javascript", max_age=0)
    # Browsers already bypass the cache for this file, but say it anyway: a
    # stale worker is the one file you cannot fix by reloading.
    response.headers["Cache-Control"] = "no-cache"
    return response


@bp.get("/manifest.webmanifest")
def manifest():
    """What iOS and Android need to treat this as an installed app.

    Served rather than shipped as a static file so the name follows whatever
    the library is actually called, and so `start_url` keeps whatever address
    the phone reached it on — a manifest with an absolute URL baked in sends
    the icon to a machine that is not there.
    """
    cfg = _cfg()
    face = current_app.config.get("NINAIVU_FACE")
    house = house_name(cfg)

    if face == "admin":
        admin_title = f"{house} Admin" if house != "Ninaivu" else "Ninaivu Admin"
        response = jsonify({
            "id": "/admin",
            "name": admin_title,
            "short_name": "Ninaivu Admin",
            "description": "Ninaivu Admin Console and Library Management.",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "display_override": ["fullscreen", "standalone", "minimal-ui"],
            "orientation": "any",
            "background_color": "#141210",
            "theme_color": "#1a1816",
            "categories": ["utilities", "productivity"],
            "icons": [
                {"src": "/static/icons/admin/icon-180.png", "sizes": "180x180",
                 "type": "image/png", "purpose": "any"},
                {"src": "/static/icons/admin/icon-192.png", "sizes": "192x192",
                 "type": "image/png", "purpose": "any"},
                {"src": "/static/icons/admin/icon-512.png", "sizes": "512x512",
                 "type": "image/png", "purpose": "any"},
                {"src": "/static/icons/admin/icon-maskable-512.png", "sizes": "512x512",
                 "type": "image/png", "purpose": "maskable"},
            ],
        })
    else:
        name = house
        response = jsonify({
            "id": "/",
            "name": name,
            "short_name": name,
            "description": "Your family's media, at home.",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "display_override": ["fullscreen", "standalone", "minimal-ui"],
            "orientation": "any",
            "background_color": "#141210",
            "theme_color": "#1a1816",
            "categories": ["photo", "lifestyle"],
            "icons": [
                {"src": "/static/icons/icon-180.png", "sizes": "180x180",
                 "type": "image/png", "purpose": "any"},
                {"src": "/static/icons/icon-192.png", "sizes": "192x192",
                 "type": "image/png", "purpose": "any"},
                {"src": "/static/icons/icon-512.png", "sizes": "512x512",
                 "type": "image/png", "purpose": "any"},
                {"src": "/static/icons/icon-maskable-512.png", "sizes": "512x512",
                 "type": "image/png", "purpose": "maskable"},
            ],
        })
    response.headers["Content-Type"] = "application/manifest+json"
    response.headers["Cache-Control"] = "public, max-age=3600"
    return response


@bp.get("/healthz")
def healthz():
    return jsonify({"ok": True, "time": time.time()})


@bp.get("/readyz")
def readyz():
    """Report whether Ninaivu's core local dependencies can serve traffic.

    ``/healthz`` deliberately remains a cheap liveness probe: it answers as
    long as the web process is running.  This separate readiness probe checks
    the SQLite schema and, when a library has been configured, verifies that
    at least one configured folder is currently reachable.  Keeping the two
    contracts separate means an unplugged media drive can take an instance out
    of a load-balancer without prompting a container restart loop.

    The response exposes only coarse states, never filesystem paths or raw
    exception messages, because both ports allow probes before sign-in.
    """
    checks = {"database": "ok", "library": "not-configured"}
    ready = True

    try:
        # Query a table that init_db always creates.  ``SELECT 1`` alone would
        # also succeed against a newly-created but uninitialised SQLite file.
        _conn().execute("SELECT 1 FROM meta LIMIT 1").fetchone()
    except Exception as exc:  # noqa: BLE001
        current_app.logger.warning("readiness database check failed: %s", exc)
        checks["database"] = "unavailable"
        ready = False

    cfg = _cfg()
    if cfg.roots or cfg.active_root:
        try:
            available = bool(cfg.libraries)
            # ``active_root`` without a matching ``roots`` entry is legacy
            # configuration, but the rest of the API still supports it.
            if not available and cfg.active_root:
                available = Path(cfg.active_root).is_dir()
            checks["library"] = "ok" if available else "unavailable"
        except Exception as exc:  # noqa: BLE001
            current_app.logger.warning("readiness library check failed: %s", exc)
            checks["library"] = "unavailable"
        if checks["library"] != "ok":
            ready = False

    response = jsonify({"ok": ready, "checks": checks, "time": time.time()})
    response.headers["Cache-Control"] = "no-store"
    return response, 200 if ready else 503


@bp.get("/ninaivu-ca.crt")
@bp.get("/cert")
def certificate_authority():
    """Ninaivu's own CA certificate, so a device can be told to trust it.

    Public by design and by nature: a CA *certificate* is the half meant to be
    handed out, and the private key that signs with it never leaves the state
    directory. Serving it here is what turns "type this address into your
    phone" into a working padlock rather than a warning people learn to
    dismiss.

    A 404 when Ninaivu is not running its own CA — behind a real certificate
    there is nothing here to install.
    """
    from ..utils import tls

    path = tls.ca_certificate_path(_cfg().state_dir)
    if not current_app.config.get("MV_SERVE_LOCAL_CA", True) or not path.is_file():
        return jsonify({
            "error": "This server is not using a Ninaivu-issued certificate.",
        }), 404

    response = send_file(path, mimetype="application/x-x509-ca-cert",
                         as_attachment=True, download_name="ninaivu-ca.crt")
    response.headers["Cache-Control"] = "no-store"
    return response


# ---------------------------------------------------------------------------
# Status / config
# ---------------------------------------------------------------------------


@bp.get("/api/status")
def status():
    cfg = _cfg()
    engine = _engine()
    user = current_user()
    payload: dict[str, Any] = {
        # The library path is infrastructure detail: admins only. Everyone
        # gets `has_library`, so the UI can tell "not set up" from "not shown".
        "has_library": bool(cfg.libraries or cfg.active_root),
        # Name, version, copyright and licence: the same for everyone.
        "about": about(),
        "root": cfg.active_root if user.is_admin else None,
        "root_label": _root_label(cfg, user),
        "roots": cfg.roots if user.is_admin else [],
        # A configured library folder that is not reachable. The count is for
        # everybody, because a gallery that is quietly short needs to say why;
        # the paths are infrastructure detail, so they are for admins, like
        # `roots` above.
        "libraries_away": len(cfg.libraries_away),
        "libraries_away_paths": cfg.libraries_away if user.is_admin else [],
        "restricted": cfg.lock_roots,
        "user": user.public(),
        "scan": _scanner().progress.snapshot() if user.is_admin else {
            "status": "idle", "running": False, "percent": 100,
        },
        "ai": engine.info if engine is not None else {"engine": "off"},
        "nsfw_filter": cfg.nsfw_filter,
        # The two ports, so each app can link to the other. Bound to 0.0.0.0 the
        # server cannot know which of its addresses this browser used, so the
        # page composes the link from its own hostname and these. Without them
        # the console link on the home page had nothing to build from and sat
        # at href="#", looking enabled and doing nothing.
        "home_port": cfg.port,
        "admin_port": cfg.admin_port,
        "scheme": current_app.config.get("MV_SCHEME") or ("https" if cfg.port == 443 else "http"),
        "hostnames": current_app.config.get("MV_HOSTNAMES", {}),
        "thumb_sizes": list(cfg.thumb_sizes),
        # Which of the family moments are switched on, so the page offers
        # only those (api_frame.py, api_capsules.py).
        "moments": {
            "frame": bool(cfg.photo_frame),
            "capsules": bool(cfg.time_capsules),
            "ask": features.on(cfg, "ask_ninaivu"),
            "year": bool(getattr(cfg, "our_year", False)),
            # Speaking to search, and colour for black-and-white photographs
            # (api_voice_search.py, api_colour.py).
            "voice": features.on(cfg, "voice_search"),
            "colour": features.on(cfg, "colour_photos"),
            # Search inside videos (api_video_moments.py).
            "video_moments": features.on(cfg, "video_moments"),
            # The same place and person years apart (api_then_and_now.py).
            "then_now": bool(getattr(cfg, "then_and_now", False)),
            # One person's life, decade by decade (api_life_story.py).
            "life": bool(getattr(cfg, "life_story", False)),
            # Faces nobody named blurred on share links (api_share.py).
            "share_blur": bool(getattr(cfg, "share_blur_strangers", False)),
            # Questions about the open photograph (api_photo_talk.py).
            "talk": features.on(cfg, "photo_talk"),
            # Every Deepavali, every Pongal (api_festivals.py).
            "festivals": bool(getattr(cfg, "festival_albums", False)),
            # An old letter's words, read aloud (api_letters.py).
            "letters": bool(getattr(cfg, "letters_aloud", False)),
            # Who an unnamed child in an old photograph may be (api_young_faces.py).
            "young_faces": bool(getattr(cfg, "young_faces", False)),
            # Which photograph a framed print is (api_find_print.py).
            "find_print": bool(getattr(cfg, "find_print", False)),
            # A burst, or a photograph and its copies, as one tile (api_stacks.py).
            "stacks": bool(getattr(cfg, "photo_stacks", False)),
            # A calmer, larger app for a grandparent, each photograph told
            # aloud (features/easy_view).
            "easy_view": bool(getattr(cfg, "easy_view", False)),
            # Albums kept on a phone for when there is no signal
            # (static/js/offline-albums.js).
            "offline_albums": bool(getattr(cfg, "offline_albums", True)),
            # Trips and festivals offered to an administrator as albums
            # (features/event_albums).
            "event_albums": bool(getattr(cfg, "event_albums", False)),
        },
        "capabilities": {
            "ffmpeg": components.ffmpeg_available(),
            "heif": media.HEIF_OK,
            "opencv": media.cv2 is not None,
            "watch": cfg.watch,
        },
    }
    # The counts are the one part of this that grows with the library, and
    # the gallery does not need them to draw a photograph. `?stats=0` leaves
    # them out so the page can render and fill the sidebar afterwards; see
    # /api/status/stats.
    if (cfg.libraries or cfg.active_root) and _bool_arg("stats", True):
        try:
            payload["stats"] = db.library_stats(_conn(), gate=visibility.current())
        except Exception as exc:  # noqa: BLE001
            current_app.logger.warning("library_stats failed: %s", exc)
            payload["stats"] = None
    return jsonify(payload)


@bp.get("/api/status/stats")
def status_stats():
    """The sidebar's counts, on their own.

    Split out because they are what the rest of /api/status is not: work
    proportional to the size of the library. The gallery asks for everything
    else first, draws, and fills these in when they arrive — so the number of
    photographs somebody owns no longer decides how long they look at an
    empty page.
    """
    cfg = _cfg()
    if not (cfg.libraries or cfg.active_root):
        return jsonify({"stats": None})
    try:
        stats = db.library_stats(_conn(), gate=visibility.current())
    except Exception as exc:  # noqa: BLE001
        current_app.logger.warning("library_stats failed: %s", exc)
        stats = None
    response = jsonify({"stats": stats})
    response.headers["Cache-Control"] = "no-store"
    return response


def _root_label(cfg: Config, user) -> str:
    """What to show a non-admin in place of an absolute path."""
    libraries = cfg.libraries or ([cfg.active_root] if cfg.active_root else [])
    if user.is_admin:
        if len(libraries) > 1:
            return f"{len(libraries)} library folders"
        return cfg.active_root or ""
    if not libraries:
        return ""
    if assigned := user.assigned_library:
        return Path(assigned).name or assigned
    if user.effective_scope:
        return user.effective_scope
    if len(libraries) > 1:
        return "Your library"
    return Path(libraries[0]).name or "Library"


#: How often a running scan's counters are looked at for the progress stream.
PROGRESS_TICK = 2.0
#: How often a quiet stream writes a keep-alive. A page that has gone is only
#: noticed by a write to it failing, and until then it holds one of the few
#: streams the console allows (api/_streams.py): at 20 s, a refresh or a quick
#: move between screens often found none free and the browser logged a 429.
#: The Archive stream's answer is the same (archive_api.KEEPALIVE_SECONDS).
IDLE_KEEPALIVE = 3.0


def _moved(now: dict[str, Any], before: dict[str, Any]) -> bool:
    """Has anything worth redrawing changed? The clock alone is not."""
    ignore = {"elapsed", "phase"}
    return any(now.get(k) != before.get(k) for k in now if k not in ignore)


@bp.get("/api/status/scan")
def scan_progress():
    """Only the scan's counters, for a page that has to ask for them.

    The gallery cannot use the event stream (it is a console route), and it
    used to ask /api/status every two seconds instead — which counts the whole
    library each time, against the same database the scan is writing to.
    This is a copy of a few integers under a lock.

    Under /api/status, not /api/scan: it is a part of the status both ports
    already serve, and /api/scan* is library management, which the family
    port must not route at all.
    """
    if not current_user().is_admin:
        return jsonify({"status": "idle", "running": False, "percent": 100})
    response = jsonify(_scanner().progress.snapshot())
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/api/status/activity")
def activity():
    """Everything running in the background right now, not just the scan.

    The strip showed the library scan alone, so a consolidation, a cloud
    upload, a straightening pass or a storage check held the disk with nothing
    anywhere to say so — "why is this machine busy?" had no answer short of
    opening every console page in turn.

    The scan snapshot rides along so the gallery can ask one question rather
    than two: it still drives the completion refresh and the added/removed
    toast, which the job list deliberately knows nothing about.

    Admin-only, like the scan it contains: which drives are being read and
    what is going to which cloud account is not the family's business.

    Except the library folders that are away, which ride along for everybody,
    as on /api/status. The gallery's "not connected" banner was drawn from
    /api/status alone, which an open tab asks for only when it is shown again
    or a scan ends, so plugging the drive back in left the banner up until
    somebody switched tabs or restarted. This is asked every ten seconds.
    """
    user = current_user()
    away = _cfg().libraries_away
    away_said = {"libraries_away": len(away),
                 "libraries_away_paths": away if user.is_admin else []}
    # Who may see what, as a number that moves when it changes (an item kept
    # "Only to me", sent for screening, hidden, flagged or deleted): an open
    # gallery brings itself up to date when it does, on every device.
    seen = db.meta_counter(_conn(), db.SEEN_GENERATION_KEY)
    if seen is not None:
        away_said["seen"] = seen
    if not user.is_admin:
        return jsonify({"jobs": [], "running": False,
                        "scan": {"status": "idle", "running": False,
                                 "percent": 100},
                        **away_said})
    scan = _scanner().progress.snapshot()
    jobs = activity_kit.running(current_app.config["MV_SERVICES"],
                                current_app.config)
    response = jsonify({
        "jobs": jobs,
        "running": bool(jobs),
        # What the machine is spending, gathered across every job, so the
        # strip can answer the disk-or-processor question in a word.
        "uses": sorted({use for job in jobs for use in job["uses"]}),
        "scan": scan,
        **away_said,
    })
    response.headers["Cache-Control"] = "no-store"
    return response


@admin_only.get("/api/events")
@require_admin
def events():
    """Server-sent scan progress — no polling loop in the browser."""
    from . import _streams                                  # noqa: PLC0415
    if not _streams.take(_cfg()):
        return jsonify({"error": "Too many open status streams."}), 429
    scanner = _scanner()
    stream: "queue.Queue[dict[str, Any]]" = queue.Queue(maxsize=32)

    def listener(payload: dict[str, Any]) -> None:
        try:
            stream.put_nowait(payload)
        except queue.Full:
            pass

    scanner.add_listener(listener)

    @stream_with_context
    def generate():
        try:
            last = scanner.progress.snapshot()
            yield f"data: {json.dumps(last)}\n\n"
            while True:
                # The scanner only announces itself between batches — every
                # 64 files, every 16 photographs tagged — and on a slow drive
                # or a CPU-only model one batch is minutes, which on screen is
                # a bar that has stopped. So while a scan runs, this looks at
                # the counters itself every couple of seconds and sends them
                # if they moved. It reads a snapshot and nothing else: the
                # scan thread does no extra work, however many consoles are
                # open, and an idle library still costs one line every few seconds.
                wait = PROGRESS_TICK if last.get("running") else IDLE_KEEPALIVE
                try:
                    payload = stream.get(timeout=wait)
                except queue.Empty:
                    now = scanner.progress.snapshot()
                    if now.get("running") or last.get("running"):
                        if _moved(now, last):
                            last = now
                            yield f"data: {json.dumps(now)}\n\n"
                            continue
                    last = now
                    yield ": keep-alive\n\n"
                    continue
                last = payload
                yield f"data: {json.dumps(payload)}\n\n"
        finally:
            scanner.remove_listener(listener)
            _streams.give()

    # Deliberately no "Connection: keep-alive". It is a hop-by-hop header,
    # which PEP 3333 forbids a WSGI application from setting — the connection
    # belongs to the server, not to the application. Werkzeug let it through;
    # waitress asserts on it, which killed every event stream at the first
    # byte. Nothing is lost: HTTP/1.1 keeps the connection alive by default,
    # and the server decides either way.
    return Response(generate(), mimetype="text/event-stream", headers={
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
    })


# ---------------------------------------------------------------------------
# The fast path: layout segments
# ---------------------------------------------------------------------------

#: Everything a segment item is built from, and nothing else: the layout needs
#: shape, kind and flags, never tags, EXIF or paths.
_SEGMENT_COLUMNS = ("id", "width", "height", "kind", "thumb", "nsfw", "dup_group",
                    "gps_lat", "visibility", "date_key", "duration", "indexed_at",
                    "rotation", "color", "is_live", "live_video_path", "raw_path",
                    "stack_count")


#: Layouts already worked out, by their tag (:func:`_segments_etag`), newest
#: last. A tag moves with every change to what it was built from, so a kept
#: one is never stale; it saves a second device, a new tab or a cleared cache
#: the two seconds a whole library's layout takes to read and shape. Bounded
#: by size: a piece of a 200,000-photo library is about five megabytes.
_SEGMENT_CACHE: "dict[str, bytes]" = {}
_SEGMENT_CACHE_BYTES = 96 * 1024 * 1024
_segment_cache_lock = threading.Lock()


def _segments_kept(etag: str) -> bytes | None:
    with _segment_cache_lock:
        body = _SEGMENT_CACHE.pop(etag, None)
        if body is not None:
            _SEGMENT_CACHE[etag] = body          # the newest again
        return body


def _segments_keep(etag: str, body: bytes) -> None:
    with _segment_cache_lock:
        _SEGMENT_CACHE.pop(etag, None)
        _SEGMENT_CACHE[etag] = body
        held = sum(len(b) for b in _SEGMENT_CACHE.values())
        while held > _SEGMENT_CACHE_BYTES and len(_SEGMENT_CACHE) > 1:
            held -= len(_SEGMENT_CACHE.pop(next(iter(_SEGMENT_CACHE))))


def _swatch(color: str | None) -> str:
    """"#a3b4c5" as "abc": a tile's colour until its picture arrives.

    A placeholder needs no more than twelve bits, and at three characters a
    colour costs a library of 200,000 items about a megabyte of layout less
    than the full six would.
    """
    if not color or len(color) != 7 or color[0] != "#":
        return ""
    return color[1] + color[3] + color[5]


def _segments_etag(conn, filters: dict[str, Any], stacked: bool = False) -> str | None:
    """A tag for this viewer's layout that moves whenever the answer could.

    Everything the answer is built from is in it: the index's change counters
    (see ``db.change_counters``), who is asking and what they may see, their
    own favourites and ratings, the thumbnail settings, the version, and the
    query as asked. An album is among them: who is in it moves the albums
    counter (``ALBUMS_GENERATION_KEY``), which is one of the change counters,
    so an album opened again unchanged is a 304 like the library is — it was
    worked out from scratch on every visit. None where something else goes
    in — words (a search reads the AI's vectors and the phrase), a smart
    album (its own rules table) or a random order — so those are always
    worked out.
    """
    if (request.args.get("q") or request.args.get("smart")
            or filters.get("sort") == "random"):
        return None
    counters = db.change_counters(conn)
    if counters is None:
        return None
    viewer = _viewer()
    mine = conn.execute(
        "SELECT group_concat(asset_id || ':' || favorite || ':' || rating) FROM "
        "(SELECT asset_id, favorite, rating FROM user_assets WHERE user_id = ? "
        "AND (favorite != 0 OR rating != 0) ORDER BY asset_id)",
        (int(viewer["viewer_id"]),)).fetchone()[0] or ""
    parts = (__version__, counters, sorted(viewer.items(), key=str), current_user().role,
             db.visibility_clause("a", viewer["max_visibility"]), _roots(),
             request.query_string, _recipe(), list(_cfg().thumb_sizes),
             hashlib.sha256(mine.encode()).hexdigest(), stacked,
             # A tag search's lines, which settings move and no counter does.
             filters.get("near_explicit"), filters.get("revealing"))
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:32]


#: Filters a stack is shown as one tile under. Every frame of a stack shares
#: its day, folder, kind, visibility and occasion, so the top one stands for
#: all of them there. Anything else — words, a person, an album, a place, a
#: camera, favourites, a quality flag — may match a frame under the top one
#: and not the top one itself, and every frame is listed then.
_STACKED_UNDER = {"kinds", "date_from", "date_to", "folder", "occasion", "visibility",
                  "sort", "include_nsfw", "include_trashed", "guest_search", "radius_km",
                  "no_screens"}


def _stacks_apply(conn, filters: dict[str, Any]) -> bool:  # noqa: ANN001
    """Whether this listing shows each photo stack as its top photograph.

    Only while ``photo_stacks`` is on, and only for the timeline and the
    narrowings in :data:`_STACKED_UNDER`. When the library has changed since
    the marks were made they are made again in the background, and this
    listing uses them as they are (stacks/storage.refresh).
    """
    if not getattr(_cfg(), "photo_stacks", False):
        return False
    if any(value for name, value in filters.items() if name not in _STACKED_UNDER):
        return False
    from ..features.stacks import storage as stacks                                # noqa: PLC0415
    stacks.refresh(conn, background=True)
    return True


@bp.get("/api/segments")
def segments():
    """Compact layout payload: everything the grid needs, nothing it doesn't.

    Each item is ``[id, aspect*100, kind, flags, duration, thumb version]``.
    That is enough to
    compute a pixel-exact justified layout, and thumbnail URLs are derived
    from the id, so drawing a page needs no further round trip.

    A large library arrives in pieces: ``offset`` picks up where the last
    piece ended and ``next_offset`` says where the next one starts, or is
    null when there is nothing more. The grid appends each piece as the
    scroll nears the end of what it holds. Two orders cannot be continued —
    a random order is drawn afresh by every query, and an AI search is one
    ranked list already — so those always come back as a single piece.
    """
    cfg = _cfg()
    viewer = visibility.current()
    roots = viewer.roots
    conn = _conn()
    filters = _filters_from_request()
    limit = max(1, min(_int_arg("limit", 100_000), 200_000))
    offset = max(0, _int_arg("offset"))

    # A burst, or a photograph and its copies, as one tile (features/stacks/storage.py).
    # Before the tag: bringing the marks up to date moves the counters in it.
    stacked = _stacks_apply(conn, filters)
    # A layout asked for again unchanged — the grid coming back to a view, a
    # phone waking — is answered with a 304 before any of it is read.
    etag = _segments_etag(conn, filters, stacked)
    if etag is not None and etag in request.if_none_match:
        response = current_app.response_class(status=304)
        response.set_etag(etag)
        response.headers["Cache-Control"] = "private, no-cache"
        return response
    kept = _segments_kept(etag) if etag is not None else None
    if kept is not None:
        response = current_app.response_class(kept, mimetype="application/json")
        response.set_etag(etag)
        response.headers["Cache-Control"] = "private, no-cache"
        return response

    ranked_ids, scores = _semantic_ids(filters["text"], roots, conn)
    order_map: dict[int, int] = {}
    if ranked_ids is not None:
        filters["text"] = ""
        filters["ids"] = ranked_ids
        # A ranking by meaning is a listing, not a request for particular
        # items: a RAW and a live clip look like their photograph, and came
        # back beside it as tiles of their own.
        filters["include_companions"] = False
        order_map = {aid: i for i, aid in enumerate(ranked_ids)}
    pageable = not order_map and filters.get("sort") != "random"
    if not pageable:
        # One piece is all there will be, so it is as large as it ever was,
        # whatever piece size the grid asked for.
        offset = 0
        limit = max(limit, 100_000)

    # The count is kept between pieces: each piece of a large library counted
    # the whole of it again, for the same answer.
    rows, total = db.query_assets(
        conn, gate=viewer, limit=limit, offset=offset, columns=_SEGMENT_COLUMNS,
        positional=True, remember_total=True, stacks=stacked, **filters)
    reached = offset + len(rows)

    if order_map:
        rows.sort(key=lambda r: order_map.get(r[0], 1 << 30))

    grouped: dict[str, list[list[Any]]] = {}
    order: list[str] = []
    # Once for the page, not once a row: asked through the app context for
    # each of 25,000 rows, the same token cost a sixth of the request.
    recipe = _recipe()
    tail = f"t{recipe}" if recipe else ""
    kinds = KIND_CODES
    # Each row by position (_SEGMENT_COLUMNS, then favourite and rating):
    # a search for a common word is tens of thousands of rows, and making
    # each a dict and asking it fifteen times by name was most of the time.
    (ID, WIDTH, HEIGHT, KIND, THUMB, NSFW, DUP, LAT, VIS, DAY, DURATION, INDEXED, TURN,
     COLOUR, LIVE, LIVE_VIDEO, RAW, STACK, FAVOURITE, RATING) = range(len(_SEGMENT_COLUMNS) + 2)
    for row in rows:
        width, height = row[WIDTH] or 0, row[HEIGHT] or 0
        aspect = round((width / height) * 100) if width and height else 100
        aspect = 30 if aspect < 30 else 400 if aspect > 400 else aspect
        level = row[VIS]
        thumb = row[THUMB]
        flags = (
            (1 if row[FAVOURITE] else 0)
            | (2 if thumb else 0)
            | (4 if row[NSFW] else 0)
            | (8 if row[DUP] else 0)
            | (16 if row[LAT] is not None else 0)
            | (32 if (row[RATING] or 0) > 0 else 0)
            | (64 if level == 0 else 0)
            | (128 if level == VIS_HIDDEN else 0)
            # A Live badge on the tile, and a RAW one for a RAW+JPEG shot.
            | (256 if row[LIVE] and row[LIVE_VIDEO] else 0)
            | (512 if row[RAW] else 0)
            # The top photograph of a stack; how many it holds follows.
            | (1024 if stacked and (row[STACK] or 0) > 1 else 0)
        )
        key = "match" if order_map else (row[DAY] or "unknown")
        items = grouped.get(key)
        if items is None:
            items = grouped[key] = []
            order.append(key)
        # The version is media.thumb_version's, by position.
        item = [
            row[ID], aspect, kinds.get(row[KIND], 0), flags,
            int(row[DURATION] or 0), f"{int(row[INDEXED] or 0)}r{int(row[TURN] or 0)}{tail}",
            _swatch(row[COLOUR]) if thumb else "",
        ]
        if flags & 1024:
            item.append(int(row[STACK]))
        items.append(item)

    response = jsonify({
        "total": total,
        "offset": offset,
        "returned": len(rows),
        "next_offset": reached if pageable and rows and reached < total else None,
        "truncated": total > reached,
        "semantic": bool(order_map),
        **_search_hints(),
        "segments": [{"key": k, "items": grouped[k]} for k in order],
        "thumb_sizes": list(cfg.thumb_sizes),
    })
    if etag is not None:
        response.set_etag(etag)
        # Private: it is this viewer's gallery. no-cache: kept, but asked
        # about every time, which the tag makes a 304.
        response.headers["Cache-Control"] = "private, no-cache"
        _segments_keep(etag, response.get_data())
    return response


@bp.get("/api/assets")
def assets():
    """Full metadata, paginated — used for detail views and exports."""
    cfg = _cfg()
    viewer = visibility.current()
    roots = viewer.roots
    conn = _conn()
    filters = _filters_from_request()
    limit = max(1, min(_int_arg("limit", cfg.page_size), cfg.max_page_size))
    offset = max(0, _int_arg("offset"))

    if request.args.get("ids"):
        # Asked for particular items: only those, and none when none of the
        # ids is one (not the first page of everything).
        wanted = _ids_from_csv(request.args.get("ids"), 1000)
        rows, total = db.query_assets(
            conn, gate=viewer, ids=wanted, include_nsfw=current_user().is_admin,
            include_trashed=current_user().is_admin,
            limit=len(wanted) or 1, offset=0,
        )
        rank = {v: i for i, v in enumerate(wanted)}
        rows.sort(key=lambda r: rank.get(r["id"], 0))
        return jsonify({"items": [_public(r) for r in rows], "total": total})

    ranked_ids, scores = _semantic_ids(filters["text"], roots, conn)
    if ranked_ids is not None:
        # The other filters — kind, folder, dates, favourites — narrow the
        # ranking *before* it is paged, the way /api/segments does. Paging
        # first handed out a page of the whole ranking with the filters applied
        # to that page alone: "beach" among videos came back as a few items a
        # page and a total counting every photograph that matched.
        filters["text"] = ""
        filters["ids"] = ranked_ids
        filters["include_companions"] = False   # see /api/segments
        matching, _ = db.query_assets(
            conn, gate=viewer, limit=len(ranked_ids), offset=0, columns=("id",), **filters)
        rank = {aid: i for i, aid in enumerate(ranked_ids)}
        kept = sorted((r["id"] for r in matching), key=rank.__getitem__)
        filters["ids"] = kept[offset:offset + limit]
        rows, _ = db.query_assets(
            conn, gate=viewer, limit=limit, offset=0, **filters, with_total=False)
        rows.sort(key=lambda r: rank[r["id"]])
        total = len(kept)
    else:
        # The total is kept between the pieces of one list, as the gallery's
        # segments keep it (db.query_assets): scrolling through a search
        # counted every match again for each page of 200.
        rows, total = db.query_assets(
            conn, gate=viewer, limit=limit, offset=offset, remember_total=True, **filters)

    return jsonify({
        "items": [_public(r, scores) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "semantic": ranked_ids is not None,
        # What a date phrase in the query was read as, so the interface can
        # show it. A search that silently narrowed to three days looks
        # exactly like a library that lost everything else.
        **_search_hints(),
    })


#: Every way of writing "the library root". A rule may be set on any folder
#: inside the library and on none of these — the whole-library control was the
#: one place where a slip cost everything, and it is refused rather than
#: guarded. Spelling it out matters: "" and "/" and "." all mean the root, and
#: a check that caught only the empty string would be one URL away from being
#: no check at all.
_ROOT_SPELLINGS = {"", "/", "\\", ".", "./", ".\\"}


def _is_root(folder: Any) -> bool:
    if folder is None:
        return True
    text = str(folder).strip()
    return text in _ROOT_SPELLINGS


def _recipe() -> str:
    """This server's thumbnail settings, as a token. Cached: it cannot change
    without a restart, and it is asked for once per item in a listing."""
    cfg = _cfg()
    cached = current_app.config.get("NINAIVU_THUMB_RECIPE")
    if not cached:
        cached = media.thumb_recipe(cfg.thumb_sizes, cfg.thumb_format,
                                    cfg.thumb_quality)
        current_app.config["NINAIVU_THUMB_RECIPE"] = cached
    return cached


def _in_background(work) -> None:
    """Run *work* at the next quiet moment (server/quiet.py) as this request's viewer.

    For a remembered answer worked out again after the library changed
    (``db.cached_aggregate``'s *background*): the page is answered with the
    one from before, checked, and *work* reads the library with the same
    limits the request had — the signed-in person, their date limit, their
    folders — from a copy of the request and what was set up for it.
    """
    from flask import copy_current_request_context, g      # noqa: PLC0415

    carried = dict(g.__dict__)

    def body() -> None:
        for name, value in carried.items():
            setattr(g, name, value)
        work()

    from ..server import quiet                                   # noqa: PLC0415
    quiet.later(copy_current_request_context(body))


def _still_visible(ids, kinds: list[str] | None = None) -> set[int]:
    """Which of *ids* this viewer may open now, through the gallery's own query."""
    wanted = sorted({int(i) for i in ids})
    seen: set[int] = set()
    conn = _conn()
    for start in range(0, len(wanted), 900):
        part = wanted[start:start + 900]
        rows, _ = db.query_assets(conn, gate=visibility.current(), kinds=kinds, ids=part,
                                  limit=len(part), offset=0, columns=("id",), with_total=False)
        seen.update(int(r["id"]) for r in rows)
    return seen


def _thumb_version(row: dict[str, Any]) -> str:
    """A token that changes exactly when an asset's thumbnails are rewritten.

    The reasoning lives with the thumbnails themselves, in
    :func:`media.thumb_version`.
    """
    return media.thumb_version(row, _recipe())


#: Away from home, a photograph larger than this is opened as the viewing
#: copy (at most 2560 px, a few hundred kilobytes) rather than the camera's
#: file: it all goes up the house's internet connection, where a 6 MB original
#: was several seconds of an empty viewer. Downloading still gives the
#: original. At home, the file itself, as always.
AWAY_VIEW_COPY_OVER = 1_500_000


def _view_url(row: dict[str, Any]) -> str:
    """Where the viewer fetches something the browser can decode."""
    native = f".{row['ext']}" in BROWSER_NATIVE
    if not native:
        return f"/api/preview/{row['id']}"
    if (g.get("away") and (row.get("kind") or "") == "picture"
            and int(row.get("size") or 0) > AWAY_VIEW_COPY_OVER
            and str(row.get("ext") or "").lower().lstrip(".") not in NO_LOCATION_EXTS):
        return f"/api/preview/{row['id']}?fit=1"
    return f"/api/file/{row['id']}"


def _public(row: dict[str, Any], scores: dict[int, float] | None = None) -> dict[str, Any]:
    """Shape a DB row for the client — no absolute paths ever leave the server.

    Guests get a deliberately thinner payload: no EXIF, no camera, no GPS, no
    download link, since they are not entitled to that detail.
    """
    user = current_user()
    out = {
        "id": row["id"],
        "name": row["filename"],
        "folder": row["folder"],
        "ext": row["ext"],
        "kind": row["kind"],
        "size": row["size"],
        "size_h": media.human_size(row["size"]),
        "date": row["date_key"],
        "date_source": row["date_source"],
        "captured_at": row["captured_at"],
        "width": row["width"],
        "height": row["height"],
        "duration": row["duration"],
        "tags": row["tags"],
        "caption": row["caption"],
        "favorite": row["favorite"],
        "rating": row["rating"],
        "nsfw": row["nsfw"],
        "blurhash": row["blurhash"],
        "color": row["color"],
        "has_thumb": bool(row["thumb"]),
        "duplicate": bool(row.get("dup_group")),
        # In a photo stack (features/stacks/storage.py), and how many it holds when
        # this is the one on top. The frames are asked for by id.
        "stack": (int(row.get("stack_count") or 0) or (1 if row.get("stack_key") else 0))
        if getattr(_cfg(), "photo_stacks", False) else 0,
        # Plain words — blurry · dark · bright · clipped · lowres. The raw
        # measurements stay server-side; a viewer needs the verdict, not the
        # Laplacian variance behind it.
        "quality": row.get("quality") or [],
        "playable": f".{row['ext']}" in BROWSER_NATIVE,
        # Where to fetch something the browser can actually decode. For an
        # ordinary JPEG this is the file itself; for HEIC or raw it is the
        # converted viewing copy.
        "view": _view_url(row),
        # A video the browser cannot open can still be watched through a
        # converted copy. The viewer asks for one rather than giving up.
        "needs_proxy": proxies.needs_proxy(row.get("ext") or "",
                                           row.get("kind") or ""),
        "src": f"/api/file/{row['id']}",
        "visibility": VIS_NAMES.get(int(row.get("visibility", 1)), "family"),
        # Why it has that visibility: "default", "folder" (an admin's rule),
        # "hidden" (it was hidden on disk) or "item" (set on this one file).
        # Without it an admin sees a hidden photo and cannot tell whether they
        # hid it or the filesystem did.
        "visibility_source": row.get("vis_source") or "default",
        # Kept "Only to me" by the person looking at it.
        "private": bool(user.id) and row.get("private_to") == user.id,
        # The clockwise turn that puts this the right way up. Thumbnails are
        # written with it already applied; the *original* served by /api/file
        # is untouched, so the browser has to be told. Zero for the ordinary
        # case of a photograph whose own EXIF tag the browser already honours.
        "rotation": int(row.get("rotation") or 0),
        # Who decided: exif · faces · ai · manual · none. An admin looking at a
        # photograph that came out sideways can tell a bad guess from a bad tag
        # and so correct the right thing.
        "rotation_source": row.get("rot_source") or "none",
        # A version for the thumbnail URL.
        #
        # Thumbnails are served `immutable` with a year's lifetime, which is
        # right for a derived file addressed by asset id — but `immutable` is a
        # promise that the bytes at that URL never change, and rotating breaks
        # it. Rewriting the file changed nothing any browser would look at
        # again: the rotation saved, the file on disk was correct, and the grid
        # went on drawing yesterday's bytes. So the URL changes instead.
        "thumb_v": _thumb_version(row),
        "is_live": bool(row.get("is_live", 0)),
        # `is_live` alone isn't enough to promise a companion clip: an
        # iPhone-style pairing sets `live_video_path` too, but a Google
        # Motion Photo (video muxed inside the JPEG/HEIC itself, detected by
        # `media.detect_motion_photo()`) only sets `is_live` -- nothing
        # extracts the embedded clip, so `live_video_path` stays empty and
        # `/api/live-video/<id>` would 404. Gating on both means the viewer's
        # `item.is_live && item.live_src` check (static/js/viewer.js) simply
        # doesn't show the LIVE badge for one of these, rather than showing
        # it and then failing silently on tap.
        "live_src": (f"/api/live-video/{row['id']}"
                     if row.get("is_live") and row.get("live_video_path")
                     else None),
    }
    if not user.is_guest:
        # A guest is never told where a photograph was taken (see
        # _phrase_vocabulary), and the town is most of it.
        out["city"] = row.get("city")
        out["country"] = row.get("country")

    if out["live_src"]:
        # The clip as the browser can play it: an iPhone's HEVC .mov plays in
        # Safari and nowhere else, and a Live Photo that does nothing when
        # held reads as broken. The viewer falls back to this.
        out["live_convert"] = f"{out['live_src']}?convert=1"
    if user.can_download:
        out["download"] = f"/api/download/{row['id']}"
        if row.get("raw_path"):
            twin = db.raw_twin_of(_conn(), row)
            # Offered only when this caller may have the RAW itself: a RAW
            # flagged or kept for administrators was offered and then 404ed.
            if twin is not None and _may_see(twin):
                # The RAW shot with this JPEG: not shown as a photograph of its
                # own, but kept, and taken away from here.
                out["raw"] = {"id": twin["id"], "ext": (twin.get("ext") or "").upper(),
                              "size_h": media.human_size(twin.get("size") or 0),
                              "download": f"/api/download/{twin['id']}"}
        out.update({
            "camera": row["camera"],
            "lens": row["lens"],
            "iso": row["iso"],
            "f_number": row["f_number"],
            "exposure": row["exposure"],
            "focal_length": row["focal_length"],
            "gps": ([row["gps_lat"], row["gps_lon"]]
                    if row["gps_lat"] is not None else None),
        })
    if user.is_admin and row.get("private_to") and row.get("private_to") != user.id:
        owner = auth.get_user(_conn(), int(row["private_to"]))
        out["private_owner"] = owner.display_name if owner else ""
    if scores and row["id"] in scores:
        out["score"] = round(scores[row["id"]], 4)
    return out


@bp.get("/api/asset/<int:asset_id>")
def asset_detail(asset_id: int):
    conn = _conn()
    row = _gate(db.get_asset(conn, asset_id, current_user().id))
    out = _public(row)
    # How many voice stories it has, for the viewer's Stories button. Past
    # the guard, so only ever said about an item this viewer may open.
    out["stories"] = stories_mod.counts(conn, [asset_id]).get(asset_id, 0)
    # What the on-device engine sees in it (storage/descriptions.py), for the
    # viewer to show under the photograph; None until it has been described.
    out["description"] = descriptions_mod.get(conn, asset_id)
    return jsonify(out)


# ---------------------------------------------------------------------------
# Binary endpoints
# ---------------------------------------------------------------------------

@bp.get("/api/thumb/<int:asset_id>")
def thumb(asset_id: int):
    cfg = _cfg()
    # The guard columns only: a grid asks for hundreds of these at a time,
    # and each fetched the whole row, caption and OCR text included.
    row = _gate(db.get_asset_brief(_conn(), asset_id))
    if not row.get("thumb"):
        abort(404)
    size = _int_arg("s", cfg.thumb_sizes[0])
    size = min(cfg.thumb_sizes, key=lambda s: abs(s - size))
    path = cfg.thumbs_dir / media.thumb_file(row["thumb"], size, cfg.thumb_format)
    if not path.is_file():
        abort(404)

    # Do not leave generated-image MIME detection to the host registry.
    # A clean Windows install commonly has no .webp association, which makes
    # Flask fall back to application/octet-stream; ``nosniff`` then prevents
    # browsers from displaying a perfectly valid thumbnail.
    thumb_mime = "image/webp" if cfg.thumb_format.upper() == "WEBP" \
        else "image/jpeg"
    # The ETag is passed *in*, not assigned afterwards.
    #
    # `conditional=True` compares the request's If-None-Match against the tag
    # send_file itself computed, and it does that inside this call. Overwriting
    # the header afterwards handed the browser one tag while the comparison
    # kept using another, so every revalidation missed and re-sent the whole
    # file — a reload of a full grid was tens of megabytes of thumbnails that
    # the browser already had, instead of a handful of 304s.
    response = send_file(
        path, conditional=True, mimetype=thumb_mime, max_age=31536000,
        etag=f'{int(row["mtime"])}-{size}')
    # Derivatives are content-addressed by (root, path) and rewritten in place
    # on change, so the long max-age is safe. "private" because what a viewer
    # may fetch depends on who they are signed in as.
    response.headers["Cache-Control"] = "private, max-age=31536000, immutable"
    return response


#: Picture formats with nowhere to keep a location, whose originals may go to
#: anybody who may see them. Every other picture carries EXIF or XMP, which is
#: where a phone writes the place it was taken — GPS to a few metres, usually
#: someone's home. GIF is here too because a re-encoded copy would stop it
#: moving.
NO_LOCATION_EXTS = frozenset({"gif", "bmp"})


def _location_may_ride_along(row: dict[str, Any]) -> bool:
    """Whether this picture's original may carry where it was taken."""
    ext = str(row.get("ext") or "").lower().lstrip(".")
    return (row.get("kind") or "") == "picture" and ext not in NO_LOCATION_EXTS


def _viewing_copy(row: dict[str, Any], path: Path, max_age: int = 86400, *,
                  turned: bool = False):
    """The picture re-encoded for viewing: upright, at most 2560 px, and with
    no metadata at all — so nothing about where or with what it was taken.

    *turned* bakes in the turn the index holds (a sideways scan put right, or
    a turn by hand) as well as the camera's tag. The gallery turns the plain
    copy on screen; a page that does not — the share page — needs this one,
    or a visitor sees the photograph on its side.
    """
    asset_id = int(row["id"])
    store = _still_store()
    turn = int(row.get("rotation") or 0) % 360 if turned else 0
    if turn:
        variant = f"-t{turn}"

        @contextmanager
        def orient(source: Path):
            with media._open_oriented(source) as image:   # noqa: SLF001
                yield upright.apply(image, turn)
    else:
        variant, orient = "", media._open_oriented          # noqa: SLF001
    ready = store.ready(asset_id, path, variant=variant) or store.build(
        asset_id, path, orient=orient, variant=variant)
    if ready is None:
        abort(415, description="This photograph could not be converted for "
                               "the browser.")
    # Same rule as the thumbnails above: the tag goes in, so that a
    # revalidation can actually match it and come back 304. The file's time is
    # in it so a photograph replaced in place is not answered with a 304 for
    # the copy of the one before.
    response = send_file(ready, conditional=True, mimetype="image/jpeg",
                         max_age=max_age,
                         etag=f"p{asset_id}-v{stills.RENDITION_VERSION}{variant}"
                              f"-{int(row.get('mtime') or 0)}")
    response.headers["Cache-Control"] = f"private, max-age={max_age}"
    return response


#: Said when a video cannot be given out without the place it was filmed.
NO_STRIPPED_VIDEO = ("This video cannot be shown here: the place it was filmed could "
                     "not be taken out of it. Ninaivu needs ffmpeg installed on the "
                     "computer it runs on to do that; an administrator can install it.")


def _stripped_video(row: dict[str, Any], path: Path, max_age: int = 3600):
    """A video with its metadata (the place it was shot among it) removed.

    None only for a file that is not a video: what the index says it is, or
    its extension, never a type guessed from the name (the host's guess made
    a .3gp sound and an .mts nothing, and those went out as they were). A
    video that cannot be copied without its metadata (no ffmpeg, a file
    ffmpeg cannot remux, a remux that ran out of time) is refused with 409:
    sending the original instead handed the place it was filmed to exactly
    the people this copy exists to keep it from.
    """
    ext = path.suffix.lower()
    if (row.get("kind") or "") != "video" and ext not in VIDEO_EXTS:
        return None
    mime = VIDEO_TYPES.get(ext) or mimetypes.guess_type(path.name)[0]
    ready = stripped_video.stripped_copy(
        _cfg().state_dir, int(row["id"]), path,
        cache_mb=getattr(_cfg(), "stripped_video_cache_mb",
                         stripped_video.DEFAULT_CACHE_MB))
    if ready is None:
        log.warning("video %s was not sent: it could not be copied without its "
                    "metadata (is ffmpeg installed?)", path.name)
        abort(409, description=NO_STRIPPED_VIDEO)
    inline = mime in INLINE_TYPES
    response = send_file(ready, conditional=True,
                         mimetype=mime if inline else "application/octet-stream",
                         max_age=max_age, etag=ready.stem, as_attachment=not inline,
                         download_name=None if inline else
                         download_name(row.get("filename") or ready.name))
    response.headers["Accept-Ranges"] = "bytes"
    response.headers["Cache-Control"] = f"private, max-age={max_age}"
    return response


#: The stores of made copies, one per state folder in this process. They were
#: one per Flask app, made on first use without a lock, and the family app and
#: the console are two apps: two stores ran twice the conversions they allow,
#: and could encode one video into the same temporary file at once.
_stores: dict[tuple[str, str], Any] = {}
_stores_lock = threading.Lock()


def _shared_store(key: str, make):  # noqa: ANN001, ANN202
    store = current_app.config.get(key)
    if store is not None:
        return store
    cfg = _cfg()
    with _stores_lock:
        store = _stores.get((key, str(cfg.state_dir)))
        if store is None:
            store = _stores[(key, str(cfg.state_dir))] = make(cfg)
    current_app.config[key] = store
    return store


def _private_copies():
    from ..utils.location import LocationFreeCopies         # noqa: PLC0415
    return _shared_store("MV_PRIVATE_COPIES", lambda cfg: LocationFreeCopies(cfg.state_dir))


def _strips_location(row: dict[str, Any]) -> bool:
    """Whether this file leaves without where it was taken, for this person:
    the home zone (ninaivu/utils/location.py). Guests have their own, stricter
    copies already; administrators always get the original."""
    from ..utils import location                            # noqa: PLC0415
    user = current_user()
    return not user.is_guest and location.should_strip(_cfg(), row, is_admin=user.is_admin)


def _leaving(row: dict[str, Any], path: Path) -> tuple[Path, str]:
    """The file a download hands over, and its name: the original, or — for a
    photograph taken inside the home zone, downloaded by anybody but an
    administrator — a copy with no location in it."""
    if not _strips_location(row):
        return path, row["filename"]
    try:
        return _private_copies().copy(row, path)
    except (OSError, ValueError) as exc:
        # Never the original instead: the whole point is that it does not leave.
        # The reason goes to the log: an OSError names the folder it was in.
        log.warning("location not stripped from asset %s: %s", row["id"], exc)
        abort(409, description="The location could not be taken out of this file, "
                               "so it cannot be downloaded here. An administrator can.")


@bp.get("/api/file/<int:asset_id>")
def original(asset_id: int):
    row = _gate(db.get_asset(_conn(), asset_id))
    path = _asset_file(row, viewing=True)
    etag = None
    if _strips_location(row):
        # A family member is shown a photograph taken at home without the
        # place in it, as a download of it would be; a picture that cannot be
        # copied that way gets the metadata-free viewing copy. Anything else
        # that cannot be copied is refused, never sent as it is: the original
        # is exactly what is not to leave.
        try:
            path, _ = _private_copies().copy(row, path)
            # The copy's name is made from the original's id, size and time,
            # so it is a tag that changes exactly when the copy would. Its own
            # time is not: using a copy touches it, and a tag made from that
            # never matched twice, so phones downloaded it every time.
            etag = f"c{path.stem}"
        except (OSError, ValueError) as exc:
            if (row.get("kind") or "") == "picture":
                response = _viewing_copy(row, path, max_age=3600)
                response.headers["Vary"] = "Cookie"
                return response
            log.warning("%s was not sent: %s", row.get("filename"), exc)
            abort(409, description=NO_STRIPPED_VIDEO
                   if (row.get("kind") or "") == "video" else
                   f"The location could not be taken out of this file ({exc}), so it "
                   "cannot be shown here. An administrator can.")
    if current_user().is_guest and _location_may_ride_along(row):
        # A guest is given the gallery's view of a photograph, never its EXIF:
        # the payload already leaves out the GPS and the camera, and the
        # original's bytes had both in them for anyone who saved the image.
        # The address is the same one family members use, so the gallery
        # needs no second code path — which is why the answer varies by who
        # is asking, and says so.
        response = _viewing_copy(row, path, max_age=3600)
        response.headers["Vary"] = "Cookie"
        return response
    if current_user().is_guest and (row.get("kind") or "") == "video":
        # The same for a video: a phone writes where it was shot into it.
        # One that cannot be copied without it is refused, not sent as it is.
        response = _stripped_video(row, path)
        if response is not None:
            response.headers["Vary"] = "Cookie"
            return response
    mime, _ = mimetypes.guess_type(path.name)
    # A type this route will render, or a download. A library indexed before
    # uploads were filtered can still hold an .html or an .svg, and the answer
    # for those is a file to save rather than a page to run: nosniff plus a
    # neutral type plus an attachment disposition, so the browser cannot be
    # talked into treating it as a document on Ninaivu's own origin.
    inline = mime in INLINE_TYPES
    response = send_file(
        path,
        conditional=True,                 # HTTP Range, so video seeking works
        mimetype=mime if inline else "application/octet-stream",
        max_age=3600,
        as_attachment=not inline,
        download_name=None if inline else download_name(row["filename"]),
        etag=etag if etag is not None else True,
    )
    response.headers["Accept-Ranges"] = "bytes"
    response.headers["Cache-Control"] = "private, max-age=3600"
    response.headers["Vary"] = "Cookie"
    return response


def _still_store():
    """One store per process, so two viewers do not convert the same file twice."""
    return _shared_store("MV_STILLS", lambda cfg: stills.StillStore(
        cfg.state_dir, getattr(cfg, "rendition_cache_mb", stills.DEFAULT_CACHE_MB)))


@bp.get("/api/preview/<int:asset_id>")
def still_preview(asset_id: int):
    """A viewable copy of a photograph the browser cannot decode.

    HEIC from a phone, raw from a camera, the odd TIFF. Ninaivu can already
    read all of them — that is where the thumbnails come from — so the only
    thing missing was a full-size copy in a format a browser accepts.

    Deliberately at the same permission level as the thumbnail rather than the
    download: this is a resized, re-encoded, metadata-free viewing copy of a
    picture the person is already being shown in the grid, and treating it as
    a download would mean a guest could see a photograph in the gallery and
    not open it. The original is still behind ``/api/file``, for family
    members and admins; a guest is given this same copy there too.
    """
    row = _gate(db.get_asset(_conn(), asset_id))
    if (row.get("kind") or "") != "picture":
        abort(404)
    path = _asset_file(row, viewing=True)
    if not stills.needs_rendition(row["ext"], "picture") and not request.args.get("fit"):
        # Already something a browser reads; no second copy needed — unless
        # the viewer is away from home and asked for one that fits the
        # screen rather than the camera's whole file (_view_url).
        return original(asset_id)
    return _viewing_copy(row, path)


@bp.get("/api/download/<int:asset_id>")
@require_family
def download(asset_id: int):
    """Guests may look, but not take copies away."""
    row = _guard(db.get_asset(_conn(), asset_id))
    path, name = _leaving(row, _asset_file(row))
    return send_file(path, as_attachment=True, download_name=download_name(name))


#: How many files one download may contain. Not a technical limit — a guard
#: against somebody selecting a hundred thousand photographs and waiting an
#: hour for a ZIP their filesystem may refuse to open.
MAX_ZIP_FILES = 2000

#: How many files one bulk turn may rewrite. The same ceiling as a bulk
#: download, and for a stronger reason: this one writes to the library.
MAX_ROTATE = 2000


#: What a bulk export may convert pictures to: name -> (Pillow format, extension).
_EXPORT_FORMATS = {"jpeg": ("JPEG", "jpg"), "png": ("PNG", "png"), "webp": ("WEBP", "webp")}


def _export_options() -> dict | None:
    """The conversion asked for by ``?format=``, or None to send files as they are.

    ``edge`` is the longest side in pixels (0 keeps the original size), and
    ``metadata=keep`` carries the camera's EXIF along; the default drops it, so
    a photograph exported to send somewhere does not carry its location.
    """
    name = (request.args.get("format") or "").lower()
    if not name:
        return None
    if name not in _EXPORT_FORMATS:
        abort(400, description="Export as JPEG, PNG or WebP.")
    try:
        edge = int(request.args.get("edge", "0"))
        quality = int(request.args.get("quality", "90"))
    except ValueError:
        abort(400, description="Size and quality must be numbers.")
    fmt, ext = _EXPORT_FORMATS[name]
    return {"fmt": fmt, "ext": ext, "edge": max(0, min(edge, 20000)),
            "quality": max(40, min(quality, 100)),
            "keep_metadata": request.args.get("metadata") == "keep"}


def _converted(path: Path, options: dict) -> bytes:
    """*path* as a picture in the format asked for, upright and, if asked, smaller."""
    import io  # noqa: PLC0415

    with media._open_oriented(path) as source:  # noqa: SLF001
        exif = source.getexif() if options["keep_metadata"] else None
        if exif is not None:
            exif.pop(0x0112, None)          # already turned upright above
        image = source
        if options["edge"]:
            image = source.copy()
            image.thumbnail((options["edge"], options["edge"]), Image.LANCZOS)
        if options["fmt"] == "JPEG" or "A" not in image.getbands():
            image = image.convert("RGB")
        elif image.mode not in ("RGBA", "LA"):
            image = image.convert("RGBA")
        args = {"quality": options["quality"]} if options["fmt"] != "PNG" else {}
        if exif:
            args["exif"] = exif
        buffer = io.BytesIO()
        image.save(buffer, options["fmt"], **args)
        return buffer.getvalue()


def _unique_zip_name(taken: set[str], filename: str) -> str:
    """A name for this entry that nothing else in the archive is using.

    Two photographs from different folders very often share a filename —
    IMG_0001.jpg is not distinctive — and a ZIP with duplicates extracts to
    one file silently overwriting another.
    """
    # A name in a Linux library may hold a backslash, which Windows reads as
    # a folder when the ZIP is opened there: ``..\..\x.jpg`` extracted outside
    # the folder the person chose. Only the last component, on either system.
    import re                                                # noqa: PLC0415
    candidate = re.split(r"[/\\]", filename)[-1]
    if candidate in ("", ".", ".."):
        candidate = "file"
    if candidate not in taken:
        taken.add(candidate)
        return candidate
    stem, suffix = Path(candidate).stem, Path(candidate).suffix
    for counter in range(2, 100000):
        attempt = f"{stem} ({counter}){suffix}"
        if attempt not in taken:
            taken.add(attempt)
            return attempt
    taken.add(candidate)
    return candidate


def download_name(name: str) -> str:
    """*name* as a header can carry it: a filename to give ``send_file``.

    A filename may legally hold a newline on some systems; a header may not,
    and Werkzeug refuses to build one rather than let the second line become
    a header of its own — so a file called that way answered with a 500
    instead of a download. Each control character becomes a space and the
    download is named as nearly as a header allows. ``send_file`` does the
    rest (the non-ASCII handling that :func:`_attachment` does by hand).
    """
    import unicodedata                                   # noqa: PLC0415
    return "".join(" " if unicodedata.category(c) == "Cc" else c for c in name)


def _attachment(name: str, fallback: str) -> str:
    """A ``Content-Disposition`` value that names *name*, whatever it is.

    Header values go out as Latin-1, so a photograph called நாள்.jpg written
    straight into the header made the server fail the whole response with a
    500. The name travels in ``filename*`` (RFC 5987), which every current
    browser prefers; ``filename`` carries an ASCII stand-in for anything
    older, and *fallback* when nothing of the name survives in ASCII.
    """
    import unicodedata                                   # noqa: PLC0415
    from urllib.parse import quote                       # noqa: PLC0415
    from werkzeug.http import dump_options_header        # noqa: PLC0415

    name = download_name(name)
    try:
        name.encode("ascii")
    except UnicodeEncodeError:
        simple = (unicodedata.normalize("NFKD", name)
                  .encode("ascii", "ignore").decode("ascii"))
        if not simple.rsplit(".", 1)[0].strip(" ._-"):
            simple = fallback
        return dump_options_header("attachment", {
            "filename": simple,
            "filename*": "UTF-8''" + quote(name, safe="!#$&+^`|~"),
        })
    return dump_options_header("attachment", {"filename": name})


@bp.get("/api/download/zip")
@require_family
def download_zip():
    """Several photographs as one download, streamed rather than assembled.

    The archive is written straight to the response as it is read, so a four
    gigabyte selection needs no temporary file and no four gigabytes of memory,
    and the browser starts saving immediately instead of waiting on a spinner.

    Media is stored, not deflated. JPEG, HEIC, MP4 and friends are already
    compressed; running them through zlib costs real CPU to make the file
    fractionally larger.

    Which files may be included is decided by the same query the gallery uses,
    so a guest asking for a hidden photograph's id simply gets an archive that
    does not contain it. Nothing here reads a path from the request.
    """
    wanted = _ids_from_csv(request.args.get("ids"), MAX_ZIP_FILES)
    if not wanted:
        abort(400, description="Choose some photographs first.")
    options = _export_options()

    conn = _conn()
    rows, _ = db.query_assets(conn, _roots(), ids=wanted,
                              limit=len(wanted), offset=0, **_viewer(), with_total=False)
    if not rows:
        abort(404, description="None of those are yours to download.")

    # Resolve every path before streaming starts: once the first byte is out
    # the status code is already sent, and a failure then can only truncate
    # the file rather than report anything.
    entries: list[tuple[Path, str, bool]] = []
    taken: set[str] = set()
    # Files that could not be included. Skipping them keeps the rest of the
    # download worth having; naming them, inside the ZIP, is what stops someone
    # believing they have every photo they picked.
    missing: list[str] = []
    for row in rows:
        if db.hidden_from(row, current_user().max_visibility):
            continue
        try:
            path, name = _leaving(row, _asset_file(row))
        except Exception:  # noqa: BLE001 - a missing file skips, never 500s
            missing.append(row["filename"])
            continue
        # Only photographs are converted; a video goes in as it is.
        convert = bool(options) and row["kind"] == "picture"
        filename = name
        if convert:
            filename = f"{Path(filename).stem}.{options['ext']}"
        entries.append((path, _unique_zip_name(taken, filename), convert))

    if not entries:
        abort(404, description="Nothing in that selection could be read.")

    stamp = time.strftime("%Y-%m-%d")
    name = (f"ninaivu-{stamp}.zip" if len(entries) > 1
            else f"{Path(entries[0][1]).stem}.zip")

    def generate():
        buffer = _ZipStream()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED,
                             allowZip64=True) as archive:
            for path, arcname, convert in entries:
                if convert:
                    try:
                        data = _converted(path, options)
                    except Exception:  # noqa: BLE001 - one bad file skips, never 500s
                        missing.append(arcname)
                        continue
                    archive.writestr(arcname, data)
                    if (out := buffer.take()):
                        yield out
                    continue
                try:
                    with archive.open(arcname, "w") as target, \
                            open(path, "rb") as source:
                        while chunk := source.read(1 << 20):
                            target.write(chunk)
                            if (out := buffer.take()):
                                yield out
                except (OSError, ValueError):
                    # A file that vanished mid-download is skipped; the rest
                    # of the archive is still worth having.
                    missing.append(arcname)
                    continue
                if (out := buffer.take()):
                    yield out
            if missing:
                note = ("These files were selected but could not be read, so they "
                        "are not in this download:\n\n" + "\n".join(missing) + "\n")
                archive.writestr(_unique_zip_name(taken, "NOT INCLUDED.txt"),
                                 note.encode("utf-8"))
                import logging
                logging.getLogger(__name__).warning(
                    "download left out %d unreadable file(s): %s",
                    len(missing), ", ".join(missing[:10]))
        if (out := buffer.take()):
            yield out

    response = Response(stream_with_context(generate()), mimetype="application/zip")
    response.headers["Content-Disposition"] = _attachment(
        name, fallback=f"ninaivu-{stamp}.zip")
    # Length is unknowable while streaming, and guessing it truncates the file.
    response.headers["X-Accel-Buffering"] = "no"
    return response


class _ZipStream:
    """A file-like sink that hands whatever ZipFile wrote to the response.

    ZipFile needs something with write() and tell(); it only needs seek() when
    it wants to rewrite a header, which ZIP64 streaming avoids. Buffering here
    rather than in memory is the whole point: the archive is produced and sent
    in chunks instead of built and then delivered.
    """

    def __init__(self) -> None:
        self._parts: list[bytes] = []
        self._position = 0

    def write(self, data: bytes) -> int:
        self._parts.append(bytes(data))
        self._position += len(data)
        return len(data)

    def tell(self) -> int:
        return self._position

    def flush(self) -> None:
        return None

    def take(self) -> bytes:
        if not self._parts:
            return b""
        out = b"".join(self._parts)
        self._parts.clear()
        return out


def _proxy_store():
    """One store per process, so conversions are not started twice."""
    return _shared_store("MV_PROXIES", lambda cfg: proxies.ProxyStore(
        cfg.state_dir, getattr(cfg, "proxy_cache_mb", proxies.DEFAULT_CACHE_MB)))


def _refuse_cross_site_start():
    """A 403 for a request another site sent here, or None to carry on.

    ``/api/proxy`` and ``/api/stream`` are GETs that do work: the first one
    starts an encode of the video. A link on any page elsewhere, clicked by
    a family member who is signed in, arrives with their cookie (SameSite=Lax
    lets a top-level navigation carry it), and ``_refuse_cross_origin_writes``
    in ``ninaivu/__init__.py`` lets every GET through on purpose. The browser
    says where such a request came from: the viewer's own ``<video>`` and
    fetches are ``same-origin``, and a navigation from another site is
    ``cross-site``. Only that last one is refused, in the same shape. No
    header at all (an older browser, a media player, the test client) is
    not a browser page with a cookie to abuse.
    """
    if request.headers.get("Sec-Fetch-Site") == "cross-site":
        return jsonify({"error": "Cross-origin request refused.", "status": 403}), 403
    return None


@bp.get("/api/proxy/<int:asset_id>")
@require_family
def video_proxy(asset_id: int):
    """A playable copy of a video the browser cannot open.

    One endpoint does the whole job. Ready: the file, with Range support so
    seeking works. Not ready: 202 and a progress figure, having started the
    conversion. The viewer polls the same address until it stops getting 202.

    Downloading is family-and-above, and so is this — it is the same footage
    in a different container, and pretending otherwise would put a copy of a
    hidden video behind a slightly different URL.
    """
    refused = _refuse_cross_site_start()
    if refused is not None:
        return refused
    conn = _conn()
    asset = _guard(db.get_asset(conn, asset_id, current_user().id))
    kind = asset.get("kind") or ""
    # Sound too: WMA and the rest of what a browser will not play. And any
    # video, not only the formats known to need it: an iPhone's HEVC in an
    # ordinary .mov plays in Safari and not in Chrome, and the viewer asks
    # here when the browser gives up.
    if kind not in ("video", "audio"):
        abort(404)
    if not current_user().can_download:
        abort(403, description="Guests cannot play converted videos.")

    store = _proxy_store()
    source = _asset_file(asset)
    # HEVC when the browser says it plays it and this Mac's media engine can
    # make it: half the size for the same picture. Anything else, H.264.
    codec = ("hevc" if request.args.get("codec") == "hevc" and kind == "video"
             and proxies.hevc_available() else "h264")
    ready = store.ready(asset_id, source, codec)
    if ready is not None:
        response = send_file(ready, conditional=True,
                             mimetype="audio/mp4" if kind == "audio" else "video/mp4",
                             max_age=3600)
        response.headers["Accept-Ranges"] = "bytes"
        response.headers["Vary"] = "Cookie"
        return response

    source = Path(asset["root"]) / asset["rel_path"]
    state = store.start(asset_id, source, asset.get("duration"), kind=kind, codec=codec)
    if state.state == "ready" and store.ready(asset_id, source, codec):
        return video_proxy(asset_id)
    status = 503 if state.state in ("failed", "unavailable", "busy") else 202
    return jsonify(state.payload()), status


@bp.get("/api/stream/<int:asset_id>")
@require_family
def converted_stream(asset_id: int):
    """The same conversion as /api/proxy, played as it is made.

    For the minutes before the finished copy exists: a fragmented MP4 that a
    browser starts playing from the first second. It cannot be skipped
    through; the viewer moves to the finished copy when there is one. Asking
    for this also starts that copy, so the next time is instant.
    """
    refused = _refuse_cross_site_start()
    if refused is not None:
        return refused
    conn = _conn()
    asset = _guard(db.get_asset(conn, asset_id, current_user().id))
    kind = asset.get("kind") or ""
    if kind not in ("video", "audio"):
        abort(404)
    if not current_user().can_download:
        abort(403, description="Guests cannot play converted videos.")
    source = _asset_file(asset)
    store = _proxy_store()
    if store.ready(asset_id, source) is None:
        store.start(asset_id, source, asset.get("duration"), kind=kind)
    mimetype = "audio/mp4" if kind == "audio" else "video/mp4"
    if request.method == "HEAD":
        # A browser asking what this is must not start an encode to find out.
        return Response(status=200, mimetype=mimetype)
    try:
        stream = proxies.live(source, kind)
    except proxies.Busy as exc:
        return jsonify({"error": str(exc), "status": 503}), 503
    except OSError as exc:
        return jsonify({**refusal("This could not be converted: {exc}", exc=exc), "status": 415}), 415
    response = Response(stream, mimetype=mimetype, direct_passthrough=True)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Accel-Buffering"] = "no"
    return response


@bp.get("/api/live-video/<int:asset_id>")
def live_video(asset_id: int):
    """Stream companion live photo video clip."""
    conn = _conn()
    row = _gate(db.get_asset(conn, asset_id))
    live_path = row.get("live_video_path")
    if not live_path:
        abort(404, description="No companion live video for this item")
    # The clip is a row of its own, and may be kept otherwise than its still
    # (hidden, flagged, in the bin): whoever may see the still is not
    # thereby given a clip they could not open by its own id.
    clip = db.live_clip_of(conn, row)
    if clip is not None and not visibility.current().may_see(clip):
        abort(404, description="Companion video file not found")
    if request.args.get("convert") == "1":
        return _live_converted(clip)
    root = Path(row["root"]).resolve()
    full_path = (root / live_path).resolve()
    # The same two rules as /api/file: never outside the library, and never a
    # type the browser would treat as a page on Ninaivu's own origin.
    if not _safe_under(full_path, root) or not full_path.is_file():
        abort(404, description="Companion video file not found")
    mime, _ = mimetypes.guess_type(full_path.name)
    if mime not in INLINE_TYPES or not mime.startswith("video/"):
        abort(404, description="Companion video file not found")
    if current_user().is_guest or _strips_location(row):
        # An iPhone's live clip carries the place it was taken, like the photo,
        # so whoever is given the photo without it is given the clip without
        # it too, or not at all. Kept under the photo's id negated, so it
        # never meets a real video's.
        stripped = _stripped_video({"id": -int(row["id"]), "filename": full_path.name},
                                   full_path)
        if stripped is not None:
            stripped.headers["Vary"] = "Cookie"
            return stripped
    response = send_file(full_path, conditional=True, mimetype=mime, max_age=3600)
    response.headers["Accept-Ranges"] = "bytes"
    response.headers["Cache-Control"] = "private, max-age=3600"
    return response



def _live_converted(clip: dict[str, Any] | None):
    """A live photo's clip converted to something every browser plays.

    The same conversion and the same store as /api/proxy, under the clip's own
    id, and answered the same way: the file when it is ready, 202 and a
    percentage while it is made (three seconds of video, so not for long).
    Whoever may see the still and the clip may see this: the copy carries no
    metadata, so not the place it was taken either. Someone who may not
    download (a guest, or a visitor where browsing is open) has /api/proxy
    refused, so this converts only what is really a live photo's clip for
    them, a few seconds long, never a film that shares the still's name.
    """
    if clip is None:
        abort(404, description="Companion video file not found")
    if not current_user().can_download:
        length = clip.get("duration")
        if length is None or float(length) > LIVE_CLIP_MAX_SECONDS:
            abort(403, description="Guests cannot play converted videos.")
    refused = _refuse_cross_site_start()
    if refused is not None:
        return refused
    store = _proxy_store()
    clip_id = int(clip["id"])
    # The same containment as every other file route: never outside the
    # library, never through a link that leads out of it.
    source = _asset_file(clip)
    ready = store.ready(clip_id, source)
    if ready is None:
        state = store.start(clip_id, source, clip.get("duration"), kind="video")
        ready = store.ready(clip_id, source) if state.state == "ready" else None
        if ready is None:
            status = 503 if state.state in ("failed", "unavailable", "busy") else 202
            return jsonify(state.payload()), status
    response = send_file(ready, conditional=True, mimetype="video/mp4", max_age=3600)
    response.headers["Accept-Ranges"] = "bytes"
    response.headers["Cache-Control"] = "private, max-age=3600"
    return response


# ---------------------------------------------------------------------------
# Mutations
# ---------------------------------------------------------------------------

@bp.post("/api/asset/<int:asset_id>")
@require_family
def update_asset(asset_id: int):
    """Favourites, ratings and tags. Visibility is a separate, admin-only route."""
    data = json_object()
    conn = _conn()
    user = current_user()
    # Called for the check, not the row: _guard aborts unless this caller
    # may see this asset. The binding is gone, the guard is not.
    _guard(db.get_asset(conn, asset_id, user.id))

    # Refused before anything is saved: answering 403 with the favourite
    # already written told the page nothing had changed when something had.
    if not user.is_admin and any(k in data for k in ("nsfw", "trashed", "tags", "caption")):
        return jsonify({
            "error": "Only an admin can change tags or visibility.",
            "status": 403,
        }), 403

    # Per-viewer state: my favourites are not your favourites.
    mine: dict[str, Any] = {}
    if "favorite" in data:
        mine["favorite"] = int(bool(data["favorite"]))
    if "rating" in data:
        mine["rating"] = _rating(data["rating"])
    if mine:
        db.set_user_asset(conn, user.id, asset_id, **mine)

    # Shared metadata: admins only, so one member cannot retag the library.
    shared: dict[str, Any] = {}
    if user.is_admin:
        if "nsfw" in data:
            shared["nsfw"] = int(bool(data["nsfw"]))
        if "trashed" in data:
            shared["trashed"] = int(bool(data["trashed"]))
        if "tags" in data and isinstance(data["tags"], list):
            shared["tags"] = [
                str(t).strip().lower() for t in data["tags"] if str(t).strip()
            ]
        if "caption" in data:
            shared["caption"] = str(data["caption"])[:500]
        if shared:
            db.update_asset(conn, asset_id, **shared)
            # Flagged or trashed, a live photo's clip goes with it.
            flags = {k: v for k, v in shared.items() if k in ("nsfw", "trashed")}
            for clip_id in db.with_companions(conn, [asset_id])[1:]:
                if flags:
                    db.update_asset(conn, clip_id, **flags)

    return jsonify(_public(db.get_asset(conn, asset_id, user.id)))


@bp.post("/api/assets/bulk")
@require_family
def bulk_update():
    data = json_object()
    ids = _id_list(data)
    if not ids:
        return jsonify({"updated": 0})

    conn = _conn()
    user = current_user()
    # Silently drop anything this viewer isn't allowed to touch.
    allowed, _ = db.query_assets(
        conn, _roots(), ids=ids, include_nsfw=user.is_admin,
        include_trashed=user.is_admin, limit=len(ids), offset=0, **_viewer(), with_total=False)
    allowed_ids = [row["id"] for row in allowed]
    if not allowed_ids:
        return jsonify({"updated": 0})

    mine: dict[str, Any] = {}
    if "favorite" in data:
        mine["favorite"] = int(bool(data["favorite"]))
    if "rating" in data:
        mine["rating"] = _rating(data["rating"])
    if mine:
        db.bulk_set_user_asset(conn, user.id, allowed_ids, **mine)

    if user.is_admin:
        shared = {}
        for key in ("nsfw", "trashed"):
            if key in data:
                shared[key] = int(bool(data[key]))
        if "nsfw" in shared:
            # Marked by hand, so neither a rescan nor the next tagging pass
            # may put it back to what the model thought (db._KEEP_DESCRIBED).
            shared["nsfw_source"] = "manual"
        if shared:
            assignments = ", ".join(f"{k}=?" for k in shared)
            # A live photo's clip goes with its still, a RAW with its JPEG
            # (db.with_companions).
            targets = db.with_companions(conn, allowed_ids)
            with db._write_lock:
                conn.execute(
                    f"UPDATE assets SET {assignments} WHERE id IN "
                    f"({','.join('?' * len(targets))})",
                    (*shared.values(), *targets),
                )
                conn.commit()

    return jsonify({"updated": len(allowed_ids), "skipped": len(ids) - len(allowed_ids)})


# ---------------------------------------------------------------------------
# Which way up — signed-in household members
# ---------------------------------------------------------------------------

# Registered on `bp` alongside the editor it serves, and family-level for the
# same reason: whoever may correct a photograph may ask where the person in it
# is. It proposes a selection and changes nothing.
@bp.get("/api/asset/<int:asset_id>/enhance")
@require_family
def enhance_suggestion(asset_id: int):
    """What the Auto button should do to *this* photograph.

    Read off the file rather than the thumbnail: white balance and the black
    and white points are exactly the things a re-encode moves, and the whole
    point of the endpoint is that the numbers belong to this picture.

    Advisory only. Nothing is written, and an empty ``settings`` means the
    editor should leave every slider where it is rather than apply a
    house average.
    """
    from ..media import enhance                          # noqa: PLC0415

    asset = _guard(db.get_asset(_conn(), asset_id))
    if asset.get("kind") != "picture":
        abort(400, description="Only photographs can be enhanced")
    try:
        with Image.open(_asset_file(asset)) as img:
            settings = enhance.suggest(img)
    except (OSError, ValueError, Image.DecompressionBombError):
        # Damaged, not a picture after all, or a header claiming more pixels
        # than any camera makes: there is nothing to suggest for it.
        abort(404)
    return jsonify({"settings": settings, "summary": enhance.describe(settings)})


# Registered on `bp`, so it exists on the family app too. Family members and
# administrators may correct a shared photograph; guests keep the harmless
# in-view CSS turn, but may not rewrite what the household sees.
class _StagedBytes:
    """Presents finished bytes with the ``save`` that upload staging expects."""

    def __init__(self, data: bytes) -> None:
        self._data = data
        self.content_length = len(data)

    def save(self, stream) -> None:
        stream.write(self._data)


#: What an edited copy inherits from the row of the photograph it came from:
#: when, where and with what it was taken. Editing changes none of that.
#: Anything read out of the pixels (faces, tags, captions, quality, hashes,
#: embeddings) is left for the scanner to work out again from the new ones.
_CARRIED_FIELDS = (
    "captured_at", "date_key", "date_source",
    "camera", "lens", "iso", "f_number", "exposure", "focal_length",
    "gps_lat", "gps_lon", "country", "city",
)

#: IFD0 tags an edited copy keeps: who took it, with what, and who owns it.
#: Orientation and Software are written fresh; sizes, resolutions and strip
#: offsets describe the old pixels and are left for Pillow to write.
_CARRIED_IFD0 = (
    0x010F,  # Make
    0x0110,  # Model
    0x013B,  # Artist
    0x8298,  # Copyright
    0x0132,  # DateTime
)

#: Exif IFD tags describing the moment and the exposure. Deliberately not the
#: MakerNote (a private, offset-laden blob that breaks once moved), pixel
#: dimensions, or serial numbers and owner names nobody asked to spread.
_CARRIED_SHOT = frozenset((
    0x9003, 0x9004,                  # DateTimeOriginal, DateTimeDigitized
    0x9010, 0x9011, 0x9012,          # OffsetTime, -Original, -Digitized
    0x9290, 0x9291, 0x9292,          # SubSecTime, -Original, -Digitized
    0x829A, 0x829D,                  # ExposureTime, FNumber
    0x8822, 0x8827, 0x8830, 0x8832,  # ExposureProgram, ISO, SensitivityType, REI
    0x9201, 0x9202, 0x9204, 0x9205,  # ShutterSpeed, Aperture, ExposureBias, MaxAperture
    0x9206, 0x9207, 0x9208, 0x9209,  # SubjectDistance, MeteringMode, LightSource, Flash
    0x920A, 0xA405,                  # FocalLength, FocalLengthIn35mmFilm
    0xA402, 0xA403, 0xA404, 0xA406,  # ExposureMode, WhiteBalance, DigitalZoom, SceneType
    0xA432, 0xA433, 0xA434,          # LensSpecification, LensMake, LensModel
))

_EXIF_IFD, _GPS_IFD = 0x8769, 0x8825


def _carried_exif(source_path, captured_at) -> Image.Exif:
    """The EXIF an edited copy is saved with: its source's, minus the pixels.

    An edit is the same photograph, taken on the same camera in the same
    place, so the camera, lens, exposure and GPS go with it; otherwise the copy
    showed up in the library as if it came from nowhere. What described the old
    pixels does not: the thumbnail, the maker's private notes, the dimensions.
    Orientation is 1 because the editor has already turned the pixels upright.

    Anything wrong with the source (no EXIF, a broken block, a format Pillow
    cannot open) leaves the copy with just its date rather than failing the
    save: losing the camera name is a far smaller loss than losing the edit.
    """
    exif = Image.Exif()
    exif[0x0112] = 1                         # Orientation: already upright
    exif[0x0131] = "Ninaivu Photo Studio"    # Software
    shot: dict[int, Any] = {}
    try:
        with Image.open(source_path) as img:
            found = img.getexif()
            carried = {tag: found[tag] for tag in _CARRIED_IFD0 if tag in found}
            shot = {tag: value for tag, value in found.get_ifd(_EXIF_IFD).items()
                    if tag in _CARRIED_SHOT}
            gps = dict(found.get_ifd(_GPS_IFD))
        candidate = Image.Exif()
        candidate.update(exif)
        candidate.update(carried)
        candidate.get_ifd(_EXIF_IFD).update(shot)
        candidate.get_ifd(_GPS_IFD).update(gps)
        # Serialise once here, so a tag Pillow read but cannot write back
        # fails now, while the minimal block is still a choice, and not in
        # the middle of publishing the file.
        candidate.tobytes()
        exif = candidate
    except Exception:                                    # noqa: BLE001
        current_app.logger.debug("Edited copy: not carrying EXIF from %s", source_path,
                                 exc_info=True)
        shot = {}
    if captured_at:
        # The library's date wins over the file's: it is the file's own date
        # unless somebody corrected it by hand, and then the file is wrong.
        when = media.capture_dates.from_timestamp(captured_at).strftime("%Y:%m:%d %H:%M:%S")
        ifd = exif.get_ifd(_EXIF_IFD)
        if shot.get(0x9003) != when:
            # The offset and fraction of a second belonged to the old value.
            ifd.pop(0x9011, None)
            ifd.pop(0x9291, None)
        ifd[0x9003] = when
    return exif


def _stage_edited_copy(conn, cfg, source, payload, name, colour=False):
    """Hold a family member's edit for an administrator instead of publishing it.

    A family member may edit any photograph they can see, and saving the result
    used to put it straight into the library beside its source. Uploading a file
    has always waited for an administrator, and an edit saved back is the same
    act with an extra step, so it waits too. Approval puts it exactly where the
    direct save would have: beside its source, with the source's visibility.
    """
    from ..media import upload_review  # noqa: PLC0415

    folder = source.get("folder") or ""
    overrides = {
        **{field: source.get(field) for field in _CARRIED_FIELDS},
        "kind": "picture", "rotation": 0, "rot_source": "manual",
        "nsfw": source.get("nsfw"), "nsfw_score": source.get("nsfw_score"),
        # Explicit content stays hidden however the source's folder is ruled.
        "visibility": VIS_HIDDEN if source.get("nsfw") else source.get("visibility"),
        "vis_source": "item",
        "caption": (f"Colour copy of {source['filename']}" if colour
                    else f"Edited copy of {source['filename']}"),
        "_pin_visibility": True,
        # Named so the review queue can say what this is and where it goes,
        # rather than showing an administrator an opaque generated filename.
        "_edited_from": source["filename"],
        # Approved, it is recorded as an edit of this photograph
        # (storage/edits.py), for the viewer's Before and after.
        "_edit_of": int(source["id"]),
    }
    if colour:
        # Approved, it is recorded as this photograph's colour copy
        # (features/colour_copies/storage.py), for the viewer's Before and after.
        overrides["_colour_of"] = int(source["id"])
    staged = upload_review.stage(conn, cfg, _StagedBytes(payload), name,
                                 source["root"], folder, current_user().id,
                                 overrides=overrides, place=folder)
    return jsonify(status="pending", pending_id=staged["id"], filename=name,
                   message="Saved for an administrator to approve. It joins the "
                           "library once they do."), 202


#: The formats an edited copy may be saved in: mimetype -> (Pillow format, extension).
_EDIT_FORMATS = {
    "image/png": ("PNG", "png"),
    "image/jpeg": ("JPEG", "jpg"),
    "image/webp": ("WEBP", "webp"),
}


@bp.post("/api/asset/<int:asset_id>/edited-copy")
@require_family
def save_edited_copy(asset_id: int):
    """Create a derivative beside its source; never accept an output path."""
    import io

    conn = _conn()
    source = _guard(db.get_asset(conn, asset_id))
    if source["kind"] != "picture" or source.get("trashed"):
        return jsonify(error="Choose a photograph from the library."), 400
    path = _asset_file(source)
    if not _safe_under(path, Path(source["root"]).resolve()):
        # Sent for from the Secondary: its folder is not on this computer to
        # save the copy beside.
        return jsonify(error="This photograph's folder is not on this computer now, so the edited copy cannot be saved beside it."), 409  # noqa: E501
    if request.mimetype not in _EDIT_FORMATS:
        return jsonify(error="The edited copy must be a JPEG, PNG or WebP image."), 400
    fmt, ext = _EDIT_FORMATS[request.mimetype]
    limit = 100 * 1024 * 1024
    if request.content_length and request.content_length > limit:
        abort(413)
    payload = request.stream.read(limit + 1)
    if len(payload) > limit:
        abort(413)
    try:
        with Image.open(io.BytesIO(payload)) as uploaded:
            if uploaded.format != fmt or uploaded.width * uploaded.height > 24_000_000:
                raise ValueError()
            uploaded.verify()
        with Image.open(io.BytesIO(payload)) as uploaded:
            has_alpha = "A" in uploaded.getbands() or "transparency" in uploaded.info
            # JPEG has no transparency to keep.
            edited = uploaded.convert("RGBA" if has_alpha and fmt != "JPEG" else "RGB")
    except (ValueError, OSError, Image.DecompressionBombError):
        return jsonify(error=f"Use a valid {fmt.title() if fmt == 'WEBP' else fmt} "
                             "image of up to 24 megapixels."), 400
    save_args = {"quality": 95} if fmt in ("JPEG", "WEBP") else {}
    # Colour for a black-and-white photograph (api_colour.py) is saved as an
    # edit is, and remembered as that photograph's colour copy.
    colour = request.args.get("made") == "colour" and features.on(_cfg(), "colour_photos")
    caption = (f"Colour copy of {source['filename']}" if colour
               else f"Edited copy of {source['filename']}")

    # Same folder retains the member's library scope. A random name and 'xb'
    # make replacement impossible, including when requests arrive together.
    name = f"{path.stem[:100]}-edited-{secrets.token_hex(12)}.{ext}"
    cfg = _cfg()
    exif = _carried_exif(path, source.get("captured_at"))
    # An administrator publishes; anyone else waits to be reviewed.
    if not current_user().is_admin:
        staged = io.BytesIO()
        edited.save(staged, fmt, exif=exif, **save_args)
        return _stage_edited_copy(conn, cfg, source, staged.getvalue(), name, colour=colour)
    # Beside its source — or, when the source's library folder cannot be
    # written (an NTFS drive on a Mac), in the same folder of the new-files
    # folder, which joins the library the first time. See new_files.py.
    try:
        root = new_files.destination(cfg, source["root"])
    except OSError as exc:
        return jsonify(error=f"Could not save the copy: {exc}"), 500
    if root == source["root"]:
        output = path.parent / name
    else:
        output = Path(root) / (source.get("folder") or "") / name
        output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(f".{ext}.tmp")
    created = False
    rel = output.relative_to(Path(root).resolve()).as_posix()
    base = media.thumb_name(root, rel, cfg.state_dir)
    try:
        # Seed the access policy BEFORE the file appears to a watching scanner.
        record = {k: source.get(k) for k in (
            "folder", *_CARRIED_FIELDS, "visibility", "nsfw", "nsfw_score",
        )}
        record.update(root=root, rel_path=rel, filename=name, ext=ext, kind="picture",
                      width=edited.width, height=edited.height, thumb=base,
                      vis_source="item", rotation=0, rot_source="manual",
                      caption=caption)
        if source.get("nsfw"):
            record["visibility"] = VIS_HIDDEN
        new_id = db.upsert_asset(conn, record)
        with temporary.open("xb") as stream:
            edited.save(stream, fmt, exif=exif, **save_args)
        # Hard-link publication is atomic and refuses an existing destination.
        os.link(temporary, output)
        created = True
        temporary.unlink()
        media.write_thumbnails(edited, cfg.thumbs_dir, base, cfg.thumb_sizes,
                               cfg.thumb_format)
        stat = output.stat()
        db.update_asset(conn, new_id, size=stat.st_size, mtime=stat.st_mtime)
        from ..storage import edits                                     # noqa: PLC0415
        edits.record(conn, new_id, asset_id, made_by=current_user().id or None)
        conn.commit()
        if colour:
            colour_copies.record(conn, new_id, asset_id, made_by=current_user().id or None)
    except Exception:
        # Only this request's exclusive, random destination can be removed.
        if 'new_id' in locals():
            if created:
                output.unlink(missing_ok=True)
            temporary.unlink(missing_ok=True)
            conn.execute("DELETE FROM assets WHERE id=?", (new_id,))
            conn.commit()
            media.remove_thumbnails(cfg.thumbs_dir, base, cfg.thumb_sizes, cfg.thumb_format)
        current_app.logger.exception("Could not save edited copy")
        return jsonify(error="Could not save the copy. Check available disk space and folder permissions."), 500
    return jsonify(_public(db.get_asset(conn, new_id))), 201


# One turn at a time per photograph. Every turn rewrites the same thumbnail
# files through the same `.tmp` names, and three clicks in a second on Windows
# had two requests renaming one temporary file: a sharing violation, a 500, and
# a saved angle decided by which thread finished last rather than which click
# came last. Held weakly, so photographs nobody is turning cost nothing.
_turning: weakref.WeakValueDictionary[int, threading.Lock] = weakref.WeakValueDictionary()
_turning_guard = threading.Lock()


def _turn_lock(asset_id: int) -> threading.Lock:
    with _turning_guard:
        lock = _turning.get(asset_id)
        if lock is None:
            lock = _turning[asset_id] = threading.Lock()
        return lock


@bp.post("/api/asset/<int:asset_id>/rotate")
@require_family
def rotate_asset(asset_id: int):
    """Set the turn that puts this photograph the right way up, for good.

    The viewer has had a rotate button for a long time and it was worth very
    little: a CSS transform that reset the moment the photograph was closed, so
    a scanned print came out sideways again tomorrow. This is the version that
    sticks — the thumbnails everybody sees are rewritten, the recorded shape
    follows the turn so the grid lays out a cell of the right proportions, and
    it is marked ``manual`` so no later rescan and no detector overrules it.

    Family members and administrators may save this shared correction. Guests
    cannot, because Ninaivu has no notion of a guest's private library view.
    """
    data = json_object()
    raw = data.get("rotation")
    # A quarter turn or nothing. Anything else means a resample, a loss of
    # sharpness and a shape no layout can predict — for a fault that is always
    # exactly a quarter turn in the first place.
    try:
        if isinstance(raw, bool) or raw is None:
            raise TypeError
        turn = int(raw)
        if turn != float(raw):
            raise ValueError
    except (TypeError, ValueError, OverflowError):   # Infinity, 1e400
        return jsonify({"error": "Rotation must be 0, 90, 180 or 270."}), 400
    turn %= 360
    if turn not in (0, 90, 180, 270):
        return jsonify({"error": "Rotation must be 0, 90, 180 or 270."}), 400

    conn = _conn()
    user = current_user()
    row = _guard(db.get_asset(conn, asset_id, user.id))
    if row["kind"] != "picture":
        # A video carries its rotation in the container, which every browser
        # already honours; re-encoding one to turn it is a different and much
        # larger promise than this endpoint makes.
        return jsonify({"error": "Only photographs can be turned."}), 400

    cfg = _cfg()
    lock = _turn_lock(asset_id)
    with lock:
        try:
            source = media._open_oriented(Path(row["root"]) / row["rel_path"])
        except Exception as exc:                   # noqa: BLE001
            return jsonify({**refusal("That file could not be read: {exc}", exc=exc)}), 400

        # `indexed_at` is the thumbnail's version, and the thumbnails are about
        # to be rewritten — without this the new file sits behind a URL every
        # browser has been told will never change. Stamped inside the lock, so
        # the turn written last also carries the newest version.
        fields: dict[str, Any] = {"rotation": turn, "rot_source": "manual",
                                  "indexed_at": time.time()}
        turned = upright.apply(source, turn)
        fields["width"], fields["height"] = turned.size
        if row["thumb"]:
            try:
                media.write_thumbnails(turned, cfg.thumbs_dir, row["thumb"],
                                       cfg.thumb_sizes, cfg.thumb_format,
                                       cfg.thumb_quality)
            except OSError as exc:
                return jsonify({**refusal("The thumbnails could not be rewritten: {exc}", exc=exc)}), 500

        was = int(row.get("rotation") or 0) % 360
        shown = source.size if was in (0, 180) else source.size[::-1]
        db.update_asset(conn, asset_id, **fields)
        db.turn_faces(conn, asset_id, turn - was, shown)
    auth.audit(conn, user.id, "rotate", f"{row['filename']} → {turn}°")
    return jsonify({"ok": True, "rotation": turn, "rotation_source": "manual",
                    "width": fields["width"], "height": fields["height"],
                    "thumb_v": media.thumb_version(
                        {"indexed_at": fields["indexed_at"], "rotation": turn},
                        _recipe())})


# ---------------------------------------------------------------------------
# Turning the files themselves — admin only
# ---------------------------------------------------------------------------

def _reshoot(row: dict[str, Any], cfg: Config) -> dict[str, Any]:
    """Rebuild the derivatives of a file that has just been turned on disk.

    The turn now lives in the file, so everything Ninaivu derived from it is a
    picture of how it used to be: the thumbnails, the shape the grid lays out,
    the blur placeholder, the colour. All of them are made again from the file
    as it is now.
    """
    path = Path(row["root"]) / row["rel_path"]
    fields: dict[str, Any] = {"indexed_at": time.time()}
    try:
        stat = path.stat()
        fields["size"], fields["mtime"] = stat.st_size, stat.st_mtime
    except OSError:
        pass

    source: Image.Image | None = None
    if row["kind"] == "video":
        source = media.extract_video_frame(path, cfg.video_thumb_offset)
        if source is not None and not media.FFMPEG:
            # ffmpeg applies the container's rotation as it decodes; OpenCV,
            # the fallback, hands back the raw frame and leaves it to us.
            source = upright.apply(source, turn_file.video_rotation(path))
    else:
        try:
            source = media._open_oriented(path)      # noqa: SLF001 — same package
        except Exception:                            # noqa: BLE001
            source = None

    if source is None:
        return fields

    try:
        fields["width"], fields["height"] = source.size
        if row.get("thumb"):
            media.write_thumbnails(source, cfg.thumbs_dir, row["thumb"],
                                   cfg.thumb_sizes, cfg.thumb_format,
                                   cfg.thumb_quality)
            fields["blurhash"] = media.blurhash_encode(source)
            fields["color"] = media.dominant_color(source)
    except Exception as exc:                         # noqa: BLE001
        # The change itself still stands; what failed is the refreshed
        # thumbnail, which would otherwise go on showing the old picture with
        # nothing anywhere to say why.
        import logging
        logging.getLogger(__name__).warning(
            "thumbnails for asset %s were not refreshed: %s: %s",
            row.get("id"), type(exc).__name__, exc)
    finally:
        try:
            source.close()
        except Exception:                            # noqa: BLE001
            pass
    return fields


@bp.post("/api/rotate")
@require_admin
def rotate_originals():
    """Turn a selection of photographs and videos — in the files themselves.

    The viewer's rotate button writes a number into the index and leaves the
    file alone. That is right for a correction one person makes to one
    photograph: it is instant, it is undoable, and nothing on the disk moves.

    It is not enough for a shoebox of scanned prints that all came out
    sideways, because the moment one of them leaves Ninaivu — copied to a
    stick, attached to an email, opened in Explorer — it is sideways again.
    This endpoint is for that: it writes the turn into the file, so the
    correction travels with the photograph.

    Everything it does is lossless. JPEG and TIFF get two bytes changed and
    are not decoded at all; MP4 and MOV are remuxed with the streams copied
    across untouched; PNG and BMP are turned and re-saved, which those formats
    survive exactly. Anything that would need re-encoding is refused by name
    and left alone, and the file's untouched original is kept in the library's
    bin before the first time Ninaivu writes to it.

    Admin only, and on the shared blueprint like deleting and hiding, for the
    same reason: deciding that forty photographs are sideways means looking at
    them, and the gallery is where you look. And, like deleting, it asks for
    the password every time: the gallery is the app left open on the sofa,
    and this rewrites up to two thousand files on the disk.
    """
    data = json_object()
    step = turn_file.quarter(data.get("rotation"))
    if step is None:
        return jsonify({"error": "Rotation must be 0, 90, 180 or 270."}), 400

    ids = _id_list(data, MAX_ROTATE)
    if not ids:
        return jsonify({"rotated": 0, "skipped": []})
    if step == 0:
        return jsonify({"rotated": 0, "skipped": []})

    conn = _conn()
    user = current_user()
    cfg = _cfg()

    # Narrow to what this admin can actually see, exactly as deleting does, so
    # an id typed into a console cannot reach a file outside their library.
    allowed, _ = db.query_assets(
        conn, _roots(), ids=ids, include_nsfw=True, include_trashed=True,
        limit=len(ids), offset=0, **_viewer(), with_total=False)
    if not allowed:
        return jsonify({"rotated": 0, "skipped": []})

    # The same gate as deleting, for the same device: a family member who
    # finds the admin's gallery unlocked must not be able to turn the whole
    # library sideways with two clicks. Lossless, with the originals kept in
    # the bin, is a safety net, not a reason to leave the door open. Limited
    # like every other password prompt.
    from .accounts_api import reauthenticate_limited              # noqa: PLC0415
    answer = reauthenticate_limited(conn, user.id, str(data.get("password", "")))
    if answer is None:
        return jsonify({"error": "Too many attempts. Wait a few minutes "
                                 "and try again."}), 429
    if not answer:
        auth.audit(conn, user.id, "rotate_refused",
                   f"{len(allowed)} files — password not given or wrong")
        return jsonify({
            "needs_password": True,
            "count": len(allowed),
            "error": ("Enter your password to turn the files."
                      if not data.get("password") else "That password is not right."),
        }), 401

    rotated: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []

    for row in allowed:
        row = dict(row)
        name = row["filename"]
        path = Path(row["root"]) / row["rel_path"]

        if not new_files.writable(row["root"]) and Path(row["root"]).is_dir():
            skipped.append({"id": row["id"], "name": name, "why": new_files.READ_ONLY})
            continue
        if row["kind"] == "audio" or not turn_file.can_rotate_original(path):
            skipped.append({"id": row["id"], "name": name,
                            "why": turn_file.rotate_original(path, step,
                                                             row["kind"]).why
                                   or "this kind of file cannot be turned"})
            continue

        # The safety net goes up before anything is written, and a failure to
        # put it up stops the write. A bulk turn over four thousand
        # photographs is exactly the operation somebody wants to take back.
        try:
            kept = (recycle.keep_original(row["root"], row["rel_path"])
                    or recycle.kept_copy_for(row["root"], row["rel_path"]))
        except OSError as exc:
            skipped.append({"id": row["id"], "name": name,
                            "why": f"a copy of the original could not be kept, "
                                   f"so it was left alone: {exc}"})
            continue

        result = turn_file.rotate_original(path, step, row["kind"])
        if not result.ok:
            skipped.append({"id": row["id"], "name": name, "why": result.why})
            continue
        try:
            recycle.note_rewritten(kept, row["root"], row["rel_path"])
        except OSError:
            pass                      # the turn stands; only the note is missing

        # One photograph that cannot be re-read must not cost the rest of the
        # batch its turn, nor the admin the list of what was done. The file is
        # already turned; its changed modified time brings it back into the
        # index at the next scan.
        try:
            fields = _reshoot(row, cfg)
            # The file now says which way up it goes, so Ninaivu must stop
            # saying it too — otherwise the turn is applied twice, once by the
            # file and once by the index, and the photograph comes out
            # sideways the other way.
            fields["rotation"] = 0
            fields["rot_source"] = "exif" if result.how == "exif" else "file"
            if result.how == "exif":
                fields["orientation"] = result.orientation
            db.update_asset(conn, row["id"], **fields)
            if row.get("width") and row.get("height"):
                db.turn_faces(conn, row["id"], step, (row["width"], row["height"]))
        except Exception as exc:                            # noqa: BLE001
            import logging
            logging.getLogger(__name__).exception(
                "Turned %s, but could not update the index", path)
            skipped.append({"id": row["id"], "name": name,
                            "why": f"it was turned, but the index could not be "
                                   f"updated until the next scan: {exc}"})
            continue
        rotated.append({
            "id": row["id"], "how": result.how,
            "width": fields.get("width"), "height": fields.get("height"),
            "thumb_v": media.thumb_version(
                {"indexed_at": fields["indexed_at"], "rotation": 0}, _recipe()),
        })

    auth.audit(conn, user.id, "rotate_files",
               f"{len(rotated)} files turned {step}°"
               + (f", {len(skipped)} left alone" if skipped else ""))
    return jsonify({"rotated": len(rotated), "items": rotated,
                    "skipped": skipped, "rotation": step})


# ---------------------------------------------------------------------------
# Visibility — admin only
# ---------------------------------------------------------------------------

# On the shared blueprint, like deleting and rotating and for the same reason:
# choosing which photographs to hide means looking at them, and the gallery is
# where you look. It was console-only, which meant the "Show to" buttons on the
# gallery's own selection bar posted to a route that does not exist there —
# they had never once worked. That matters more now than it did: hiding is the
# step that has to happen before anything can be deleted.
#
# `/api/visibility/folder` stays console-only. A folder rule is library
# management, and the console is where folders are managed.
@bp.post("/api/visibility")
@require_admin
def set_visibility():
    """Mark items public, family-only or hidden."""
    data = json_object()
    level = str(data.get("visibility", "")).lower()
    if level not in VIS_VALUES:
        return jsonify({"error": "Visibility must be public, family or hidden."}), 400

    ids = _id_list(data)
    if not ids:
        return jsonify({"updated": 0})

    conn = _conn()
    # Counted from the rows themselves, before the change. "Fewer updated than
    # asked for" also covered ids that no longer exist, and a live photo's
    # clip is added to the count, so the note blamed sound recordings for both.
    held_back = 0
    if VIS_VALUES[level] < VIS_HIDDEN and db.ADMIN_ONLY_KINDS:
        kinds = ",".join("?" * len(db.ADMIN_ONLY_KINDS))
        for start in range(0, len(ids), 500):
            piece = ids[start:start + 500]
            held_back += conn.execute(
                f"SELECT COUNT(*) FROM assets WHERE kind IN ({kinds}) AND id IN "
                f"({','.join('?' * len(piece))})",
                (*db.ADMIN_ONLY_KINDS, *piece)).fetchone()[0]
    count = db.set_visibility(conn, ids, VIS_VALUES[level],
                              source="item", user_id=current_user().id)
    auth.audit(conn, current_user().id, "set_visibility",
               f"{count} items → {level}")

    payload: dict[str, Any] = {"updated": count, "visibility": level}
    # Sound recordings are administrator-only and stay that way. Saying so is
    # the point: an admin who selected fourteen items and saw "12 changed"
    # deserves to know which two did not move, and why.
    if held_back:
        payload["kept_back"] = held_back
        payload["note"] = ("Sound recordings stay administrator-only and were "
                           "left as they are.")
    return jsonify(payload)


@admin_only.post("/api/visibility/folder")
@require_admin
def set_folder_visibility():
    """Mark a folder — and anything scanned into it later.

    The library root is not a folder for this purpose. See :func:`_is_root`.
    """
    data = json_object()
    level = str(data.get("visibility", "")).lower()
    if level not in VIS_VALUES:
        return jsonify({"error": "Visibility must be public, family or hidden."}), 400

    folder = auth.normalise_scope(data.get("folder")) or ""
    conn = _conn()
    root = _root()
    wanted = VIS_VALUES[level]

    if _is_root(folder):
        auth.audit(conn, current_user().id, "visibility_refused",
                   f"whole-library change to {level} refused")
        return jsonify({
            "error": ("The whole library cannot be changed in one go. Set the "
                      "visibility on a folder, or on the photographs "
                      "themselves."),
            "folder": folder,
            "visibility": level,
        }), 403

    impact = db.preview_folder_visibility(conn, root, folder, wanted)

    # A change that would make currently-hidden files visible to more people
    # has to be asked for twice. The client sends `confirm` only after it has
    # shown the reader what the first answer said, so a mis-click on a control
    # that sits one pixel from the right one cannot expose anything.
    if impact["exposed"] and not data.get("confirm"):
        return jsonify({
            "needs_confirmation": True,
            "impact": impact,
            "folder": folder,
            "visibility": level,
        }), 409

    count = db.set_folder_visibility(
        conn, root, folder, wanted, current_user().id
    )
    auth.audit(conn, current_user().id, "set_folder_visibility",
               f"{folder or '(whole library)'} → {level} ({count} items"
               + (f", {impact['exposed']} newly visible)" if impact["exposed"] else ")"))
    return jsonify({
        "updated": count,
        "folder": folder,
        "visibility": level,
        "impact": impact,
        "undo": db.undo_batches(conn, limit=1),
        "rules": db.folder_rules(conn, root),
    })


@bp.post("/api/delete")
@require_admin
def delete_items():
    """Move the chosen items into the library's recycle bin.

    Lives on the shared blueprint on purpose: this is the one management action
    that belongs in the gallery, because choosing what to delete means looking
    at the photographs. It is still admin-only, and it still asks for the
    password every time — the gallery is the app left open on the sofa.

    The password is the whole gate. What this does is reversible: the file is
    moved into the library's recycle bin, keeping its name, and the console
    can put it back. Erasing for good is a separate, deliberate act there.
    """
    return _move_to_bin(json_object(), ask_password=True)


@admin_only.post("/api/admin/folders/delete")
@require_admin
def delete_from_folders():
    """Move files to the recycle bin from the console's Folders screen.

    No password here, at the household's request: the console is already
    signed in as an administrator, what this does is a move into the bin
    that Recently deleted below it puts back, and on the screen where an
    admin goes through hidden and explicit files one after another a
    password for each was a chore. The gallery's Delete keeps asking (the app
    left open on the sofa), and erasing for good from the bin still does.
    """
    return _move_to_bin(json_object(), ask_password=False)


def _move_to_bin(data: dict[str, Any], *, ask_password: bool):
    """The chosen items into the recycle bin; see :func:`delete_items`."""
    ids = _id_list(data)
    if not ids:
        return jsonify({"deleted": 0, "failed": []})

    conn = _conn()
    user = current_user()

    # Narrow to what this admin can actually see, exactly as bulk_update does,
    # so an id typed into a console cannot reach outside their library.
    allowed, _ = db.query_assets(
        conn, _roots(), ids=ids, include_nsfw=True, include_trashed=True,
        limit=len(ids), offset=0, **_viewer(), with_total=False)
    allowed_ids = [row["id"] for row in allowed]
    if not allowed_ids:
        return jsonify({"deleted": 0, "failed": []})

    # The password is the gate, and it is the only one.
    #
    # There used to be a second: a photograph had to be hidden before it could
    # be deleted. It was meant as a pause for thought, and in practice it was
    # two chores to do one thing — nobody choosing a picture to delete is in
    # any doubt about which picture it is. What follows is a move into the
    # recycle bin, where the file keeps its name and can be put back, so the
    # pause for thought is already there and does not need staging.
    #
    # Limited like every other password prompt, and on the same allowance as
    # changing the password: this one had no limit at all.
    from .accounts_api import reauthenticate_limited              # noqa: PLC0415
    answer = (reauthenticate_limited(conn, user.id, str(data.get("password", "")))
              if ask_password else True)
    if answer is None:
        return jsonify({"error": "Too many attempts. Wait a few minutes "
                                 "and try again."}), 429
    if not answer:
        auth.audit(conn, user.id, "delete_refused",
                   f"{len(allowed_ids)} items — password not given or wrong")
        return jsonify({
            "needs_password": True,
            "count": len(allowed_ids),
            "error": ("Enter your password to delete." if not data.get("password")
                      else "That password is not right."),
        }), 401

    # A live photo's clip goes into the bin with its still; left behind, it
    # became an ordinary video in every listing once the still was gone.
    doomed = db.with_companions(conn, allowed_ids)
    result = recycle.recycle(conn, doomed, user_id=user.id, roots=_roots())

    auth.audit(conn, user.id, "delete",
               f"{result['deleted']} items moved to the recycle bin"
               + ("" if ask_password else " from the Folders screen"))
    return jsonify({
        "deleted": result["deleted"],
        "failed": result["failed"],
        "bin": recycle.count(conn),
    })


def _forget_vanished(conn) -> None:
    """Forget the bin entries whose files were taken out of _deleted by hand."""
    forgotten = recycle.forget_vanished(conn)
    _clear_after_purge(conn, forgotten)
    if forgotten["purged"]:
        auth.audit(conn, current_user().id, "recycle_forget",
                   f"{forgotten['purged']} items no longer in the recycle bin folder")


def _clear_after_purge(conn, result: dict) -> None:
    """Take away what an erased entry kept for a restore that cannot come.

    The gallery thumbnail outlived the file so the bin could show what was
    in it, and the face crops so names could come back. Nothing is going to
    show either now.
    """
    cfg = _cfg()
    for base in result.pop("thumbs", []):
        try:
            media.remove_thumbnails(cfg.thumbs_dir, base, cfg.thumb_sizes,
                                    cfg.thumb_format)
        except OSError:
            pass
    recycle.erase_face_crops(conn, cfg.state_dir, result.pop("asset_ids", []))
    # A letter's reading aloud, kept beside the index, goes with its words
    # (the bin_swept hook, ninaivu/features).
    from .. import features as feature_hooks                    # noqa: PLC0415
    feature_hooks.call("bin_swept", cfg.state_dir, conn)


@admin_only.get("/api/recycle")
@require_admin
def recycle_bin():
    """What is in the bin, and where it is on disk."""
    conn = _conn()
    # Files taken out of _deleted by hand left rows nobody could clear. They
    # are left out here and forgotten on the next restore, erase or start-up:
    # a GET is outside the cross-origin write guard, so it erases nothing.
    gone = set(recycle.vanished(conn)[0])
    items = [item for item in recycle.listing(conn) if item["id"] not in gone]
    summary = recycle.count(conn)
    if gone:
        marks = ",".join("?" * len(gone))
        row = conn.execute(
            f"SELECT COUNT(*) n, COALESCE(SUM(size),0) bytes FROM recycled "
            f"WHERE id IN ({marks})", list(gone)).fetchone()
        summary = {"items": max(0, summary["items"] - int(row["n"] or 0)),
                   "bytes": max(0, summary["bytes"] - int(row["bytes"] or 0))}
    for item in items:
        item["thumbnail"] = (f"/api/recycle/thumb/{item['id']}"
                             if item.get("thumb") and item["present"] else None)
    cfg = _cfg()
    return jsonify({
        "items": items,
        "summary": summary,
        "folders": [str(recycle.bin_path(r)) for r in cfg.roots],
        # What the household chose, so the screen can say it rather than
        # leaving somebody to wonder whether anything is being erased.
        "erase_after_days": float(getattr(cfg, "bin_erase_after_days", 0) or 0),
    })


@admin_only.get("/api/recycle/thumb/<int:entry_id>")
@require_admin
def recycle_thumbnail(entry_id: int):
    """The retained gallery thumbnail for a file in the recycle bin."""
    row = _conn().execute(
        "SELECT thumb FROM recycled WHERE id=? AND restored_at IS NULL",
        (entry_id,),
    ).fetchone()
    if row is None or not row["thumb"]:
        abort(404)

    cfg = _cfg()
    size = _int_arg("s", cfg.thumb_sizes[0])
    size = min(cfg.thumb_sizes, key=lambda value: abs(value - size))
    path = cfg.thumbs_dir / media.thumb_file(row["thumb"], size, cfg.thumb_format)
    if not path.is_file():
        abort(404)
    mime = "image/webp" if cfg.thumb_format.upper() == "WEBP" else "image/jpeg"
    response = send_file(path, conditional=True, mimetype=mime, max_age=86400)
    response.headers["Cache-Control"] = "private, max-age=86400"
    return response


@admin_only.post("/api/recycle/restore")
@require_admin
def recycle_restore():
    """Put files back where they came from, then re-index them."""
    data = json_object()
    ids = _id_list(data)            # the usual 5000, as purge already has
    conn = _conn()
    _forget_vanished(conn)
    result = recycle.restore(conn, ids, roots=_cfg().library_roots)
    if result["restored"]:
        auth.audit(conn, current_user().id, "recycle_restore",
                   f"{result['restored']} items put back")
        # The files are on disk again but not in the index; a scan is what
        # makes them visible, so start one rather than making somebody find it.
        # The library folders they went back to, each queued behind a running
        # scan if there is one. Only the active one was scanned before, and
        # only when nothing was running: items put back while a scan ran, or
        # into another library folder, stayed out of the index.
        marks = ",".join("?" * len(ids))
        listed = set(_cfg().library_roots)
        roots = sorted({row["root"] for row in conn.execute(
            f"SELECT DISTINCT root FROM recycled WHERE id IN ({marks})", ids)
            if row["root"] in listed})
        if roots:
            _scanner().start(roots)
    return jsonify(result)


@admin_only.post("/api/recycle/purge")
@require_admin
def recycle_purge():
    """Erase files from the bin for good, after asking for the password.

    Deleting from the gallery is reversible and asks for the password. This is
    not reversible, so it asks again — the console being open is not evidence
    that the person in front of it meant to lose a photograph permanently.
    """
    data = json_object()
    ids = _id_list(data)
    if not ids:
        return jsonify({"purged": 0, "failed": []})

    conn = _conn()
    user = current_user()
    # The same allowance as deleting and changing the password.
    from .accounts_api import reauthenticate_limited              # noqa: PLC0415
    answer = reauthenticate_limited(conn, user.id, str(data.get("password", "")))
    if answer is None:
        return jsonify({"error": "Too many attempts. Wait a few minutes "
                                 "and try again."}), 429
    if not answer:
        auth.audit(conn, user.id, "recycle_purge_refused",
                   f"{len(ids)} items — password not given or wrong")
        return jsonify({
            "needs_password": True,
            "count": len(ids),
            "error": ("Enter your password to erase these."
                      if not data.get("password") else "That password is not right."),
        }), 401

    result = recycle.purge(conn, ids)
    _clear_after_purge(conn, result)

    auth.audit(conn, user.id, "recycle_purge",
               f"{result['purged']} items erased from the recycle bin")
    _forget_vanished(conn)
    result["bin"] = recycle.count(conn)
    return jsonify(result)


@admin_only.post("/api/visibility/preview")
@require_admin
def preview_folder_visibility():
    """What a folder rule would do, without doing any of it."""
    data = json_object()
    level = str(data.get("visibility", "")).lower()
    if level not in VIS_VALUES:
        return jsonify({"error": "Visibility must be public, family or hidden."}), 400
    folder = auth.normalise_scope(data.get("folder")) or ""
    return jsonify(db.preview_folder_visibility(
        _conn(), _root(), folder, VIS_VALUES[level]))


@admin_only.get("/api/visibility/history")
@require_admin
def visibility_history():
    """Recent bulk visibility changes, so one can be picked out and undone."""
    return jsonify({"changes": db.undo_batches(_conn(), limit=10),
                    "names": VIS_NAMES})


@admin_only.post("/api/visibility/undo")
@require_admin
def undo_visibility():
    """Put a bulk visibility change back exactly as it was."""
    data = json_object()
    batch = data.get("batch_id")
    try:
        batch = int(batch) if batch else None
    except (TypeError, ValueError, OverflowError):
        return jsonify({"error": "batch_id must be a number."}), 400
    conn = _conn()
    result = db.undo_visibility_batch(conn, batch)
    if not result.get("ok"):
        return jsonify(result), 409
    auth.audit(conn, current_user().id, "undo_visibility",
               f"restored {result['restored']} items to how they were before "
               f"{result['folder'] or '(whole library)'} was changed")
    result["rules"] = db.folder_rules(conn, _root())
    return jsonify(result)


@admin_only.get("/api/visibility/rules")
@require_admin
def visibility_rules():
    return jsonify({"rules": [
        {**rule, "visibility_name": VIS_NAMES[int(rule["visibility"])]}
        for rule in db.folder_rules(_conn(), _root())
    ]})


@admin_only.delete("/api/visibility/folder")
@require_admin
def clear_folder_visibility():
    """Take a folder's own rule away: "stop hiding this folder".

    Its files go back to whatever covers them without it — a rule further up,
    or the default — rather than staying at the level the rule gave them.
    Anything that would become visible to more people is asked about first,
    the same as a rule that widens (:func:`set_folder_visibility`).
    """
    folder = auth.normalise_scope(request.args.get("folder")) or ""
    if _is_root(folder):
        return jsonify({"error": "The whole library has no rule of its own to take away.",
                        "folder": folder}), 403
    conn = _conn()
    root = _root()
    impact = db.preview_clear_folder_rule(conn, root, folder)
    if impact["exposed"] and not _bool_arg("confirm"):
        return jsonify({"needs_confirmation": True, "impact": impact,
                        "folder": folder}), 409
    count = db.clear_folder_rule(conn, root, folder, current_user().id)
    auth.audit(conn, current_user().id, "clear_folder_visibility",
               f"{folder}: rule removed ({count} items"
               + (f", {impact['exposed']} newly visible)" if impact["exposed"] else ")"))
    return jsonify({"ok": True, "updated": count, "folder": folder, "impact": impact,
                    "rules": db.folder_rules(conn, root)})


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------

@bp.get("/api/facets")
def facets():
    found = db.facets(_conn(), gate=visibility.current())
    if current_user().is_guest:
        # No EXIF, no camera, no GPS for a guest (_public); the list of every
        # camera in the house, with counts, is the same information.
        found["cameras"] = []
    return jsonify(found)


@bp.get("/api/occasions")
def occasions():
    """The occasions the library groups itself into.

    Read-only and derived: every scan rebuilds these, so nothing here is a
    place to put something a person wants to keep. Hand-made albums are what
    that is for.
    """
    return jsonify({"occasions": db.list_occasions(
        _conn(), gate=visibility.current(), limit=max(1, min(_int_arg("limit", 200), 1000)),
        with_place=not current_user().is_guest,
    )})


@bp.get("/api/timeline")
def timeline():
    return jsonify({"days": db.timeline(_conn(), gate=visibility.current())})


@bp.get("/api/duplicates")
@require_family
def duplicates():
    groups = db.duplicate_groups(_conn(), _roots(), **_viewer())
    recipe = _recipe()
    return jsonify({
        "groups": [
            {"group": g["group"], "wasted": g["wasted"],
             "wasted_h": media.human_size(g["wasted"]),
             # The frame worth keeping, by focus then resolution — but never
             # over a favourite or a starred shot. Advisory: nothing is
             # deleted or hidden on the strength of it.
             "best": g["best"],
             "items": [_duplicate_item(i, recipe) for i in g["items"]]}
            for g in groups
        ],
        "total_wasted": sum(g["wasted"] for g in groups),
    })


def _duplicate_item(row: dict[str, Any], recipe: str) -> dict[str, Any]:
    """A member of a duplicate group as the review draws it: its thumbnail,
    name, shape and size. The viewer it opens fetches the rest by id, as the
    gallery's does; every member's whole record (EXIF, tags, place) made the
    answer 49 MB on a family library."""
    return {
        "id": row["id"], "name": row["filename"], "folder": row["folder"],
        "ext": row["ext"], "kind": row["kind"], "date": row["date_key"],
        "size": row["size"], "size_h": media.human_size(row["size"]),
        "width": row["width"], "height": row["height"],
        "has_thumb": bool(row["thumb"]), "thumb_v": media.thumb_version(row, recipe),
        "favorite": bool(row["favorite"]), "rating": int(row["rating"] or 0),
    }


@bp.get("/api/similar/<int:asset_id>")
def similar(asset_id: int):
    conn = _conn()
    _gate(db.get_asset(conn, asset_id))
    # Vision's fingerprint first: it compares the pictures themselves, where
    # the search vector compares the words they were described with.
    own = db.print_of(conn, asset_id)
    ids, buffer, dim, _ = db.print_store(conn) if own else ([], b"", 0, {})
    if own and dim and len(own) == dim * 4:
        ranked = ai_mod.similar_to(own, ids, buffer, dim, top_k=60)
    else:
        row = conn.execute(
            "SELECT vector, dim FROM embeddings WHERE asset_id=?", (asset_id,)
        ).fetchone()
        if not row:
            return jsonify({"items": [], "reason": "no-embedding"})
        ids, buffer, dim, _ = db.embedding_store(conn)
        ranked = ai_mod.similar_to(row["vector"], ids, buffer, dim, top_k=60)
    ranked = [(i, s) for i, s in ranked if i != asset_id]
    if not ranked:
        return jsonify({"items": []})
    wanted = [i for i, _ in ranked]
    # Not the photograph's own RAW or clip, which were always the "most
    # similar" of all.
    viewer = visibility.current()
    rows, _ = db.query_assets(
        conn, gate=viewer, ids=wanted, limit=len(wanted), offset=0,
        with_total=False, include_companions=False, **viewer.search_shield())
    scores = dict(ranked)
    rows.sort(key=lambda r: -scores.get(r["id"], 0))
    return jsonify({"items": [_public(r, scores) for r in rows]})


@bp.get("/api/suggest")
def suggest():
    """Autocomplete for the search box: people, places, the things Vision saw
    (tags), folders and cameras."""
    text = request.args.get("q", "").strip().lower()
    data = db.facets(_conn(), gate=visibility.current(), limit=200)
    out: list[dict[str, Any]] = []
    if text and not current_user().is_guest:
        # People by name, as the viewer sees them (nobody only in photographs
        # they may not open), and the places their photographs were taken.
        for person in db.list_people(_conn(), gate=visibility.current()):
            name = str(person.get("name") or "")
            if name and text in name.lower():
                out.append({"type": "person", "value": name, "id": int(person["id"]),
                            "count": int(person.get("photo_count") or 0)})
        viewer = visibility.current()
        where, params = viewer.sql("a")
        for row in _conn().execute(
                f"SELECT a.city AS name, COUNT(*) AS n FROM assets a WHERE {where} "
                "AND a.trashed=0 AND a.city IS NOT NULL AND a.city != '' AND LOWER(a.city) LIKE ? "
                "GROUP BY a.city ORDER BY n DESC LIMIT 5", (*params, f"%{text}%")):
            out.append({"type": "place", "value": str(row["name"]), "count": int(row["n"])})
    for kind, items, field in (
        ("tag", data["tags"], "name"),
        ("folder", data["folders"], "name"),
        ("camera", [] if current_user().is_guest else data["cameras"], "name"),
    ):
        for item in items:
            value = str(item[field] or "")
            if value and (not text or text in value.lower()):
                out.append({"type": kind, "value": value, "count": item["count"]})
    out.sort(key=lambda x: (-x["count"], x["value"]))
    return jsonify({"suggestions": out[:20], "concepts": [
        c for c in ai_mod.LABELS if text and text in c
    ][:8]})


# ---------------------------------------------------------------------------
# Albums
# ---------------------------------------------------------------------------

def _own_album(album_id: int):
    """404 for an album that is not there; 403 for one that is not theirs.

    Albums made before Ninaivu recorded an owner (``created_by`` NULL) stay
    editable by any family member, so upgrading does not lock the household
    out of its own albums. An admin can always edit.
    """
    exists, owner = db.album_owner(_conn(), album_id)
    if not exists:
        abort(404)
    viewer = visibility.current()
    # Only a restricted viewer needs the album's date, and that is all this
    # needs: loading every item id to learn whether there were any was most
    # of the cost of each edit to a large album.
    if viewer.restricted:
        album = db.get_album(_conn(), album_id)
        if album["item_ids"] and not viewer.in_dates(album):
            abort(404)
    user = current_user()
    if owner is not None and owner != user.id and not user.is_admin:
        abort(403)


#: How many ids go into one ``IN (...)`` — well under SQLite's variable limit.
_IN_CHUNK = 500


def _visible_ids(ids: Sequence[int]) -> list[int]:
    """Narrow caller-supplied asset ids to the ones this viewer may see."""
    if not ids:
        return []
    # In pieces: every id becomes one bound variable in ``a.id IN (...)``, and
    # SQLite's ceiling is 32,766 on stock builds. An album that grew past it —
    # a family member adding a whole library to one, a few thousand at a time
    # — could then not be read, patched or added to at all.
    ids = list(ids)
    conn, viewer = _conn(), visibility.current()
    seen: list[int] = []
    for start in range(0, len(ids), _IN_CHUNK):
        piece = ids[start:start + _IN_CHUNK]
        rows, _ = db.query_assets(conn, gate=viewer, ids=piece, limit=len(piece),
                                 offset=0, columns=("id",), with_total=False)
        seen.extend(int(r["id"]) for r in rows)
    return seen


@bp.get("/api/albums")
@require_family
def albums():
    user = current_user()
    return jsonify({"albums": db.list_albums(
        _conn(), gate=visibility.current(), viewer_id=user.id, is_admin=user.is_admin)})


@bp.get("/api/albums/<int:album_id>")
@require_family
def album_get(album_id: int):
    album = db.get_album(_conn(), album_id)
    if not album:
        abort(404)
    user = current_user()
    viewer = visibility.current()
    visible_ids = _visible_ids(album.get("item_ids", []))
    if not viewer.in_dates(album):
        abort(404)
    if not visible_ids and (viewer.restricted or (album.get("created_by") != user.id and not user.is_admin)):
        abort(404)
    album["item_ids"] = visible_ids
    album["n"] = len(visible_ids)
    # Dated by what this viewer can see; the whole album's date (above)
    # still decides whether they may open it.
    album["date_key"] = db.earliest_date(_conn(), visible_ids)
    if album.get("cover_id") not in visible_ids:
        album["cover_id"] = next(iter(visible_ids), None)
    return jsonify({"album": album})


@bp.patch("/api/albums/<int:album_id>")
@require_family
def album_update(album_id: int):
    _own_album(album_id)
    data = _album_payload()
    name = data.get("name")
    cover_id = data.get("cover_id")
    if name is not None and (not isinstance(name, str) or not name.strip()):
        abort(400, description="Album name must be non-empty text")
    if cover_id is not None:
        cover_id = _album_id(cover_id, allow_zero=True)
    if cover_id:
        if not _visible_ids([cover_id]):
            abort(400, description="Cover asset not accessible")
    # Album names are unique. Renaming onto another album's name was an
    # IntegrityError, answered as an error 500; creating one says this.
    if name is not None and _conn().execute(
            "SELECT 1 FROM albums WHERE name=? AND id<>?",
            (name.strip()[:120], album_id)).fetchone():
        return jsonify({"error": "An album with that name already exists. "
                                 "Choose another name."}), 409
    db.update_album(_conn(), album_id, name=name, cover_id=cover_id)
    album = db.get_album(_conn(), album_id)
    album["item_ids"] = _visible_ids(album["item_ids"])
    album["n"] = len(album["item_ids"])
    album["date_key"] = db.earliest_date(_conn(), album["item_ids"])
    if album.get("cover_id") not in album["item_ids"]:
        album["cover_id"] = next(iter(album["item_ids"]), None)
    return jsonify({"ok": True, "album": album})


@bp.post("/api/albums")
@require_family
def album_create():
    data = _album_payload()
    name = data.get("name", "")
    if not isinstance(name, str):
        abort(400, description="Album name must be text")
    name = name.strip()[:120]
    if not name:
        return jsonify({"error": "Name required"}), 400
    ids = _visible_ids(_album_ids(data))
    existing = _conn().execute("SELECT id, created_by FROM albums WHERE name=?",
                               (name,)).fetchone()
    user = current_user()
    if (existing is not None and not user.is_admin
            and existing["created_by"] not in (None, user.id)):
        # Names are unique, so "create" with somebody else's album's name used
        # to hand back that album and put the caller's photographs in it: an
        # admin's private album then showed up for the whole family, and its
        # share links served what was added. Someone else's album is never
        # written to from here, whatever it is called.
        return jsonify({"error": "An album with that name already exists. "
                                 "Choose another name."}), 409
    album_id = db.create_album(_conn(), name, created_by=user.id)
    # Only assets the caller can actually see may go in, so an album cannot be
    # used to collect ids the caller was never allowed to know exist.
    if ids:
        db.album_add(_conn(), album_id, ids)
    return jsonify({"id": album_id, "name": name})


@bp.post("/api/albums/<int:album_id>/items")
@require_family
def album_items(album_id: int):
    _own_album(album_id)
    data = _album_payload()
    if "remove" in data and not isinstance(data["remove"], bool):
        abort(400, description="Remove must be true or false")
    ids = _visible_ids(_album_ids(data))
    if data.get("remove"):
        db.album_remove(_conn(), album_id, ids)
    else:
        db.album_add(_conn(), album_id, ids)
    # Counted in one query. Read back as ids and narrowed 500 at a time, every
    # addition to a 50,000-photograph album ran a hundred queries (240 ms).
    _, count = db.query_assets(_conn(), gate=visibility.current(), album=album_id,
                               include_companions=True, limit=1, offset=0, columns=("id",))
    return jsonify({"ok": True, "count": count})


def _album_payload() -> dict[str, Any]:
    data = json_body()
    if not isinstance(data, dict):
        abort(400, description="Album settings must be a JSON object")
    return data


def _album_id(value: Any, *, allow_zero: bool = False) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        abort(400, description="Asset IDs must be integers")
    minimum = 0 if allow_zero else 1
    if isinstance(value, (bool, float)) or not minimum <= parsed <= 2**63 - 1:
        abort(400, description="Asset ID is out of range")
    return parsed


def _album_ids(data: dict[str, Any]) -> list[int]:
    values = data.get("ids", [])
    if not isinstance(values, list):
        abort(400, description="Asset IDs must be a list")
    if len(values) > 5000:
        abort(400, description="Send at most 5000 asset IDs at a time")
    return [_album_id(value) for value in values]


@bp.delete("/api/albums/<int:album_id>")
@require_family
def album_delete(album_id: int):
    _own_album(album_id)
    db.delete_album(_conn(), album_id)
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

# Every status the API actually raises, not most of them.
#
# 400 was missing, which meant `abort(400, description=...)` — the way this
# module explains a bad folder, an empty upload or a malformed request —
# returned Flask's HTML error page. The client asked for JSON, got markup,
# and showed nothing at all: the careful sentence explaining that a phone is
# not a folder never reached anybody.
@bp.app_errorhandler(400)
@bp.app_errorhandler(401)
@bp.app_errorhandler(403)
@bp.app_errorhandler(404)
@bp.app_errorhandler(409)
@bp.app_errorhandler(410)
@bp.app_errorhandler(413)
@bp.app_errorhandler(415)
@bp.app_errorhandler(429)
@bp.app_errorhandler(500)
def json_errors(error):  # noqa: ANN001
    if request.path.startswith("/api/"):
        code = getattr(error, "code", 500)
        description = getattr(error, "description", str(error))
        # Werkzeug's own wording ("The requested URL was not found on the
        # server. If you entered the URL manually…") is for a web developer;
        # a person in the gallery is told plainly, in a sentence the page can
        # translate.
        stock = getattr(type(error), "description", None)
        if description == stock or not description:
            description = PLAIN_ERRORS.get(code, PLAIN_ERRORS[500])
        reason = getattr(error, "reason", None) or problems.for_status(code)
        return jsonify({**body_for(description), "status": code, "reason": reason}), code
    return error


@bp.app_errorhandler(OverflowError)
def number_too_large(error: OverflowError):
    """A number in a request too large for the database: a 400, not a 500.

    SQLite holds 64-bit integers, and binding a larger one raises
    OverflowError wherever an id from a request reaches a query: undo a
    batch, confirm a face, put duplicates back. Most routes check their own
    numbers; this is the answer for any that a route did not, so a typed or
    tampered number is told so rather than logged as a fault. Any other
    OverflowError is a fault, and is answered as one.
    """
    if request.path.startswith("/api/") and "SQLite INTEGER" in str(error):
        return jsonify({**body_for(said("That number is too large.")), "status": 400,
                        "reason": problems.NUMBER_TOO_LARGE}), 400
    from werkzeug.exceptions import InternalServerError                      # noqa: PLC0415
    current_app.logger.error("Unhandled OverflowError on %s", request.path, exc_info=error)
    return json_errors(InternalServerError(original_exception=error))


@bp.app_errorhandler(ValueError)
def null_in_a_path(error: ValueError):
    """A NUL character in a folder or file name a request sent: a 400, not a 500.

    No file system allows one, and Python refuses such a path with
    ValueError ("embedded null byte") the moment it is looked at. The routes
    that take a folder typed by a person (add a library, add the archive to
    the library, restore an off-site folder) reached that before any check of
    their own and answered with a server error. Any other ValueError is left
    as it was: raised again, so it is logged and answered as a fault.
    """
    if request.path.startswith("/api/") and "embedded null" in str(error):
        return jsonify({**body_for(said("That folder or file name has a character no folder can have.")),
                        "status": 400, "reason": problems.INVALID_PATH}), 400
    raise error


#: What an error with nothing more particular to say tells a person.
PLAIN_ERRORS = {
    400: said("That request could not be understood."),
    401: said("Sign in to do that."),
    403: said("You are not allowed to do that."),
    404: said("Not found."),
    409: said("That changed while it was being done. Try again."),
    410: said("This is no longer available."),
    413: said("That is too large."),
    415: said("That kind of file is not accepted here."),
    429: said("Too many requests. Wait a moment and try again."),
    500: said("Something went wrong on the Ninaivu computer. Try again, and if it keeps happening, look at the log."),
}

# ---------------------------------------------------------------------------
# The rest of the API
# ---------------------------------------------------------------------------
#
# Three thousand lines in one module was one module too many. These four hold
# the sections that were easiest to lift out whole — faces, straightening and
# phones, the library folder, and shares with what grew up beside them. They
# register on the blueprints above, so they must be imported after those exist,
# which is why this sits at the foot of the file rather than the head.
#
# A feature's routes (ninaivu/features: smart albums, photo books, memory
# films, ...) are put on by its manifest, _feature(name), in the very place
# its module was imported before 4.0, so the URL map is the same, rule for
# rule. Each still answers 404 from inside while it is switched off.
from ..features import register_routes as _feature                    # noqa: E402
from . import (api_faces, api_library, api_phone_backup,             # noqa: E402,F401
               api_portrait, api_share)
_feature("smart")
from . import api_straighten                                         # noqa: E402,F401
from . import api_apple_tools                                       # noqa: E402,F401
# The week's health, for administrators on either app (server/health_week.py).
from . import api_health_week                                        # noqa: E402,F401
# What each person sees, for administrators (server/privacy_view.py).
from . import api_privacy                                            # noqa: E402,F401
# "Who is this?" links and the family tree.
_feature("ask_family")
_feature("family_tree")
_feature("books")
_feature("films")
_feature("handover")
_feature("stories")
# The phone inbox for sync apps (WebDAV, phone keys): media/phone_keys.py.
from . import api_webdav                                            # noqa: E402,F401
# "Only to me": a family member's items kept out of everybody else's view.
from . import api_private                                           # noqa: E402,F401
# The duplicates review, side by side: look, then keep one and hide or merge.
from . import api_duplicates                                        # noqa: E402,F401
# Blurred previews for the gallery's tiles, a few hundred at a time.
from . import api_placeholders                                      # noqa: E402,F401
# Home's discovery shelves and an edited copy's original (5.8).
from . import api_discover                                          # noqa: E402,F401
# Thumbnails in bulk for the Mac app's own store of them.
from . import api_thumb_store                                       # noqa: E402,F401
# Sent for screening: family members flag items, an administrator decides.
_feature("screening")


# The AI Playground's routes live in their own module and register on `bp`.
from . import ai_playground_api  # noqa: E402,F401 - registers routes

# Scan old prints: the family's, so on `bp` too (paths under /api/prints).
_feature("scan_prints")

# Family moments, each off until switched on: the living photo frame and
# time capsules.
_feature("capsules")
_feature("frame")

# Ask Ninaivu: questions about the photographs, answered on this computer.
_feature("ask_ninaivu")

# Our Year: the family's year in photographs, as cards.
_feature("our_year")

# A life in photographs: one person's life, decade by decade.
_feature("life_story")

# Talk about this photo: questions about the photograph open in the viewer.
_feature("photo_talk")
# Festival albums: every Deepavali, every Pongal, found from the calendar.
_feature("festivals")

# Letters read aloud: an old letter's words, written out and spoken.
_feature("letters")

# Young faces, older names: who an unnamed child in an old photograph may be.
_feature("young_faces")

# Find this print: the library photograph a framed print is a copy of.
_feature("find_print")

# Photo stacks: a burst, or a photograph and its copies, as one tile.
_feature("stacks")

# Speaking to search, and colour for black-and-white photographs: each off
# until switched on, each answered on this computer.
_feature("colour_copies")
_feature("voice_search")

# Moments inside videos: search finds the second inside a long clip.
_feature("video_moments")

# Then and now: the same place, the same person, years apart.
_feature("then_and_now")

# Easy view: a calmer, larger app for a grandparent, each photograph told aloud.
_feature("easy_view")

# Event albums: trips and festivals offered to an administrator as albums.
_feature("event_albums")

# Dates for old photographs: the console's Dates tab.
_feature("old_dates")
