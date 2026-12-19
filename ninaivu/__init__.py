"""Ninaivu — the family media library.

Ninaivu runs as **two applications in one process**, on two ports:

``80`` — the *home* app
    What the household sees. Opens on a profile picker: tap your face to come
    in (with a PIN only if the admin set one), or browse as a guest. Nothing
    administrative is even routed here — an admin endpoint on this port is a
    404, not a 403, so the family app has no attack surface for it at all.
    80 is the default because it's the standard HTTP port, so an mDNS name
    (``http://ninaivu.local``) needs no port typed after it; it steps up to
    the next free port if 80 is already taken.

``3000`` — the *admin console*
    A separate, purpose-built management interface behind an admin login.
    People and profiles, folder visibility, library and scan controls, an
    activity log, the **Archive** tab — the consolidation engine that sweeps
    old drives, cards and backup folders into one hash-verified
    ``YYYY/MM/DD`` archive, which the library can then be pointed at — and the
    **Cloud** tab, a one-way backup of the library into a single folder in a
    Google Drive account, which never reads anything back.

Both share one config, one index and one session table, so a change made in
the console shows up on the home app immediately.
"""

from __future__ import annotations
from .words import refusal, said

import functools
import logging
import mimetypes
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Any

# Before anything imports Pillow's text layout: the portable builds carry the
# FriBiDi it needs for Tamil, and it must be found the first time it is looked for.
from .utils import fribidi as _fribidi
_fribidi.make_ready()

from flask import Flask, Response, g, jsonify, request

from .server.config import Config
from .scan_plan import ScanPlanning
from . import extensions

__version__ = "6.0.0"
APP_NAME = "Ninaivu"
TAGLINE = "Your family's media, at home."
#: Who holds the copyright, shown in About and the console. The licence stays
#: MIT (see LICENSE): naming the holder does not take any freedom away.
COPYRIGHT_HOLDER = "Jagadeesh Rajendran"
COPYRIGHT = f"© 2026 {COPYRIGHT_HOLDER}"
LICENCE = "MIT"


def about() -> dict[str, str]:
    """Name, version, copyright and licence, for any page or API that shows them."""
    return {"name": APP_NAME, "version": __version__,
            "copyright": COPYRIGHT, "licence": LICENCE}

#: Which face an app is wearing.
FACE_HOME = "home"
FACE_ADMIN = "admin"

#: How long the parts of a stop asked after its budget was spent are waited
#: for, together, before any is named as not having stopped. Short: they are
#: the ones that stop in a moment; a part still busy after its own share of
#: the budget is named at once, and the stop keeps to its budget.
LATE_STOP_GRACE = 1.0
# A part given less of the stop's budget than this, and still stopping, waits
# with the late ones instead of being named at once: on Windows a join can
# return a few milliseconds early, and the next part was left a sliver of
# budget no part could stop in.
FAIR_STOP_SHARE = 0.2

__all__ = [
    "create_app", "create_home_app", "create_admin_app", "build_services",
    "Config", "APP_NAME", "TAGLINE", "FACE_HOME", "FACE_ADMIN", "__version__",
    "COPYRIGHT_HOLDER", "COPYRIGHT", "LICENCE", "about",
]


class _VisionOnceLoaded:
    """The image model, for an import picked up before the model has loaded.

    Start-up carries an interrupted import on straight away rather than after
    the model, which can take minutes. The import asks the model about a
    borderline folder only now and then, and the first time it does this waits
    for the model; with no model, the question fails and is answered "no
    opinion", exactly as a run without the model would answer it.
    """

    def __init__(self, services: "Services", ready: threading.Event) -> None:
        self._services = services
        self._ready = ready

    def _engine(self) -> Any:
        self._ready.wait()
        engine = self._services._ai_mod.get_engine()
        if not callable(getattr(engine, "embed_images", None)):
            raise RuntimeError("the image model is not available")
        return engine

    @property
    def unavailable(self) -> bool:
        """Loaded, and there is no image model: nothing worth asking."""
        if not self._ready.is_set():
            return False
        engine = self._services._ai_mod.get_engine()
        return not callable(getattr(engine, "embed_images", None))

    def embed_images(self, images: Any) -> Any:
        return self._engine().embed_images(images)

    def embed_texts(self, texts: Any) -> Any:
        return self._engine().embed_texts(texts)

    @property
    def model_id(self) -> str:
        return str(getattr(self._engine(), "model_id", "") or "")


