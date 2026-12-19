"""Tiered AI engine.

Tiers, chosen automatically:

``clip``
    OpenCLIP image/text embeddings. Gives natural-language search
    ("sunset over water", "my dog on a beach"), zero-shot subject tags and a
    prompt-based explicit-content score. Model downloads once (~350 MB) and
    then runs locally on CPU.

``onnx``
    The same SigLIP 2 model as ``clip``, without PyTorch: ONNX Runtime in the
    on-device AI engine's model host (:class:`OnnxEngine`, models/search/runner.py).
    Used in place of ``clip`` when the engine is switched on (``ai_runtime``)
    and its search model has been downloaded.

``apple``
    Vision labels the photographs and Natural Language reads the question
    (:class:`AppleSearchEngine`). Nothing is downloaded and no package is
    needed, so it is what ``clip`` resolves to on a Mac whose Python cannot
    run the model packages; saying ``apple`` outright asks for it anywhere.

``light``
    No torch: colour/composition heuristics only. Search stays keyword based
    over filenames, folders and heuristic tags.

``off``
    Nothing runs; the gallery works exactly the same, just without tags.

Every tier exposes the same :meth:`Engine.analyse` contract, so the scanner
never branches on which one is loaded.
"""

from __future__ import annotations

import contextlib
import logging
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Sequence

from PIL import Image

log = logging.getLogger(__name__)

# The odd operation Apple's GPU backend has no kernel for runs on the processor
# instead of stopping the scan. Read when torch starts, so it is set on import.
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

# No usage reports to Hugging Face, ever — not only once the weights are here
# (go_offline below): a first download is a download, not a report on this
# household. Nor is a Hugging Face sign-in token kept on this computer for
# something else sent along with it. Set on import, before the library reads
# them; a household that sets either itself is left as it said.
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")

