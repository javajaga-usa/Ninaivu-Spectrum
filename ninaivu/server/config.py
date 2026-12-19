"""Configuration for Ninaivu.

Settings resolve in this order (later wins):
  1. Defaults below
  2. ``config.json`` in the state directory
  3. ``NINAIVU_*`` environment variables
"""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import MISSING, dataclass, field, fields, asdict
from pathlib import Path
from typing import Any


#: Serialises ``Config.save`` across threads; see there.
_SAVE_LOCK = threading.Lock()


def _field_defaults() -> dict[str, Any]:
    """Every setting's name and the value it has when nobody has chosen one."""
    out: dict[str, Any] = {}
    for f in fields(Config):
        if f.default is not MISSING:
            out[f.name] = f.default
        elif f.default_factory is not MISSING:
            out[f.name] = f.default_factory()
    return out


def _jsonable(value: Any) -> Any:
    """A value as JSON will hold it, so that comparing to a default works.

    A tuple and the list it is read back as are not equal, and neither are a
    set and its contents in some other order — which without this would make
    ``thumb_sizes`` and ``ignore_dirs`` look changed on every single save.
    """
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (set, frozenset)):
        return sorted(str(v) for v in value)
    if isinstance(value, (tuple, list)):
        return [_jsonable(v) for v in value]
    return value


def _default_state_dir() -> Path:
    from ..storage.relocate import resolve
    env = os.environ.get("NINAIVU_STATE_DIR")
    if env:
        return resolve(Path(env))
    base = os.environ.get("XDG_DATA_HOME")
    if base:
        return resolve(Path(base).expanduser().resolve() / "ninaivu")
    return resolve(Path.home() / ".ninaivu")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, low: int | None = None,
             high: int | None = None) -> int:
    """An integer from the environment, held to *low*..*high* when given.

    A value that is not a number, or is out of range, is said in the log
    rather than taken quietly: NINAIVU_MAX_UPLOAD_MB=0 refused every request
    with a body, signing in included, and nothing said why.
    """
    raw = os.environ.get(name)
    if raw is None:
        return default
    import logging                                   # noqa: PLC0415
    try:
        value = int(raw)
    except ValueError:
        # The value itself stays out of the log: a variable set by mistake
        # could hold anything, a password included.
        logging.getLogger(__name__).warning(
            "%s is not a whole number; using %s", name, default)
        return default
    bounded = value
    if low is not None:
        bounded = max(low, bounded)
    if high is not None:
        bounded = min(high, bounded)
    if bounded != value:
        logging.getLogger(__name__).warning(
            "%s=%s is out of range (%s to %s); using %s", name, value,
            low if low is not None else "any", high if high is not None else "any", bounded)
    return bounded


def _shape(default: Any) -> str:
    """What kind of value a setting holds, in words for the log."""
    if isinstance(default, bool):
        return "true or false"
    if isinstance(default, (int, float)):
        return "number"
    if isinstance(default, (list, tuple, set, frozenset)):
        return "list"
    if isinstance(default, dict):
        return "table of names and values"
    return "text"


def _fits(value: Any, default: Any) -> bool:
    """Whether *value*, read from config.json, has the shape the setting's
    default has. Only the shape: the console checks the ranges when a value
    is set (settings_groups.py), and a number out of range is held to its
    bounds where it is used."""
    if default is None:                     # a folder, an address, a coordinate
        return value is None or (isinstance(value, (str, int, float))
                                 and not isinstance(value, bool))
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, (int, float)):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if isinstance(default, (list, tuple, set, frozenset)):
        return isinstance(value, list) and all(
            isinstance(item, (str, int, float)) and not isinstance(item, bool)
            for item in value)
    if isinstance(default, dict):
        return isinstance(value, dict)
    return isinstance(value, str)           # text, and the state folder's path


IMAGE_EXTS = {
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff", ".tif",
    ".heic", ".heif", ".avif", ".jfif", ".ico",
}
RAW_EXTS = {".cr2", ".cr3", ".nef", ".arw", ".dng", ".orf", ".rw2", ".raf", ".srw"}
VIDEO_EXTS = {
    ".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm", ".flv", ".wmv",
    ".mpg", ".mpeg", ".3gp", ".ts", ".mts", ".m2ts",
}
#: The type each video is served as. Python guesses from the host's own list,
#: which can be missing (the slim Docker image has none), wrong (.3gp is
#: audio/3gpp, .mts a 3D model) or a registry entry on Windows; registered at
#: start-up so a video is never mistaken for something else.
VIDEO_TYPES = {
    ".mp4": "video/mp4", ".m4v": "video/x-m4v", ".mov": "video/quicktime",
    ".avi": "video/x-msvideo", ".mkv": "video/x-matroska", ".webm": "video/webm",
    ".flv": "video/x-flv", ".wmv": "video/x-ms-wmv", ".mpg": "video/mpeg",
    ".mpeg": "video/mpeg", ".3gp": "video/3gpp", ".ts": "video/mp2t",
    ".mts": "video/mp2t", ".m2ts": "video/mp2t",
}
AUDIO_EXTS = {
    ".mp3", ".wav", ".flac", ".aac", ".ogg", ".oga", ".m4a", ".wma",
    ".opus", ".aiff", ".alac",
}

#: Extensions a browser can play/render directly.
BROWSER_NATIVE = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".avif", ".ico", ".jfif",
    ".mp4", ".m4v", ".webm", ".mov",
    ".mp3", ".wav", ".ogg", ".oga", ".m4a", ".opus", ".flac", ".aac",
}


def setting(default: Any = MISSING, *, factory: Any = MISSING, env: str | None = None,
            low: int | None = None, high: int | None = None,
            env_wins: bool = False, runtime: bool = False) -> Any:
    """One setting, declared beside its field: everything about it in one place.

    * ``env`` — the ``NINAIVU_*`` variable that sets it. A ``bool`` field reads
      1/true/yes/on; an ``int`` field a whole number held to ``low``..``high``
      (said in the log when out of range); anything else the text as given.
    * ``env_wins`` — the variable says *where* things are, so it beats what
      config.json says. Every other variable only fills in a value the
      household has not chosen in the console (:meth:`Config.load`).
    * ``runtime`` — how *this process* was started rather than what the
      household wants kept: shown, never written into config.json, or a
      one-off ``--port 8080`` would become permanent.

    The meaning is the ``#:`` comment above the field (settings_groups.py
    reads it), and the group is in settings_groups.GROUPS. :data:`RUNTIME_ONLY`,
    :data:`ENV_ALWAYS_WINS` and :data:`ENVIRONMENT` are worked out from these
    declarations, so a variable can no longer be added in one place and
    forgotten in another.
    """
    meta = {"env": env, "low": low, "high": high, "env_wins": env_wins, "runtime": runtime}
    if factory is not MISSING:
        return field(default_factory=factory, metadata=meta)
    return field(default=default, metadata=meta)


def _from_env(var: str, kind: str, current: Any, low: int | None, high: int | None) -> Any:
    """The value the variable *var* gives a setting of *kind*, or *current*."""
    if kind == "bool":
        return _env_bool(var, current)
    if kind == "int":
        return _env_int(var, current, low, high)
    return os.environ.get(var, current)