class Services(ScanPlanning):
    """Everything both apps share: config, scanner and AI engine."""

    def __init__(self, cfg: Config) -> None:
        from . import ai as ai_mod
        from . import archive
        from .archive.guardian import ArchiveGuardian
        from .archive.scanner import is_scanning
        from .media.scanner import Scanner
        from .server import auth
        from .storage import db
        from .utils import logs, PowerPolicy

        cfg.ensure_dirs()
        # Before anything else that might have something to say.
        logs.configure(cfg.state_dir, debug=cfg.debug)
        # A database found damaged while Ninaivu runs is checked and repaired
        # at the next start, before anything opens it (storage/index_check.py).
        from .storage import index_check                            # noqa: PLC0415
        index_check.watch(cfg.state_dir)
        from .utils.files import open_file_limit                    # noqa: PLC0415
        limit = open_file_limit()
        if limit is not None:
            logging.getLogger(__name__).info(
                "open files: up to %s%s", f"{limit[1]:,}",
                f" (raised from {limit[0]:,})" if limit[1] != limit[0] else "")
        from .utils import redact                                   # noqa: PLC0415
        redact.hide_settings(cfg)
        self.cfg = cfg
        # Which kind of computer this is, and so what "auto" means below. The
        # models folder first: whether the search model is here is part of it.
        from .media import model_catalog                            # noqa: PLC0415
        model_catalog.configure(cfg.ai_models_dir or None)
        from .server import tiers                                   # noqa: PLC0415
        self.tier = tiers.current(cfg)
        tiers.apply(cfg, self.tier["tier"])
        logging.getLogger(__name__).info("hardware tier: %s (%s)", self.tier["tier"], self.tier["why"])
        # How hard to work this computer: everything at its best, sized from
        # its cores, memory and drives (server/tuning.py).
        from .server import tuning                                  # noqa: PLC0415
        try:
            tuning.apply(cfg)
        except Exception:                                           # noqa: BLE001
            logging.getLogger(__name__).warning(
                "tuning could not be measured; keeping the default numbers", exc_info=True)
        conn = db.init_db(cfg.db_path)
        auth.init_auth_schema(conn)
        # An index brought from another computer keeps its faces' model.
        from .media.faceindex import follow_the_index               # noqa: PLC0415
        if followed := follow_the_index(cfg, conn):
            logging.getLogger(__name__).info(
                "faces are found with %s, the model this index's faces were made by", followed)
        # The change journal: what changed in the library and when, written
        # by triggers that are there only while it is switched on.
        from .storage import journal                                # noqa: PLC0415
        journal.switch(conn, journal.enabled(cfg))

        # The archive engine keeps its own database — the record of every file
        # it has copied and verified. Point it at Ninaivu's state directory so
        # that record lives with everything else Ninaivu owns, and survives
        # reinstalling the application.
        archive.configure(cfg.state_dir, cfg.min_media_bytes,
                          cfg.import_voice_audio_only, cfg.import_copy_workers)
        archive.database.init_db()

        from .storage import BackupKeeper                 # noqa: PLC0415
        self.backups = BackupKeeper(cfg)

        # Reads what Windows already records about failing drives, which until
        # now somebody had to find in the event log by hand. See
        # ninaivu/storage/disk_health.py.
        from .storage.disk_health import DiskWatch        # noqa: PLC0415
        self.disks = DiskWatch(cfg, lambda: db.connect(cfg.db_path),
                               notify=self._tell_somebody)

        # A library drive plugged back in while Ninaivu runs is watched and
        # read again, and one mounted at a new place is noticed, without a
        # restart. See ninaivu/storage/library_drives.py.
        # Not on the Pi, which serves the Mac's library as it is handed over.
        from .storage import library_id                    # noqa: PLC0415
        from .storage.library_drives import LibraryDrives  # noqa: PLC0415
        self.library_drives = LibraryDrives(
            cfg, self._library_back,
            notice_moves=library_id.notice_moves)

        # The one part of Ninaivu that speaks first. Everything else here is
        # about keeping photographs; this sends one back. Off unless the
        # household asks for it — see ninaivu/utils/digest.py.
        from .utils.digest import DigestKeeper             # noqa: PLC0415
        self.digest = DigestKeeper(
            cfg,
            connect=lambda: db.connect(cfg.db_path),
            roots=lambda: cfg.library_roots,
        )

        # Every AI model in one folder — the search and editing models, the
        # face detector and recogniser, the orientation model. They used to be
        # split between `.ai-models` and the state directory, which meant
        # moving Ninaivu to another machine left half of them behind and the
        # household re-downloaded gigabytes to get face grouping back.
        from .media import model_catalog, orientnet, straighten
        model_catalog.configure(cfg.ai_models_dir or None)
        models = model_catalog.models_root()
        self._gather_models(models)
        orientnet.configure(models, getattr(cfg, "ai_image_device", None))
        straighten.init_schema(conn)

        # Downloaded models are found through absolute paths in settings.json,
        # which point at where Ninaivu *was* after it moves to another folder or
        # machine. Repaired here, on every start, so a model that is on disk is
        # a model that works. Never fatal: the gallery does not need it.
        try:
            if repaired := model_catalog.ensure_settings():
                logging.getLogger(__name__).info(
                    "pointed %s back at where their models are", ", ".join(repaired))
        except Exception:                                   # noqa: BLE001
            logging.getLogger(__name__).exception("could not check model settings")

        # The record of what has gone to the cloud lives in the same database
        # as the index, so a backup of Ninaivu's state directory carries both.
        # Losing one without the other is what causes a library to be uploaded
        # twice, so they are deliberately not separable.
        from .cloud import service as cloud_service, store as cloud_store
        cloud_store.init_schema(conn)
        from .media import phone_backup, phone_keys
        phone_backup.init_schema(conn)
        phone_keys.init_schema(conn)
        self._app_configs = []
        from .server.workload import Workload
        #: The household's claim on the machine: which background work waits
        #: while people use the app, and when it may run flat out.
        self.workload = Workload(cfg)
        self.cloud = cloud_service.CloudService(
            cfg, connect_db=lambda: db.connect(cfg.db_path), idle=self._cloud_idle,
            hold=lambda: self.workload.hold("upload"))

        self.scanner = Scanner(cfg)
        # A restore writes into the library: the indexer stands down while it
        # does, and indexes what came back afterwards.
        self.cloud.scanner = self.scanner
        # And what a scan finds goes into a running backup's queue then, not
        # when everything owed before it has gone.
        self.scanner.add_listener(self._scan_found)
        # Proves the cloud backup restores, a few files a week. See
        # ninaivu/cloud/restore_test.py.
        from .cloud.restore_test import RestoreTester          # noqa: PLC0415
        self.restore_tests = RestoreTester(
            cfg, self.cloud, connect_db=lambda: db.connect(cfg.db_path),
            notify=self._tell_somebody, hold=lambda: self.workload.hold("upload"))
        # The index itself, in Drive, so a lost computer loses nothing but
        # time. See ninaivu/cloud/index_copy.py.
        from .cloud.index_copy import IndexCopy                 # noqa: PLC0415
        self.index_copy = IndexCopy(
            cfg, self.cloud, connect_db=lambda: db.connect(cfg.db_path),
            hold=lambda: self.workload.hold("upload"))
        # A second, plain copy of the library on another disk. See
        # ninaivu/storage/mirror.py.
        from .storage.mirror import Mirror                      # noqa: PLC0415
        self.mirror = Mirror(cfg, lambda: db.connect(cfg.db_path),
                             hold=lambda: self.workload.hold("upload"))
        self.mirror.scanner = self.scanner
        self.mirror.notify = self._tell_somebody
        # An encrypted copy away from home. See ninaivu/cloud/offsite.py.
        from .cloud.offsite import Offsite                      # noqa: PLC0415
        self.offsite = Offsite(cfg, lambda: db.connect(cfg.db_path),
                               hold=lambda: self.workload.hold("upload"))
        self.offsite.notify = self._tell_somebody
        # One button that restores a few photographs from every copy and
        # holds them to the library's fingerprints. See ninaivu/copies/drill.py.
        from .copies.drill import BackupDrill                   # noqa: PLC0415
        self.backup_drill = BackupDrill(
            cfg, connect_db=lambda: db.connect(cfg.db_path), mirror=self.mirror,
            offsite=self.offsite, cloud=self.cloud,
            backups=self.backups, restore_tests=self.restore_tests,
            hold=lambda: self.workload.hold("upload"), notify=self._tell_somebody)
        # Damaged files put back from a copy that matches, and the storage
        # check on a schedule. See ninaivu/storage/repair.py.
        from .storage.repair import Repairer                    # noqa: PLC0415
        from .api import admin_api as _admin_api                # noqa: PLC0415
        self.repairer = Repairer(
            cfg, lambda: db.connect(cfg.db_path), mirror=self.mirror, cloud=self.cloud,
            scanner=self.scanner,
            start_check=lambda on_done=None: _admin_api.start_scrubber_job(
                cfg.db_path, scanner=self.scanner, notify=self._tell_somebody,
                on_done=on_done),
            check_running=_admin_api.scrubber_running,
            notify=self._tell_somebody, workload=self.workload)
        # Every check of this library hands what it found to repair when it
        # ends, however it was started: a check carried on after a restart
        # (_resume_the_jobs) or started from the Storage page used to end
        # without it, so damage it found waited a week for the next one.
        _admin_api.after_every_check(cfg.db_path, self.repairer.after_check)
        # XMP sidecars beside the photographs, so the household's work is
        # readable by other programs too. See ninaivu/storage/xmp.py.
        from .storage.xmp import XmpWriter                      # noqa: PLC0415
        self.xmp = XmpWriter(cfg, lambda: db.connect(cfg.db_path),
                             hold=lambda: self.workload.hold("upload"))
        # And reading back the sidecars of photographs new here, written by
        # another Ninaivu (storage/xmp_read.py): their names, albums and stars.
        from .storage.xmp_read import XmpReader                 # noqa: PLC0415
        self.xmp_reader = XmpReader(cfg, lambda: db.connect(cfg.db_path),
                                    confirm=self._confirm_face)
        # The family archive: the library on a USB drive, readable with a
        # browser alone. See ninaivu/storage/keepsake.py.
        from .storage.keepsake import Keepsake                  # noqa: PLC0415
        self.keepsake = Keepsake(cfg, lambda: db.connect(cfg.db_path),
                                 hold=lambda: self.workload.hold("upload"))
        # Google Photos, iCloud and WhatsApp exports, brought into the library.
        from .storage.importer import Importer                  # noqa: PLC0415
        # Held as indexing is (only while somebody watches a video): it was
        # held as an upload, so an import started at two in the afternoon in
        # overnight mode copied nothing until eleven at night, and somebody
        # browsing from outside paused a copy that uses no internet at all.
        self.importer = Importer(cfg, lambda: db.connect(cfg.db_path),
                                 scanner=self.scanner,
                                 hold=lambda: self.workload.hold("index"))
        # "Is everything safe?", asked of every one of the above at once.
        from .server.safety import Safety                        # noqa: PLC0415
        self.safety = Safety(self)
        # And what happened over the last week, for the administrator who
        # looks once a week (server/health_week.py).
        from .server.health_week import HealthWeek                # noqa: PLC0415
        self.health_week = HealthWeek(self, notify=self._tell_somebody)
        self.scanner.workload = self.workload
        self.straightener = straighten.Straightener(cfg, self.scanner,
                                                    hold=self.workload.catchup_hold)
        # The heavy work started once a day while the computer is idle, when
        # that is switched on (daily_catchup). See ninaivu/server/catchup.py.
        from .server.catchup import DailyCatchUp                  # noqa: PLC0415
        self.catchup = DailyCatchUp(cfg, self.workload, self.scanner, self.straightener,
                                    owed=self._roots_owing_analysis)
        # The on-device AI engine (ninaivu/runtime): a model host process,
        # started only when something asks it for a capability, and the voice
        # stories written down by it while the engine is switched on.
        from .runtime.transcriber import Transcriber              # noqa: PLC0415
        self._model_host = None
        self._model_host_lock = threading.Lock()
        # A second host for what somebody is waiting on (a search spoken
        # aloud, colour for a photograph): it never queues behind a long
        # story being written down or a night of descriptions.
        self._quick_host = None
        self.transcriber = Transcriber(cfg, lambda: db.connect(cfg.db_path),
                                       host=self.model_host,
                                       hold=self.analysis_hold)
        # And a description of every photograph, from the same host.
        from .runtime.describer import Describer                  # noqa: PLC0415
        self.describer = Describer(cfg, lambda: db.connect(cfg.db_path),
                                   host=self.model_host,
                                   hold=self.analysis_hold)
        # The best frame of each burst, by Apple's Vision on the Mac
        # (media/best_shot.py); nothing elsewhere.
        from .media.best_shot import BestShot                    # noqa: PLC0415
        self.best_shot = BestShot(cfg, lambda: db.connect(cfg.db_path),
                                  hold=self.analysis_hold)
        # The moments inside long videos, by the gallery's picture-search
        # model, while video_moments is on (features/video_moments/media.py).
        from .features.video_moments.media import MomentFinder             # noqa: PLC0415
        self.moment_finder = MomentFinder(cfg, lambda: db.connect(cfg.db_path),
                                          engine=lambda: self.engine,
                                          hold=self.analysis_hold)
        # The video frames kept for what was said in videos, a feature the
        # household asked to be gone (October 2026), go with its words
        # (storage/db.py drops those).
        shutil.rmtree(Path(cfg.thumbs_dir) / "words", ignore_errors=True)
        # One album for the televisions at home, over DLNA; off unless an
        # administrator chooses one. See ninaivu/server/tv_album.py.
        from .server.tv_album import TvAlbum                     # noqa: PLC0415
        self.tv_album = TvAlbum(cfg, lambda: db.connect(cfg.db_path))
        self.power = PowerPolicy()
        self.guardian = ArchiveGuardian(is_scanning)
        # One supervisor for the background loops (server/supervisor.py),
        # handed to each keeper that has moved onto it.
        from .server.supervisor import Supervisor                 # noqa: PLC0415
        self.supervisor = Supervisor(self.scanner)
        for keeper in (self.digest, self.library_drives, self.index_copy, self.restore_tests,
                       self.health_week, self.backup_drill):
            keeper.supervisor = self.supervisor
        # The backups, the drive watch and the archive guardian.
        for keeper in (self.backups, self.disks, self.guardian):
            keeper.supervisor = self.supervisor
        # The second copy, the off-site copy, the sidecars and the catch-up.
        for keeper in (self.mirror, self.offsite, self.xmp, self.xmp_reader, self.catchup):
            keeper.supervisor = self.supervisor
        # The schedule of the nightly storage check.
        self.repairer.supervisor = self.supervisor
        # The AI passes: descriptions, voice stories and moments in videos.
        for keeper in (self.describer, self.transcriber, self.moment_finder, self.best_shot):
            keeper.supervisor = self.supervisor
        self.engine = None
        self._ai_mod = ai_mod
        self._started = False

    def analysis_hold(self) -> str | None:
        """Why the AI passes (descriptions, voice stories, moments in videos)
        wait right now, or None: the household's workload, then a scan of the
        library, which goes first (decided 9 November 2026).

        They wait for the scan rather than make it wait (no ``cpu`` claim on
        the supervisor): a night of descriptions would otherwise keep the
        day's new photographs out of the gallery until morning. They look
        again every few seconds, so they carry on as soon as it is done."""
        why = self.workload.hold("analysis")
        if why:
            return why
        if self.scanner.running:
            return said("new photographs are being added first")
        return None

    def model_host(self):
        """The on-device engine's model host, made on first use (runtime/host.py).

        Made, not started: its process starts at the first call and leaves
        when it has been idle a while.
        """
        with self._model_host_lock:
            if self._model_host is None:
                from .runtime import ModelHost, host_setup        # noqa: PLC0415
                self._model_host = ModelHost(host_setup(self.cfg))
            return self._model_host

    def quick_host(self):
        """The model host for answers a person is waiting for: a search
        spoken aloud, colour for one photograph (models/colour/runner.py). Its own
        process, so it is never behind the background's long calls; it
        leaves sooner when idle, as what it holds is asked for in bursts."""
        with self._model_host_lock:
            if self._quick_host is None:
                from .runtime import ModelHost, host_setup        # noqa: PLC0415
                from .runtime.host import QUICK_IDLE_SECONDS      # noqa: PLC0415
                setup = host_setup(self.cfg)
                # A person is waiting: the whole of the tuning, not half.
                from .utils import resources                      # noqa: PLC0415
                setup.update(threads=max(1, resources.compute_threads()),
                             idle_seconds=QUICK_IDLE_SECONDS)
                self._quick_host = ModelHost(setup)
            return self._quick_host

    def close_model_host(self) -> None:
        """Stop the model hosts now; a story being written down stays owed.
        The next call makes a new one."""
        with self._model_host_lock:
            hosts = (self._model_host, self._quick_host)
            self._model_host = self._quick_host = None
        for host in hosts:
            if host is not None:
                host.close()

    def _scan_found(self, payload: dict) -> None:
        # "indexed" as soon as a folder's new files are in, "done" once they
        # have been checked for screenshots, which holds pictures back till then.
        if (payload.get("phase") in ("indexed", "done")
                and (payload.get("added") or payload.get("updated"))):
            self.cloud.library_changed()
        # Sidecars another Ninaivu wrote, beside photographs new here.
        reader = getattr(self, "xmp_reader", None)
        if (reader is not None and payload.get("phase") == "done"
                and payload.get("added")):
            reader.wake()
        # The on-device engine describes what the scan brought in.
        describer = getattr(self, "describer", None)
        if (describer is not None and payload.get("phase") == "done"
                and (payload.get("added") or payload.get("updated"))):
            describer.wake()
        finder = getattr(self, "moment_finder", None)
        if (finder is not None and payload.get("phase") == "done"
                and (payload.get("added") or payload.get("updated"))):
            finder.wake()
        best = getattr(self, "best_shot", None)
        if (best is not None and payload.get("phase") == "done"
                and (payload.get("added") or payload.get("updated"))):
            best.wake()
        # Once the scan has settled: look for sideways photographs among what
        # it indexed, if the household has left that switch on (the default).
        # The survey holds the indexer aside while it runs, so it is started
        # after "done" rather than during, and never while a scan is running.
        straightener = getattr(self, "straightener", None)
        if (straightener is not None and payload.get("phase") == "done"
                and (payload.get("added") or payload.get("updated"))):
            cfg = self.cfg
            roots = cfg.libraries or ([cfg.active_root] if cfg.active_root else [])
            try:
                straightener.after_scan([str(r) for r in roots])
            except Exception:                                      # noqa: BLE001
                logging.getLogger(__name__).debug("the straightening survey did not start",
                                                  exc_info=True)

    def _file_phone_backups(self, conn, user_id: int) -> None:
        """File a person's staged phone backups, the indexer stood down once,
        as the family app does when a phone has finished (api_phone_backup)."""
        from .api import api_phone_backup                       # noqa: PLC0415
        api_phone_backup._file(conn, self.cfg, self.scanner, user_id, user_id)  # noqa: SLF001

    def _confirm_face(self, conn, face_id: int, person_id: int) -> None:
        """A face named from a sidecar: confirmed as a person here would, with
        the person's likeness rebuilt when the face models are loaded."""
        indexer = getattr(self.scanner, "_faces", None)
        if indexer is not None:
            indexer.confirm(conn, face_id, person_id)
        else:
            from .storage import db                                 # noqa: PLC0415
            db.set_face_person(conn, face_id, person_id, source="confirmed", confidence=1.0)

    def _tell_somebody(self, event: str, summary: str, detail: str) -> None:
        """A notification, if the household has set somewhere to send one."""
        from .utils import notify                                  # noqa: PLC0415

        try:
            notify.from_config(self.cfg).send(event, summary, detail)
        except Exception:                                          # noqa: BLE001
            logging.getLogger(__name__).debug("could not report %s", event,
                                              exc_info=True)

    def _cloud_idle(self) -> bool:
        """May the upload take its larger, idle-time chunks right now?

        Only when the household is not using the app (see workload.py) and no
        other background job wants the disk — except at night in overnight
        mode, which is the time set aside for exactly this.
        """
        from .server.activity import other_work_active
        from .server.workload import OVERNIGHT
        workload = self.workload
        if not workload.boost("upload"):
            return False
        if workload.upload_full_speed():
            return True
        if workload.mode == OVERNIGHT and workload.is_night():
            return True
        return not any(other_work_active(self, config)
                       for config in (self._app_configs or [None]))

    #: The folder the face and orientation models used to live in, inside the
    #: state directory. Anything still there is moved into the shared model
    #: folder once, on start-up.
    OLD_MODELS_FOLDER = "models"

    def _gather_models(self, models: Path) -> None:
        """Bring models left in the state directory in with the rest.

        A household that has been running Ninaivu for a while has the face
        detector, the recogniser and the orientation model in
        ``<state>/models`` and everything else in ``.ai-models``. Left split,
        the promise this change makes — copy three things and Ninaivu works on
        the new machine — would be false for exactly the people who have been
        using it longest.

        Moved rather than copied, and never fatal: a model that cannot be
        moved is re-downloaded, which is slow but not wrong.
        """
        old = Path(self.cfg.state_dir) / self.OLD_MODELS_FOLDER
        log = logging.getLogger(__name__)
        try:
            if not old.is_dir() or old.resolve() == Path(models).resolve():
                return
            found = [path for path in old.iterdir() if path.is_file()]
        except OSError:
            return
        if not found:
            return
        moved = []
        for path in found:
            target = Path(models) / path.name
            try:
                if target.exists():
                    path.unlink()           # already here; the copy is spare
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(path), str(target))
                moved.append(path.name)
            except OSError as exc:
                log.warning("could not move %s in with the other models: %s",
                            path.name, exc)
        if moved:
            log.info("moved %s into %s, so every model is in one folder",
                     ", ".join(sorted(moved)), models)
        try:
            old.rmdir()                     # only when nothing is left in it
        except OSError:
            pass

    #: What the retired display copies, smaller-videos trial and video
    #: compression of earlier versions left in the state folder.
    OLD_FOLDERS = ("display", "video-trial")
    OLD_FILES = ("mugil-display.db", "video-trial.db", "compress-queue.json")

    def _clear_old_copies(self) -> None:
        """Remove what earlier versions' smaller copies left in the state
        folder: nothing shows or makes them any more. Never stops the start,
        and never touches the library."""
        import shutil                                           # noqa: PLC0415
        base = Path(self.cfg.state_dir)
        try:
            for name in self.OLD_FOLDERS:
                if (base / name).is_dir():
                    shutil.rmtree(base / name, ignore_errors=True)
            for name in self.OLD_FILES:
                for path in (base / name, base / (name + "-wal"), base / (name + "-shm")):
                    if path.is_file():
                        path.unlink(missing_ok=True)
        except Exception:                                       # noqa: BLE001
            logging.getLogger(__name__).debug("the old smaller copies were left as they are",
                                              exc_info=True)

    def _clear_compress_leftovers(self) -> None:
        """Half-written compressed videos an earlier version left beside the
        library's videos, often gigabytes each, removed once
        (video_damage.clear_compress_leftovers). Nothing makes one any more."""
        try:
            from .media import video_damage                     # noqa: PLC0415
            from .storage import db                             # noqa: PLC0415
            video_damage.clear_compress_leftovers(db.connect(self.cfg.db_path))
        except Exception:                                       # noqa: BLE001
            logging.getLogger(__name__).exception(
                "could not clear half-written compressed videos")

    def _prepare_new_files_folder(self) -> None:
        """Set up the new-files folder now if a library folder is read-only.

        A library folder that is connected but cannot be written — an NTFS
        drive on a Mac — sends new files to the new-files folder
        (ninaivu/storage/new_files.py). Made at start-up, not at the first save,
        so it is in the library folders and on the Performance page from the
        beginning, and the first scan includes it. A drive that is not plugged
        in is not read-only, only away, and a writable library needs nothing.
        """
        from .storage import new_files

        for root in list(self.cfg.roots):
            if Path(root).is_dir() and not new_files.writable(root):
                try:
                    new_files.destination(self.cfg, root)
                except OSError as exc:
                    logging.getLogger(__name__).warning(
                        "%s is read-only and no folder for new files could be made: %s",
                        root, exc)

    def start(self, rescan: bool = False) -> None:
        """Load the AI engine off the request path, then start the first scan.

        ``rescan`` forces a full re-index. It is sequenced inside boot because
        the engine may take minutes to become ready (a first-run model
        download): a rescan that starts earlier indexes the whole library
        without embeddings, and later incremental scans never repair that.
        """
        if self._started:
            return
        self._started = True
        self._prepare_new_files_folder()
        self.power.start()
        self.guardian.start()
        self.backups.start()
        self.digest.start()
        self.disks.start()
        self.health_week.start()
        self.library_drives.start()
        self.restore_tests.start()
        self.backup_drill.keep()
        self.index_copy.start()
        self.mirror.keep()
        self._clear_old_copies()
        self.repairer.keep()
        self.offsite.keep()
        self.xmp.keep()
        # Started here, with the other timers, not where the services are
        # built: services built and never started (as much of the test suite
        # does) started a timer nothing stopped, and each one kept its whole
        # app alive (#392: the Basic tier ran out of its 2 GB).
        self.xmp_reader.schedule()
        self.transcriber.keep()
        self.describer.keep()
        self.moment_finder.keep()
        self.best_shot.keep()
        self.catchup.keep()
        # Before any page can ask after them: a film or book still marked
        # "being made" with nothing making it is shown as failed.
        self._carry_on_the_makers()
        if self.tv_album.album_id:
            # On its own thread: finding this computer's addresses and the
            # remote-access ranges can take a moment, and start-up waits for
            # nothing it does not need.
            threading.Thread(target=self.tv_album.start, name="tv-album-start",
                             daemon=True).start()

        # Said before anything slow, so a page opened during start-up shows the
        # import that is about to carry on instead of nothing at all.
        from .archive import scanner as archive_scanner      # noqa: PLC0415
        archive_scanner.announce_resume()
        model_ready = threading.Event()

        def boot() -> None:
            # Large files wait for an administrator's approval before they go
            # to the cloud: hold what is already queued, before any upload
            # starts. First thing on this thread, ahead of the cloud backup
            # carried on below (_resume_jobs), and no longer on the thread
            # that goes on to open the ports: on a large queue it is a walk of
            # every row, and the pages did not answer until it was done. Every
            # other way an upload starts (CloudService.start) applies it too.
            try:
                self.cloud.apply_approvals()
            except Exception:                               # noqa: BLE001
                logging.getLogger(__name__).exception(
                    "could not hold large files for approval")
            # Before the model, which can take minutes to load: an interrupted
            # import carries on now and asks the model about borderline folders
            # only once it is there, exactly as Start would. Before the library
            # scan too: a consolidation takes the disk, and a scan asked for
            # while it runs is queued rather than started and then stood down a
            # moment later.
            self._resume_archive(vision=_VisionOnceLoaded(self, model_ready))
            self._sweep_the_bin()
            self._tidy_records()
            self._clear_compress_leftovers()
            # The scan, the folder watchers and the interrupted jobs before the
            # model too. They waited for it, and on a Pi it can take a minute
            # to load (a first start downloads it): new photographs were not
            # noticed and an interrupted backup or storage check sat idle, with
            # nothing on the screen saying why. The scan waits for the model
            # itself, only where it needs it (Scanner.model_ready).
            self.scanner.model_ready = model_ready
            self._scan_the_libraries(rescan)
            self._resume_jobs(downloads=False)
            try:
                engine = self._ai_mod.build_engine(self.cfg)
                bound = self._ai_mod.bind(engine, self.cfg)
                self.engine = bound
                self.scanner.ai = bound
                # The moments inside videos waited for a model to read them.
                self.moment_finder.wake()
            finally:
                model_ready.set()
            if self.cfg.hide_screens:
                # Now, not at the end of a scan's indexing, which on a large
                # library is hours of the gallery still showing what was
                # already known to be a screenshot. Only items that have a
                # name or a vector are judged, so it does not wait on the scan.
                try:
                    self.scanner.apply_screen_rule()
                except Exception:                           # noqa: BLE001
                    logging.getLogger(__name__).exception(
                        "could not hide screenshots and documents")
            # Model downloads after the model has loaded, as before, so a
            # download never races the load of the model it replaces.
            self._resume_jobs(jobs=False)
            self._warm_the_pages_the_gallery_asks_for()

        # Kept, so whoever must know start-up is over (the tests, before they
        # stop the scan it may start) can wait for it.
        self._keep_the_bin_swept()
        # The copies ledger filled from the engines' records, by the
        # supervisor, never under a page's read (ninaivu/copies/).
        from . import copies                                     # noqa: PLC0415
        self.supervisor.add(copies.fill_job(self))
        self.boot_thread = threading.Thread(target=boot, name="ninaivu-boot", daemon=True)
        self.boot_thread.start()

    def _warm_the_pages_the_gallery_asks_for(self) -> None:
        """Read the columns the first page load will need, off its path.

        Every query the gallery opens with is fast once the pages it touches
        are in the operating system's cache and slow before that, and the
        cost is the *size* of the column rather than the number of rows. The
        sidebar counts read 358 MB of vectors to count them until an index
        fixed that; the tag cloud still reads 12 MB of JSON, which on a cold
        cache was four and a half seconds of somebody looking at a page that
        had not drawn yet.

        Doing it here rather than caching the answers is deliberate: a cache
        has to be invalidated, and a wrong tag cloud is a worse failure than
        a slow one. This makes the first real request find what it needs
        already in memory, and is wrong about nothing.

        Never fatal, and last in the boot sequence — this is a courtesy, and
        it must not delay anything that matters.
        """
        from .storage import db                              # noqa: PLC0415

        log = logging.getLogger(__name__)
        roots = self.cfg.library_roots
        if not roots:
            return
        started = time.time()
        try:
            conn = db.connect(self.cfg.db_path)
            db.library_stats(conn, roots)
            # The tag/year/folder lists are kept per visibility (what a guest,
            # a family member and an administrator may see differ), so each is
            # worked out here: warming only the family's left an
            # administrator's first sign-in reading every row's tags itself.
            for visibility in (1, 2, 0):
                db.facets(conn, roots, max_visibility=visibility)
        except Exception:                                    # noqa: BLE001
            log.debug("could not warm the gallery's first page", exc_info=True)
            return
        log.info("read the gallery's opening queries in %.1fs, so the first "
                 "page does not have to", time.time() - started)
        self._warm_search(conn)
        self._warm_festival_days(conn, roots)

    def _warm_festival_days(self, conn, roots) -> None:
        """Work out the festival days of every year the library has photographs
        of. Each is the moon's and the sun's places found by search, about a
        second for a library spanning thirty years, and it was the first
        visit to Festivals that waited for it. Kept for the life of the
        process (media/festival_calendar.days), so nothing is held that the
        first visit would not have held anyway."""
        if not getattr(self.cfg, "festival_albums", False):
            return
        from .media import festival_calendar                 # noqa: PLC0415
        from .storage import db                              # noqa: PLC0415
        try:
            years = [int(y["year"]) for y in db.picture_years(conn, roots, max_visibility=2)
                     if 1826 <= int(y["year"]) <= 2200]
            for year in years:
                for key in festival_calendar.FESTIVALS:
                    festival_calendar.days(key, year)
        except Exception:                                    # noqa: BLE001
            logging.getLogger(__name__).debug("could not work out the festival days",
                                              exc_info=True)

    def _warm_search(self, conn) -> None:
        """Load the photographs' vectors for searching by description.

        The first search after a start read all of them from the index: 197,015
        vectors, 4.5 s of somebody waiting on a search that takes 10 ms once
        they are in memory, where they stay. They are loaded here instead, off
        every request's path. Nothing is held that the first search would not
        have held anyway.
        """
        from .storage import db                              # noqa: PLC0415

        if not self.cfg.ai_enabled:
            return
        started = time.time()
        try:
            ids, _, _, _ = db.embedding_store(conn)
        except Exception:                                    # noqa: BLE001
            logging.getLogger(__name__).debug("could not load the search vectors",
                                              exc_info=True)
            return
        if ids:
            logging.getLogger(__name__).info(
                "loaded %s photographs' search vectors in %.1fs, so the first "
                "search does not have to", f"{len(ids):,}", time.time() - started)

    def _resume_jobs(self, *, jobs: bool = True, downloads: bool = True) -> None:
        """Carry on the long jobs somebody started and nobody stopped.

        Each writes itself down when it starts and crosses itself off when it
        finishes or is stopped (storage/resume.py); a shutdown does neither,
        so what is still written down is exactly what a restart interrupted.
        The library scan and the archive have their own records and are
        picked up before this.
        """
        from .storage import db, resume                          # noqa: PLC0415

        log = logging.getLogger(__name__)
        conn = db.connect(self.cfg.db_path)
        try:
            wanted = resume.wanted(conn)
        except Exception:                                        # noqa: BLE001
            log.exception("could not read which jobs to carry on")
            wanted = {}

        def attempt(what: str, action, interrupted: bool = True) -> None:
            try:
                action()
                if interrupted:
                    log.info("%s was running when Ninaivu stopped; it has been "
                             "carried on", what)
                else:
                    log.info("%s started, as set to at start-up", what)
            except Exception:                                    # noqa: BLE001
                log.exception("could not carry on %s", what)

        if jobs:
            self._resume_the_jobs(wanted, conn, attempt)
        if downloads:
            self._resume_the_downloads(wanted, conn, attempt)

    def _resume_the_jobs(self, wanted, conn, attempt) -> None:
        from .api import admin_api                               # noqa: PLC0415
        from .cloud import service as cloud_service              # noqa: PLC0415
        from .media import straighten                            # noqa: PLC0415
        from .storage import resume                              # noqa: PLC0415

        # A cloud upload somebody started, or every start when they asked for
        # that. Starting an upload of a whole library just because the server
        # restarted is not a decision software gets to make on somebody's
        # broadband — carrying on one they started is not that.
        if self.cfg.cloud_enabled and (self.cfg.cloud_autostart
                                       or cloud_service.RESUME_NAME in wanted):
            attempt("the cloud backup", self.cloud.start,
                    interrupted=cloud_service.RESUME_NAME in wanted)
        elif cloud_service.RESUME_NAME in wanted:
            resume.done(conn, cloud_service.RESUME_NAME)   # switched off since

        job = wanted.get(straighten.RESUME_NAME)
        if job and job.get("job") == "survey":
            roots = self.cfg.libraries or ([self.cfg.active_root]
                                           if self.cfg.active_root else [])
            survey = functools.partial(
                self.straightener.survey, roots, limit=job.get("limit") or None,
                rescan=False, auto_apply=bool(job.get("auto_apply")),
                since=float(job.get("since") or 0) or None,
                governed=bool(job.get("governed")),
                # Only the new photographs, when that is what it was looking at.
                **({"added_since": float(job["added_since"])}
                   if job.get("added_since") is not None else {}))
            attempt("the straightening survey",
                    lambda: self._once_the_model_is_ready(survey))
        elif job and job.get("job") == "apply":
            attempt("straightening", lambda: self.straightener.apply(
                [int(i) for i in job.get("ids") or []] or None,
                float(job.get("min_confidence") or 0.0),
                batch=int(job["batch"]) if job.get("batch") else None))
        elif job and job.get("job") == "undo" and job.get("batch"):
            # Putting a batch back, cut short: what is still turned of it.
            attempt("putting straightened photographs back",
                    lambda: self.straightener.undo_in_background(int(job["batch"])))

        job = wanted.get(self.importer.RESUME_NAME)
        if job and job.get("folder") and job.get("root"):
            if Path(job["folder"]).is_dir():
                attempt("the import", lambda: self.importer.start(
                    job["folder"], job["root"], job.get("user_id")))
            else:
                # A drive not plugged in yet: tried again at the next start.
                logging.getLogger(__name__).info(
                    "the import from %s carries on once that folder is there",
                    job["folder"])
        elif job is not None:
            resume.done(conn, self.importer.RESUME_NAME)

        if admin_api.SCRUBBER_RESUME in wanted:
            after = int(wanted[admin_api.SCRUBBER_RESUME].get("after_id") or 0)
            attempt("the storage check",
                    lambda: admin_api.start_scrubber_job(self.cfg.db_path, after,
                                                         scanner=self.scanner,
                                                         notify=self._tell_somebody))

    def _carry_on_the_makers(self) -> None:
        """Make again the memory film and photo book a restart cut short.

        Each wrote down what it is made from when it started; stopping
        Ninaivu ends it without crossing that off. Every feature that makes
        something this way answers the ``carry_on`` hook (ninaivu/features).
        Never on the Pi, which only serves a copy.
        """
        from . import features                                   # noqa: PLC0415
        from .storage import db, resume                          # noqa: PLC0415

        log = logging.getLogger(__name__)
        try:
            wanted = resume.wanted(db.connect(self.cfg.db_path))
        except Exception:                                        # noqa: BLE001
            log.exception("could not read which films and books to carry on")
            return
        for feature, carry_on in features.hooked("carry_on"):
            what = feature.noun or feature.title
            try:
                for made in carry_on(wanted, db_path=self.cfg.db_path,
                                     state_dir=self.cfg.state_dir):
                    log.info("%s %s was being made when Ninaivu stopped; it is "
                             "being made again", what, made)
            except Exception:                                    # noqa: BLE001
                log.exception("could not carry on the %s", what)

    #: How long a job carried on after a restart waits for the image model.
    MODEL_WAIT_SECONDS = 600.0

    def _once_the_model_is_ready(self, job) -> None:
        """Run *job* once the image model start-up loads is there.

        A survey carried on after a restart asks whether it can run beside
        the scan (straighten.room_beside_the_scan), and the answer turns on
        the image model being on a graphics processor. Asked before the model
        had loaded, it was always no: the survey held the start-up scan down
        for the whole of itself, on the very machines with room for both, and
        the library was walked again from the start afterwards.
        """
        ready = getattr(self.scanner, "model_ready", None)
        if ready is None or ready.is_set():
            job()
            return

        def wait() -> None:
            ready.wait(self.MODEL_WAIT_SECONDS)
            if getattr(self.scanner, "closed", False):
                return
            try:
                job()
            except Exception:                                # noqa: BLE001
                logging.getLogger(__name__).exception(
                    "could not carry on the straightening survey")

        threading.Thread(target=wait, name="ninaivu-after-the-model", daemon=True).start()

    def _resume_the_downloads(self, wanted, conn, attempt) -> None:
        from .api import ai_models_api                           # noqa: PLC0415
        from .media import model_catalog                         # noqa: PLC0415
        from .storage import resume                              # noqa: PLC0415

        queued: list[str] = []
        for name, args in wanted.items():
            if not name.startswith(ai_models_api.MODEL_RESUME_PREFIX):
                continue
            model_id = str(args.get("model_id") or name.split(":", 1)[1])
            if model_id not in model_catalog.MODELS or model_catalog.installed(model_id):
                resume.done(conn, name)
                continue
            if args.get("queued") and not args.get("force"):
                # Part of "Download all needed models": one after another
                # again, as they were asked for, not all at once.
                queued.append(model_id)
                continue
            # Whether it was a plain download or a "download again": a
            # forced fetch interrupted half way must carry on being forced,
            # or it would step over the very file it was replacing.
            again = bool(args.get("force"))
            attempt(f"the {model_id} model download",
                    lambda m=model_id, f=again: ai_models_api.start_model_download(
                        self.cfg.db_path, m, force=f))
        if queued:
            attempt("the needed model downloads",
                    lambda: ai_models_api.queue_model_downloads(self.cfg.db_path, queued))

    #: How long start-up keeps trying to pick up an interrupted archive job
    #: whose folders are not there yet — a network share still reconnecting, a
    #: USB disk still mounting after a reboot.
    ARCHIVE_RESUME_ATTEMPTS = 20
    ARCHIVE_RESUME_WAIT = 30.0

    def _resume_archive(self, vision: Any = None) -> None:
        """Carry on with a consolidation or audit Ninaivu stopped in the middle of.

        Stopping Ninaivu pauses the job so it ends cleanly, and nothing used to
        start it again: after a restart the archive sat idle until somebody
        noticed and pressed Start. It was started on purpose and has not
        finished, so it carries on, the same way Start would carry it on, and
        comes back paused if somebody had paused it.
        """
        from .archive import scanner as archive_scanner      # noqa: PLC0415
        log = logging.getLogger(__name__)

        def attempt() -> bool:
            """One try. True when there is nothing more to try."""
            from .api.archive_api import YIELD_LABELS, _yield_the_disk  # noqa: PLC0415
            model = vision
            if model is None:
                engine = self._ai_mod.get_engine()
                model = engine if callable(getattr(engine, "embed_images", None)) else None
            job, problems = archive_scanner.resume_interrupted(vision=model)
            if job is None:
                return True
            if problems:
                log.info("the interrupted archive job %s cannot start yet: %s",
                         job["id"], "; ".join(problems))
                return False
            _yield_the_disk(self.scanner,
                            YIELD_LABELS.get(job["mode"], "an archive job is running"),
                            self.power)
            log.info("archive job %s was running when Ninaivu stopped; it has "
                     "been picked up again", job["id"])
            return True

        def keep_trying() -> None:
            for _ in range(self.ARCHIVE_RESUME_ATTEMPTS):
                time.sleep(self.ARCHIVE_RESUME_WAIT)
                if archive_scanner.resume_pending() is None:
                    return          # Stop or Start was pressed meanwhile
                try:
                    if attempt():
                        return
                except Exception:                            # noqa: BLE001
                    log.exception("could not resume the archive job")
                    archive_scanner.forget_resume()
                    return
            archive_scanner.forget_resume()
            log.warning("gave up resuming the interrupted archive job; press "
                        "Start on the Archive page once its folders are back")

        try:
            if attempt():
                return
        except Exception:                                    # noqa: BLE001
            log.exception("could not resume the archive job")
            archive_scanner.forget_resume()
            return
        threading.Thread(target=keep_trying, name="archive-resume",
                         daemon=True).start()

    def _tidy_records(self) -> None:
        """Old sign-in records and archive run logs, past their keeping time
        (backup.tidy_records). Here as well as with the scheduled backups, so
        a household that keeps no backups is tidied too."""
        try:
            from .storage import backup                      # noqa: PLC0415
            backup.tidy_records(self.cfg)
        except Exception:                                    # noqa: BLE001
            logging.getLogger(__name__).exception("could not tidy old records")

    def _keep_the_bin_swept(self) -> None:
        """The bin swept and the records tidied once a day, after start-up's.

        A server that stays up for months never reached start-up again, and
        the bin policy the console showed as in force was never applied.
        """
        from .server.supervisor import INDEX_WRITE, Job, every   # noqa: PLC0415

        def sweep() -> None:
            self._sweep_the_bin()
            self._tidy_records()

        self.supervisor.add(Job("bin-sweep", sweep, every(24 * 3600),
                                claims={INDEX_WRITE},
                                log=logging.getLogger(__name__),
                                failure="could not sweep the recycle bin"))

    def _sweep_the_bin(self) -> None:
        """Erase what the household said it was done with.

        Off unless somebody sets a number of days. It runs at start-up rather
        than on a timer because that is the moment nothing else is happening,
        and a bin a fortnight past its policy is not an emergency. Entries
        whose files were taken out of _deleted by hand go either way.
        """
        days = float(getattr(self.cfg, "bin_erase_after_days", 0) or 0)
        try:
            from .storage import db, recycle             # noqa: PLC0415
            from .media import media

            conn = db.connect(self.cfg.db_path)
            # Whatever was taken out of _deleted by hand goes from the list
            # whether or not the bin empties itself.
            results = [recycle.forget_vanished(conn)]
            if days > 0:
                results.append(recycle.sweep(conn, days))
            for result in results:
                for base in result.get("thumbs", []):
                    try:
                        media.remove_thumbnails(self.cfg.thumbs_dir, base,
                                                self.cfg.thumb_sizes,
                                                self.cfg.thumb_format)
                    except OSError:
                        pass
                recycle.erase_face_crops(conn, self.cfg.state_dir,
                                         result.get("asset_ids", []))
            # What a feature kept beside a photograph that went while Ninaivu
            # was not looking: a letter's reading aloud (ninaivu/features).
            from . import features                       # noqa: PLC0415
            features.call("bin_swept", self.cfg.state_dir, conn)
        except Exception:                                # noqa: BLE001
            logging.getLogger(__name__).exception(
                "could not sweep the recycle bin")

    def _scan_the_libraries(self, rescan: bool = False) -> list[str]:
        """Walk the library folders that need it, and watch all of them.

        Every library folder, not only the one the console has selected: a
        household with a second drive had it neither walked at start-up nor
        watched afterwards, so its new photographs waited for Rescan. Returns
        the folders a scan was started for.
        """
        due = [root for root in self.cfg.libraries
               if rescan or self._scan_worth_it(root)]
        # A folder the last scan read through, moments before the restart,
        # owes only its analysis: that carries on without walking it again.
        analyse = [] if rescan else [root for root in due if self._read_through(root)]
        walk = [root for root in due if root not in analyse]
        # Not worth a walk, but place names, text or faces still owe work a
        # pass left waiting for its turn: that carries on without a walk too.
        owing = [] if rescan else [root for root in self.cfg.libraries
                                   if root not in due and self._passes_owed(root)]
        analyse += owing
        due += owing
        # On a Mac, the drive's own record of what changed while Ninaivu was
        # not running says which folders to read (storage/journal.py); a
        # folder where nothing changed is not walked at all.
        scoped: dict[Path, frozenset[str]] = {}
        if walk and not rescan:
            scoped = self._scoped_by_the_drive(walk)
            walk = [root for root in walk if Path(root) not in scoped]
            # Nothing changed on the drive says nothing about the analysis a
            # stopped scan left. Read as "nothing to do", a restart in the
            # middle of "Analysing with AI" (or faces, text, videos,
            # fingerprints) on a Mac left it stopped until somebody pressed
            # Rescan. It carries on without reading the folder again.
            analyse += [root for root in due
                        if Path(root) in scoped and not scoped[Path(root)]
                        and root not in analyse and self._work_left(root)]
        if walk:
            self.scanner.start(walk, full=rescan)
        reading = {root: folders for root, folders in scoped.items() if folders}
        if reading:
            self.scanner.start(list(reading), scopes=reading)
        if analyse:
            logging.getLogger(__name__).info(
                "carrying on the analysis of %s without reading it again: the "
                "last scan read it through, and only its analysis is owed",
                ", ".join(analyse))
            self.scanner.start(analyse, scopes={Path(root): frozenset() for root in analyse})
        if not (walk or reading or analyse):
            # Nothing to walk — the library was scanned moments before a
            # restart — but still something to watch. Skipping the walk is
            # only safe because a watcher notices whatever arrives next.
            self.scanner.watch()
        return due

    def _library_back(self, roots: list[str]) -> None:
        """Library folders whose drive is plugged in again: watch them afresh
        and read what changed while they were away.

        On a Mac the drive's own record of what changed says which folders to
        read, as at start-up; elsewhere, or when it cannot say, the folder is
        walked, which reads only what is new or changed.
        """
        roots = [root for root in roots if root in self.cfg.libraries]
        if not roots:
            return
        self.scanner.rewatch(roots)
        walk = list(roots)
        scoped = self._scoped_by_the_drive(walk)
        walk = [root for root in walk if Path(root) not in scoped]
        reading = {root: folders for root, folders in scoped.items() if folders}
        if walk:
            self.scanner.start(walk)
        if reading:
            self.scanner.start(list(reading), scopes=reading)

    def stop(self, timeout: float = 20.0) -> list[str]:
        """Bring everything to a stop that can be picked up again.

        Every long-running job in Ninaivu already survives the process being
        killed — the scan checkpoints per file, the archive keeps its progress
        in SQLite and renames whole files into place, the cloud upload holds a
        resumable session. So this is not about preventing loss. It is about
        not *leaving work on the floor*: a job asked to stop writes down where
        it got to and deletes the temporary file it was part-way through,
        where the same job killed mid-write leaves both to be worked out
        again on the next run.

        Each part is asked separately and a part that will not stop is
        reported rather than waited on forever, because a stop that hangs is
        worse than a stop that says what it could not close.
        """
        problems: list[str] = []
        # One budget for the whole stop. Each part waits for its own thread
        # with its own limit, and one after another those came to minutes —
        # longer than a service manager waits before it kills the process.
        # Each part is still asked in turn; once the budget is spent, the rest
        # are asked without being waited for, and whatever had not finished is
        # named rather than reported as stopped.
        deadline = time.monotonic() + max(0.0, float(timeout))
        # Parts asked once the budget was spent. Joined for no time at all,
        # each was named as "still stopping" a moment after it was asked:
        # a scan that took the whole budget had every part after it reported
        # stuck, twenty lines of it, though they stop in milliseconds. They
        # are given a short wait together at the end instead.
        late: list[tuple[str, threading.Thread, list[BaseException]]] = []

        def attempt(what: str, action) -> None:
            failed: list[BaseException] = []

            def run() -> None:
                try:
                    action()
                except Exception as exc:                    # noqa: BLE001
                    failed.append(exc)

            worker = threading.Thread(target=run, name="ninaivu-stop-part", daemon=True)
            worker.start()
            left = deadline - time.monotonic()
            worker.join(max(0.0, left))
            if worker.is_alive():
                if left >= FAIR_STOP_SHARE:
                    # It had its share of the budget, and is still going.
                    problems.append(f"{what}: still stopping after {timeout:g} seconds")
                else:
                    late.append((what, worker, failed))
            elif failed:
                problems.append(f"{what}: {failed[0]}")

        def settle_late() -> None:
            last = time.monotonic() + LATE_STOP_GRACE
            for what, worker, failed in late:
                worker.join(max(0.0, last - time.monotonic()))
                if worker.is_alive():
                    problems.append(f"{what}: still stopping after {timeout:g} seconds")
                elif failed:
                    problems.append(f"{what}: {failed[0]}")
            late.clear()

        # The scan first, and joined: it is the one holding the database open
        # for writing, so letting it finish the file it is on is what makes
        # the index consistent at the moment the process ends.
        # Closed, not only stopped: every job stopped after it lets go of its
        # hold on the indexer, and each let-go used to start the scan it had
        # queued — a new scan and new watchers while the process was ending.
        # Before the scan, so it cannot start one while the scan is stopping.
        if getattr(self, "catchup", None) is not None:
            attempt("the daily catch-up", functools.partial(self.catchup.stop, join=True))
        # A film or book being made is ended without being recorded as
        # failed, so the next start makes it again (the stand_down hook).
        from . import features                                   # noqa: PLC0415
        features.call("stand_down")
        attempt("the library scan", lambda: (self.scanner.close()
                                             if hasattr(self.scanner, "close")
                                             else self.scanner.stop(join=True)))
        attempt("the straightening pass",
                lambda: self.straightener.stop(join=True))
        # A filing the phone inbox had waiting (api/api_webdav.py): what it
        # would have filed stays in the review queue, and is filed with the
        # next file the phone sends.
        attempt("the phone inbox", _cancel_phone_inbox)
        # Paused, not stopped. Pausing keeps the resumable upload session and
        # records the file as still waiting; stopping would count an orderly
        # shutdown as a failed attempt, and five quiet nights of that turns a
        # large video into a file that has "failed" too often to retry.
        attempt("the cloud backup", self.cloud.pause)
        attempt("the restore from Google Drive", self.cloud.restore_stop)
        attempt("the archive run", self._pause_archive)
        attempt("the archive guardian", self.guardian.stop)
        attempt("the index backup", self.backups.stop)
        attempt("the weekly photograph", self.digest.stop)
        attempt("the drive watch", self.disks.stop)
        attempt("the library drives", self.library_drives.stop)
        attempt("the test restore", self.restore_tests.stop)
        if getattr(self, "backup_drill", None) is not None:
            attempt("the backup drill", self.backup_drill.stop)
        attempt("the copy of the index", self.index_copy.stop)
        if getattr(self, "tv_album", None) is not None:
            attempt("the TV album", self.tv_album.close)
        for name, label in (("mirror", "the second copy"), ("offsite", "the off-site copy"),
                            ("repairer", "the repair"), ("xmp", "the sidecars"),
                            ("xmp_reader", "reading the sidecars"),
                            ("keepsake", "the family archive"), ("importer", "the import")):
            part = getattr(self, name, None)
            if part is not None:
                attempt(label, functools.partial(part.stop, join=True))
        if getattr(self, "transcriber", None) is not None:
            attempt("writing down voice stories",
                    functools.partial(self.transcriber.stop, join=True))
        if getattr(self, "describer", None) is not None:
            attempt("describing photographs",
                    functools.partial(self.describer.stop, join=True))
        if getattr(self, "moment_finder", None) is not None:
            attempt("finding moments in videos",
                    functools.partial(self.moment_finder.stop, join=True))
        if getattr(self, "best_shot", None) is not None:
            attempt("judging burst frames",
                    functools.partial(self.best_shot.stop, join=True))
        if (getattr(self, "_model_host", None) is not None
                or getattr(self, "_quick_host", None) is not None):
            attempt("the AI model host", self.close_model_host)
        engine = getattr(self, "engine", None)
        if engine is not None and callable(getattr(engine, "close", None)):
            # The on-device engine's search model has a host of its own.
            attempt("the search model host", engine.close)
        if getattr(self, "supervisor", None) is not None:
            # Whatever is left on it (the daily bin sweep), within what is
            # left of the budget; the keepers above stopped their own jobs.
            def stop_the_rest() -> None:
                left = self.supervisor.stop(timeout=max(0.0, deadline - time.monotonic()))
                if left:
                    raise RuntimeError("still running: " + ", ".join(left))

            attempt("the background jobs", stop_the_rest)
        attempt("the power policy", self.power.stop)
        settle_late()
        # Its stop waits only so long for the file in hand; a scan still
        # running after that has not stopped, whatever the call returned.
        if (getattr(self.scanner, "running", False)
                and not any(p.startswith("the library scan") for p in problems)):
            problems.append("the library scan: still running")
        for problem in problems:
            logging.getLogger(__name__).warning("did not stop cleanly: %s", problem)
        return problems

    @staticmethod
    def _pause_archive() -> None:
        from .archive import scanner as archive_scanner

        if archive_scanner.is_scanning():
            archive_scanner.pause_scan()


