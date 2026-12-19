"""Apple's own on-device AI, for the Spectrum edition's Mac.

macOS carries two things a photo library can use without downloading a
model: **Vision** (reading the words in a picture, and judging how well made
a picture is) and, on a Mac with Apple Intelligence, **the on-device language
model** of the Foundation Models framework, which looks at a picture and
writes about it. Both run on the Mac's own Neural Engine and graphics
processor; nothing leaves the machine.

Neither has a Python interface, so a small Swift program does the asking
(``apple_helper.swift``, beside this file). It is compiled here the first
time it is wanted, with the Swift compiler that comes with the Command Line
Tools, into the user's caches folder under a name taken from its source, so
an edited helper is compiled again and an unchanged one never is. It runs as
a helper process that reads one JSON request per line and answers each with
one JSON line.

Everything here is a best effort with a way back. Off a Mac, without the
Swift compiler, with Apple Intelligence turned off, or with
``NINAIVU_APPLE_AI=0``, :func:`can` answers False and each caller keeps the
model it always used (PP-OCR for text, sharpness for the best shot,
Florence-2 for descriptions). A helper that crashes or hangs costs one answer
and is started again for the next.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import select
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

SOURCE = Path(__file__).with_name("apple_helper.swift")

#: The environment switch: "0" keeps Apple's AI out of this process.
SWITCH = "NINAIVU_APPLE_AI"

#: Seconds one answer may take before the helper is taken to be hung. Text
#: and looks are a fraction of a second; a description a second or two, and
#: longer the first time the model is loaded.
TIMEOUTS = {"hello": 30.0, "text": 60.0, "looks": 60.0, "describe": 180.0,
            "see": 60.0, "embed": 60.0, "picture": 60.0, "frame": 60.0,
            "frames": 180.0, "plan": 60.0, "faces": 120.0, "print": 60.0,
            "lift": 120.0, "rectangles": 60.0, "listen": 900.0, "qr": 30.0}

#: Seconds the Swift compiler may take. About ten on an M-series Mac.
COMPILE_SECONDS = 300.0

_lock = threading.Lock()
_helper: "_Helper | None" = None
#: Further helper processes, so the scan's threads are not queued behind one
#: another for Vision: each process answers one question at a time, and the
#: Neural Engine and GPU have room for several. Measured on the Mac Studio.
_extra: list["_Helper"] = []
#: How many helper processes at most: one per four performance cores, from
#: one to four.
POOL = max(1, min(4, (os.cpu_count() or 4) // 4))
_hello: dict[str, Any] | None = None
_broken: str | None = None


def wanted() -> bool:
    """Whether this process may use Apple's AI at all."""
    if sys.platform != "darwin":
        return False
    return os.environ.get(SWITCH, "").strip().lower() not in ("0", "false", "no", "off")


def _cache_dir() -> Path:
    told = os.environ.get("NINAIVU_APPLE_CACHE", "").strip()
    if told:
        return Path(told).expanduser()
    return Path.home() / "Library" / "Caches" / "Ninaivu" / "apple"