@dataclass
class Config:
    """Runtime configuration."""

    # --- Library ---------------------------------------------------------
    #: Every library folder Ninaivu indexes. Members can be assigned one of
    #: these, or any folder inside one.
    roots: list[str] = setting(factory=list, env_wins=True)
    #: The folder the console shows by default. Always one of :attr:`roots`.
    active_root: str | None = setting(None, env_wins=True)
    #: Confine the folder picker to :attr:`roots` and nothing else. Off by
    #: default: the picker is behind an admin sign-in, and an admin who cannot
    #: reach their own Pictures folder cannot set the library up. Turn it on
    #: with ``--lock-roots`` when the console is exposed beyond your machine.
    lock_roots: bool = setting(False, env="NINAIVU_LOCK_ROOTS")
    #: Where new files go when the library folder they belong in cannot be
    #: written — an NTFS drive on a Mac, which macOS mounts read-only. Edited
    #: copies, approved uploads and phone backups land here instead, in the
    #: same folder layout, and it joins the library folders on first use so
    #: they appear in the gallery. See ninaivu/storage/new_files.py.
    new_files_folder: str = "~/Pictures/Ninaivu"
    #: Follow symbolic links inside the library. Off: a link that points back up a tree indexes it twice.
    follow_symlinks: bool = False
    #: Index media found in hidden files and folders, but hide it by default.
    #:
    #: Somebody went to the trouble of hiding it. Skipping it entirely loses
    #: photographs the household may still want; showing it in the gallery
    #: publishes what was deliberately put out of sight. Indexing it as
    #: *hidden* — admin-only, and visible in the console with a reason — is the
    #: only reading that respects both. Set False to skip hidden items again.
    index_hidden: bool = setting(True, env="NINAIVU_INDEX_HIDDEN")
    #: Smallest file, in bytes, that counts as a real photo or video.
    #:
    #: A folder of old media is full of things that are technically images:
    #: icons, sprites, email signatures, web-page furniture, thumbnails left
    #: behind by other software. They are not anybody's photographs, and they
    #: pad the library and the archive with noise. Anything smaller than this
    #: is passed over as if it were not media at all.
    min_media_bytes: int = setting(60 * 1024, env="NINAIVU_MIN_MEDIA_BYTES", low=0)
    #: Importing from a drive brings in the household's own recordings and
    #: leaves songs and film soundtracks behind. Every song is listened to
    #: before it is copied: one that sounds like continuous music is held back
    #: on the Import page with the downloads found by name, where it can still
    #: be kept. Voice notes, call recordings, speech and anything a phone or a
    #: recorder made are always copied. Off, only songs whose names or tags
    #: say they are downloads are held back.
    import_voice_audio_only: bool = True
    #: Files an import copies at once. 0 leaves it to the engine: half the
    #: cores, between two and four. 1 copies one file at a time, as before
    #: 2.1. More than a few only queue up on a slow source drive.
    import_copy_workers: int = 0
    #: Answer this computer's Tailscale name (``<computer>.<tailnet>.ts.net``)
    #: with the certificate Tailscale gives it, so the household's devices on
    #: the tailnet reach Ninaivu from anywhere without a certificate warning
    #: (ninaivu/utils/tailnet.py). Does nothing without Tailscale, or until the
    #: tailnet owner turns HTTPS certificates on.
    tailnet_https: bool = True
    #: How the household reaches Ninaivu from outside the house: "auto"
    #: (Tailscale if it is on this machine, else none), "tailscale",
    #: "wireguard", "tunnel", "proxy" or "none". See ninaivu/server/remote.py
    #: for what each one changes.
    remote_access: str = "auto"
    #: For "wireguard": the tunnel's address ranges ("10.8.0.0/24"), which
    #: nothing can tell from the LAN without being told.
    remote_networks: list = field(default_factory=list)
    #: For "tunnel" and "proxy": the public name that reaches Ninaivu, listed
    #: on the Server page for the household. Ninaivu answers to it.
    remote_hostname: str = ""
    #: Public names Ninaivu answers to besides the ones a home network uses
    #: (addresses, ``.local``, ``.lan``, dotless names, ``.ts.net``). A name a
    #: tunnel or a reverse proxy gives it goes here — ``photos.example.org``,
    #: or ``*.example.org`` for every name under it. Anything else is refused,
    #: which is what stops a website pointing its own domain at this computer
    #: (DNS rebinding) and reading the library. See ninaivu/server/hosts.py.
    allowed_hosts: list[str] = field(default_factory=list)
    #: Whether the first-day walk-through in the console has been finished (or
    #: skipped). It opens once, right after the administrator is made, and
    #: never again once this is set.
    first_day_done: bool = False
    #: Size of the request thread pool. Eight is generous for a household
    #: and small enough that the SQLite connection cache stays a cache.
    server_threads: int = setting(8, env="NINAIVU_SERVER_THREADS", low=2, high=64, env_wins=True, runtime=True)

    #: How many reverse proxies sit in front of Ninaivu, each adding one
    #: address to X-Forwarded-For on the way in. Set it to the number of
    #: proxies you run — 1 for Caddy, nginx or a Cloudflare tunnel alone —
    #: and never higher: Ninaivu counts that many addresses in from the right
    #: and believes the one it lands on, so every hop beyond your real proxies
    #: is an address the visitor wrote, and the rate limits, "home or the
    #: internet" and "this computer" would all be judged by it.
    #:
    #: Zero — the default — means the client address and the scheme are read
    #: from the connection itself, which is right for a machine in the house
    #: answering the household directly. Behind nginx or Caddy that address is
    #: always 127.0.0.1, which silently collapses the login rate limiter into
    #: one shared bucket for the whole world and leaves the session cookie
    #: without its Secure flag on an HTTPS site. Setting this to 1 makes
    #: Ninaivu read X-Forwarded-For and X-Forwarded-Proto instead, from a
    #: proxy on this computer; one elsewhere (another machine, another
    #: container) is listed in NINAIVU_TRUSTED_PROXY_ADDRESSES as well.
    #:
    #: It is off by default because on a directly-exposed port those headers
    #: are written by whoever is calling, and trusting them there would let an
    #: attacker forge a new address for every attempt and defeat the very
    #: limiter this is meant to protect.
    trusted_proxies: int = setting(0, env="NINAIVU_TRUSTED_PROXIES", low=0, high=10, env_wins=True, runtime=True)

    #: Only ever straighten a photograph with a person in it.
    #:
    #: Off (the default since 5.4), the whole library is straightened. A found
    #: face is still the second witness for a photograph with people in it;
    #: one with nobody in it (a landscape, a meal, a sign) is turned only when
    #: the model reads it the same way shown turned each of the four ways
    #: (orientnet.agrees_all_ways), which leaves alone pictures with no way up
    #: of their own, such as coins on a table or a page shot from above. On,
    #: only photographs with somebody in them are turned, as before 5.4.
    straighten_requires_face: bool = setting(False, env="NINAIVU_STRAIGHTEN_REQUIRES_FACE")
    #: Look for sideways photographs by itself, after every scan.
    #:
    #: On, the survey runs over whatever a scan has just indexed (and only
    #: that — what it has already looked at is remembered), and what it finds
    #: waits on Review → Straighten for a person to approve, unless
    #: ``straighten_auto_apply`` is on. This only decides whether somebody has
    #: to remember to press the button. Off, the button is the only way.
    straighten_auto: bool = setting(True, env="NINAIVU_STRAIGHTEN_AUTO")
    #: Turn what that automatic survey finds, without waiting for approval.
    #:
    #: The survey only proposes what the model is sure of (and holds a
    #: photograph with nobody in it to a second check), and each run is one batch that Undo
    #: puts back exactly, thumbnails included. A survey started by the button is
    #: never applied for you: somebody who pressed it is there to look.
    straighten_auto_apply: bool = setting(True, env="NINAIVU_STRAIGHTEN_AUTO_APPLY")

    #: Work out which way up a photograph goes when the file does not say.
    #:
    #: Only ever for files with no usable EXIF orientation — a camera's own tag
    #: is never second-guessed. Scanned prints, photographs a messaging app
    #: stripped on the way through, anything re-saved by an editor that dropped
    #: the tag: those are the cases. Set False to leave every untagged
    #: photograph exactly as it sits on disk.
    detect_orientation: bool = setting(True, env="NINAIVU_DETECT_ORIENTATION")
    #: Also ask CLIP when the faces found nothing. Off by default.
    #:
    #: Faces are decisive and nearly free. CLIP is neither: it has to embed all
    #: four rotations of a photograph, and the photographs that reach it are
    #: the ones with no faces in them — landscapes, mostly, which it has least
    #: to say about. On a fifty-thousand-item library that is minutes of work
    #: for a handful of corrections, so it is offered rather than assumed.
    orientation_ai: bool = setting(False, env="NINAIVU_ORIENTATION_AI")
    #: Let family members use extensions that send a photograph out of the
    #: house (Gemini). Off: turning such an extension on is the
    #: administrator's decision, and so is each photograph it sends.
    outside_ai_for_family: bool = False
    #: Detect and group faces. Off unless the models have been fetched, and
    #: independent of the AI tier: face grouping is OpenCV, not CLIP, so it
    #: works on a machine with no torch at all.
    faces_enabled: bool = setting(False, env="NINAIVU_FACES")
    #: Which pair of models finds faces and tells people apart: ``sface``
    #: (OpenCV's YuNet and SFace, the default, Apache-2.0) or ``arcface``
    #: (InsightFace's SCRFD and ArcFace, downloaded from the AI models page;
    #: better at relatives and at a child over the years; their licence allows
    #: non-commercial use only). Switching has the next scan look at every
    #: photograph again; names already confirmed are kept by position.
    face_model: str = setting("sface", env="NINAIVU_FACE_MODEL")
    #: Directory names skipped during a scan.
    ignore_dirs: set[str] = field(default_factory=lambda: {
        # Ninaivu's own recycle bin. Deleted files are moved here, so a scan
        # must step over it or the next pass would put them straight back.
        "_deleted",
        ".ninaivu", ".mediavault", ".cache", "@eaDir", ".git", ".svn", "node_modules",
        "__pycache__", ".Trash", "$RECYCLE.BIN", "System Volume Information",
    })

    # --- Cloud backup ----------------------------------------------------
    #: Copy the library up to Google Drive, one way, in the background.
    #:
    #: Off until somebody turns it on, and it stays a *copy*: nothing in Drive
    #: can change, move or remove anything here. Deleting a photograph from
    #: Drive does not delete it from the library and does not cause it to be
    #: uploaded again — the record of what has gone up is kept here and is
    #: never cleared by anything the cloud does.
    cloud_enabled: bool = setting(False, env="NINAIVU_CLOUD")
    #: The single Drive folder Ninaivu owns. Everything it uploads goes inside
    #: this folder, and it touches nothing else in the account.
    cloud_folder_name: str = setting("Ninaivu", env="NINAIVU_CLOUD_FOLDER")
    #: Start uploading by itself when the server starts. Off by default: a
    #: household on a metered connection chooses when the upload begins.
    cloud_autostart: bool = setting(False, env="NINAIVU_CLOUD_AUTOSTART")
    #: Ceiling on the upload, in kilobytes per second. Zero means no limit,
    #: which is the default because a limit nobody chose is its own surprise —
    #: but one file at a time is not a cap, and on a slow or metered line the
    #: difference matters. Applied between chunks, so it takes effect on a
    #: running upload without restarting it.
    cloud_rate_kbps: int = setting(0, env="NINAIVU_CLOUD_RATE_KBPS", low=0)
    #: The hours uploading may run, in local time, as ``HH:MM``. Both empty
    #: means any time. A start later than the end crosses midnight, which is
    #: the case this is for: ``22:00`` to ``07:00`` is "overnight". An upload
    #: caught by the closing time stops where it is and resumes the next night.
    cloud_window_start: str = setting("", env="NINAIVU_CLOUD_WINDOW_START")
    #: When the backup's allowed hours end (``HH:MM``); empty means any time.
    cloud_window_end: str = setting("", env="NINAIVU_CLOUD_WINDOW_END")
    #: How many files the backup sends at once. Each waits about two seconds
    #: on Google before any of it moves, so one at a time a library of
    #: photographs used a third of a 32 Mbit/s line. 1 is one at a time.
    cloud_parallel: int = 3
    #: Keep uploading at full speed while people use Ninaivu at home, whatever
    #: the workload mode says for background work: the backup does not make way
    #: for the household, and sends in its larger pieces. It still makes way
    #: for anybody using Ninaivu from outside the house, whose photographs come
    #: up the same internet connection. The upload hours and the speed cap
    #: above still apply.
    cloud_full_speed: bool = False
    #: Encrypt files before they go to Drive, with the key in
    #: cloud-encryption.json (made once on the Cloud backup page). On by default, and
    #: nothing is uploaded until the key exists: the promise is that a
    #: photograph leaves the house encrypted, and a default of off meant the
    #: first backups — and the copy of the index, with everybody's names —
    #: went up in the clear. An administrator can still turn it off.
    cloud_encrypt: bool = True
    #: Whether hidden things are backed up too: "never" (what the household
    #: hid does not leave the house), "encrypted" (the default: only while
    #: the backup is encrypted, with its key there), or "always". Hidden
    #: includes every sound file — call recordings, voice notes — the
    #: screenshots and documents Ninaivu hides by itself, and explicit
    #: photographs. With "never" those have no copy outside the house, and
    #: the scanned passports and certificates are the first things a house
    #: needs back after a fire; encrypted, Google cannot read them.
    cloud_hidden: str = "encrypted"
    #: What the household chose to leave out of the backup
    #: (ninaivu/cloud/rules.py). Kinds: "all", "no_video" or "pictures".
    cloud_kinds: str = "all"
    #: Nothing larger than this many megabytes goes up. 0 is no limit.
    cloud_max_mb: int = 0
    #: Files larger than this (megabytes) are not uploaded to the cloud until
    #: an administrator approves each one on the Cloud backup page — cloud storage
    #: is paid for by the gigabyte (ninaivu/cloud/approvals.py). 0: none need it.
    cloud_approval_mb: int = 1024
    #: Folders of the library — paths inside a library folder — that are not
    #: backed up, nor anything in them.
    cloud_skip_folders: list[str] = field(default_factory=list)
    #: A file with any of these in its name or path is not backed up.
    cloud_skip_words: list[str] = field(default_factory=list)
    #: Restore a few random files from the backup this often, in days, and
    #: check them against the originals (ninaivu/cloud/restore_test.py). 0 is off.
    restore_test_days: int = 7
    #: How many files each test restores, and the largest it will pick.
    restore_test_files: int = 5
    #: The largest file the weekly restore test will bring back to check.
    restore_test_max_mb: int = 1024
    #: Run the backup drill (ninaivu/copies/drill.py) by itself this often, in
    #: days, when nobody is using the library. 0 is never; the button on the
    #: Health page always works.
    backup_drill_days: int = 7
    #: Copies of every photograph the household wants besides the library
    #: itself (copies/health.py): the Health page lists the photographs kept
    #: at fewer places, and a delete that would leave one so asks first.
    backup_policy_copies: int = 2
    #: Send a copy of the index (faces, albums, visibility, full paths — no
    #: secrets) to Drive at most this often, in hours, when it has changed.
    #: 0 turns it off. See ninaivu/cloud/index_copy.py.
    cloud_index_every_hours: float = 24
    #: Keep a second, plain copy of the library in a folder on another disk
    #: (ninaivu/storage/mirror.py).
    mirror_enabled: bool = False
    #: The folder the second copy is kept in: on another disk, never inside
    #: the library or the state folder.
    mirror_dir: str = ""
    #: How often Ninaivu brings the second copy up to date by itself, in
    #: hours (0: only when asked). An unplugged disk is caught up when it returns.
    mirror_every_hours: float = 24
    #: Read the whole second copy back and compare every fingerprint this often,
    #: in days, a share of it each day (storage/mirror.py). 0 is only when asked.
    mirror_verify_days: int = 30
    #: An encrypted copy somewhere else — any S3-compatible service, or a
    #: folder on a share or somebody else's disk (ninaivu/cloud/offsite.py).
    #: The secret key is kept apart, owner-only, in the state folder.
    offsite_enabled: bool = False
    #: ``folder`` or ``s3``.
    offsite_kind: str = "folder"
    #: The folder, for ``folder``: a mounted share or another house's disk.
    offsite_folder: str = ""
    #: The S3-compatible service's address, e.g. https://s3.eu-central-003.backblazeb2.com
    offsite_endpoint: str = ""
    #: The service's region, as it names it.
    offsite_region: str = "us-east-1"
    #: The bucket the off-site copy goes in.
    offsite_bucket: str = ""
    #: The folder inside the bucket.
    offsite_prefix: str = "ninaivu"
    #: The service's access key id (the secret key is kept apart, never here).
    offsite_access_key: str = ""
    #: How often the off-site copy is brought up to date, in hours.
    offsite_every_hours: int = 24
    #: How often the storage check reads every file of the library and
    #: compares it with its fingerprint, by itself, starting in the small
    #: hours (ninaivu/storage/repair.py). 0 leaves it to the button.
    scrub_every_days: int = 30
    #: Put back what that check finds damaged, from the second copy or Drive
    #: — only ever from a copy whose bytes match what the file was. Missing
    #: files wait for the admin on the Storage check: removed on purpose, or
    #: put back (storage/on_purpose.py).
    scrub_repair: bool = True

    # --- Location privacy (ninaivu/utils/location.py) -------------------------
    #: The home zone's centre, latitude. Photographs taken inside the zone
    #: leave Ninaivu without their location (see strip_location). None: no zone.
    home_lat: float | None = None
    #: The home zone's centre, longitude.
    home_lon: float | None = None
    #: The home zone's radius, in metres.
    home_radius_m: int = 300
    #: Which files family members open or download without their location:
    #: ``off``, ``home`` (taken in the home zone) or ``all``. Administrators
    #: always get the original; guests and shared links never get a location.
    strip_location: str = "home"
    #: Write what the household told Ninaivu — people, albums, favourites,
    #: stars, corrected dates, places — beside each photograph as an XMP
    #: sidecar (``IMG_1.jpg.xmp``) other photo programs read
    #: (ninaivu/storage/xmp.py). Off: it puts files in the library folders.
    xmp_sidecars: bool = False
    #: The letter written into the family archive on a USB drive
    #: (ninaivu/storage/keepsake.py), for whoever opens it.
    keepsake_letter: str = ""
    #: The drive or folder the family archive was last made in.
    keepsake_folder: str = ""
    #: When the family archive was last made whole (seconds since 1970; 0
    #: for never).
    keepsake_made: float = 0

    # --- Sharing the machine with the household ----------------------------
    #: How background work — indexing, analysis, uploads, storage checks —
    #: shares the machine with people using Ninaivu. ``balanced`` gives way to
    #: video playback; ``quiet`` waits whenever anyone is using the app;
    #: ``overnight`` keeps the heavy work for the night hours below and runs
    #: it flat out then; ``maintenance`` gives the whole computer to the
    #: administrators' work and shows the family app's members a downtime
    #: notice. See ninaivu/server/workload.py.
    workload_mode: str = "balanced"
    #: While Maintenance mode is on: the workload mode it put aside, and when
    #: it began, so leaving it puts the mode back. Empty otherwise.
    maintenance_before: dict = field(default_factory=dict)
    #: The night, for ``overnight``, as local ``HH:MM``. Crosses midnight.
    workload_night_start: str = "23:00"
    #: When overnight mode's night ends (``HH:MM``).
    workload_night_end: str = "06:00"
    #: The daily catch-up (new in 2.0, a trial): the heavy analysis (tags,
    #: faces, words in photographs, descriptions, voice stories, fingerprints,
    #: video and the straightening survey) waits for one stretch of the day and runs then only
    #: while the computer is idle: nobody using the app for five minutes, no
    #: video playing, and other programs using under 15% of the processor for
    #: three minutes. It stops when somebody opens the app or the computer gets
    #: busy, and carries on the next day where it got to. New photographs still
    #: appear straight away. The computer must be awake at that time: Ninaivu
    #: cannot wake it. Off: analysis follows the Background work choice.
    daily_catchup: bool = setting(False, env="NINAIVU_DAILY_CATCHUP")
    #: When the daily catch-up's stretch begins, local ``HH:MM``.
    daily_catchup_at: str = "02:00"
    #: How many hours the daily catch-up's stretch lasts (24: all day, whenever idle).
    daily_catchup_hours: int = 6
    #: Overrides of the machine's plan, set outright in config.json, by name.
    #: Anything not here is sized from the machine at start: every logical
    #: core, and up to 95% of the memory. See server/tuning.py.
    tuning: dict = field(default_factory=dict)

    # --- State -----------------------------------------------------------
    #: Where Ninaivu keeps its index, thumbnails, models and settings. Set at start (``NINAIVU_STATE_DIR``).
    state_dir: Path = setting(factory=_default_state_dir, runtime=True)

    # --- Scanner ---------------------------------------------------------
    #: Threads the indexer uses for thumbnails.
    workers: int = setting(factory=lambda: min(8, (os.cpu_count() or 4)), env="NINAIVU_WORKERS", low=1, high=64)
    #: Thumbnail edge lengths made for every photograph.
    thumb_sizes: tuple[int, ...] = (256, 640)
    #: Thumbnail compression quality (1–100).
    thumb_quality: int = 82
    #: Thumbnail file format: ``WEBP`` or ``JPEG``.
    thumb_format: str = "WEBP"
    #: Seconds into a video to grab the poster frame.
    video_thumb_offset: float = 1.0
    # --- Place names -------------------------------------------------------
    #: Turn the coordinates a camera recorded into the name of a place, so an
    #: occasion can be called "Ooty, 12–14 May 2023" rather than a date alone.
    #:
    #: Off by default because turning it on fetches a gazetteer once — about
    #: 11 MB from GeoNames. That request is the only one: after it, every
    #: lookup is arithmetic on a table in the state directory, and no
    #: coordinate of yours is ever sent anywhere.
    place_names: bool = False
    #: Further than this from the nearest known place and the photograph is
    #: left unnamed, rather than given a name it has no real claim to.
    place_max_km: float = 50.0

    # --- The map -----------------------------------------------------------
    #: Draw the map on tiles fetched from OpenStreetMap instead of the outline
    #: Ninaivu ships.
    #:
    #: Off by default, and this is the one setting in Ninaivu that decides
    #: whether anything about your photographs leaves the machine. A tile
    #: server is sent the square of the world you are looking at, one request
    #: per tile: open the map on last summer's holiday and somebody else's
    #: logs know where your family spent it, and roughly when you looked.
    #:
    #: With it off the map is drawn from `static/data/world.geojson`, a
    #: coastline-and-borders outline of the whole world that ships in the
    #: repository. It shows which country and which coast, which is what a map
    #: of a family library is usually being asked; it does not show streets.
    #: Turning this on trades that privacy for streets, knowingly.
    map_tiles: bool = False

    # --- Reading text in pictures ------------------------------------------
    #: Read the words in photographs — signs, menus, screenshots, the back of
    #: a postcard — and make them searchable. Off by default: it needs the
    #: optional OCR package (see requirements-ocr.txt), and it is a second or
    #: so per photograph the first time through a library.
    #:
    #: Like faces, this is a capability rather than an AI tier: it answers a
    #: different question from tagging and is turned on separately.
    ocr_enabled: bool = False
    #: Below this the reader is guessing. Foliage, brickwork and carpet all
    #: produce confident-looking nonsense, and one wrong line in the index is
    #: worse than a missing one.
    ocr_min_score: float = 0.5
    #: Characters kept per photograph. A scan of a newspaper page would
    #: otherwise put a whole article into a column meant for a shop sign.
    ocr_max_chars: int = 4000

    # --- The on-device AI engine (2.0, a trial) ----------------------------
    #: Switch on the on-device AI engine (a trial of Ninaivu 2.0): model
    #: processes of their own that run the newer models on this computer.
    #: Today they write down what is said in voice stories, in Tamil or
    #: English, with an English translation (the speech reader under Extras
    #: and a speech model); run search without PyTorch and describe every
    #: photograph (the image engine under Extras and its models). Each part
    #: works once its pieces are there; nothing is downloaded until asked
    #: for. Search moves to the engine at the next start. Off: nothing of it
    #: runs.
    ai_runtime: bool = setting(True, env="NINAIVU_AI_RUNTIME")
    #: Describe every photograph with the on-device engine's description
    #: model, in the background (runtime/describer.py). Off: none is
    #: described from now on, and those already written stay and are still
    #: searched; on again, it carries on where it stopped. Needs ai_runtime
    #: and the description model (AI models page).
    describe_photos: bool = setting(True, env="NINAIVU_DESCRIBE_PHOTOS")
    #: The languages the household speaks in its voice stories, as two-letter
    #: codes, most used first. A story heard as any other language is taken to
    #: be the first one (Whisper sometimes hears Tamil as Malayalam).
    speech_languages: str = "ta,en"
    #: Switch on memory films (a trial of Ninaivu 2.0): "Make a film" beside
    #: the photo books, a few minutes of video from the best photographs,
    #: clips and voice stories of a year, a trip or a person, with the family's
    #: own music and the stories' words as subtitles, made on this computer.
    #: Needs ffmpeg. Off: the films page and its API are not there.
    memory_films: bool = setting(True, env="NINAIVU_MEMORY_FILMS")
    #: Search by speaking: a microphone in the search box. What is said, in
    #: Tamil or English, is written down on this computer by the voice-story
    #: model (Whisper, AI models page; the speech reader under Extras) and
    #: searched as if typed, a Tamil search with its English beside it so
    #: the picture search understands it too. The recording is read and
    #: thrown away; nothing is kept and nothing is sent anywhere. The
    #: browser allows the microphone only over the secure (https) address.
    voice_search: bool = setting(True, env="NINAIVU_VOICE_SEARCH")
    #: Colour for black-and-white photographs: "Add colour" in the viewer of
    #: a photograph that has none, by the colouring model (DDColor, AI models
    #: page) on this computer. The result is shown beside the original to
    #: compare and kept, if wanted, as a copy beside it, as an edit is; the
    #: original is never changed. The copy can be compared with its original
    #: at any time afterwards.
    colour_photos: bool = setting(True, env="NINAIVU_COLOUR_PHOTOS")

    #: How many moments across a clip to tag, rather than the poster frame
    #: alone. A holiday video is a beach, a restaurant and a car park; one
    #: frame at the one-second mark describes none of them. Zero or one keeps
    #: the old single-frame behaviour.
    video_keyframes: int = 5
    #: Keep a fingerprint of every file's contents (BLAKE3), so a photograph
    #: moved or renamed in Finder or Explorer keeps its faces, stories, albums
    #: and edits, and exact copies are found across every library folder.
    #: Filling them in reads every file once, after a scan's other work, and
    #: carries on where it was after a stop. Nothing on disk changes. Off: as
    #: in 1.12, a moved file is indexed as a new one.
    content_fingerprints: bool = setting(True, env="NINAIVU_CONTENT_FINGERPRINTS")
    #: Keep a journal of what changes in the library: every file added,
    #: edited, renamed, moved, put in the bin or removed, with when. The
    #: console's Library changes shows it a day at a time and warns when
    #: hundreds of files go or are written over in one folder at once; on a
    #: Mac, start-up reads only the folders the drive says changed while
    #: Ninaivu was not running. Kept a year. Off: nothing is written down.
    change_journal: bool = setting(True, env="NINAIVU_CHANGE_JOURNAL")
    #: Watch the library for changes and index incrementally.
    watch: bool = setting(True, env="NINAIVU_WATCH")
    #: Seconds. If the watcher is on and a scan finished this recently, start-up
    #: does not walk the library again — that gap is a restart, not a day away.
    #: Zero always scans.
    boot_scan_after: float = 900.0

    #: The index is the one thing the library itself does not carry: names,
    #: albums, visibility, share links, corrected dates. Hours between
    #: snapshots; zero turns it off. They land in the state directory unless
    #: `backup_dir` says otherwise — put that on another disk if you have one.
    backup_every_hours: float = 24.0
    #: How many dated copies of the index to keep on this computer.
    backup_keep: int = setting(7, env="NINAIVU_BACKUP_KEEP", low=0)
    #: Where the copies of the index go; empty means inside the state folder.
    #: Not inside a library folder or the second copy. Outside the state
    #: folder, the copies leave out the cloud key and the Google sign-in.
    backup_dir: str = setting("", env="NINAIVU_BACKUP_DIR", env_wins=True)

    #: Where every AI model lives — the search model, the editing models, the
    #: face detector and recogniser, the orientation model. Empty means the
    #: `.ai-models` folder beside the application in a checkout, and a folder
    #: of the person's own for an installed copy (model_catalog.user_models_dir),
    #: which upgrades never replace. One folder on purpose: moving Ninaivu to another machine is then
    #: this, the state folder and the library, and nothing else to hunt for.
    ai_models_dir: str = setting("", env="NINAIVU_AI_MODELS_DIR", env_wins=True)

    #: Days after which a file in the recycle bin is erased for good. Zero —
    #: the default — keeps everything until somebody says otherwise, which is
    #: what a bin is for.
    bin_erase_after_days: float = 0.0
    #: Seconds a folder must stay quiet after a change before it is re-read.
    watch_debounce: float = 2.0

    # --- AI server ---------------------------------------------------------
    #: A ComfyUI instance on another machine in the house, for image edits the
    #: Ninaivu machine is too small to run. Off until an administrator sets the
    #: address in the console; photographs go to that address and nowhere else.
    ai_server_url: str = ""
    #: Hand heavy edits to the AI server named in ``ai_server_url``.
    ai_server_enabled: bool = False
    #: Workflow (by its id in the console) that serves each Playground job;
    #: empty leaves that job on the local model, as before.
    ai_server_edit_workflow: str = ""
    #: ComfyUI workflow file for object removal; empty uses the built-in one.
    ai_server_remove_workflow: str = ""
    #: ComfyUI workflow file for upscaling; empty uses the built-in one.
    ai_server_upscale_workflow: str = ""
    #: ComfyUI workflow file for photo restoration; empty uses the built-in one.
    ai_server_restore_workflow: str = ""
    #: ComfyUI workflow file for colourising; empty uses the built-in one.
    ai_server_colorize_workflow: str = ""
    #: The workflow that redraws a painted area to a request (Sudar's Add hair).
    ai_server_inpaint_workflow: str = ""
    #: Seconds to wait for one job, queue time included.
    ai_server_timeout: int = 180
    #: Longest side of the preview the Playground sends for a server job.
    ai_server_max_side: int = 1024

    # --- AI --------------------------------------------------------------
    #: Run the AI passes at all (tagging, search, descriptions). Off leaves the gallery, faces and places working.
    ai_enabled: bool = setting(True, env="NINAIVU_AI")
    #: "auto" picks CLIP when torch is importable, Apple's own frameworks on a
    #: Mac whose Python cannot run the model packages, else the light tagger.
    ai_engine: str = setting("auto", env="NINAIVU_AI_ENGINE")  # auto | clip | apple | light | off
    #: Which kind of computer this is treated as: ``auto`` (measured from the
    #: memory and the graphics processor at start), ``basic`` (2 GB and no
    #: GPU: everything but the large models) or ``full``. Decides what
    #: ``ai_engine = auto`` means and the defaults of the expensive passes;
    #: never turns a switch the household set. See server/tiers.py.
    hardware_tier: str = "auto"
    #: Run the image model on a graphics processor when there is one that
    #: works: NVIDIA's (CUDA) or a Mac's own (Metal). Off keeps it on the
    #: processor. Takes effect when Ninaivu next starts.
    ai_gpu: bool = setting(True, env="NINAIVU_AI_GPU")
    #: Where the on-device AI engine (ai_runtime) runs its image models:
    #: ``auto``, ``cpu`` (the processor), ``coreml`` (a Mac's Neural Engine
    #: and graphics processor) or ``coreml-gpu`` (its graphics processor
    #: only). ``auto`` is Core ML for search on a Mac with Apple silicon,
    #: where an M4 Pro analysed photographs ten times faster than on the
    #: processor, and Core ML's processor and graphics processor for the
    #: description model's image encoder, the colouring model and the ArcFace
    #: face models (runtime/devices.py says what was measured); the best
    #: graphics card there is elsewhere for search, the processor for the rest.
    #: Core ML compiles a model once, a minute or two, and keeps it. Off
    #: (ai_gpu) means the processor whatever this says. Takes effect when
    #: Ninaivu next starts.
    ai_image_device: str = setting("auto", env="NINAIVU_AI_IMAGE_DEVICE")
    #: "auto": SigLIP 2 once downloaded (Admin → AI models), else ViT-B-32.
    clip_model: str = "auto"
    #: Which weights of the CLIP model to use.
    clip_pretrained: str = "laion2b_s34b_b79k"
    #: Photographs handed to the model at once; lower on a small machine.
    clip_batch_size: int = 16
    #: Minimum cosine similarity for a zero-shot tag to be kept.
    tag_threshold: float = 0.18
    #: The most tags kept per photograph.
    max_tags: int = 8
    #: Flag adult content as explicit: admins only, reviewed on the console's
    #: Folders screen. Screenshots and documents are hidden, never explicit.
    nsfw_filter: bool = setting(True, env="NINAIVU_NSFW_FILTER")
    #: Put the photographs everybody may see into the Mac's Spotlight, so
    #: ⌘-Space finds them by what is in them. Off takes them all out again.
    spotlight: bool = setting(True, env="NINAIVU_SPOTLIGHT")
    #: How sure the screen must be before a photograph is held back as explicit (0–1).
    nsfw_threshold: float = 0.6
    #: How much a picture must look like people in only their underwear before
    #: it is flagged explicit too (media/revealing.py; SigLIP 2's scale, 0–1).
    #: Measured on a family library of 153,765 pictures: 0.005 flags 1,292,
    #: 0.02 flags 328 and 0.05 only 130. 0 turns the check off.
    underwear_threshold: float = 0.005
    #: The explicit check's line on SigLIP 2's scale (sigmoid probabilities),
    #: where ``nsfw_threshold`` above is CLIP's. 0.01 until 2026-10-26, when
    #: a family library had about 3,900 photos and videos scored between
    #: 0.005 and 0.01 still shown to the family; the household asked that
    #: family members see only clean content.
    explicit_threshold: float = 0.005
    #: Hide screenshots, documents and photographs of screens from everyone but
    #: administrators (media/screens.py). By name on every install; by picture
    #: once the search model has looked at it.
    hide_screens: bool = setting(True, env="NINAIVU_HIDE_SCREENS")
    #: Hamming distance under which two pHashes count as near-duplicates.
    duplicate_distance: int = 6

    # --- Picture quality --------------------------------------------------
    #: Laplacian variance below which a photograph reads as soft. Measured at
    #: a fixed size (see media.QUALITY_EDGE) so one number holds across
    #: cameras. Deliberately low — a wrongly flagged keeper is worse than a
    #: soft frame that slips through.
    blur_threshold: float = 45.0
    #: Mean luma, 0-1. Below the first is underexposed, above the second is
    #: washed out.
    dark_threshold: float = 0.16
    #: Mean brightness above which a photograph counts as blown out (0–1).
    bright_threshold: float = 0.86
    #: Fraction of pixels at the top of the range before highlights count as
    #: blown.
    highlight_clip_threshold: float = 0.12
    #: Pixel count below which a still is flagged as low resolution.
    low_res_pixels: int = 640 * 480

    # --- Occasions (auto-albums) ------------------------------------------
    #: A silence longer than this ends one occasion and starts the next. Six
    #: hours keeps a day out and the evening that followed it together, and
    #: still separates two consecutive days.
    occasion_gap_hours: float = 6.0
    #: Kilometres. A jump further than this between two photographs that both
    #: carry coordinates also ends an occasion. Zero groups on time alone.
    occasion_radius_km: float = 60.0
    #: Runs shorter than this are not occasions, just stray frames.
    occasion_min_items: int = 4

    # --- Search -----------------------------------------------------------
    #: Which half of the world the seasons in those phrases belong to. June
    #: is summer in Atlanta and winter in Adelaide, and a search engine that
    #: assumes one of them is wrong for half its households.
    southern_hemisphere: bool = False

    # --- People ----------------------------------------------------------
    #: Let anyone who reaches the server browse public media without signing
    #: in. Family and admin features still require a login. Admins can turn
    #: this off to make the whole library private.
    open_browsing: bool = setting(True, env="NINAIVU_OPEN_BROWSING")
    #: Cover the screen after this many minutes with nobody there, in both the
    #: family app and the console, until the person unlocks it with their
    #: password or PIN. Nobody is signed out and nothing in progress stops.
    #: 0 turns the lock off. See the screen lock in ninaivu/server/auth.py.
    lock_after_minutes: int = setting(15, env="NINAIVU_LOCK_AFTER_MINUTES", low=0)
    #: What the household calls this library. The admin sets it once and it is
    #: what everyone sees; each family member may then keep their own name for
    #: it instead. Empty means "Ninaivu".
    house_name: str = setting("", env="NINAIVU_HOUSE_NAME")
    #: The extensions switched on, by name (see ninaivu/extensions.py). Every
    #: extension is off until an administrator turns it on in the console, and
    #: a change takes effect at the next start. Empty by default, always.
    extensions: list = field(default_factory=list)
    #: Ceiling for the folder of converted videos, in megabytes. They are
    #: derivatives, so losing them costs only the time to make them again.
    proxy_cache_mb: int = setting(4096, env="NINAIVU_PROXY_CACHE_MB", low=0)

    # --- Notifications ---------------------------------------------------
    #: Off unless one of these is set. Nothing phones anywhere by default.
    notify_webhook: str = setting("", env="NINAIVU_NOTIFY_WEBHOOK")
    #: Shape of the webhook body: ``json`` (also read by Slack and Discord), ``ntfy`` or ``form``.
    notify_webhook_format: str = "json"     # json | ntfy | form
    #: Mail server for notifications; empty means no email.
    notify_smtp_host: str = setting("", env="NINAIVU_NOTIFY_SMTP_HOST")
    #: Mail server port.
    notify_smtp_port: int = 587
    #: Mail server sign-in name.
    notify_smtp_user: str = ""
    #: Mail server password. Kept in config.json readable by this account only.
    notify_smtp_password: str = ""
    #: Who notification emails go to.
    notify_smtp_to: str = setting("", env="NINAIVU_NOTIFY_SMTP_TO")
    #: Use STARTTLS when talking to the mail server (port 465 is always TLS).
    #: Off, a mail password is sent only to a relay on this computer.
    notify_smtp_tls: bool = True
    #: Which events are sent; empty means all of them.
    notify_events: list[str] = field(default_factory=list)
    #: The same event is not sent again within this many seconds.
    notify_quiet_seconds: int = 6 * 60 * 60

    # --- The weekly photograph -------------------------------------------
    #: One photograph from this day in a past year, sent to the family.
    #:
    #: Off by default, and it borrows the mail server above rather than
    #: asking for it twice — but nothing else. Alerts go to whoever looks
    #: after the machine; photographs go to the household, which is a
    #: different list of people and a different promise about what may be
    #: put in a message. See `ninaivu/utils/digest.py`.
    digest_enabled: bool = False
    #: Who it goes to. Comma-separated; empty means nobody, which is off.
    digest_to: str = ""
    #: Monday is 0, as `datetime.weekday()` counts. Sunday morning by
    #: default: the time a household is most likely to have a minute for it.
    digest_weekday: int = 6
    #: Hour of the day (0–23) the weekly digest is sent.
    digest_hour: int = 9
    #: Where "see the rest" points. A home server is only reachable from the
    #: house, so this is offered rather than assumed.
    digest_link: str = ""

    # --- The TV album ----------------------------------------------------
    #: The one album the televisions at home may show, by its number; 0 is
    #: off, which is the default. Ninaivu then answers as a DLNA media server
    #: (what a TV's own media player, VLC and Kodi look for), on the home
    #: network only and with nobody signed in, so it offers this album and
    #: nothing else: never a hidden or flagged photograph, a sound recording
    #: or anything in the bin, even when the album holds one. See
    #: ninaivu/server/tv_album.py.
    tv_album: int = 0
    #: The port the TV album answers on. 8200 is what home media servers
    #: commonly use; it only matters if another program already has it.
    tv_port: int = 8200

    # --- Family moments (trials, each off until switched on) -------------
    #: The living photo frame: a tablet or a TV's browser, signed in, opens
    #: Ninaivu at ``/#frame`` and drifts through the library full screen,
    #: this day in past years first, with when, where, who and the start of
    #: any story told about each photograph. See ninaivu/features/frame/media.py.
    photo_frame: bool = True
    #: Time capsules: photographs and a letter sealed for somebody in the
    #: family until a date. Nobody sees inside before then, not even whoever
    #: sealed it. See ninaivu/features/capsules/storage.py.
    time_capsules: bool = True
    #: Ask Ninaivu: questions about the family's photographs, in Tamil or
    #: English, answered on this computer from what the library already
    #: knows (people, places, dates, descriptions, words in photos and
    #: stories), with the photographs the answer comes from. Writes its
    #: answers with the on-device writing model when it is downloaded, and
    #: plainly without it. Nothing is sent anywhere. See ninaivu/ask.
    ask_ninaivu: bool = setting(True, env="NINAIVU_ASK")
    #: Our Year: the family's year in photographs as a set of cards, in Tamil
    #: or English: how many, the busiest month and day, who appears most and
    #: who for the first time, trips and the furthest place from home, the
    #: favourites and stories, a photograph for every month, then a book or a
    #: film of the year. Counted on this computer from what the library
    #: already knows; opening words by the on-device writing model when it is
    #: downloaded. See ninaivu/features/our_year/media.py.
    our_year: bool = setting(True, env="NINAIVU_OUR_YEAR")
    #: Moments inside videos: search finds the second inside a long video
    #: ("candles" opens the birthday video where the cake comes in), and the
    #: viewer opens the clip there. Each clip of 20 seconds or more is read
    #: once in the background, a frame every few seconds, by the same
    #: picture-search model the gallery uses, and its scenes are kept with the
    #: second each starts. On this computer; nothing is sent anywhere. Needs
    #: ffmpeg and the picture search (AI settings). See
    #: ninaivu/features/video_moments/media.py. Off since the household asked for it
    #: off (October 2026): ``"video_moments": true`` in config.json turns it
    #: back on.
    video_moments: bool = setting(False, env="NINAIVU_VIDEO_MOMENTS")
    #: Then and now: the same place, the same person, years apart, side by
    #: side with a slider between them. The same small square of the map that
    #: also looks like the same view to the picture search (or the very same
    #: view, for an old print with no place), each named person early and
    #: late, and a parent beside their child at the same age (from the family
    #: tree and the years they were born). A strip above the gallery shows the
    #: pairs taken this week years ago; chosen pairs become a memory film with
    #: memory_films on. On this computer; nothing is sent anywhere. See
    #: ninaivu/features/then_and_now/media.py.
    then_and_now: bool = setting(True, env="NINAIVU_THEN_AND_NOW")
    #: A life in photographs: one person's life told decade by decade, from
    #: their page or the Create menu: each chapter the best photographs of
    #: those years, where they were, who was beside them and who joined their
    #: photographs for the first time, the trips, and the stories the family
    #: told, their own voice first. A short title and a few sentences for each
    #: chapter by the on-device writing model when it is downloaded, kept for
    #: next time; plain words without it. Counted on this computer from what
    #: the library already knows; nothing is sent anywhere. See
    #: ninaivu/features/life_story/media.py.
    life_story: bool = setting(True, env="NINAIVU_LIFE_STORY")
    #: Share without strangers: on every share link, the faces nobody in the
    #: household has named are blurred: the photograph, its browser copy and
    #: its tiles. The family named on the People page stays clear. Each
    #: photograph is looked at again for faces at the lower bar the retouching
    #: tools use, so the small and soft faces at the back are blurred too;
    #: one that cannot be looked at (no face model downloaded and never seen by
    #: the face pass, or hidden, which AI does not read) goes out blurred all
    #: over. Videos are shared as they are. On this computer; nothing is sent
    #: anywhere. See ninaivu/media/share_faces.py.
    share_blur_strangers: bool = setting(False, env="NINAIVU_SHARE_BLUR_STRANGERS")
    #: Talk about this photo: ask the photograph open in the viewer a
    #: question ("what does the banner say?", "which temple is this?") and
    #: the on-device writing model looks at it and answers in a few sentences,
    #: in Tamil or English. Needs ai_runtime, the writing model and its vision
    #: part (AI models page). Hidden and explicit photographs are never shown
    #: to the model; nothing is kept and nothing is sent anywhere. See
    #: ninaivu/features/photo_talk/media.py.
    photo_talk: bool = setting(True, env="NINAIVU_PHOTO_TALK")
    #: Festival albums: every Deepavali, every Pongal, Karthigai Deepam,
    #: Navaratri's golu and the rest, found without anybody tagging. Each
    #: festival's day is worked out on this computer from the Tamil calendar,
    #: the photographs of the days around it are checked by the picture search
    #: (lamps, kolam, golu dolls, sugarcane), and the years are shown side by
    #: side from the first to now. Nothing is sent anywhere. See
    #: ninaivu/features/festivals/media.py.
    festival_albums: bool = setting(True, env="NINAIVU_FESTIVAL_ALBUMS")
    #: Albums for when there is no signal: the last six albums a family
    #: member or administrator opened are kept on their phone or tablet (only
    #: thumbnails, never hidden or explicit photographs, never an original),
    #: for that person only, and shown when the server cannot be reached.
    #: Wiped on sign-out and when somebody else signs in on the device. See
    #: ninaivu/static/js/offline-albums.js and static/sw.js.
    offline_albums: bool = setting(True, env="NINAIVU_OFFLINE_ALBUMS")
    #: Event albums: trips (several days away from home, from the occasions'
    #: places) and festival years (as the festival albums find them) offered
    #: to an administrator in the family app's sidebar, who makes each one an
    #: album or turns it down. Nothing is shown to anybody else until it is
    #: made an album. Dates and places only; nothing is sent anywhere. See
    #: ninaivu/features/event_albums/media.py.
    event_albums: bool = setting(True, env="NINAIVU_EVENT_ALBUMS")
    #: Letters read aloud: an old letter, a recipe card or a note in a
    #: grandparent's hand, photographed, is given its words, written out
    #: under it (read by the text reader, or typed and corrected by the
    #: family) and read aloud in a calm Tamil or English voice, from Read
    #: aloud in the viewer. A memory film narrates a letter with that
    #: reading when nobody recorded a story about it. The voices are Meta's
    #: MMS models from the AI models page, never anybody's own voice. On
    #: this computer; nothing is sent anywhere. See ninaivu/features/letters/media.py.
    letters_aloud: bool = setting(False, env="NINAIVU_LETTERS_ALOUD")
    #: Young faces, older names: who an unnamed child in an old photograph
    #: may be, from the faces the family has named in later years, the year
    #: each person was born and the family tree. Shown to the family in the
    #: Create menu to say yes or no, or to send to a relative as a "Who is
    #: this?" link. Worked out on this computer from the faces already found;
    #: nothing is sent anywhere, and nothing is named until somebody says
    #: yes. See ninaivu/media/young_faces.py.
    young_faces: bool = setting(True, env="NINAIVU_YOUNG_FACES")
    #: Easy view: for a grandparent, the family app with bigger photographs
    #: and words, fewer buttons, and each photograph told aloud in Tamil or
    #: English: who the family named in it, where and when it was taken and
    #: how long ago that was, and a caption the family wrote. Turned on per
    #: profile, by the person in their profile or by an administrator on the
    #: console's People page. Said from what the index already knows (no
    #: model looks at the photograph) in the voice letters are read in, or
    #: the device's own; nothing is sent anywhere. See
    #: ninaivu/features/easy_view/media.py.
    easy_view: bool = setting(False, env="NINAIVU_EASY_VIEW")
    #: Find this print: photograph a framed print or a page of an album with
    #: the family app (Add photos menu) and Ninaivu finds the photograph it is
    #: a copy of, by the picture fingerprint every photograph keeps and by the
    #: picture search, or says it has no copy yet and takes the print in as a
    #: scanned print. Compared on this computer; the phone's picture is sent
    #: nowhere. See ninaivu/features/find_print/media.py.
    find_print: bool = setting(True, env="NINAIVU_FIND_PRINT")
    #: Photo stacks: the frames of a burst, and a photograph with the copies
    #: edited from it, are one tile in the timeline, with how many there are
    #: on it; the sharpest is on top unless somebody chose another, and the
    #: viewer shows the rest beside it. Near-identical photographs of the
    #: same day in the same folder, from the picture fingerprint every scan
    #: keeps; only photographs every viewer sees alike are stacked together.
    #: Nothing is moved or deleted, and albums, people, search and the
    #: folders screen still list every frame. See ninaivu/features/stacks/storage.py.
    photo_stacks: bool = setting(True, env="NINAIVU_PHOTO_STACKS")

    # --- Server ----------------------------------------------------------
    #: Which addresses to serve on. ``0.0.0.0`` means "every address this
    #: machine has", which is what makes phones and tablets on the same Wi-Fi
    #: able to reach it — the whole point of a family library. Pass
    #: ``--local-only`` (or set ``host`` to ``127.0.0.1``) to keep it to this
    #: machine.
    host: str = setting("0.0.0.0", env="NINAIVU_HOST", env_wins=True, runtime=True)
    #: The Network access switch on the console's Server page. Off, Ninaivu
    #: answers only on this computer - the family app and the console both
    #: bind to 127.0.0.1 and no name is announced - however it was started:
    #: an explicit ``--host 0.0.0.0`` from start.py or the desktop panel does
    #: not override it. On, ``host`` and ``--local-only`` decide as before.
    network_access: bool = True
    #: The "Use HTTPS" switch on the console's Server page: "on" or "off".
    #: Empty until the first start decides (server/https_choice.py): HTTP for
    #: a new install, HTTPS kept for one that has served it before.
    https: str = ""
    #: The family app — the one everyone in the house opens. 80 is the
    #: standard HTTP port, so an mDNS name resolves with nothing typed after
    #: it (``http://ninaivu.local``, not ``http://ninaivu.local:5000``).
    #: start.py's own ``--port`` default is what actually governs a normal
    #: launch (it always passes an explicit value through), so this default
    #: mainly matters for `python -m ninaivu` run directly.
    port: int = setting(80, env="NINAIVU_PORT", low=1, high=65535, env_wins=True, runtime=True)
    #: The admin console, deliberately on a different port so it can be
    #: firewalled off or bound to localhost independently -- set via
    #: ``admin_host`` below, or ``--admin-host``/``NINAIVU_ADMIN_HOST``.
    admin_port: int = setting(3000, env="NINAIVU_ADMIN_PORT", low=1, high=65535, env_wins=True, runtime=True)
    #: Address the admin console binds to. ``None`` means "the same as
    #: ``host``", which is today's behaviour and keeps an existing
    #: deployment's reachable addresses unchanged on upgrade. Set this to
    #: ``127.0.0.1`` to serve the family app to the whole house while keeping
    #: the console reachable only from this machine -- the split the two
    #: ports exist for in the first place. main() warns at startup whenever
    #: the console ends up bound beyond loopback.
    admin_host: str | None = setting(None, env="NINAIVU_ADMIN_HOST", env_wins=True, runtime=True)
    #: Let other devices at home open the console too. Off by default: the
    #: console is where the library is run, and on a new install it is where
    #: the administrator is made, so it answers on this computer only until
    #: somebody decides otherwise on the Server page. ``--admin-host`` (or
    #: ``NINAIVU_ADMIN_HOST``) still sets the address outright.
    console_on_network: bool = False
    #: Let the console open from the internet: through a public tunnel or
    #: proxy, or from a public address. Off by default, and best left off — the
    #: console is where the library is run, and from away it is reached over
    #: Tailscale or WireGuard, which this never blocks.
    console_from_internet: bool = False
    #: Answer only this Mac and devices on your Tailscale network. On, a phone
    #: or laptop on the home Wi-Fi that is not signed in to Tailscale is
    #: refused, and so is everything else that is not this computer: the
    #: family app and the console are for the household's own devices, and
    #: Tailscale is how those reach it, at home and away. Off by default, so
    #: the home network keeps working as it always has.
    tailscale_only: bool = False
    #: Ceiling on a single request body, in megabytes. Covers /api/upload --
    #: raise it if the household shoots video larger than this.
    max_upload_mb: int = setting(512, env="NINAIVU_MAX_UPLOAD_MB", low=1, high=1048576, env_wins=True, runtime=True)
    #: Put family members' phone backups straight into the library instead of
    #: the review queue. Off by default: a family upload waits for an
    #: administrator, and a backup is an upload. An administrator's own phone
    #: is always filed straight away.
    phone_backup_trusted: bool = False
    #: Largest file a phone's sync app may send to the phone inbox (/dav/), in
    #: gigabytes. The app sends a file whole, so the web server holds it until
    #: it has all arrived; the backup page sends pieces and is not limited by
    #: this. Eight is about eighteen minutes of a phone's 4K video.
    phone_upload_max_gb: int = 8
    #: The most one family member may have waiting for an administrator's
    #: approval, in gigabytes: uploads, phone backups, scanned prints and
    #: saved edits together. More is refused until some of it is approved or
    #: turned away, so one profile (or a phone signed in to it) cannot fill
    #: the disk. Zero means no limit. Administrators are not held to it.
    upload_quota_gb: int = 50
    #: Flask debug mode. Set at start; never in a house.
    debug: bool = setting(False, env="NINAIVU_DEBUG", env_wins=True, runtime=True)
    #: Page size for the gallery API.
    page_size: int = 200
    #: The most items one gallery request may ask for.
    max_page_size: int = 1000

    #: The index file, when it is not ``index.db`` in the state folder.
    index_file: str = setting("", runtime=True)

    # ---------------------------------------------------------------------
    @property
    def db_path(self) -> Path:
        if self.index_file:
            return Path(self.index_file)
        return self.state_dir / "index.db"

    @property
    def thumbs_dir(self) -> Path:
        return self.state_dir / "thumbs"

    @property
    def config_path(self) -> Path:
        return self.state_dir / "config.json"

    def ensure_dirs(self) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        # The index (who signs in, and how), the mail password and the keys
        # are in here: for this account only, not for every account on a
        # shared computer. A folder made before this was 0755, so it is
        # tightened, when it is ours.
        if os.name == "posix":
            try:
                st = self.state_dir.stat()
                if st.st_uid == os.getuid() and st.st_mode & 0o077:
                    os.chmod(self.state_dir, 0o700)
            except OSError:
                pass
        self.thumbs_dir.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["state_dir"] = str(self.state_dir)
        data["ignore_dirs"] = sorted(self.ignore_dirs)
        data["thumb_sizes"] = list(self.thumb_sizes)
        return data

    @property
    def library_roots(self) -> list[str]:
        """Every configured library folder, without looking at the disk.

        :attr:`roots`, or the active folder alone where a file from before
        there were several set only that. The parts that walk a library
        (the second copy, the sidecars, the cloud queue) each spelled this
        out for themselves; one place now.
        """
        return list(self.roots or ([self.active_root] if self.active_root else []))

    @property
    def libraries(self) -> list[str]:
        """Configured library folders that are on disk right now.

        Callers that are about to *read files* want this. Callers that are
        about to answer "what is in this library" want :attr:`roots`, because
        a drive that is unplugged has not stopped being one of the household's
        library folders — and with two roots and one of them away, filtering
        here used to make that library's photographs vanish from the gallery
        with nothing on screen to say why.
        """
        from ..storage import roots as roots_kit          # noqa: PLC0415

        return [root for root in self.roots if roots_kit.available(root)]

    @property
    def libraries_away(self) -> list[str]:
        """Configured library folders that are not reachable at the moment."""
        from ..storage import roots as roots_kit          # noqa: PLC0415

        return [root for root in self.roots if not roots_kit.available(root)]

    def add_library(self, path: str) -> bool:
        """Register a library folder. Returns True if it was new."""
        resolved = str(Path(path).expanduser().resolve())
        if any(str(Path(r)) == resolved for r in self.roots):
            return False
        self.roots.append(resolved)
        if not self.active_root:
            self.active_root = resolved
        return True

    def remove_library(self, path: str) -> bool:
        # The folder exactly as it is listed, as well as resolved. A library
        # brought over from another kind of machine — "E:\MasterArchive" on a
        # Mac — is not a path here at all: resolving it makes it relative to
        # wherever Ninaivu was started, it matched nothing, and the one folder
        # that most needed removing could not be.
        wanted = {path, str(Path(path).expanduser().resolve())}

        def matches(root: str) -> bool:
            return root in wanted or str(Path(root)) in wanted

        before = len(self.roots)
        self.roots = [r for r in self.roots if not matches(r)]
        if self.active_root and matches(self.active_root):
            self.active_root = self.roots[0] if self.roots else None
        return len(self.roots) != before

    def save(self) -> None:
        """Persist everything the household has changed to ``config.json``.

        This used to be a hand-written list of keys, and a setting left off it
        was silently dropped the next time anything at all was saved: set it by
        hand, touch one switch in the console, and it was gone. Forty-two of
        the ninety-seven settings were in that position, including whether to
        read text in photographs and how many moments of a video to describe —
        which is fifteen hours of work on a large library, quietly reinstated.

        So the list is inverted. Everything is written except the settings that
        describe how this process was started rather than what the household
        wants, and a setting is written only when it differs from the default —
        so a household that never touched a threshold still picks up a better
        one in a later version, instead of having today's default frozen into
        their file for ever.
        """
        self.ensure_dirs()
        # One writer at a time. Saves come from the console's request threads
        # and from the upload and phone-backup paths at once; two writing the
        # same ``.tmp`` left the longer one's tail after the shorter one's
        # text, and the second rename found nothing to rename. The settings are
        # read inside the lock too: read outside it, a save that took its copy
        # first could be written last, putting back a value the other had just
        # changed.
        with _SAVE_LOCK:
            persisted = {}
            # Values the hardware tier filled in (tiers.apply) are this start's
            # answer for this computer, not the household's choice: written only
            # once somebody has changed them — and then even when the change is
            # back to the shipped default, or a Basic machine would put its own
            # number back at the next start.
            tier_filled = getattr(self, "_tier_filled", {}) or {}
            # The same for values the environment supplied (load()): kept out of
            # the file unless somebody has since changed them in the console.
            env_seeded = getattr(self, "_env_seeded", {}) or {}
            for name, default in _field_defaults().items():
                if name in RUNTIME_ONLY:
                    continue
                value = _jsonable(getattr(self, name))
                if name in tier_filled:
                    if value != _jsonable(tier_filled[name]):
                        persisted[name] = value
                    continue
                if name in env_seeded:
                    if value != _jsonable(env_seeded[name]):
                        persisted[name] = value
                    continue
                if value != _jsonable(default):
                    persisted[name] = value
            tmp = self.config_path.with_suffix(".json.tmp")
            # Made 0600, not made and then changed: in between it held the mail
            # password at the umask's 0644. One left over from before is
            # removed first, since opening it would keep its old permissions.
            tmp.unlink(missing_ok=True)
            with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600),
                           "w", encoding="utf-8") as out:
                out.write(json.dumps(persisted, indent=2))
                # On the disk before the rename, not only in the page cache: a
                # power cut after the rename but before the data reached the
                # disk leaves an empty config.json on some filesystems — and
                # with it the library folders, the backup and the mail settings.
                out.flush()
                os.fsync(out.fileno())
            # This file holds the SMTP password for the notification emails, so
            # it is not for anybody else with an account on this machine to
            # read. Set again on the temporary file, before the rename, for a
            # file system that did not take the mode it was made with.
            try:
                os.chmod(tmp, 0o600)
            except OSError:                             # Windows, and that is fine
                pass
            os.replace(tmp, self.config_path)
            # A mail password or webhook just set is masked in the log from
            # now on, not only from the next start (utils/redact.py).
            from ..utils import redact                  # noqa: PLC0415
            redact.hide_settings(self)
            # And the rename itself, which lives in the folder. Best effort:
            # Windows cannot open a directory for this, and does not need to.
            if os.name == "posix":
                try:
                    folder = os.open(self.config_path.parent, os.O_RDONLY)
                    try:
                        os.fsync(folder)
                    finally:
                        os.close(folder)
                except OSError:
                    pass

    @classmethod
    def load(cls, **overrides: Any) -> "Config":
        cfg = cls()
        # Only the settings themselves are read from the file or the overrides.
        # ``hasattr`` was the test before, and it is true of the properties
        # (``db_path``, ``libraries``) and the methods (``save``) as well: a
        # hand-edited key with one of those names made ``setattr`` raise at
        # start, or replaced a method with a string that failed at first use.
        names = {f.name for f in fields(cls)}

        stored = cfg.config_path
        if stored.exists():
            try:
                data = json.loads(stored.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                # Not "carry on as if nobody had set anything": the next save
                # would then replace the household's only copy — the library
                # folders, the Drive backup, the mail settings — with a file
                # holding the defaults. The damaged file is set aside under a
                # name that says what happened, and Ninaivu starts fresh beside
                # it, so a person can still read it back by hand.
                import logging
                aside = stored.with_name(f"{stored.name}.broken-{int(time.time())}")
                try:
                    stored.replace(aside)
                except OSError:
                    aside = None
                logging.getLogger(__name__).error(
                    "%s could not be read (%s); starting with default settings%s",
                    stored, exc,
                    f" — the damaged file is kept at {aside}" if aside else "")
                data = {}
            if not isinstance(data, dict):
                data = {}
            defaults = _field_defaults()
            for key, value in list(data.items()):
                if key not in names:
                    continue
                if not _fits(value, defaults.get(key)):
                    # A hand edit of the wrong shape. Taken as it was, a number
                    # where a list belongs stopped Ninaivu starting with a bare
                    # TypeError, and a word where a list of folders belongs
                    # became a list of its letters — so the bin, .git and
                    # node_modules were scanned again.
                    import logging                                 # noqa: PLC0415
                    logging.getLogger(__name__).error(
                        "%s in %s is %r, which is not a %s; using the default",
                        key, stored, value, _shape(defaults.get(key)))
                    del data[key]
                    continue
                setattr(cfg, key, value)
            # What the household has actually chosen, as opposed to a default:
            # the hardware tier fills in only what is not here (tiers.py).
            cfg._chosen = {key for key in data if key in names}

        # Environment overrides.
        #
        # What the environment says about *where* things are — folders, ports,
        # addresses — always wins. What it says about *behaviour* only seeds a
        # value the household has not chosen: a Docker `.env` that set
        # NINAIVU_OPEN_BROWSING=1 used to reopen a library somebody had made
        # private in the console, at every restart. And a value that came from
        # the environment is not written into config.json (see save()), or it
        # would harden into a "choice" the environment could no longer change.
        import copy as _copy                                     # noqa: PLC0415
        before_env = {f.name: _copy.deepcopy(getattr(cfg, f.name)) for f in fields(cls)}
        if env_roots := os.environ.get("NINAIVU_ROOTS"):
            cfg.roots = [p for p in env_roots.split(os.pathsep) if p]
        if env_root := os.environ.get("NINAIVU_ROOT"):
            cfg.active_root = env_root
            if env_root not in cfg.roots:
                cfg.roots.append(env_root)
        for f in fields(cls):
            if var := f.metadata.get("env"):
                setattr(cfg, f.name, _from_env(
                    var, _kind_of(f), getattr(cfg, f.name),
                    f.metadata.get("low"), f.metadata.get("high")))

        chosen = getattr(cfg, "_chosen", set()) or set()
        seeded = {}
        for name, was in before_env.items():
            now = getattr(cfg, name)
            if now == was:
                continue
            if name not in ENV_ALWAYS_WINS and name in chosen:
                setattr(cfg, name, was)          # the console's choice stands
            else:
                seeded[name] = _copy.deepcopy(now)
        cfg._env_seeded = seeded

        for key, value in overrides.items():
            if value is not None and key in names:
                setattr(cfg, key, value)

        from ..storage.relocate import resolve
        cfg.state_dir = resolve(Path(cfg.state_dir))
        cfg.ignore_dirs = set(cfg.ignore_dirs)
        cfg.thumb_sizes = tuple(cfg.thumb_sizes)
        cfg.roots = [str(Path(r).expanduser()) for r in cfg.roots]
        if cfg.active_root:
            cfg.active_root = str(Path(cfg.active_root).expanduser())
        return cfg


def _kind_of(f: Any) -> str:
    """``bool``, ``int`` or ``text``: how a variable for field *f* is read."""
    head = str(f.type).split("|")[0].strip()
    return head if head in ("bool", "int") else "text"


#: Settings that say how *this process* was started rather than what the
#: household wants kept (``setting(runtime=True)``). The command line and the
#: ``NINAIVU_*`` variables own these, and writing them down would make a
#: one-off ``--port 8080`` permanent — and a state directory written into a
#: file inside itself.
RUNTIME_ONLY = frozenset(f.name for f in fields(Config) if f.metadata.get("runtime"))

#: Settings the environment sets outright, whatever config.json says: where
#: things are, not how Ninaivu behaves (``setting(env_wins=True)``). Every
#: other NINAIVU_* value only fills in what the household has not chosen in
#: the console (Config.load).
ENV_ALWAYS_WINS = frozenset(f.name for f in fields(Config) if f.metadata.get("env_wins"))

#: Every setting a ``NINAIVU_*`` variable sets, by variable. ``NINAIVU_ROOTS``,
#: ``NINAIVU_ROOT`` and ``NINAIVU_STATE_DIR`` are read on their own in
#: Config.load and _default_state_dir: a list of folders and the folder
#: everything else is in are not one value each.
ENVIRONMENT: dict[str, str] = {
    f.metadata["env"]: f.name for f in fields(Config) if f.metadata.get("env")}


#: Directories that must never *become* a library root. Browsing through them
#: is fine — you have to pass through ``C:\\`` to reach ``C:\\Master`` — but
#: pointing a media scanner at one is never what anybody meant.
FORBIDDEN_LIBRARY_ROOTS = {
    "/", "/bin", "/boot", "/dev", "/etc", "/lib", "/lib32", "/lib64", "/proc",
    "/sbin", "/sys", "/usr", "/var", "/opt", "/private", "/system",
    # macOS. /Volumes is where external drives are *mounted*, so it is a
    # parent of good library folders and never one itself — picking it would
    # make the library follow whatever happens to be plugged in.
    "/System", "/Library", "/Applications", "/Volumes", "/cores", "/Network",
    # macOS keeps /etc and /var under /private and leaves a symlink at the top
    # level, so "/etc" resolves to "/private/etc". The link's own name is
    # caught as typed (see _forms); these catch the real folder, reached by
    # the picker through /private or by any other symlink that leads there.
    "/private/etc", "/private/var",
    "c:\\", "d:\\", "e:\\", "f:\\",
    "c:\\windows", "c:\\program files", "c:\\program files (x86)",
    "c:\\programdata", "c:\\$recycle.bin",
}


#: Never readable, never useful, and walking them can hang.
UNBROWSABLE = ("/proc", "/sys", "/dev")


def _looks_like_windows(text: str) -> bool:
    return len(text) > 1 and text[1] == ":" and text[0].isalpha()


def _normalise(path: Path, resolve: bool = True) -> str:
    """A comparable form of a path: case-folded and separator-normalised on
    Windows, resolved on POSIX. Windows paths are recognised by their drive
    letter rather than by the host OS, so the rules are testable anywhere.

    With ``resolve=False`` a POSIX path is made absolute and tidied, but no
    symlink in it is followed."""
    raw = str(path)
    if _looks_like_windows(raw):
        text = raw.replace("/", "\\").rstrip("\\").lower()
        if len(text) == 2 and text[1] == ":":   # "c:" means the drive root
            text += "\\"
        elif len(text) == 2:
            text += "\\"
        return text or "\\"
    try:
        return str(path.resolve()) if resolve else os.path.abspath(raw)
    except OSError:
        return raw


def _forms(path: Path) -> set[str]:
    """Every form of a path the system-folder rules look at: as typed, and
    where it leads.

    Resolving alone misses a system folder that is itself a symlink. On macOS
    "/etc" leads to "/private/etc", and on a Linux with a merged /usr "/bin"
    leads to "/usr/bin"; neither destination is the name in the list, so the
    folder is judged by the name it was given as well."""
    return {_normalise(path), _normalise(path, resolve=False)}


def is_browsable(path: Path) -> bool:
    """Whether the folder picker may list this directory at all."""
    for text in _forms(path):
        for blocked in UNBROWSABLE:
            if text == blocked or text.startswith(blocked + os.sep) or \
                    text.startswith(blocked + "/"):
                return False
    return True


def is_forbidden_root(path: Path) -> bool:
    """True for directories that must not be used as the media library."""
    if not is_browsable(path):
        return True
    return not _forms(path).isdisjoint(FORBIDDEN_LIBRARY_ROOTS)


#: The picker asks for these on every navigation, and the answer changes only
#: when somebody plugs something in. Recomputing it per click is what made the
#: folder picker sit on "Loading…".
_BROWSE_CACHE: dict[str, Any] = {"at": 0.0, "roots": None}
BROWSE_CACHE_SECONDS = 20.0


#: What the Windows shell shows that is not a folder on any disk.
#:
#: "This PC\Apple iPhone\Internal Storage" looks like a path and is not one.
#: A phone connected over USB appears in Explorer through MTP, which is a
#: protocol for asking a device for files one at a time — there is no drive
#: letter, no UNC name, and nothing `os.path` can open. Pasting it into a
#: folder box produces "folder does not exist", which is true and useless.
_SHELL_PREFIXES = ("this pc", "computer", "my computer", "dieser pc",
                   "ce pc", "questo pc", "este equipo")


def shell_namespace_hint(raw: str) -> str | None:
    """Explain a path that Windows shows but no program can open, or None."""
    text = str(raw or "").strip().strip('"')
    if not text:
        return None
    if text.startswith("::{") or "::{" in text:
        return ("That is a Windows shell location rather than a folder on a "
                "disk, so Ninaivu cannot read it directly.")
    first = text.replace("/", "\\").lstrip("\\").split("\\", 1)[0].lower()
    if first in _SHELL_PREFIXES:
        rest = text.replace("/", "\\").split("\\")
        device = rest[1] if len(rest) > 1 else "the device"
        return (f"“{device}” is shown by Windows through the shell rather than "
                f"as a folder on a disk — a phone or camera connected by USB "
                f"appears this way. There is no path underneath it for Ninaivu "
                f"to read.")
    return None


def default_browse_roots() -> list[Path]:
    """Sensible starting points for the folder picker on this machine."""
    now = time.time()
    cached = _BROWSE_CACHE.get("roots")
    if cached is not None and now - _BROWSE_CACHE["at"] < BROWSE_CACHE_SECONDS:
        return list(cached)

    home = Path.home()
    candidates = [home]
    for name in ("Pictures", "Photos", "Videos", "Movies", "Music", "Downloads",
                 "Documents", "Desktop", "OneDrive"):
        candidate = home / name
        if candidate.is_dir():
            candidates.append(candidate)

    for mount in ("/Volumes", "/media", "/mnt", "/run/media", "/srv", "/home"):
        path = Path(mount)
        if path.is_dir():
            candidates.append(path)

    unique: list[Path] = []
    for candidate in candidates:
        if candidate not in unique:
            unique.append(candidate)
    _BROWSE_CACHE.update(at=now, roots=list(unique))
    return unique


#: The longest a home name may be. Long enough for "The Rivera Family
#: Home", short enough that it cannot push the rest of the top bar off a phone.
HOME_NAME_MAX = 40


def clean_home_name(raw: Any) -> str:
    """Tidy a name somebody typed. Empty means "fall back to the default".

    Control characters are stripped and runs of whitespace collapsed, because
    this string is rendered into a heading and a browser tab title where a
    newline or a tab would either break the layout or silently disappear.
    """
    text = "" if raw is None else str(raw)
    # Whitespace becomes a space *before* unprintables are dropped. A tab is
    # not "printable", so filtering first would delete it and weld the words
    # either side together: "Our<tab>Home" -> "OurHome".
    text = "".join(" " if ch.isspace() else (ch if ch.isprintable() else "")
                   for ch in text)
    return " ".join(text.split())[:HOME_NAME_MAX].strip()


def house_name(cfg: Any) -> str:
    """What this library is called. One place decides the fallback.

    Matches ``APP_NAME``; it is spelled out rather than imported because the
    package imports this module, not the other way round.
    """
    return clean_home_name(getattr(cfg, "house_name", "")) or "Ninaivu"


def home_name_for(user: Any, cfg: Any) -> str:
    """What *this person* calls it: their own name, or the household's.

    Every surface goes through here so the fallback chain cannot drift — the
    top bar, the tab title, the profile picker and the photo frame all give
    the same answer for the same viewer.
    """
    personal = clean_home_name(getattr(user, "home_label", "") or "")
    return personal or house_name(cfg)


#: Extensions that mean two entirely different things.
#:
#: ``.ts`` is an MPEG transport stream — and it is also TypeScript, which is
#: how eighty-two ``index.d.ts`` files ended up indexed as videos in a family
#: photo library. ``.mts`` is AVCHD, and also TypeScript's module flavour of
#: the same. For these, the extension is a question rather than an answer, and
#: the first bytes settle it.
AMBIGUOUS_EXTS = {".ts", ".mts"}

#: Every MPEG transport stream packet opens with this sync byte. Checking three
#: packets is enough to tell a real stream from a text file that happens to
#: open with one.
_TS_SYNC = 0x47


def looks_like_transport_stream(path: str | Path) -> bool:
    """True when the file really is MPEG-TS rather than a TypeScript source.

    Two packet layouts are real video. A downloaded or broadcast ``.ts`` has
    188-byte packets from the first byte. A camcorder's AVCHD ``.mts`` (and a
    Blu-ray's ``.m2ts``) puts a 4-byte timestamp before each packet, making
    them 192 bytes with the sync byte at offset 4 -- checking only the first
    layout dismissed every camcorder clip in a library as unknown.
    """
    try:
        with open(path, "rb") as handle:
            head = handle.read(400)
    except OSError:
        return False
    plain = len(head) >= 377 and all(head[i] == _TS_SYNC for i in (0, 188, 376))
    stamped = len(head) >= 389 and all(head[i] == _TS_SYNC for i in (4, 196, 388))
    return plain or stamped


def media_kind(path: str | Path) -> str:
    """Classify a path as ``picture`` / ``video`` / ``audio`` / ``unknown``.

    Extension first, because that is what it is for. The one exception is the
    handful of extensions two different worlds both claim: those are decided
    by looking, and a file that cannot be opened is not assumed to be media.
    """
    return media_kind_named(Path(path).name, path)


def media_kind_named(name: str, path: str | Path) -> str:
    """:func:`media_kind` for a file whose name is already known.

    The walk of a library has every name in hand from the folder listing,
    and building a ``Path`` for each file only to take its suffix again was
    most of the time a rescan of 200,000 unchanged files spent in Python.
    The suffix is taken by the rule ``PurePath.suffix`` uses, so the answer
    is the same for every name, a leading dot or a trailing one included.
    """
    dot = name.rfind(".")
    ext = name[dot:].lower() if 0 < dot < len(name) - 1 else ""
    if ext in IMAGE_EXTS or ext in RAW_EXTS:
        return "picture"
    if ext in AMBIGUOUS_EXTS:
        return "video" if looks_like_transport_stream(path) else "unknown"
    if ext in VIDEO_EXTS:
        return "video"
    if ext in AUDIO_EXTS:
        return "audio"
    return "unknown"