def build_services(cfg: Config | None = None, **overrides: Any) -> Services:
    return Services(cfg or Config.load(**overrides))


# ---------------------------------------------------------------------------

def _remote_access(services: Services):
    """The household's remote-access provider, resolved once a minute at most:
    it may look for Tailscale's command and read a saved name."""
    from .server import remote                            # noqa: PLC0415
    cached = getattr(services, "_remote", None)
    now = time.monotonic()
    if cached is None or now - cached[0] > 60:
        cached = (now, remote.resolve(services.cfg))
        services._remote = cached
    return cached[1]


#: The types the app's own static files must be served with, whatever the
#: host says. On Windows ``mimetypes`` reads the registry, which can map .js
#: and .mjs to text/plain; with ``nosniff`` set, a browser then refuses the
#: scripts, and a module script is refused whatever the header says.
_STATIC_TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css"}


def _base_app(services: Services, face: str, template: str) -> Flask:
    from .server import auth
    from .server import workload as workload_mod
    from .storage import db

    from .server.config import VIDEO_TYPES

    # Videos too: what a guest or a share link is sent is decided by the type,
    # and a host that guessed .3gp as sound or .mts as nothing sent the
    # original, the place it was filmed in it.
    for extension, mime in {**VIDEO_TYPES, **_STATIC_TYPES}.items():
        mimetypes.add_type(mime, extension)
    cfg = services.cfg
    # Gallery and console can each own video conversions; check both.
    app = Flask(
        __name__,
        static_folder="static",
        template_folder="templates",
        static_url_path="/static",
    )
    services._app_configs.append(app.config)
    app.config.update(
        MV_CONFIG=cfg,
        MV_SERVICES=services,
        MV_SCANNER=services.scanner,
        MV_STRAIGHTEN=services.straightener,
        MV_POWER=services.power,
        MV_GUARDIAN=services.guardian,
        MV_BACKUPS=services.backups,
        APP_NAME=APP_NAME,
        NINAIVU_FACE=face,
        NINAIVU_TEMPLATE=template,
        JSON_SORT_KEYS=False,
        # Both of the next two were set unconditionally, which is a debug
        # posture: every render stats the template, every asset is fetched
        # again. The bug they were fixing was real — a cached script running
        # against fresh markup throws and takes every control wired after it
        # down — but the fix for that is the version stamp on the asset URLs
        # below, not turning caching off for the household for ever.
        SEND_FILE_MAX_AGE_DEFAULT=0 if cfg.debug else 31536000,
        # Templates are compiled once and cached by default, while the CSS and
        # JavaScript beside them are served with no-cache and update on the
        # next reload. That split is worse than either choice on its own: after
        # editing a page the browser runs the new script against the old
        # markup, and a handler bound to an element that does not exist yet
        # throws and takes every control wired after it down with it. The stat
        # per render costs nothing next to reading and hashing photographs.
        TEMPLATES_AUTO_RELOAD=cfg.debug,
        # Applies to every request body, /api/upload included -- 8 MiB was
        # fine for JSON API calls but silently rejected any real photo and
        # every video, since nothing on this route ever raised it.
        # Configurable so an admin can size it to what their household shoots.
        MAX_CONTENT_LENGTH=cfg.max_upload_mb * 1024 * 1024,
    )

    # Behind a reverse proxy every request arrives from 127.0.0.1 over plain
    # HTTP, whatever the household actually connected to. Both configs Ninaivu
    # ships set X-Forwarded-For and X-Forwarded-Proto faithfully; this is what
    # makes the application read them, and it is deliberately opt-in — see
    # Config.trusted_proxies for why trusting them unasked would be worse than
    # not trusting them at all.
    # And read only from a connection that comes from a proxy: this computer,
    # or an address the household listed (server/hosts.py). From anywhere else
    # those headers are whatever the caller wanted them to be.
    hops = int(getattr(cfg, "trusted_proxies", 0) or 0)
    if hops > 0:
        from .server import hosts as hosts_mod

        app.wsgi_app = hosts_mod.ProxyFromTrustedPeers(
            app.wsgi_app, networks=hosts_mod.trusted_proxy_networks(),
            x_for=hops, x_proto=hops, x_host=hops, x_prefix=0)

    # The engine is loaded asynchronously; the before_request below re-reads
    # it from the services object on every request, so both apps see it the
    # moment it is ready.
    app.config["MV_ENGINE"] = None

    @app.context_processor
    def _asset_versions():
        """`asset(path)` — a static URL that changes when the file does.

        This is what makes long caching safe: the browser may keep
        /static/js/app.js for a year, because editing it produces a different
        URL rather than the same one with different contents.
        """
        import hashlib as _hashlib                   # noqa: PLC0415

        cache: dict[str, str] = app.config.setdefault("MV_ASSET_V", {})
        stamps: dict[str, Any] = app.config.setdefault("MV_ASSET_SEEN", {})

        def asset(path: str) -> str:
            if cfg.debug:
                return f"{path}?v={time.time():.0f}"
            # Looked at again when the file's time or size moves: a page now
            # names every module by its stamp (server/modules.py), and a stamp
            # kept from before a module changed would hand out the old one.
            whole = Path(app.static_folder or "") / path.removeprefix("/static/")
            try:
                st = whole.stat()
                seen = (st.st_mtime_ns, st.st_size)
            except OSError:
                seen = None
            if path not in cache or stamps.get(path) != seen:
                try:
                    digest = _hashlib.sha256(whole.read_bytes()).hexdigest()[:12]
                except OSError:
                    digest = __version__
                cache[path] = digest
                stamps[path] = seen
            return f"{path}?v={cache[path]}"

        # Only the Windows and Linux builds carry the Tamil font file; every
        # other build would ask for it and get a 404 on every page. Looked at per
        # page rather than once, so a font dropped in later is picked up.
        tamil_font = (Path(app.static_folder or "") / "fonts" / "NotoSansTamil.ttf").is_file()

        # `map_tiles` rides along here because the page needs it before any
        # JavaScript runs and there is no inline script to put it in — the
        # policy above forbids one, deliberately.
        from .server.modules import page_modules as _page_modules  # noqa: PLC0415

        def modules(entry: str):
            """The import map and preloads for a page's entry module."""
            return _page_modules(Path(app.static_folder or ""), entry, asset)

        # Which computer this is, for the sample paths in the console's hints
        # (static/js/i18n.js samplePaths): the folders typed there are on it.
        return {"asset": asset, "map_tiles": bool(getattr(cfg, "map_tiles", False)),
                "tamil_font": tamil_font, "about": about(), "modules": modules,
                "host_os": sys.platform}

    @app.after_request
    def _every_refusal_has_a_reason(response):  # noqa: ANN001
        # A route that built its own error body ({"error": ...}, 409) is
        # given the general reason for its status, so every refusal under
        # /api/ carries a stable code (problems.py), whoever wrote it.
        if response.status_code >= 400 and request.path.startswith("/api/"):
            from . import problems                                  # noqa: PLC0415
            return problems.stamp(response)
        return response

    @app.after_request
    def _ranges_sent_by_the_server(response):  # noqa: ANN001
        # A part of a file (a video being played: every request has a Range)
        # came back wrapped by Werkzeug to cut it to the range, which waitress
        # cannot hand to its own sending loop. So the web thread copied the
        # part itself and sat in the write until the player had read it — a
        # paused video held its thread, and six of them (a Raspberry Pi has
        # six) left no thread for anyone's thumbnails. The file is handed
        # back to waitress positioned at the start of the range instead; it
        # stops at the Content-Length, which is the range's.
        body = response.response
        wrapper = request.environ.get("wsgi.file_wrapper")
        if (response.status_code != 206 or not response.direct_passthrough
                or wrapper is None or not isinstance(wrapper, type)):
            return response
        inner = getattr(body, "iterable", None)
        start = getattr(body, "start_byte", None)
        handle = getattr(inner, "file", None)
        if not isinstance(inner, wrapper) or start is None or handle is None:
            return response
        try:
            handle.seek(int(start))
        except (OSError, ValueError):
            return response
        response.response = wrapper(handle, getattr(inner, "block_size", 32768))
        return response

    @app.before_request
    def _count_request():
        # Background refreshes wait for a moment with no page open (server/quiet.py).
        from .server import quiet                                   # noqa: PLC0415
        g.ninaivu_counted = True
        quiet.started()

    @app.teardown_request
    def _uncount_request(exc):  # noqa: ANN001, ARG001
        from .server import quiet                                   # noqa: PLC0415
        if g.pop("ninaivu_counted", False):
            quiet.finished()

    @app.teardown_request
    def _no_transaction_outlives_its_request(exc):  # noqa: ANN001
        # Each web thread keeps its database connection for life. A write
        # that failed (a busy index during a big import, say) left that
        # connection inside its transaction: every later request on the
        # thread read a frozen snapshot of the library, failed every write
        # at once with "database is locked", and held the WAL file from
        # being checkpointed, until a restart.
        db.end_open_transactions(failed=exc is not None)

    @app.before_request
    def _refuse_unknown_hosts():
        """Answer only to names a household uses for its own server.

        The defence against DNS rebinding: see ninaivu/server/hosts.py.
        """
        from .server import hosts                            # noqa: PLC0415
        name = hosts.checked_host(request.headers, request.host, cfg)
        if hosts.allowed(name, cfg):
            return None
        return jsonify({
            **refusal("Ninaivu does not answer to the name {name}. If that is a name you set up "
                      "for it (a tunnel or a reverse proxy), add it to allowed_hosts on Advanced "
                      "settings, or set remote_hostname.", name=f"{name!r}"),
            "status": 421}), 421

    @app.before_request
    def _refuse_the_internet_where_it_does_not_belong():
        """Two doors that stay shut to the internet, whatever else is set up.

        Plain HTTP straight from a public address (a router forwarding a
        port): passwords, PINs, cookies and share links would cross the
        internet readable on the way, so nothing is answered at all.

        The console from the internet: it is where the library is run, and
        the house reaches it from home, over Tailscale or over WireGuard.
        ``console_from_internet`` opens it to a tunnel or proxy on purpose.
        Shutdown answers for itself: 404 to anything not from this computer.
        """
        from .server import remote as _remote                   # noqa: PLC0415
        if getattr(cfg, "tailscale_only", False) and request.path not in ("/healthz", "/readyz") \
                and not _remote.this_mac_or_tailnet(request.remote_addr, headers=request.headers):
            return jsonify({
                "error": ("Ninaivu answers only this Mac and devices on Tailscale. "
                          "Sign this device in to Tailscale, or turn off tailscale_only "
                          "in Remote access settings."),
                "status": 403}), 403
        if _remote.plain_http_from_internet(request):
            return jsonify({
                "error": ("Ninaivu does not answer the internet over plain HTTP: "
                          "passwords and photos would cross it unprotected. Reach "
                          "it with Tailscale, or put HTTPS in front of it."),
                "status": 403}), 403
        if face == FACE_ADMIN and not getattr(cfg, "console_from_internet", False) \
                and request.path not in ("/healthz", "/readyz", "/api/admin/shutdown") \
                and _remote.from_the_internet(cfg, request):
            return jsonify({
                "error": ("The console does not open from the internet. Use it at "
                          "home or over Tailscale, or turn on console_from_internet "
                          "in Advanced settings."),
                "status": 403}), 403
        return None

    @app.before_request
    def _refuse_cross_origin_writes():
        """No state-changing request from a page Ninaivu did not serve.

        The session cookies are SameSite=Lax, which stops a page on another
        *site* — but every port on this machine is the same site, so a page
        served by anything else here (another app, an AI server) could post a
        form to the console and the browser would attach the admin's cookie.
        Endpoints that take no body accepted such a form as readily as the
        console's own fetch. The browser says where a request came from; a
        write that came from anywhere but this origin is refused.

        Requests carrying neither header are mostly not from a browser page
        (scripts, stop.bat, the test client) and have no ambient cookie to
        abuse. Mostly: an engine from before fetch metadata — Firefox before
        70, some embedded WebViews — posts a cross-origin *form* with the
        cookie attached and no Origin named. What such a form can carry is a
        multipart or urlencoded body, never ``application/json``, so the JSON
        routes are already out of its reach (api/_body.py reads nothing
        else); the routes that take a file — an upload, an avatar, a voice
        story, an edited copy, a piece of a phone backup — are not. For those,
        a headerless request that carries a body has to say it came from a
        script: ``X-Requested-With``, which the family app's and console's
        fetch helpers send. A form cannot set a header of its own, and a
        cross-origin script that tries is stopped by the preflight the header
        provokes, which this app never answers. A request with no body at all
        is left as it was, so a bare ``POST /api/scan/stop`` from a script
        still works.
        """
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return None
        site = request.headers.get("Sec-Fetch-Site")
        if site is not None:
            if site in ("same-origin", "none"):
                return None
            return jsonify({"error": "Cross-origin request refused.",
                            "status": 403}), 403
        origin = request.headers.get("Origin")
        if not origin:
            carries_body = bool(request.content_length) or "chunked" in (
                request.headers.get("Transfer-Encoding") or "").lower()
            if request.is_json or not carries_body \
                    or request.headers.get("X-Requested-With"):
                return None
            # The phone inbox is spoken to by sync apps, which send neither
            # header and a body with every PUT and PROPFIND, and it signs in
            # with a phone key on each request, never a cookie: there is no
            # ambient credential for a form to borrow, and a form cannot send
            # its methods. Refused here, every real sync app was told 403,
            # which it takes as "never send this again".
            if request.path == "/dav" or request.path.startswith("/dav/"):
                return None
            return jsonify({"error": "Cross-origin request refused.",
                            "status": 403}), 403
        from urllib.parse import urlsplit
        # Compared by host and port only: behind a TLS-terminating proxy the
        # scheme the app sees is not the one the browser used.
        allowed = {request.host.lower()}
        # The forwarded name only when a proxy is known to be there: without
        # one, any client can write that header.
        if int(getattr(cfg, "trusted_proxies", 0) or 0) > 0:
            allowed.update(h.strip().lower() for h in
                           request.headers.get("X-Forwarded-Host", "").split(",") if h.strip())
        if origin != "null" and urlsplit(origin).netloc.lower() in allowed:
            return None
        return jsonify({"error": "Cross-origin request refused.", "status": 403}), 403

    @app.before_request
    def _identify():
        app.config["MV_ENGINE"] = services.engine
        workload = getattr(services, "workload", None)
        if face != FACE_ADMIN and workload is not None:
            # Somebody using the family app. The console is not counted: an
            # administrator watching a scan is not a household to make way for.
            workload.noticed(request.path,
                             ranged=bool(request.headers.get("Range")),
                             background=workload_mod.background_request(
                                 request.path, request.headers, request.args))
        # Away from home — Tailscale, a tunnel, a proxy: whatever is sent goes
        # up the house's internet connection, so the viewer is given a viewing
        # copy rather than a camera's whole file (api.asset_json).
        g.away = workload_mod.from_outside(
            request.remote_addr, request.headers,
            int(getattr(cfg, "trusted_proxies", 0) or 0),
            outside_networks=_remote_access(services).outside_networks)
        if workload is not None and request.path.startswith(workload_mod._MEDIA) and g.away:
            # Family app or console: either way, its answers go up the house's
            # internet connection, and the backup makes way (workload.py).
            workload.noticed_outside(request.path)
        g.face = face
        conn = db.connect(cfg.db_path)
        if face != FACE_ADMIN and (request.path == "/dav" or request.path.startswith("/dav/")):
            # The phone inbox signs in with a phone key, never a cookie, and
            # has no screen to lock (api/api_webdav.py).
            from .api import api_webdav                          # noqa: PLC0415
            return api_webdav.identify(conn, cfg)
        g.user = auth.load_user(conn, face)

        # Locked for inactivity: still signed in, so what the page is doing
        # carries on, but nothing else is answered until it is unlocked. See
        # the screen lock in server/auth.py.
        g.locked = False
        lock_after = max(0, int(getattr(cfg, "lock_after_minutes", 0) or 0)) * 60
        if g.user.id and lock_after:
            lock = auth.lock_state(conn, g.get("session_token", ""), lock_after)
            if lock and lock["locked"]:
                g.locked = True
                if not auth.open_while_locked(request.path, request.method):
                    return jsonify({
                        "error": "Ninaivu is locked. Unlock it to carry on.",
                        "locked": True,
                        "status": 423,
                    }), 423

        if face == FACE_ADMIN:
            # The console is staff-only: anonymous callers get the login page
            # and nothing else.
            path = request.path
            open_paths = (
                path == "/"
                or path.startswith("/static/")
                or path.startswith("/api/auth/")
                or path == "/healthz"
                or path == "/readyz"
                or path == "/ninaivu-ca.crt"
                or path == "/cert"
                or path == "/manifest.webmanifest"
                or path == "/sw.js"
                # Stopping the server, asked for by a script on this machine.
                # It has no session to offer and no password to type; it
                # proves itself with the token from the run file instead, and
                # the route refuses anything not coming from loopback and
                # answers 404 rather than 403 to everything else. See
                # admin_api.shutdown.
                or path == "/api/admin/shutdown"
                # What Shortcuts and Siri ask, through the App Intents in the
                # app's own executable (installers/macos/ninaivu_intents.swift):
                # the same proof, the same 404. See intents_api.
                or path == "/api/admin/intents/backup"
                or path == "/api/admin/intents/day"
                or path == "/api/admin/intents/ask"
                # The Shortcuts the console just made, opened on the phone by
                # their QR code: a 15-minute random name, home network only.
                # See shortcuts_api.
                or path.startswith("/api/shortcuts/")
            )
            if not g.user.is_admin and not open_paths:
                return jsonify({
                    "error": "Administrator sign-in required.",
                    "status": 401,
                }), 401
            return None

        # A session that was ended (signed out everywhere, the profile turned
        # off) while this browser held its cookie: with open browsing the
        # requests went on as nobody's and answered 200 with nothing in them,
        # so the page showed an empty library instead of asking to sign in
        # again (audit C-56). The cookie goes with the answer.
        path = request.path
        if (g.user.id == 0 and request.cookies.get(auth.cookie_name(face))
                and path.startswith("/api/")
                and path != "/api/me"          # "who am I" answers nobody, as before
                and not path.startswith(("/api/auth/", "/api/share/", "/api/ask/"))):
            ended = jsonify({"error": "Your session has ended. Please sign in again.",
                             "session_ended": True, "status": 401})
            ended.status_code = 401
            auth.clear_session_cookie(ended, face)
            return ended

        # Maintenance: the computer is the administrators' for a while, and
        # the household is told so instead of being shown the gallery
        # (server/workload.py). Administrators carry on as they were.
        down = _maintenance_gate(cfg, g.user, path)
        if down is not None:
            return down

        # Home app: closed library means sign in before anything loads. Through
        # a public tunnel or proxy it is always closed: browsing without
        # signing in is for the house, not for whoever finds the address.
        from .server import remote as _remote_mod                 # noqa: PLC0415
        if g.user.id == 0 and (not cfg.open_browsing
                               or _remote_mod.from_the_internet(cfg, request)):
            path = request.path
            allowed = (
                path == "/"
                or path.startswith("/static/")
                or path.startswith("/api/auth/")
                or path.startswith("/api/share/")
                or path.startswith("/share/")
                # A "who is this?" link (api_ask_family.py), the same kind of
                # door as a share link: the token is the only authority.
                or path.startswith("/api/ask/")
                or path.startswith("/ask/")
                or path == "/sw.js"
                or path == "/healthz"
                or path == "/readyz"
                or path == "/ninaivu-ca.crt"
                or path == "/cert"
                or path == "/manifest.webmanifest"
            )
            if not allowed:
                return jsonify({
                    "error": "This library is private. Please sign in.",
                    "status": 401,
                }), 401
        return None

    @app.after_request
    def _headers(response):  # noqa: ANN001
        # A fingerprinted URL may be kept forever. Nothing else may.
        #
        # The version stamp is what makes long caching safe: editing the file
        # produces a different URL rather than the same one with different
        # contents. So a `?v=` that matches what this process computed is the
        # one case where a year is honest, and it is the only one.
        #
        # Everything else has to revalidate, because the template can only
        # stamp what the template names. Two kinds of asset it never names:
        # the modules the entry point `import`s, and the files the scripts
        # fetch for themselves — `/static/css/leaflet.css` and
        # `/static/data/world.geojson`, both hardcoded in app.js. Those are
        # requested bare, so they can never match a fingerprint, and a
        # year-long default froze them in the browser with no way to shift
        # them: the map drew into a container whose stylesheet was a year old
        # and showed a grey rectangle. Guarding only `/static/js/` here is
        # what let that through.
        #
        # `no-cache` means "revalidate", not "do not store", so an unchanged
        # file still costs a 304 and not a download.
        if request.path.startswith("/static/"):
            asked = request.args.get("v")
            current = app.config.get("MV_ASSET_V", {}).get(request.path)
            if asked and current and asked == current:
                response.headers["Cache-Control"] = \
                    "public, max-age=31536000, immutable"
            else:
                response.headers["Cache-Control"] = "no-cache"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        # HTTPS from here on, for the names that carry a certificate every
        # browser trusts: the public name of a tunnel or proxy, and Tailscale's
        # .ts.net. Never for a name on Ninaivu's own certificate authority —
        # a browser that has not installed it would then have no way past
        # the warning — nor for an address or a .local name.
        if request.is_secure:
            host = (request.host or "").rsplit(":", 1)[0].strip("[]").lower().rstrip(".")
            public = str(getattr(cfg, "remote_hostname", "") or "").strip().lower().rstrip(".")
            if host and (host == public or host.endswith(".ts.net")):
                response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        # Nothing in Ninaivu uses these; saying so means a script that got in
        # some other way cannot ask for them either. The one exception is the
        # family app's own page, which may record a voice story about a
        # photograph (static/js/stories.js) — and the browser still asks the
        # person, when Record is pressed. Only that document: the policy is
        # read from the page, and the console and a share link never record.
        microphone = "(self)" if face == FACE_HOME and request.path == "/" else "()"
        response.headers.setdefault(
            "Permissions-Policy",
            f"camera=(), microphone={microphone}, geolocation=(), payment=()")
        # The tile servers are named here only when the household has asked
        # for tiles. Left in unconditionally, the policy would permit the one
        # request Ninaivu exists to avoid on every installation that never
        # turns the map on — and a Content-Security-Policy is worth more as a
        # statement of what may happen than as a list of what might.
        tiles = (" https://*.tile.openstreetmap.org https://tile.openstreetmap.org"
                 if getattr(cfg, "map_tiles", False) else "")
        # The page's import map, by hash: the one inline script allowed
        # (server/modules.py).
        from .server.modules import csp_hashes as _csp_hashes  # noqa: PLC0415
        from .server.csp import style_src as _csp_style_src  # noqa: PLC0415
        importmap = _csp_hashes()
        response.headers.setdefault(
            "Content-Security-Policy",
            f"default-src 'self'; img-src 'self' data: blob:{tiles}; "
            f"media-src 'self' blob:; {_csp_style_src()}"
            f"script-src 'self'{importmap}; connect-src 'self'{tiles}; font-src 'self' data:; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
        )
        # The same "never in a frame" for the browsers that read the older
        # header and not frame-ancestors — the engines from before fetch
        # metadata that _refuse_cross_origin_writes also has to allow for.
        # A page that could be framed could be clicked through.
        response.headers.setdefault("X-Frame-Options", "DENY")
        # What a request may see depends on who is signed in, so responses
        # must never be reused across sessions by a shared cache.
        if request.path.startswith("/api/"):
            response.headers.setdefault("Vary", "Cookie")
            from .server import date_policy
            if face == FACE_HOME and date_policy.restricted():
                response.headers["Cache-Control"] = "private, no-store"
        _gzip_text(response)
        return response

    @app.before_request
    def _unsuffix_etags():
        # A browser given the gzipped file sends its ETag back with the "-gz"
        # suffix _gzip_text added; the file's own conditional check has to
        # see the bare one, or every revisit is a download instead of a 304.
        given = request.environ.get("HTTP_IF_NONE_MATCH")
        if given and "-gz" in given:
            request.environ["HTTP_IF_NONE_MATCH"] = given.replace('-gz"', '"')
        return None

    return app