def _swiftc() -> list[str]:
    """The Swift compilers to try, best first.

    The ``swiftc`` on the PATH is the one the active developer directory
    names; when that is Xcode.app and its licence has not been agreed, it
    refuses to compile anything. The Command Line Tools' own compiler is not
    gated that way, so it is kept as a way back, told explicitly where its
    SDK is.
    """
    candidates: list[str] = []
    found = shutil.which("swiftc")
    if found:
        candidates.append(found)
    xcrun = shutil.which("xcrun")
    if xcrun is not None:
        try:
            done = subprocess.run([xcrun, "--find", "swiftc"], capture_output=True,
                                  text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            done = None
        if done is not None and done.returncode == 0:
            path = done.stdout.strip()
            if path and path not in candidates:
                candidates.append(path)
    tools = Path("/Library/Developer/CommandLineTools/usr/bin/swiftc")
    if tools.is_file() and str(tools) not in candidates:
        candidates.append(str(tools))
    return candidates


def _compiler_arguments(compiler: str) -> list[str]:
    """The compiler's own arguments: the Command Line Tools' compiler is told
    where its SDK is, so an unagreed Xcode licence cannot hide it."""
    arguments = [compiler, "-O", "-parse-as-library"]
    if "CommandLineTools" in compiler:
        sdk = Path(compiler).parents[2] / "SDKs" / "MacOSX.sdk"
        if sdk.is_dir():
            arguments += ["-sdk", str(sdk)]
    return arguments


def binary() -> Path | None:
    """The compiled helper, compiled now if it is not there yet; None when it
    cannot be (no compiler, or the source would not compile)."""
    try:
        source = SOURCE.read_bytes()
    except OSError:
        return None
    digest = hashlib.sha256(source).hexdigest()[:16]
    folder = _cache_dir() / digest
    target = folder / "ninaivu-apple"
    if target.is_file() and os.access(target, os.X_OK):
        return target
    compilers = _swiftc()
    if not compilers:
        log.info("Apple's AI is not used: there is no Swift compiler "
                 "(xcode-select --install puts one here)")
        return None
    folder.mkdir(parents=True, exist_ok=True)
    # Several worker processes may want it at once: one compiles, the rest
    # wait on the lock file and then find it made.
    import fcntl                                             # noqa: PLC0415 - macOS only
    with open(folder / ".lock", "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        if target.is_file() and os.access(target, os.X_OK):
            return target
        partial = folder / f"ninaivu-apple.{os.getpid()}.partial"
        errors: list[str] = []
        for compiler in compilers:
            try:
                done = subprocess.run(
                    _compiler_arguments(compiler) + [str(SOURCE), "-o", str(partial)],
                    capture_output=True, text=True, timeout=COMPILE_SECONDS)
            except (OSError, subprocess.SubprocessError) as exc:
                errors.append(f"{compiler}: {exc}")
                continue
            if done.returncode == 0 and partial.is_file():
                os.replace(partial, target)
                return target
            errors.append(f"{compiler}: {(done.stderr or '').strip()[-400:]}")
            partial.unlink(missing_ok=True)
        log.warning("could not compile the Apple AI helper:\n%s", "\n".join(errors[-2:]))
        return None


class _Helper:
    """One helper process, asked one question at a time."""

    def __init__(self, path: Path) -> None:
        self.proc = subprocess.Popen(
            [str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, bufsize=0)
        self.lock = threading.Lock()
        self._buffer = b""

    def alive(self) -> bool:
        return self.proc.poll() is None

    def ask(self, request: dict[str, Any], timeout: float) -> dict[str, Any]:
        with self.lock:
            assert self.proc.stdin is not None and self.proc.stdout is not None
            self.proc.stdin.write((json.dumps(request) + "\n").encode("utf-8"))
            self.proc.stdin.flush()
            deadline = time.monotonic() + timeout
            fd = self.proc.stdout.fileno()
            while b"\n" not in self._buffer:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError(f"no answer to {request.get('op')} in {timeout:.0f} s")
                ready, _, _ = select.select([fd], [], [], left)
                if not ready:
                    continue
                chunk = os.read(fd, 65536)
                if not chunk:
                    raise EOFError("the helper ended")
                self._buffer += chunk
            line, _, self._buffer = self._buffer.partition(b"\n")
            return json.loads(line.decode("utf-8"))

    def close(self) -> None:
        try:
            self.proc.kill()
            self.proc.wait(timeout=5)
        except Exception:                                    # noqa: BLE001
            pass


def _free_helper() -> "_Helper":
    """A helper process not busy with another question, starting another
    (up to :data:`POOL`) when every one is; the first one otherwise. Called
    with ``_lock`` held, once the first helper is running."""
    assert _helper is not None
    for helper in (_helper, *_extra):
        if helper.alive() and not helper.lock.locked():
            return helper
    _extra[:] = [helper for helper in _extra if helper.alive()]
    if 1 + len(_extra) < POOL:
        path = binary()
        if path is not None:
            try:
                started = _Helper(path)
                _extra.append(started)
                return started
            except OSError:
                pass
    return _helper


def _ask(op: str, **values: Any) -> dict[str, Any] | None:
    """One answer from the helper, or None when there is none to be had."""
    global _helper, _broken
    if not wanted():
        return None
    with _lock:
        if _broken is not None:
            return None
        if _helper is None or not _helper.alive():
            path = binary()
            if path is None:
                _broken = "no helper"
                return None
            try:
                _helper = _Helper(path)
            except OSError as exc:
                log.warning("could not start the Apple AI helper: %s", exc)
                _broken = str(exc)
                return None
        helper = _free_helper()
    try:
        answer = helper.ask({"op": op, **values}, TIMEOUTS.get(op, 60.0))
    except (TimeoutError, EOFError, OSError, ValueError) as exc:
        log.warning("the Apple AI helper gave no answer to %s: %s", op, exc)
        helper.close()
        with _lock:
            if _helper is helper:
                _helper = None
            elif helper in _extra:
                _extra.remove(helper)
        return None
    return answer if isinstance(answer, dict) else None


def hello() -> dict[str, Any]:
    """What Apple's AI can do on this Mac, asked once per process."""
    global _hello
    if _hello is None:
        _hello = _ask("hello") or {"ok": False}
    return _hello


def can(capability: str) -> bool:
    """Whether this Mac does *capability*: ``"text"``, ``"looks"``, ``"see"``,
    ``"faces"`` and ``"prints"`` (Vision), ``"embed"`` (Natural Language's
    sentence vectors), ``"picture"`` (Image I/O), ``"frame"``
    (AVFoundation), ``"describe"`` and ``"plan"`` (the on-device language
    model)."""
    facts = hello()
    if not facts.get("ok"):
        return False
    if capability in ("text", "looks", "see"):
        return bool(facts.get("vision"))
    if capability in ("describe", "plan", "embed", "picture", "frame",
                      "faces", "prints", "lift", "rectangles", "listen", "qr"):
        return bool(facts.get(capability))
    return False


def why_not_describe() -> str | None:
    """Why the on-device language model cannot describe pictures, or None."""
    facts = hello()
    if not facts.get("ok"):
        return "Apple's AI is not available in this process"
    if facts.get("describe"):
        return None
    return str(facts.get("describe_why_not") or "Apple Intelligence is not available")


def read_text(path: str | Path) -> list[tuple[str, float]] | None:
    """The lines of text Vision reads in a picture, each with its confidence;
    None when Vision gave no answer (the caller then uses its own reader)."""
    answer = _ask("text", path=str(path))
    if not answer or not answer.get("ok"):
        return None
    out = []
    for line in answer.get("lines") or []:
        try:
            out.append((str(line["text"]), float(line["score"])))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def looks(path: str | Path) -> float | None:
    """How well made a picture is, -1 to 1 (Vision's aesthetics score); a
    picture Vision takes for a receipt or screenshot counts low. None when
    Vision gave no answer."""
    answer = _ask("looks", path=str(path))
    if not answer or not answer.get("ok"):
        return None
    try:
        score = float(answer["score"])
    except (KeyError, TypeError, ValueError):
        return None
    if answer.get("utility"):
        score = min(score, -0.5)
    return max(-1.0, min(1.0, score))


def describe(path: str | Path) -> str | None:
    """One sentence about a picture from the on-device language model, or
    None when it gave none."""
    answer = _ask("describe", path=str(path))
    if not answer or not answer.get("ok"):
        if answer and answer.get("error"):
            log.info("the on-device model did not describe %s: %s", path, answer["error"])
        return None
    text = " ".join(str(answer.get("text") or "").split()).strip().strip('"')
    return text or None


def see(path: str | Path | None = None, *, png: bytes | None = None,
        limit: int = 12, floor: float = 0.1) -> list[tuple[str, float]] | None:
    """What Vision sees in a picture: its labels, best first, each with its
    confidence (at least *floor*); None when Vision gave no answer. *path* is
    the photograph's own file, or *png* its pixels as a PNG made in memory."""
    request: dict[str, Any] = {"limit": int(limit), "floor": float(floor)}
    if path is not None:
        request["path"] = str(path)
    elif png is not None:
        import base64                                          # noqa: PLC0415
        request["b64"] = base64.b64encode(png).decode("ascii")
    else:
        return None
    answer = _ask("see", **request)
    if not answer or not answer.get("ok"):
        return None
    out = []
    for row in answer.get("labels") or []:
        try:
            out.append((str(row["label"]), float(row["score"])))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def embed(texts: list[str]) -> list[list[float]] | None:
    """A sentence vector for each of *texts* (Natural Language's English
    model, as it comes, not yet of unit length); None without an answer."""
    if not texts:
        return []
    answer = _ask("embed", texts=[str(text) for text in texts])
    if not answer or not answer.get("ok"):
        return None
    vectors = answer.get("vectors")
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        return None
    return vectors


def picture(path: str | Path, out: str | Path, *, edge: int) -> tuple[int, int] | None:
    """Write a copy of the photograph at *path* to *out* as a JPEG, no smaller
    than *edge* on its short side, keeping its metadata and leaving its
    orientation tag to be applied by the reader. Answers the photograph's own
    size, or None when Image I/O could not read it."""
    answer = _ask("picture", path=str(path), out=str(out), edge=int(edge))
    if not answer or not answer.get("ok"):
        return None
    try:
        return int(answer["width"]), int(answer["height"])
    except (KeyError, TypeError, ValueError):
        return None


def frame(path: str | Path, out: str | Path, *, at: float = 1.0,
          edge: int = 0) -> bool:
    """Write one frame of the video at *path*, near *at* seconds, to *out* as
    a JPEG, decoded by the Mac's media engine; at most *edge* pixels on its
    long side (0: full size). False when AVFoundation cannot play the file."""
    answer = _ask("frame", path=str(path), out=str(out), at=float(at), edge=int(edge))
    return bool(answer and answer.get("ok"))


def frames(path: str | Path, ats: list[float], out_dir: str | Path, *,
           edge: int = 0) -> list[dict[str, Any]] | None:
    """Several frames of one video in a single media-engine pass: the moments
    a clip is read by, at once, each written as *out_dir*/*index*.jpg. Each
    answer row says its width, height and the time it was reached; None when
    AVFoundation cannot play the file."""
    answer = _ask("frames", path=str(path), ats=[float(at) for at in ats],
                  out=str(out_dir), edge=int(edge))
    if not answer or not answer.get("ok"):
        return None
    rows = answer.get("frames")
    return rows if isinstance(rows, list) else None


def plan(system: str, user: str) -> dict[str, Any] | None:
    """The on-device model's reading of a search question, in the fields
    ``ask.question.PLAN_SCHEMA`` names; None without an answer."""
    answer = _ask("plan", system=str(system), user=str(user))
    if not answer or not answer.get("ok"):
        if answer and answer.get("error"):
            log.info("the on-device model did not read a question: %s", answer["error"])
        return None
    fields = answer.get("plan")
    return fields if isinstance(fields, dict) else None


def faceprints(path: str | Path | None = None, *, png: bytes | None = None) -> list[dict[str, Any]] | None:
    """Every face Vision finds in a photograph: its box and five points in
    whole pixels from the top left, its identity fingerprint as bytes, and its
    aligned crop as PNG bytes. *path* is the photograph's own file, or *png*
    its pixels as a PNG made in memory. None when Vision gave no answer."""
    request: dict[str, Any] = {"op": "faces"}
    if path is not None:
        request["path"] = str(path)
    elif png is not None:
        import base64                                          # noqa: PLC0415
        request["b64"] = base64.b64encode(png).decode("ascii")
    else:
        return None
    answer = _ask("faces", **{k: v for k, v in request.items() if k != "op"})
    if not answer or not answer.get("ok"):
        return None
    import base64                                                # noqa: PLC0415
    out: list[dict[str, Any]] = []
    for row in answer.get("faces") or []:
        try:
            face: dict[str, Any] = {
                "bbox": [float(value) for value in row["bbox"]],
                "landmarks": [[float(p[0]), float(p[1])] for p in row.get("landmarks") or []],
                "confidence": float(row.get("confidence") or 0.0),
            }
            if row.get("capture_quality") is not None:
                face["capture_quality"] = float(row["capture_quality"])
            if row.get("print"):
                face["print"] = base64.b64decode(str(row["print"]))
                face["print_count"] = int(row.get("print_count") or 0)
            if row.get("crop_png"):
                face["crop_png"] = base64.b64decode(str(row["crop_png"]))
            out.append(face)
        except (KeyError, TypeError, ValueError):
            continue
    return out


def fingerprint(path: str | Path | None = None, *, png: bytes | None = None) -> bytes | None:
    """A photograph's own fingerprint (Vision's image feature print) as raw
    bytes: two pictures of the same thing sit close together on it, and two
    different things far apart. None when Vision gave no answer."""
    request: dict[str, Any] = {"op": "print"}
    if path is not None:
        request["path"] = str(path)
    elif png is not None:
        import base64                                          # noqa: PLC0415
        request["b64"] = base64.b64encode(png).decode("ascii")
    else:
        return None
    answer = _ask("print", **{k: v for k, v in request.items() if k != "op"})
    if not answer or not answer.get("ok"):
        return None
    import base64                                                # noqa: PLC0415
    try:
        return base64.b64decode(str(answer["print"]))
    except (KeyError, TypeError, ValueError):
        return None


def lift(path: str | Path, out: str | Path) -> bool | None:
    """The people and things in front of *path* lifted onto transparency,
    written as a PNG at *out*. True when something was lifted, False when
    Vision found nothing in front, None when Vision gave no answer."""
    answer = _ask("lift", path=str(path), out=str(out))
    if not answer or not answer.get("ok"):
        return None
    return bool(answer.get("found"))


def rectangles(png: bytes) -> list[list[tuple[float, float]]] | None:
    """The rectangles Vision finds in a picture (its PNG or JPEG bytes): each
    four corners in whole pixels from the top left, clockwise from the
    top-left one, most certain first. None when Vision gave no answer."""
    import base64                                              # noqa: PLC0415
    answer = _ask("rectangles", b64=base64.b64encode(png).decode("ascii"))
    if not answer or not answer.get("ok"):
        return None
    out: list[list[tuple[float, float]]] = []
    for row in answer.get("rectangles") or []:
        try:
            out.append([(float(x), float(y)) for x, y in row["corners"]])
        except (KeyError, TypeError, ValueError):
            continue
    return out


def listen(path: str | Path) -> dict[str, Any] | None:
    """What was said in the WAV at *path*, by Apple's on-device speech
    transcriber: ``{"text", "segments": [{"start", "end", "text"}]}``. None
    when it gave no answer."""
    answer = _ask("listen", path=str(path))
    if not answer or not answer.get("ok"):
        return None
    return {"text": str(answer.get("text") or ""),
            "segments": [dict(s) for s in answer.get("segments") or [] if isinstance(s, dict)]}


def qr(text: str, out: str | Path) -> bool:
    """*text* as a QR code, written as a PNG at *out*."""
    answer = _ask("qr", text=str(text), out=str(out))
    return bool(answer and answer.get("ok"))


def reset() -> None:
    """Forget the helper and what it said (tests, and a changed setting)."""
    global _helper, _hello, _broken
    with _lock:
        if _helper is not None:
            _helper.close()
        for helper in _extra:
            helper.close()
        _extra.clear()
        _helper, _hello, _broken = None, None, None