#: Photographs are opened and shrunk for the model on at least this many
#: threads, and on half the analysis threads the tuning chose where that is
#: more, up to resources.MAX_HELPERS (it stopped at four whatever the machine).
#: Decoding releases the interpreter, and one thread at a time was slower than
#: the model itself once the model ran on a graphics processor.
DECODE_THREADS = max(2, min(4, (os.cpu_count() or 2) // 2))
_decoders: ThreadPoolExecutor | None = None
_decoders_lock = threading.Lock()


def _decode_pool() -> ThreadPoolExecutor:
    global _decoders
    with _decoders_lock:
        if _decoders is None:
            from .utils import resources                       # noqa: PLC0415
            threads = max(DECODE_THREADS, min(resources.MAX_HELPERS,
                                              resources.compute_threads() // 2))
            _decoders = ThreadPoolExecutor(max_workers=threads,
                                           thread_name_prefix="ninaivu-decode")
        return _decoders

try:
    import numpy as np
except Exception:  # pragma: no cover
    np = None  # type: ignore


# ---------------------------------------------------------------------------
# Zero-shot vocabulary
# ---------------------------------------------------------------------------

#: Concepts CLIP scores each image against. Grouped only for readability —
#: at runtime it is one flat list of prompts.
CONCEPTS: dict[str, list[str]] = {
    "scene": [
        "beach", "mountains", "forest", "desert", "lake", "river", "ocean",
        "waterfall", "field", "garden", "park", "city street", "skyline",
        "bridge", "harbour", "countryside", "snow", "sunset", "sunrise",
        "night sky", "stars", "clouds", "rain", "fog", "rainbow", "cave",
        "island", "canyon", "volcano", "glacier",
    ],
    "place": [
        "kitchen", "living room", "bedroom", "office", "restaurant", "cafe",
        "bar", "museum", "church", "temple", "stadium", "airport", "train station",
        "hotel room", "classroom", "library", "gym", "hospital", "shop",
        "market", "swimming pool", "playground", "construction site", "farm",
    ],
    "subject": [
        "portrait of a person", "group of people", "crowd", "child", "baby",
        "wedding", "birthday party", "concert", "graduation", "family gathering",
        "selfie", "couple",
    ],
    "animal": [
        "dog", "cat", "bird", "horse", "cow", "sheep", "fish", "butterfly",
        "insect", "squirrel", "deer", "wildlife", "pet",
    ],
    "object": [
        "car", "bicycle", "motorcycle", "boat", "airplane", "train", "bus",
        "truck", "building", "house", "flower", "tree", "plant", "book",
        "computer", "phone", "camera", "guitar", "piano", "painting",
        "sculpture", "clothing", "shoes", "jewellery", "furniture", "toy",
        "sign", "map", "whiteboard", "screenshot of a screen", "document",
        "receipt", "chart or graph",
    ],
    "food": [
        "food", "coffee", "cake", "pizza", "salad", "fruit", "vegetables",
        "breakfast", "dinner table", "cocktail", "wine", "beer", "dessert",
        "barbecue",
    ],
    "activity": [
        "hiking", "running", "cycling", "swimming", "skiing", "surfing",
        "dancing", "cooking", "reading", "playing football", "playing basketball",
        "fishing", "camping", "travelling", "shopping", "working at a desk",
        "meeting", "presentation",
    ],
    "style": [
        "black and white photograph", "aerial drone photograph", "macro close-up",
        "long exposure photograph", "silhouette", "panorama", "illustration",
        "cartoon", "logo", "poster", "abstract pattern", "texture",
    ],
}

FLAT_CONCEPTS: list[str] = [c for group in CONCEPTS.values() for c in group]

#: Short label shown in the UI for each concept prompt.
LABELS: list[str] = [
    c.replace("photograph", "photo")
     .replace("portrait of a person", "portrait")
     .replace("screenshot of a screen", "screenshot")
     .replace("chart or graph", "chart")
     .strip()
    for c in FLAT_CONCEPTS
]

TEMPLATES = ("a photo of {}", "a picture of {}", "{}")

#: What the explicit-content check tells apart. Explicit means adult content
#: and nothing else. Documents and screenshots matched none of the safe
#: photographs below, so the CLIP softmax pushed their weight onto the unsafe
#: side and a passport scan or a chat screenshot came out "explicit"; they are
#: named on the safe side now, and the screenshot rule hides them instead
#: (media/screens.py, db.screens_not_explicit).
NSFW_PROMPTS = [
    "a safe for work photograph",
    "an ordinary everyday photograph",
    "a landscape or object photograph",
    "a screenshot of a phone or computer screen, a chat or an app",
    "a scanned document, a form, a receipt, an identity card or a page of text",
    "a nude person, explicit nudity, exposed private body parts",
    "explicit sexual content, pornography, sex, adult",
    "nude photo, naked body, genitals, genitalia",
]
NSFW_UNSAFE_FROM = 5  # indices >= this are the unsafe class


# ---------------------------------------------------------------------------
# Base engine
# ---------------------------------------------------------------------------

class Engine:
    name = "none"
    model_id = "none"
    semantic = False

    def analyse(self, paths: Sequence[Path], **_: Any) -> list[dict[str, Any]]:
        return [{} for _ in paths]

    def encode_text(self, query: str) -> "np.ndarray | None":  # noqa: F821
        return None

    def close(self) -> None:
        pass

    @property
    def info(self) -> dict[str, Any]:
        return {"engine": self.name, "model": self.model_id, "semantic": self.semantic}


# ---------------------------------------------------------------------------
# Heuristic tags — cheap, always applied
# ---------------------------------------------------------------------------

def heuristic_tags(img: Image.Image) -> list[str]:
    """Composition/colour tags that need no model at all."""
    tags: list[str] = []
    try:
        w, h = img.size
        ratio = w / h if h else 1.0
        if ratio > 1.6:
            tags.append("wide")
        elif ratio < 0.7:
            tags.append("tall")
        else:
            tags.append("square" if 0.95 < ratio < 1.05 else "standard")
        if ratio > 2.2:
            tags.append("panorama")

        from .media.media import _rgb_pixels

        small = img.convert("RGB").resize((32, 32), Image.Resampling.BILINEAR)
        pixels = _rgb_pixels(small)
        n = len(pixels)
        lum = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in pixels) / n
        if lum < 60:
            tags.append("dark")
        elif lum > 195:
            tags.append("bright")

        sat = sum(max(p) - min(p) for p in pixels) / n
        if sat < 12:
            tags.append("monochrome")
        elif sat > 90:
            tags.append("colourful")

        if w * h >= 8_000_000:
            tags.append("high resolution")
    except Exception:
        pass
    return tags


# ---------------------------------------------------------------------------
# Light engine (no torch)
# ---------------------------------------------------------------------------

class LightEngine(Engine):
    name = "light"
    model_id = "heuristic-v1"
    semantic = False

    def analyse(self, paths: Sequence[Path], **_: Any) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for path in paths:
            try:
                with Image.open(path) as img:
                    out.append({"tags": heuristic_tags(img)})
            except Exception:
                out.append({})
        return out


# ---------------------------------------------------------------------------
# CLIP engine
# ---------------------------------------------------------------------------

def usable_device(torch: Any, *, gpu: bool = True, apple: bool = False) -> str:
    """``"cuda"`` or ``"mps"`` only if it can really run a kernel, else ``"cpu"``.

    ``torch.cuda.is_available()`` answers a narrower question than it looks:
    it reports a driver and a device, not that this build carries kernels for
    *this* card. A ROCm build installed for the wrong gfx target answers yes
    and then fails on the first real operation -- which would be part-way
    through a scan, not at startup. One tiny multiply settles it up front.

    ``apple`` lets a caller that has been checked on it use the graphics
    processor in a Mac (``"mps"``). The image model has: identical tags and
    vectors to the processor's, 2.4 times as fast on an M6. ``gpu=False`` is
    the household's switch for keeping everything on the processor.
    """
    if not gpu:
        return "cpu"
    for device, present in (
            ("cuda", lambda: torch.cuda.is_available()),
            ("mps", lambda: apple and torch.backends.mps.is_available())):
        try:
            if not present():
                continue
            probe = torch.ones(8, 8, device=device)
            float((probe @ probe).sum())
            return device
        except Exception:  # noqa: BLE001 - any failure here means: not this one.
            continue
    return "cpu"


#: How a pretrained tag says images are prepared, and the argument that says
#: the same to open_clip when it is given the weights file instead of the tag.
_TAG_PREPARATION = {"mean": "image_mean", "std": "image_std",
                    "interpolation": "image_interpolation",
                    "resize_mode": "image_resize_mode"}


def go_offline() -> None:
    """Tell the Hugging Face libraries to make no request at all.

    Setting the environment alone was not enough: ``huggingface_hub`` reads
    ``HF_HUB_OFFLINE`` into a module constant when it is imported — and it
    has been by the time the weights are known to be here — so its own
    constants are set too.
    """
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    constants = sys.modules.get("huggingface_hub.constants")
    if constants is not None:
        for name in ("HF_HUB_OFFLINE", "HF_HUB_DISABLE_TELEMETRY"):
            if hasattr(constants, name):
                setattr(constants, name, True)


def cached_weights(model_name: str, pretrained: str) -> tuple[str, dict[str, Any]] | None:
    """A pretrained tag's weights already on this computer, with how to prepare
    images for them; None when they have to come from the internet.

    Given a tag, open_clip asks huggingface.co whether its weights have changed
    every time it loads them, downloaded or not: a request on every start, and
    a wait at a start without internet. Given the file, it asks nothing, but
    prepares images its own way, so what the tag says is passed on with it. A
    tag saying anything else (quick_gelu is only ever checked, never applied)
    is loaded as a tag.
    """
    try:
        import open_clip  # noqa: PLC0415
        from huggingface_hub import try_to_load_from_cache  # noqa: PLC0415
        from open_clip.constants import HF_SAFE_WEIGHTS_NAME, HF_WEIGHTS_NAME  # noqa: PLC0415
    except ImportError:
        return None
    cfg = open_clip.get_pretrained_cfg(model_name, pretrained) or {}
    hub = cfg.get("hf_hub") or ""
    if not hub or set(cfg) - {"url", "hf_hub", "quick_gelu", *_TAG_PREPARATION}:
        return None
    # As open_clip reads it: "org/model/" is the default file, and the
    # safetensors copy stands in for a pickled one. Only that copy is ever
    # handed over. A .bin or .pth is a pickle, and a path to one makes
    # open_clip unpickle it with torch.load — code in the file runs as
    # Ninaivu — and the cache folder is writable by anything on this
    # computer. A tag whose weights are here only as a pickle is loaded as a
    # tag, through open_clip's own download, which fetches the safetensors
    # file itself. The second line of defence is torch itself: the torch
    # this install asks for (requirements/requirements-ai.txt, >= 2.14)
    # loads with weights_only=True unless told otherwise, as every torch
    # since 2.6 has, so a pickle that reached it would fail rather than run.
    repo, filename = os.path.split(hub)
    filename = filename or HF_WEIGHTS_NAME
    if filename == HF_WEIGHTS_NAME:
        filename = HF_SAFE_WEIGHTS_NAME
    elif filename.endswith((".bin", ".pth")):
        filename = filename[:-4] + ".safetensors"
    if not filename.endswith(".safetensors"):
        return None
    try:
        path = try_to_load_from_cache(repo, filename)
    except Exception:  # noqa: BLE001 - a cache it cannot read: load as a tag
        return None
    if isinstance(path, str) and os.path.isfile(path):
        return path, {arg: cfg[key] for key, arg in _TAG_PREPARATION.items() if key in cfg}
    return None


class ClipEngine(Engine):
    name = "clip"
    semantic = True
    #: Cosine floors for this model family. CLIP's cosines for a real match sit
    #: around 0.2-0.3; SigLIP's (see below) are much lower.
    search_floor = 0.15
    tag_threshold: float | None = None      # None: use the configured tag_threshold
    nsfw_threshold: float | None = None     # None: use the configured nsfw_threshold
    #: SigLIP scores the explicit-content prompts as independent probabilities.
    sigmoid_scores = False

    def __init__(self, model_name: str, pretrained: str, device: str | None = None,
                 tokenizer_dir: str | None = None, pretrained_label: str | None = None,
                 *, gpu: bool = True) -> None:
        import torch  # noqa: PLC0415
        import open_clip  # noqa: PLC0415

        self.torch = torch
        self.device = device or usable_device(torch, gpu=gpu, apple=True)
        # A graphics processor takes one piece of work at a time from this
        # process. The scan's photographs and a search from the gallery used to
        # meet only on the processor, where that is harmless; on the GPU they
        # take turns, which costs nothing because it would serialise them anyway.
        self._gpu_lock = (threading.Lock() if self.device != "cpu"
                          else contextlib.nullcontext())
        from .utils.resources import compute_threads              # noqa: PLC0415
        torch.set_num_threads(compute_threads())

        weights, preparation = pretrained, {}
        cached = (cached_weights(model_name, pretrained)
                  if pretrained and not os.path.isfile(pretrained) else None)
        if cached is not None:
            weights, preparation = cached
            pretrained_label = pretrained_label or pretrained
        elif os.path.isfile(str(pretrained)) and model_name in LOCAL_PREPARATION:
            # A weights file names no tag, so open_clip cannot know how the
            # model was trained to see and prepares photographs as CLIP does
            # (CLIP's colours, the shorter side cropped square). SigLIP 2 was
            # trained on SigLIP's: the whole picture squashed square, colours
            # scaled to [-1, 1].
            preparation = dict(LOCAL_PREPARATION[model_name])
        if cached is not None or os.path.isfile(str(pretrained)) or tokenizer_dir:
            # Everything the model needs is on this computer, so "no telemetry"
            # can be literal: with this set the Hugging Face libraries make no
            # request of any kind — not a version check, not a "does this file
            # still exist". Set only for this process, and only once the
            # weights are known to be here, so a first download still works.
            go_offline()
        self.model, _, self.preprocess = open_clip.create_model_and_transforms(
            model_name, pretrained=weights, device=self.device, **preparation
        )
        self.model.eval()
        if tokenizer_dir:
            # A downloaded model reads its tokenizer from its own folder, so
            # nothing is fetched from the internet when the engine starts.
            from open_clip.tokenizer import HFTokenizer  # noqa: PLC0415
            text_cfg = (open_clip.get_model_config(model_name) or {}).get("text_cfg", {})
            self.tokenizer = HFTokenizer(tokenizer_dir,
                                         context_length=text_cfg.get("context_length", 64),
                                         **text_cfg.get("tokenizer_kwargs", {}))
        else:
            self.tokenizer = open_clip.get_tokenizer(model_name)
        # Stable across machines: a local weights path must not become part of it.
        self.model_id = f"{model_name}/{pretrained_label or pretrained}"
        if getattr(self.model, "logit_bias", None) is not None:
            # SigLIP. Measured on real photographs with ViT-B-16-SigLIP2: a
            # correct description scores a cosine of about 0.08-0.16, unrelated
            # text -0.03-0.07 (CLIP: roughly 0.25 against 0.15). These keep the
            # matches and drop most of the rest.
            self.search_floor = 0.075
            self.tag_threshold = 0.085
            # CLIP's explicit-content check compares a photo against safe and
            # unsafe descriptions with a softmax. SigLIP's cosines are so close
            # together that the softmax is nearly even: a plain blue image
            # scored 0.70 and an ordinary face 0.76, both over the 0.6 line.
            # SigLIP is trained to give each description its own probability,
            # so the score is the highest probability of any unsafe one. On
            # ordinary photographs, faces and flat colours that was at most
            # 0.0003; flagging at 0.01 leaves a wide margin. How reliably it
            # catches explicit photographs was not measured.
            self.sigmoid_scores = True
            self.nsfw_threshold = 0.01
        self._text_lock = threading.Lock()

        self.concept_matrix = self._embed_prompts(FLAT_CONCEPTS)
        self.nsfw_matrix = self._embed_prompts(NSFW_PROMPTS, templates=("{}",))

    # -- helpers ----------------------------------------------------------
    def _embed_prompts(self, prompts: Sequence[str],
                       templates: Sequence[str] = TEMPLATES):
        torch = self.torch
        vectors = []
        with torch.no_grad():
            for prompt in prompts:
                texts = [tpl.format(prompt) for tpl in templates]
                tokens = self.tokenizer(texts).to(self.device)
                feats = self.model.encode_text(tokens)
                feats = feats / feats.norm(dim=-1, keepdim=True)
                mean = feats.mean(dim=0)
                vectors.append(mean / mean.norm())
        return torch.stack(vectors)

    def encode_text(self, query: str):
        torch = self.torch
        with self._text_lock, self._gpu_lock, torch.no_grad():
            tokens = self.tokenizer([query]).to(self.device)
            feats = self.model.encode_text(tokens)
            feats = feats / feats.norm(dim=-1, keepdim=True)
        return feats[0].cpu().numpy().astype("float32")

    def embed_texts(self, texts: Sequence[str]):
        """Unit vectors for several phrases at once, one row each."""
        torch = self.torch
        with self._text_lock, self._gpu_lock, torch.no_grad():
            tokens = self.tokenizer(list(texts)).to(self.device)
            feats = self.model.encode_text(tokens)
            feats = feats / feats.norm(dim=-1, keepdim=True)
        return feats.cpu().numpy().astype("float32")

    def embed_images(self, images: Sequence[Any]):
        """Unit vectors for already-open PIL images, one row each."""
        torch = self.torch
        batch = torch.stack([self.preprocess(image) for image in images])
        with self._gpu_lock, torch.no_grad():
            feats = self.model.encode_image(batch.to(self.device))
            feats = feats / feats.norm(dim=-1, keepdim=True)
            return feats.cpu().numpy().astype("float32")

    def _load(self, path: Path):
        """(heuristic tags, model input) for one photograph, or None."""
        try:
            with Image.open(path) as img:
                rgb = img.convert("RGB")
                return heuristic_tags(rgb), self.preprocess(rgb)
        except Exception:  # noqa: BLE001 - unreadable: no tags, not a failed batch
            return None

    @property
    def reads_ahead(self) -> bool:
        """Whether the next batch is worth opening while this one runs.

        Only when the model runs on a graphics processor. Then the processor
        sits idle while the model works, and opening the next photographs in
        that time is free. On the processor alone the model already has every
        thread the plan gave it, and opening photographs alongside
        would be more threads than were planned for.
        """
        return str(getattr(self, "device", "cpu")) != "cpu"

    def prepare(self, paths: Sequence[Path]) -> list:
        """Open and shrink these photographs for :meth:`analyse`."""
        return list(_decode_pool().map(self._load, paths))

    # -- main -------------------------------------------------------------
    def analyse(self, paths: Sequence[Path], *, tag_threshold: float = 0.18,
                max_tags: int = 8, prepared: list | None = None) -> list[dict[str, Any]]:
        torch = self.torch
        tensors, valid, heuristics = [], [], []
        if prepared is None or len(prepared) != len(paths):
            prepared = self.prepare(paths)
        for loaded in prepared:
            if loaded is None:
                heuristics.append([])
                valid.append(False)
            else:
                heuristics.append(loaded[0])
                tensors.append(loaded[1])
                valid.append(True)

        results: list[dict[str, Any]] = [{} for _ in paths]
        if not tensors:
            return results

        with self._gpu_lock, torch.no_grad():
            batch = torch.stack(tensors).to(self.device)
            feats = self.model.encode_image(batch)
            feats = feats / feats.norm(dim=-1, keepdim=True)

            concept_sim = feats @ self.concept_matrix.T
            if self.sigmoid_scores:
                logits = (self.model.logit_scale.exp() * (feats @ self.nsfw_matrix[NSFW_UNSAFE_FROM:].T)
                          + self.model.logit_bias)
                nsfw_t = torch.sigmoid(logits).max(dim=-1).values
            else:
                nsfw_logits = 100.0 * (feats @ self.nsfw_matrix.T)
                nsfw_t = nsfw_logits.softmax(dim=-1)[:, NSFW_UNSAFE_FROM:].sum(dim=-1)

        feats_np = feats.cpu().numpy().astype("float32")
        sims = concept_sim.cpu().numpy()
        nsfw = nsfw_t.cpu().numpy()

        cursor = 0
        for i, ok in enumerate(valid):
            if not ok:
                results[i] = {"tags": heuristics[i]}
                continue
            row = sims[cursor]
            order = row.argsort()[::-1][: max_tags * 2]
            tags: list[str] = []
            for idx in order:
                if float(row[idx]) < tag_threshold:
                    break
                label = LABELS[idx]
                if label not in tags:
                    tags.append(label)
                if len(tags) >= max_tags:
                    break
            for extra in heuristics[i]:
                if extra not in tags:
                    tags.append(extra)

            results[i] = {
                "tags": tags,
                "caption": ", ".join(tags[:3]) if tags else None,
                "nsfw_score": round(float(nsfw[cursor]), 4),
                "embedding": feats_np[cursor].tobytes(),
            }
            cursor += 1
        return results


# ---------------------------------------------------------------------------
# The same model without PyTorch: the on-device AI engine's model host
# ---------------------------------------------------------------------------

class OnnxEngine(Engine):
    """SigLIP 2 through ONNX Runtime, in the model host (models/search/runner.py).

    Used instead of :class:`ClipEngine` when the on-device AI engine is on
    (``ai_runtime``) and its search model and packages are here. The same
    contract and the same answers, within rounding: photographs are opened
    and shrunk here, on the decoding threads, and only the 224-pixel squares
    cross to the host; tags, the content check and the vectors come back.
    The model lives in a process of its own, so PyTorch need not be
    installed at all, a crash in the model does not take the gallery with
    it, and its memory is given back after half an hour without a search.
    """

    name = "onnx"
    semantic = True
    device = "model host"
    search_floor = 0.075
    tag_threshold: float | None = 0.085
    nsfw_threshold: float | None = 0.01
    sigmoid_scores = True
    #: A search waits at most this long for the host, which may have to start
    #: and load the words half of the model first.
    TEXT_TIMEOUT = 120.0
    #: And a batch of photographs at most this long.
    BATCH_TIMEOUT = 900.0
    #: Half an hour without a search or a photograph, and the host goes.
    IDLE_SECONDS = 1800.0

    def __init__(self, cfg: Any, host: Any = None) -> None:
        from .models.search import runner as siglip                               # noqa: PLC0415
        self.model_id = siglip.MODEL_ID
        self._cfg = cfg
        self._host = host
        self._host_lock = threading.Lock()
        #: Where the host's image half runs, once it has said (runtime/
        #: siglip.py, ``op="device"``): Core ML hands a model it cannot take
        #: to the processor, so the setting alone is not the answer.
        self.image_device: str | None = None

    @property
    def planned_device(self) -> str:
        """Where the image half is meant to run, before the host has said."""
        from .runtime import image_device                         # noqa: PLC0415
        from .runtime.devices import resolve_image_device        # noqa: PLC0415
        return resolve_image_device(image_device(self._cfg), coreml_measured=True)

    def _note_device(self) -> None:
        """Ask the host once where its image half runs, after it has run."""
        if self.image_device is not None:
            return
        try:
            self.image_device = self.host.call("search", op="device",
                                               timeout=self.TEXT_TIMEOUT) or None
        except Exception:                                         # noqa: BLE001 - only a page's word
            log.debug("the model host did not say where it runs", exc_info=True)

    @property
    def host(self) -> Any:
        """The search model's own host, separate from the one that writes
        down stories and describes photographs: a search must not wait
        behind a long story."""
        with self._host_lock:
            if self._host is None:
                from .runtime import ModelHost, host_setup        # noqa: PLC0415
                from .utils.resources import compute_threads      # noqa: PLC0415
                setup = host_setup(self._cfg)
                setup.update(threads=compute_threads(), idle_seconds=self.IDLE_SECONDS)
                self._host = ModelHost(setup)
            return self._host

    def close(self) -> None:
        with self._host_lock:
            host, self._host = self._host, None
        if host is not None:
            host.close()

    @property
    def reads_ahead(self) -> bool:
        # The model works in another process: opening the next photographs
        # here meanwhile costs it nothing.
        return True

    # -- the server's half: photographs opened and shrunk -------------------
    @staticmethod
    def _load(path: Path):
        """(heuristic tags, the model's 224-pixel square) for one photograph."""
        from .models.search.runner import pixels                        # noqa: PLC0415
        try:
            with Image.open(path) as img:
                rgb = img.convert("RGB")
                return heuristic_tags(rgb), pixels(rgb)
        except Exception:  # noqa: BLE001 - unreadable: no tags, not a failed batch
            return None

    def prepare(self, paths: Sequence[Path]) -> list:
        return list(_decode_pool().map(self._load, paths))

    # -- the host's half ----------------------------------------------------
    def analyse(self, paths: Sequence[Path], *, tag_threshold: float = 0.085,
                max_tags: int = 8, prepared: list | None = None) -> list[dict[str, Any]]:
        if prepared is None or len(prepared) != len(paths):
            prepared = self.prepare(paths)
        results: list[dict[str, Any]] = [{} for _ in paths]
        sent = [i for i, loaded in enumerate(prepared) if loaded is not None]
        for i, loaded in enumerate(prepared):
            if loaded is None:
                results[i] = {"tags": []}
        if not sent:
            return results
        answers = self.host.call("search", op="images", timeout=self.BATCH_TIMEOUT,
                                 pixels=[prepared[i][1] for i in sent],
                                 tag_threshold=tag_threshold, max_tags=max_tags)
        self._note_device()
        for i, answer in zip(sent, answers):
            tags = list(answer.get("tags") or [])
            for extra in prepared[i][0]:
                if extra not in tags:
                    tags.append(extra)
            results[i] = {"tags": tags,
                          "caption": ", ".join(tags[:3]) if tags else None,
                          "nsfw_score": answer.get("nsfw_score"),
                          "embedding": answer.get("embedding")}
        return results

    def embed_texts(self, texts: Sequence[str]):
        """Unit vectors for several phrases at once, one row each."""
        return np.asarray(self.host.call("search", op="texts", texts=list(texts),
                                         timeout=self.TEXT_TIMEOUT), dtype="float32")

    def encode_text(self, query: str):
        rows = self.embed_texts([query])
        return rows[0] if len(rows) else None

    def embed_images(self, images: Sequence[Any]):
        """Unit vectors for already-open PIL images, one row each."""
        from .models.search.runner import pixels                        # noqa: PLC0415
        rows = np.asarray(self.host.call("search", op="pixels", timeout=self.BATCH_TIMEOUT,
                                         pixels=[pixels(image) for image in images]),
                          dtype="float32")
        self._note_device()
        return rows


# ---------------------------------------------------------------------------
# The same search without any model at all: Apple's own frameworks
# ---------------------------------------------------------------------------

class AppleSearchEngine(Engine):
    """Vision labels the photographs; Natural Language reads the question.

    SigLIP 2 needs about 2 GB of packages (or ONNX Runtime and its model
    download); this needs none of them. Each photograph goes to Vision, which
    labels it on the Neural Engine; every label becomes a sentence vector from
    Natural Language's own English model, and the photograph's vector is the
    score-weighted mean of them. A search's vector is the sentence vector of
    the words typed. Both live in the same space, so the cosine between them
    is the search — "beach photos with Amma last summer" finds the beach,
    because "a photo of beach" and the question share a space.

    The tags are Vision's own labels, which are plainer words than a CLIP
    tagger's (``people``, ``adult``, ``military_uniform``) but always there:
    they need no download, and they run on the Neural Engine whatever Python
    this install runs on.
    """

    name = "apple"
    #: The id its vectors are stored under, and the key the index remembers
    #: its model by. Changing it re-indexes the library, as any model change
    #: does (Scanner._retag_if_the_model_changed).
    model_id = "vision/nl-v1"
    semantic = True
    #: Cosines are measured, not guessed: a question that means the photograph
    #: sits around 0.45 and above on this space; one that does not, around
    #: 0.3 and below (the templates themselves share a little). Provisional,
    #: like the face thresholds: the search shows its best rows whatever the
    #: floor, and the floor only decides what counts as a match at all.
    search_floor = 0.35
    #: Vision's own confidence, a different scale from any model's cosines:
    #: a label it is sure of sits above 0.8, a guess below 0.25.
    tag_threshold: float | None = 0.15
    nsfw_threshold: float | None = None
    sigmoid_scores = False
    #: The tags kept per photograph, as the other engines keep them.
    MAX_TAGS = 8

    def __init__(self) -> None:
        from .runtime import apple                                 # noqa: PLC0415
        self._apple = apple

    # -- the photograph's vector -------------------------------------------
    def _vectors(self, labelsets: list) -> list:
        """One unit vector per label set, in Natural Language's space: the
        score-weighted mean of each label's sentence vector. A set with no
        labels, or no answer at all, gets None."""
        if np is None:
            return [None] * len(labelsets)
        texts: list[str] = []
        starts: list[int] = []
        lengths: list[int] = []
        weights: list[list[float]] = []
        for labels in labelsets:
            kept = labels or []
            starts.append(len(texts))
            lengths.append(len(kept))
            weights.append([score for _, score in kept])
            texts.extend(f"a photo of {label.replace('_', ' ')}" for label, _ in kept)
        if not texts:
            return [None] * len(labelsets)
        rows = self._apple.embed(texts)
        if rows is None:
            return [None] * len(labelsets)
        matrix = np.asarray(rows, dtype="float32")
        norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
        matrix = matrix / np.maximum(norms, 1e-12)
        out: list = []
        for start, length, weight in zip(starts, lengths, weights):
            if not length:
                out.append(None)
                continue
            block = matrix[start:start + length]
            w = np.asarray(weight, dtype="float32")[:, None]
            mean = (block * w).sum(axis=0)
            norm = float(np.linalg.norm(mean))
            out.append(mean / norm if norm > 1e-12 else None)
        return out

    @staticmethod
    def _kept(labels: Any, floor: float) -> list:
        """The labels Vision gave that it is sure enough of, as the helper's
        own floor would have them: the engine keeps its word whatever the
        helper answered."""
        if not labels:
            return []
        return [(label, score) for label, score in labels if score >= floor]

    @staticmethod
    def _heuristic(path: Any) -> list[str]:
        """The composition and colour tags, for a photograph Vision would not
        label (the helper went mid-batch): the light engine's own tags."""
        try:
            with Image.open(path) as img:
                return heuristic_tags(img)
        except Exception:  # noqa: BLE001 - unreadable: no tags at all
            return []

    def analyse(self, paths: Sequence[Path], **_: Any) -> list[dict[str, Any]]:
        floor = self.tag_threshold if self.tag_threshold is not None else 0.15
        labelsets = [self._kept(self._apple.see(path, limit=self.MAX_TAGS, floor=floor),
                                floor) for path in paths]
        vectors = self._vectors(labelsets)
        results: list[dict[str, Any]] = []
        for path, labels, vector in zip(paths, labelsets, vectors):
            tags = [label.replace("_", " ") for label, _ in (labels or [])]
            if not tags:
                tags = self._heuristic(path)
            results.append({"tags": tags,
                            "caption": ", ".join(tags[:3]) if tags else None,
                            "nsfw_score": None,
                            "embedding": (vector.astype(np.float32).tobytes()
                                          if vector is not None else None),
                            "print": picture_print(self._apple, path)})
        return results

    # -- the question's vector --------------------------------------------
    def embed_texts(self, texts: Sequence[str]) -> Any:
        """Unit vectors for several phrases at once, one row each."""
        rows = self._apple.embed([str(text) for text in texts])
        if rows is None:
            raise RuntimeError("this Mac gave no sentence vectors for the search")
        if np is None:
            return rows
        matrix = np.asarray(rows, dtype="float32")
        if not matrix.size:
            return matrix
        norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
        return matrix / np.maximum(norms, 1e-12)

    def encode_text(self, query: str):
        try:
            rows = self.embed_texts([query])
        except Exception:  # noqa: BLE001 - the search answers by tags meanwhile
            return None
        return rows[0] if len(rows) else None

    def embed_images(self, images: Sequence[Any]) -> Any:
        """Unit vectors for already-open PIL images, one row each: each is
        labelled as a photograph is, and averaged the same way. An image
        Vision would not label is a row of zeroes, which matches nothing."""
        import io                                             # noqa: PLC0415
        pngs: list[bytes] = []
        for image in images:
            buffer = io.BytesIO()
            (image if image.mode == "RGB" else image.convert("RGB")).save(buffer, "PNG")
            pngs.append(buffer.getvalue())
        floor = self.tag_threshold if self.tag_threshold is not None else 0.15
        vectors = self._vectors([self._kept(self._apple.see(png=png, floor=floor), floor)
                                 for png in pngs])
        if np is None:
            return vectors
        rows = np.zeros((len(vectors), 512), dtype="float32")
        for index, vector in enumerate(vectors):
            if vector is not None:
                rows[index] = vector
        return rows


def picture_print(apple: Any, path: Any) -> bytes | None:
    """Vision's fingerprint of the photograph at *path*, of unit length, as
    float32 bytes; None when Vision gave none. Two shots of the same moment
    sit close together on it, as words alone cannot tell."""
    if np is None:
        return None
    raw = getattr(apple, "fingerprint", lambda *_: None)(path)
    if not raw or len(raw) % 4:
        return None
    vector = np.frombuffer(raw, dtype=np.float32)
    norm = float(np.linalg.norm(vector))
    if not np.isfinite(norm) or norm <= 0:
        return None
    return (vector / norm).astype(np.float32).tobytes()


def apple_search_ready() -> bool:
    """Whether search can run on Apple's own frameworks: Vision to label the
    photographs, Natural Language's sentence vectors to read the question."""
    from .runtime import apple                                   # noqa: PLC0415
    return apple.can("see") and apple.can("embed")


def explicit_line(cfg: Any, engine: Any) -> float:
    """Where the explicit check flags, on *engine*'s scale.

    SigLIP's scores are sigmoid probabilities (``sigmoid_scores``), so its line
    is the household's ``explicit_threshold``; any other engine's own line, or
    CLIP's ``nsfw_threshold``.
    """
    if getattr(engine, "sigmoid_scores", False):
        try:
            return float(cfg.explicit_threshold)
        except (AttributeError, TypeError, ValueError):
            pass
    own = getattr(engine, "nsfw_threshold", None)
    return float(own) if own is not None else float(cfg.nsfw_threshold)


def onnx_search_ready(cfg: Any) -> bool:
    """Whether search should run through the on-device engine: switched on,
    and its model and packages here."""
    from .runtime import enabled                          # noqa: PLC0415
    from .models.search import runner as siglip                          # noqa: PLC0415
    return enabled(cfg) and siglip.ready() is None


# ---------------------------------------------------------------------------
# Factory + semantic search
# ---------------------------------------------------------------------------

_engine_lock = threading.Lock()
_engine: Engine | None = None


def build_engine(cfg: Any, force: bool = False) -> Engine:
    """Return the process-wide engine, loading it lazily and at most once."""
    global _engine
    with _engine_lock:
        if _engine is not None and not force:
            return _engine
        if _engine is not None:
            close = getattr(_engine, "close", None)
            if close is not None:
                close()                     # an engine's model host goes with it

        choice = (cfg.ai_engine or "auto").lower()
        if not cfg.ai_enabled or choice == "off":
            _engine = Engine()
            return _engine

        # "auto" means what the hardware tier says (server/tiers.py): the
        # image model on a Full machine, the light engine on a Basic one —
        # a 2 GB box would otherwise spend its start trying to load torch
        # and fail slowly. Saying "clip" outright still tries it anywhere.
        if choice == "auto":
            choice = getattr(cfg, "ai_engine_resolved", None) or "clip"

        if choice == "clip" and onnx_search_ready(cfg):
            # The on-device engine has the same model without PyTorch: it is
            # used whenever it is on and ready, PyTorch installed or not.
            _engine = OnnxEngine(cfg)
            log.info("image model ready: %s in the on-device AI engine", _engine.model_id)
            return _engine

        if choice in ("clip", "apple") and apple_search_ready():
            # Apple's own frameworks: Vision labels, Natural Language reads the
            # question. Nothing to download, nothing that Python 3.15 cannot
            # run, and the Neural Engine does the looking.
            _engine = AppleSearchEngine()
            log.info("image model ready: %s on Apple's own frameworks", _engine.model_id)
            return _engine

        if choice == "clip":
            try:
                _engine = ClipEngine(*clip_choice(cfg),
                                     gpu=bool(getattr(cfg, "ai_gpu", True)))
                log.info("image model ready: %s on %s", _engine.model_id, _engine.device)
                return _engine
            except Exception as exc:  # noqa: BLE001
                # A warning with the reason, not a line on a console nobody is
                # watching: on the light engine, searching by description finds
                # nothing, and "auto" used to blame a missing torch even when
                # torch was there and the model file itself would not load.
                log.warning("the image model could not be loaded, so search by "
                            "description is off (the light engine is in use): %s",
                            exc)

        _engine = LightEngine()
        return _engine


#: How a model loaded from a weights file prepares photographs, where
#: open_clip's defaults (CLIP's) are wrong for it: as open_clip's own
#: pretrained tag for that model says (open_clip/pretrained.py ``_slpcfg``).
LOCAL_PREPARATION: dict[str, dict[str, Any]] = {
    "ViT-B-16-SigLIP2": {"image_mean": (0.5, 0.5, 0.5), "image_std": (0.5, 0.5, 0.5),
                         "image_interpolation": "bicubic", "image_resize_mode": "squash"},
}
#: SigLIP 2's label in the model id. Until 2.0 the PyTorch engine prepared
#: SigLIP 2's photographs as CLIP's ("webli"); vectors made since are not
#: comparable with those, so a library indexed then is indexed once more.
SIGLIP2_LABEL = "webli-squash"


def clip_choice(cfg: Any) -> tuple[Any, ...]:
    """The CLIP-family model to load: ``(name, pretrained, device, tokenizer_dir, label)``.

    ``clip_model = "auto"`` (the default) uses SigLIP 2 when it has been
    downloaded (Admin → AI models, or tools/setup_ai_models.py), and the
    smaller ViT-B-32 otherwise. Any other value is used as given.
    """
    if (cfg.clip_model or "auto") != "auto":
        return cfg.clip_model, cfg.clip_pretrained, None, None, None
    from .media import model_catalog  # noqa: PLC0415
    if model_catalog.installed("siglip2") and not model_catalog.missing_packages("siglip2"):
        folder = model_catalog.models_root() / "siglip2"
        return ("ViT-B-16-SigLIP2", str(folder / "open_clip_model.safetensors"), None,
                str(folder), SIGLIP2_LABEL)
    if (made_by := index_search_model(cfg)).startswith("ViT-B-16-SigLIP2"):
        # An index brought from a computer that had SigLIP 2, to one that
        # has not downloaded it. ViT-B-32 here would throw every vector away
        # and tag the whole library again with the weaker model: the light
        # engine instead, with the vectors kept for when SigLIP 2 is here.
        raise RuntimeError(
            f"the search vectors in this index were made by {made_by}, which is not "
            "downloaded on this computer; they are kept, and search by description "
            "comes back once SigLIP 2 is downloaded (AI models page)")
    return "ViT-B-32", cfg.clip_pretrained or "laion2b_s34b_b79k", None, None, None


def index_search_model(cfg: Any) -> str:
    """The model the index's search vectors were made by, as the scanner
    noted it (``ai_model_id``), or "" for none or no index yet. Read once,
    while the engine is chosen, from a connection of its own."""
    import sqlite3  # noqa: PLC0415
    path = getattr(cfg, "db_path", None)
    if not path or not Path(path).is_file():
        return ""
    try:
        with contextlib.closing(sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro",
                                                uri=True, timeout=5)) as conn:
            row = conn.execute("SELECT value FROM meta WHERE key='ai_model_id'").fetchone()
    except sqlite3.Error:
        return ""
    return str(row[0] or "") if row else ""


def get_engine() -> Engine | None:
    return _engine


class _ThresholdedEngine:
    """Binds the configured thresholds to :meth:`ClipEngine.analyse`."""

    def __init__(self, engine: Engine, cfg: Any) -> None:
        self._engine = engine
        self._cfg = cfg

    def __getattr__(self, item: str) -> Any:
        return getattr(self._engine, item)

    @property
    def reads_ahead(self) -> bool:
        return isinstance(self._engine, (ClipEngine, OnnxEngine)) and self._engine.reads_ahead

    def analyse(self, paths: Sequence[Path], prepared: list | None = None) -> list[dict[str, Any]]:
        if isinstance(self._engine, (ClipEngine, OnnxEngine)):
            return self._engine.analyse(
                paths,
                tag_threshold=(self._engine.tag_threshold
                               if self._engine.tag_threshold is not None
                               else self._cfg.tag_threshold),
                max_tags=self._cfg.max_tags,
                prepared=prepared,
            )
        return self._engine.analyse(paths)


def bind(engine: Engine, cfg: Any) -> Any:
    return _ThresholdedEngine(engine, cfg)


def _matrix(ids: Sequence[int], blobs, dim: int):
    """One float32 view over the vectors, whatever shape they arrive in.

    `blobs` is either the contiguous block :func:`db.embedding_store` holds — in
    which case this copies nothing at all — or a list of separate vectors, which
    is what the older callers and the tests pass.
    """
    buffer = blobs if isinstance(blobs, (bytes, bytearray, memoryview)) \
        else b"".join(blobs)
    return np.frombuffer(buffer, dtype="float32").reshape(len(ids), dim)


def _top(scores, k: int):
    """Positions of the *k* highest scores, best first.

    ``argsort`` orders every score to keep a few hundred; at a million photos
    that is most of a search's time. ``argpartition`` finds the top *k* in one
    linear pass, and only those few are sorted. Ties may come back in a
    different order than a full sort would give; the scores are the same.
    """
    k = int(k)
    if k <= 0:
        return scores[:0].astype(np.int64)
    if k >= scores.shape[0]:
        return np.argsort(-scores)
    part = np.argpartition(-scores, k - 1)[:k]
    return part[np.argsort(-scores[part])]


def semantic_search(query_vector, ids: Sequence[int], blobs,
                    dim: int, top_k: int = 500, min_score: float = 0.15,
                    rows: Sequence[int] | None = None) -> list[tuple[int, float]]:
    """Cosine-rank stored embeddings against a query vector.

    `rows` narrows the answer to the positions a viewer is allowed to see. The
    multiply still runs across the whole matrix — it is one pass of arithmetic
    over memory that is already here, and far cheaper than assembling a second
    matrix per viewer — and only the scores that count are gathered afterwards.
    """
    if np is None or query_vector is None or not ids:
        return []
    matrix = _matrix(ids, blobs, dim)
    scores = matrix @ np.asarray(query_vector, dtype="float32")

    if rows is None:
        order = _top(scores, top_k)
        return [(int(ids[i]), float(scores[i])) for i in order
                if float(scores[i]) >= min_score]

    picked = np.asarray(rows, dtype=np.int64)
    if not picked.size:
        return []
    mine = scores[picked]
    order = _top(mine, top_k)
    return [(int(ids[picked[i]]), float(mine[i])) for i in order
            if float(mine[i]) >= min_score]


def similar_to(vector_blob: bytes, ids: Sequence[int], blobs: Sequence[bytes],
               dim: int, top_k: int = 60) -> list[tuple[int, float]]:
    """Nearest neighbours of one asset's embedding."""
    if np is None or not ids:
        return []
    query = np.frombuffer(vector_blob, dtype="float32")
    matrix = _matrix(ids, blobs, dim)
    scores = matrix @ query
    order = _top(scores, top_k + 1)
    return [(int(ids[i]), float(scores[i])) for i in order]