#: What the family app still answers during maintenance: the page itself, so
#: it can show the notice; signing in, so an administrator can; and the
#: question of whether it is over.
_MAINTENANCE_OPEN = ("/static/", "/api/auth/")
_MAINTENANCE_OPEN_EXACT = ("/", "/api/me", "/api/maintenance", "/sw.js",
                           "/manifest.webmanifest", "/healthz", "/readyz",
                           "/ninaivu-ca.crt", "/cert", "/favicon.ico")


def _maintenance_gate(cfg, user, path: str):  # noqa: ANN001
    """The family app's answer while Maintenance mode is on, or None to go on.

    Family members and guests get 503 with ``maintenance`` set, which the app
    shows as a downtime notice (static/js/downtime.js); a page other than the
    app's own gets the notice as a page. ``/api/maintenance`` says whether it
    is on, to anyone, so the notice knows when to go."""
    from .server import workload as workload_mod                # noqa: PLC0415
    if path == "/api/maintenance":
        return jsonify(workload_mod.maintenance_snapshot(cfg))
    if not workload_mod.in_maintenance(cfg) or getattr(user, "is_admin", False):
        return None
    if path in _MAINTENANCE_OPEN_EXACT or path.startswith(_MAINTENANCE_OPEN):
        return None
    from .words import said                                     # noqa: PLC0415
    message = said("Ninaivu is down for maintenance. The photographs are safe; the albums come back when it is over.")  # noqa: E501
    if path.startswith("/api/"):
        response = jsonify({"error": message, "maintenance": True, "status": 503})
    else:
        from html import escape                                 # noqa: PLC0415
        from .server.csp import style_attr                      # noqa: PLC0415
        response = Response(
            "<!doctype html><meta charset=utf-8><meta name=viewport "
            "content='width=device-width,initial-scale=1'><title>Ninaivu</title>"
            f"<style{style_attr()}>body{{font:16px system-ui;display:grid;place-items:center;"
            "min-height:90vh;margin:0 16px;text-align:center}</style><body><div><h1>"
            "Down for maintenance</h1><p>" + escape(message) + "</p></div>",
            mimetype="text/html")
    response.status_code = 503
    response.headers["Retry-After"] = "300"
    response.headers["Cache-Control"] = "no-store"
    return response


from .server.compress import gzip_text as _gzip_text  # noqa: E402,F401 - the old name


def _cancel_phone_inbox() -> None:
    from .api import api_webdav                              # noqa: PLC0415
    api_webdav.cancel_pending()


def _declared(app: Flask, face: str) -> None:
    """Refuse to serve a route that does not say who may call it
    (server/routes.py: the route manifest)."""
    from .server import routes                                   # noqa: PLC0415
    routes.check(app, face)


def _register(app: Flask, blueprints) -> None:
    """Register *blueprints* on *app*, every feature's routes with them, and
    the gate that answers 404 for those of a feature switched off right now
    (ninaivu/features ``gate``): switched on in the console, it is there at
    once."""
    from . import features                                       # noqa: PLC0415
    for blueprint in blueprints:
        app.register_blueprint(blueprint)
    features.gate(app)


def _console_blueprints() -> tuple:
    """Everything beyond the family API and the accounts: the console's.

    One list, so the two apps that carry it (the console, and the single
    all-in-one app the tests use) cannot drift apart -- they had: the
    migration page was on the console and missing from the other.
    """
    from .api.admin_api import admin_bp
    from .api.archive_api import archive_bp
    from .api.drives_api import drives_bp
    from .api.cloud_api import cloud_bp
    from .api.ai_models_api import ai_models_bp
    from .api.components_api import components_bp
    from .api.migration_api import migration_bp
    from .api.server_api import server_bp
    from .api.setup_check_api import setup_check_bp
    from .api.import_api import import_bp

    return (
        admin_bp,
        # Consolidating drives writes gigabytes and can enumerate every disk on
        # the machine: console only, never the family port.
        archive_bp,
        # A drive plugged in: copying the library onto it reads every photograph.
        drives_bp,
        # Cloud backup hands out a Google consent URL and can copy the household's
        # photographs off the premises. Console only, for the same reason.
        cloud_bp,
        # The AI models tab downloads model files onto this machine.
        ai_models_bp,
        # Migration rewrites every path in the index and renames every thumbnail.
        # Console only, and admin-only within it, for reasons that need no stating.
        migration_bp,
        # The Extras tab installs ffmpeg and Ninaivu's optional packages on this
        # machine, which is why it is here and not on the family port.
        components_bp,
        # The Server page restarts and stops the whole of Ninaivu.
        server_bp,
        # The Setup check asks the firewall, Tailscale and every library disk.
        setup_check_bp,
        # Importing an export reads any folder on this machine: console only.
        import_bp,
    )


def create_home_app(services: Services) -> Flask:
    """Port 80 by default: the gallery, for family members and guests."""
    from .api.accounts_api import accounts, home_accounts
    from .api import bp

    app = _base_app(services, FACE_HOME, "index.html")
    _register(app, (bp, accounts, home_accounts))
    extensions.install(app, services.cfg, FACE_HOME)
    _declared(app, FACE_HOME)
    return app


def create_admin_app(services: Services) -> Flask:
    """Port 3000: the admin console."""
    from .api.accounts_api import accounts, admin_accounts
    from .api import admin_only, bp

    app = _base_app(services, FACE_ADMIN, "admin.html")
    # The console reuses the media API (for the preview and per-item
    # visibility) plus every library-level and management endpoint.
    _register(app, (bp, admin_only, accounts, admin_accounts, *_console_blueprints()))
    extensions.install(app, services.cfg, FACE_ADMIN)
    _declared(app, FACE_ADMIN)
    return app


def create_app(cfg: Config | None = None, **overrides: Any) -> Flask:
    """Backwards-compatible single-app factory (the home app, all features).

    Used by the test suite and by anyone who wants one port instead of two.
    """
    services = build_services(cfg, **overrides)
    from .api.accounts_api import accounts, admin_accounts, home_accounts
    from .api import admin_only, bp

    app = _base_app(services, FACE_HOME, "index.html")
    _register(app, (bp, admin_only, accounts, home_accounts, admin_accounts,
                    *_console_blueprints()))
    extensions.install(app, services.cfg, FACE_HOME)
    _declared(app, "all")
    services.start()
    return app
