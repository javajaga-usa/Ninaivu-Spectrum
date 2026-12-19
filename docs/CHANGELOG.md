# Changelog

## Unreleased

- **"More like this" and duplicates by Vision's picture fingerprint.** Each photograph's Vision feature print is kept (`picture_prints`); "Find similar photos" ranks by it, and two shots of the same day that sit close on it (cosine 0.97 or more) join the duplicate groups the picture hash made. The hash's groups are never split.
- **Each person's clearest face.** A face's quality folds in Apple's face capture quality (lighting, expression, eyes, pose), so the portrait on People and in the sidebar is their best face; a person with only soft photographs says so.
- **Photographs in Spotlight.** After each scan, the photographs everybody may see go into the Mac's Spotlight with their description, tags, text and place, through the app's own `--spotlight` mode; hidden, private and explicit ones are taken out, and the new `spotlight` switch clears it all.
- **Cut out the people.** The viewer's Cut out button (C) lifts the people onto transparency with Vision and saves them as a sticker (`/api/cutout`).
- **Smaller playback copies.** A browser that plays HEVC is given an HEVC copy made on the media engine (`hevc_videotoolbox`, about half the size); every other browser gets H.264 as before.
- **Old prints found by Vision.** Scanning old prints asks Vision's rectangle finder when the outline finder sees no print.
- **Apple's speech.** Voice stories and spoken searches are written down by macOS's own on-device transcriber when the Mac has it, with no model to download; words an older model wrote are written down again.
- **Apple Photos comes in with its albums and favourites.** The console's Library page copies the Apple Photos library into an `Apple Photos` folder through the app (`--photos-import`, which asks macOS for the Photos permission once), and the next scan makes the albums, marks the favourites and keeps the items Photos hides to administrators. Running it again copies only what is new.
- **Siri & Shortcuts on the console.** One button makes the four Shortcuts and shows a QR code (drawn by Core Image) that opens them on the phone, for fifteen minutes and from the home network only.
- **The duplicates review says why.** The best shot of a group is marked with the reason it won: a favourite, starred, eyes open, sharper, more detail or the fuller copy.
- **Search suggests people and places** as you type, beside the things Vision saw, folders and cameras.
- **Vision runs in parallel.** Up to four helper processes answer the scan's threads at once: on 100 photographs of the real library, labels, fingerprint and text took 4.5 s instead of 16.7 s.

- **Siri knows Ninaivu on the Mac.** The app's App Intents now come with Siri phrases that all say the app's name: "Ninaivu memories", "Back up Ninaivu", "Ask Ninaivu" and others. `build.sh` gathers the intents' constant values and, when Xcode is installed, runs its App Intents metadata tool, so Siri and Shortcuts list them with no setting up. The phone Shortcuts are named for Ninaivu too.
- **Siri Shortcuts for an iPhone, an iPad or another Mac.** `ninaivu shortcuts` writes four signed Shortcuts: *Ninaivu memories* and *Search Ninaivu* open the family app on this day in past years or on a search (the family app follows `?q=` and `#memories`), and *Ninaivu backup* and *Ask Ninaivu* talk to the console with a Shortcut key. Only the key's SHA-256 is kept, in the state folder; it counts only from the home network or Tailscale, never through a proxy, and making the Shortcuts again turns the old key away.
- **Films are encoded by the Mac's media engine** (`h264_videotoolbox`) before the software encoder, leaving the cores to draw the frames.
- **Apple's frameworks do the AI work that waited on ONNX Runtime and PyTorch on Python 3.15**: search by description with Vision's labels and Natural Language's sentence vectors, video frames from AVFoundation (a 4K frame in 13 ms against ffmpeg's 106 ms), HEIC and RAW photographs through Image I/O (a large HEIC in 62 ms against 105 ms), and Ask Ninaivu's questions read by the on-device model when no writing model is there. App Intents for the app itself are compiled into its executable when a Swift compiler is present.
- **The last Windows-only code paths are gone**: drive letters, the Windows certificate store, battery readings, the registry theme, Segoe fonts, DirectML and the per-user AppData folders. Their tests went with them.

- **Starting at sign-in is a LaunchAgent and nothing else.** The Windows Run-key and Linux autostart paths of the sign-in start are gone, and so is the Windows-only code that kept console windows from flashing up (`ninaivu/nowindow.py`) for the worker pool and the AI host.
- **The console's "Mugil" page is now "Cloud backup".** The name now belongs to a separate private-cloud app on the same Mac; every page, message and guide that named the Google Drive copy "Mugil" says "Cloud backup".
- **The release check no longer pairs two copies of the download**, and the Debian package checker (`tools/check_deb.py`) is gone: Spectrum ships for the Mac only.
- **Spectrum is one computer: the two-computer setup is gone.** The Primary and Secondary pairing, sending originals to the Secondary, letting originals go to free space, the family's read-only copy on the Secondary, its phone inbox, its updates and its checklist are removed (`ninaivu/mugil/`, `ninaivu/replica/`, their APIs, the `ninaivu mugil` command and their settings). The second disk, the encrypted off-site copy, Google Drive, the copy ledger, copy health and the backup drill all stay. A `config.json` that still names the old settings loads as before; they are ignored. An index from an older pair that recorded originals as let go keeps those rows, and the console says they are not on this Mac.
- **A design document for the Mugil private cloud** (`docs/SPECTRUM-DESIGN.md`): Spectrum's architecture, ports, storage, APIs, Apple AI and design tokens, and how Mugil sits beside it on the same Mac.

- **The Spectrum Edition wears a new finish.** One design system across the family app and the console, in the edition's own file (`static/css/spectrum.css`): the primary action is the edition's blue-into-purple gradient, lifting a breath under the pointer and casting a coloured glow; the chosen place in the navigation is marked with a wash and a hairline of light; the sidebar, the search suggestions and the dialogs are the system's glass; every field focuses with the two-hue ring; a chosen tile wears a double ring; the journeys' cards — home, moments, books, the year in review, then and now, the life story — lift together under the pointer; the console's tab rows are the segmented control the system draws; counts and tables set in tabular figures. Everything that moves stays inside `prefers-reduced-motion`, the top bars stay solid and the dark look keeps its no-pure-white rule, so the tests that guard those still pass; light, dark and the explicit toggle are untouched for every other edition.
- **The console opens on its page again at full width.** The edition's sheet made the console's sidebar sticky, which from 1100 px up took it out of its fixed place and pushed every panel below the length of the navigation, so the console opened on an empty screen; and the segmented-control track meant for the narrow window's two tab rows was drawn around the whole sidebar as a tall arch. The sticky bar and the segmented control are now for narrow windows only, and the sidebar's chosen row takes the family app's wash and hairline.
- **The dark look's primary button takes the dark accents.** The light look pinned the button's gradient to its own blue and purple, so the dark looks showed the light colours.
- **Under reduced motion, a pressed button no longer moves.** The press rules outweighed the reduce block that was meant to stop them.
- **The Performance page answers sooner.** It asked diskutil about each disk on every opening (a tenth of a second each), and a second report within a quarter of a second waited 0.3 s to measure the processor again; the disk's answer is remembered while it stays mounted, and a report asked at once is given the reading just made.
- **An address in `NINAIVU_HOME` is not taken for a folder.** The browser suites set it to the family app's address; a server or panel started from that shell made `http:/127.0.0.1:…/.ninaivu-control` in the folder it was started from.
- **Apple's own AI does the reading, the describing and the choosing of the best shot.** A small Swift helper, built from the repo the first time it is needed (`runtime/apple_helper.swift`, `runtime/apple.py`), gives the server three of macOS's own abilities: Apple Vision reads the text in photographs (text recognition with language correction), Apple Vision's aesthetics score picks the best frame of a burst, and Apple's on-device language model writes the one-sentence descriptions behind search by description, with no 2 GB model to download. Each falls back to the model it replaces when Apple Intelligence is off or the Mac cannot run it; `NINAIVU_APPLE_AI=0` turns all three off. Best shot is a new keeper (`media/best_shot.py`) that judges the frames of each burst once and stores the score in two new columns, `looks` and `looks_version`; the stack's cover and the duplicates' keeper now prefer the best-looking frame after the favourite and the rating.
- **Background work gives way to the gallery.** The indexing workers, the describer and the best-shot keeper run at macOS's utility quality of service (`utils/qos.py`), so they use the efficiency cores and the performance cores stay free for browsing while a library is indexed.
- **English only.** The Spectrum edition has no language to choose: the family app's language button, the sign-in, lock-screen, console, profile, ask-page and handover switches draw nothing, the Tamil translations (`static/i18n/ta.json`) are gone, a letter is read in the language its words are written in, and easy view and the handover sheet speak English. The words still go through `i18n.t()` with English as the source.
- **The Server and Setup check pages open at once.** Each gives its last answer straight away and looks again behind it once it is older than a minute (Server) or half a minute (Setup check); the Setup check is looked at once at start, so even the first visit has an answer. Before, each opening could wait on Tailscale and the network for up to half a minute.
- **Only this Mac and Tailscale (`tailscale_only`).** A new switch under Remote access: on, Ninaivu answers this Mac and devices on the Tailscale network only, and refuses everything else, the home Wi-Fi included, and anything Tailscale Funnel brings in from the internet. Off by default.
- **The main buttons sit flat.** The new finish's glow under the primary and danger buttons is gone; a thin inset highlight is all that is left. The guard that keeps buttons flat now reads `spectrum.css` too.
- **Tests for the edition's sheet.** `tests/test_spectrum_finish.py` reads `spectrum.css` itself (scoped to the edition, the sticky bar and the pill track for narrow windows only, every animation inside no-preference, every hover move stilled under reduce, no light colours pinned into the shared tokens), and `tests/spectrum_console_ui.mjs` opens the console wide and narrow, light and dark.
- **The JavaScript lint runs again.** `eslint.config.mjs` names the four packages to install in one command; installing them one at a time took Playwright away.
- **Python 3.15.** The floor is 3.15 everywhere: `pyproject.toml` and the extensions, the launchers (`start.py`, `start.sh`, `Ninaivu.command`, `install-python-mac.sh`, which now installs 3.15.3 from Homebrew or python.org), the Mac build's bundled Python (python-build-standalone 3.15.3, release 20261215, with its checksum) and CI. There is no onnxruntime for Python 3.15 yet (microsoft/onnxruntime#33271), so the requirement files leave it out there and the AI models page says it is waiting instead of offering a command that fails; Core ML search through onnxruntime, the ArcFace face model and the photo studio's object removal, upscaling, face restoring and colourising come back once it ships. Text in photos and descriptions do not need it any more: Apple's AI does both.

## 6.0.0 — 18 December 2026

- **Ninaivu-Spectrum: a private edition for one machine.** This is the Spectrum edition, built for one Apple-silicon Mac Studio and one household: the Windows and Linux installers, the Docker and systemd deployments, the Windows launcher scripts and the tests that checked them are gone; the macOS installer, the launchers and the app remain. Double-clicking `launcher/Ninaivu.command` opens the Control Panel beside the server and installs anything missing — Tk for Homebrew's Python, the tray's pystray — as part of its own setup. The version is 6.0.0.
- **Everything at its best: the performance profile is gone.** There is no resource mode to choose and no Tuning page: every start plans the same way on this one machine — every logical core goes to the background work (the indexing workers and the analysis threads each get every core), the web server gets twice that many threads (8 to 32), the image model a batch of 64, the cloud uploader six files at once, and the index cache 128 MB. What physics demands is still honoured: the plan is sized from the machine's own facts, held under 95% of the memory, a spinning library gets at most four readers, and the orientation survey keeps two cores to run beside the scan when the machine can afford it. A number given at start (`--workers`, `NINAIVU_SERVER_THREADS`, a number written into config.json by hand) still wins over the plan. The Tuning page, its endpoint `/api/admin/tuning`, the `tuning_profile` setting and the `NINAIVU_RESOURCE_MODE` variable are removed.
- **6.0: the same answers on every platform, and code that is easier to keep.** No new screens; behaviour is unchanged unless a line below says otherwise.
  - **One check for every folder typed into the console.** Choosing a library, the archive, the second copy, an export or import, a restore or a fit now goes through one check (`ninaivu/utils/folder_text.py`) on 21 routes, before the text is used as a path. It runs the same way on Windows, macOS and Linux. A NUL or any other control character, a name over 4,096 characters, or a value that is not text gets a 400 with the same sentence everywhere. Before this, the same bad folder got three different sentences and, on some routes, a 500.
  - **Every refusal under `/api/` has a stable `reason`** (`invalid_path`, `path_too_long`, `folder_missing`, `drive_disconnected`, `share_disconnected`, `number_too_large`, `signed_out`, `conflict` and so on; listed in `ninaivu/problems.py`). It does not change with the wording or the language, so the browser, the Mac Viewer and tests can tell refusals apart without comparing English. An away second copy now says which of the three it is (`away_reason` in its status).
  - **The family app and the console fail requests the same way** (`http.js` `apiError`): each error carries `status`, `reason` and the body. A page that cancels its own console request no longer shows "Ninaivu is offline". `api.js` also groups every route function by area (`areas.home.albums`, `areas.admin.backupHealth`).
  - **Background work has one set of states and one table of retry rules** (`ninaivu/lifecycle.py`): queued, running, paused, interrupted, failed and completed, and how often and when the job engine, the second copy, the off-site copy, the Secondary, Google Drive uploads, backup bundles and imports try again. The modules take their numbers from it, and none of the numbers changed. The status strip gives each job a `state`, and the console's job list gives each row a `lifecycle` state. The table is in `docs/development/background-work.md`.
  - **app.js and grid-base.js are split into smaller parts.** The family app's start-up, its handling of a server that goes away, and the timeline rail are now modules of their own under `static/js/gallery/`, and app.js went from 3,059 to about 2,600 lines. The grid's tiles (`grid-tiles.js`) and its input (`grid-input.js`) are now separate from its layout and scrolling, and grid-base.js went from 1,549 to about 800 lines.
  - **CI checks upgrades and speed.** On Apple silicon — this edition's one machine — a checkout of the latest release indexes a library and saves a bundle, then this version takes it over, restores the bundle, and the older version restores the bundle and starts again (`tools/check_upgrade_source.py`). On a pull request, the large-library numbers are measured for the base branch and for the pull request, then compared on the summary page (`tools/bench_compare.py`).

- **Home has discovery shelves (5.8): From years ago, People, Trips, Places and Lately in the family**, under On This Day. *From years ago* is the day's best photographs at least three years old, one from each year first, never a screenshot, document, blurred frame or this day's date. *People* are the named faces, *Trips* the occasions with a place or more than one day, *Places* the most photographed towns (with **Open the map**, and each place opening the map on itself), and *Lately in the family* the albums made and stories told in the last 30 days. Every shelf is the existing list narrowed by the viewer's own visibility gate, so nobody is named, no trip, place pin or card is offered and nothing is counted from a photograph the viewer may not open; a shelf with nothing in it (no faces named, no GPS, nothing older) is left out, and a guest is sent only the older photographs, with no place. One new read, `GET /api/discover` (`ninaivu/api/api_discover.py`).
- **TV slideshow of one person, trip, place or album.** While the photo frame is on, each card on those shelves has a **Play on TV** button that opens the frame on that alone: `/api/frame/next` takes `album`, `occasion`, `person` or `place`, applied to every one of its pools on top of the viewer's limits; an album with nothing the viewer may see is refused, and a guest may not ask for a person or a place.
- **Compare any edited copy with its original.** The viewer's **Compare with the original** lays an edited copy (the photo editor's, a colour copy) over the original it came from, with the line to drag that colour copies already had. Every edited copy is now recorded with its original when it is saved or approved (`edit_sources`); a copy saved before is found once by its caption and folder. The original is never written to, so an edit is undone by putting the copy in the bin. New reads `GET /api/asset/<id>/edits` and `GET /api/asset/<id>/upright`, each only where the viewer may open the original.
- **Optional colour themes**: **Colour theme** in the top bar's menu goes round Standard, Peacock, Lotus, Marigold and Kolam, on top of light, dark or the system's choice, kept on this device.
- English and Tamil. `tests/test_discover.py` checks that every shelf, slideshow and comparison respects visibility; `tests/discover_ui.mjs` keeps Home's shelves at 1280 and 390 px.

- **Large libraries are quicker: measured on a made-up library of 200,000 items**, idle, while the second copy was copying and while it was checking (`python tools/bench_large.py`; medians, 95th percentiles and peak memory in the pull request). Home opened again went from about 180 ms to 12 ms, mostly because **On this day** no longer reads every row: it has an index of its own on the month and day (450 ms to 26 ms).
- **Then and now, Young faces and the face review queue no longer stall after a change.** Hiding a photograph or naming a face used to make the next visit work everything out again: 1.3 s for Then and now, 0.6 s for Young faces, and about a second for each person's review queue every time. The answer from before is now shown at once, checked against what may be seen now (a photograph just hidden, a face just named or ignored is left out), and worked out again in the background at the next moment nobody is opening a page (never more than 20 seconds later). Then and now after a change: 2 ms; the review queue keeps every unnamed face in memory, half-size, and reads none of them again per person (0.9 s to about 0.1 s).
- **Photo stacks are rebuilt in the background** once they have been built, instead of inside the page that noticed the change.
- **Describing and face finding make way for people and for memory.** While someone browses or a phone is backing up, a quarter of the processor cores (at least two) are kept free for them; when free memory falls below 15% (or 3 GB) the workers are halved, and below 7% (1.5 GB) the work waits, with "the computer is short of memory" as its reason.
- **The second copy keeps its reads and writes out of the system's file cache**, so a long copy or check does not push the library's thumbnails and index out of memory.
- New tests show that an interrupted second copy, run again, sends each photograph once, and that a photograph already copied but not yet recorded is not sent again.

- **Backup health: every copy on its own, and how sure we are of it.** Admin → Health has a new **Backup health** table with the library and each place a copy is kept as rows of their own (second disk, Google Drive, off-site copy, the Secondary). Each row says what the place keeps and still owes, when it was last reached, and three kinds of evidence told apart: **uploaded** (the other end took the file), **checked** (its contents were compared since: the second disk reads files back, the Secondary confirms fingerprints; Google Drive and the off-site bucket only confirm sizes, and are shown as not compared) and **restored** (the last backup drill's sample). Evidence older than 90 days, an out-of-date drill and a place that cannot be reached now are shown as unknown. Each row also gives an estimate of the time left at the pace of its recent transfers, says when a run has stalled (nothing recorded for an hour, or nothing confirmed for three days with photographs owed) and when it is being tried again. Above it: the photographs kept nowhere but the library and those kept at fewer places than the new `backup_policy_copies` asks for (2 by default), each listable; below it, whether the totals add up. Built on the copies ledger (`ninaivu/copies/health.py`); new reads `GET /api/admin/backup-health` and `GET /api/admin/backup-health/gaps`. English and Tamil. `tests/test_backup_health.py` reconciles the totals on a library with moved, changed, duplicated and unavailable photographs; `tests/backup_health_ui.mjs` keeps the page.
- **A warning before a delete that leaves photographs unprotected.** Deleting files from the second copy now says, in the password box, how many of those photographs would be left with no other copy or below the policy until the next run; erasing from the bin for good says how many are kept in no copy at all (`POST /api/admin/backup-health/before-delete`, which only reads).
- **The second copy and the off-site copy send notifications.** New events: `second_copy` (it stopped with an error, or its check found damaged or missing files), `offsite_failed` (it stopped, or could not reach its destination) and `copies_stalled` (any copy stopped making progress; looked for each time the copies ledger is filled). Counts and words only, never a path.
- **The week's health digest has a sixth part, Copies**: photographs kept nowhere but the library or below the policy, stalled copies and copies that could not be reached.
- **The backup drill keeps the checksum each restored file came to**, and refuses to run if its temporary folder would be inside a library or copy folder.

## 5.5.0 — Release candidate

- **Home** offers a rotating selection of visible photographs, recent additions, On This Day and albums. Open it from the sidebar or the phone dock. Memories remains the default until a profile chooses Home on this device.
- Return to a gallery or album with **Continue browsing**, pin favourite albums locally, and jump to search from the phone dock. The viewer adapts its background to the current photo. Reduced motion keeps the controls visible.
- Includes the 5.4.1 stability changes below.

## 5.4.1 — Release candidate

- Folder selection rejects embedded NUL characters consistently during library setup, archive adoption and offsite restore. The second-copy status distinguishes a missing folder on a connected drive from a disconnected drive.
- **Check the copy** begins at the first recorded file. Scheduled checks resume interrupted work, even after a disconnect before the first checkpoint. Empty checks preserve the previous result. An unexpected copy ID stops the operation. Restore reports interruptions and counts when the share disappears.
- **Straighten** submits the selection and skipped photographs together. Refresh a changed proposal list before applying it. Busy or stale requests leave the review untouched.
- **Ninaivu Viewer** reconciles thumbnails on each complete refresh. Browsing and background downloads share a storage budget. Failed writes are reported and browsing can replace older cached photos.

## 5.4.0 — 30 November 2026

- **Straighten every photograph waiting in one press.** The Straighten page shows the 200 clearest of what waits for review, and its button turned only those: with 1,475 waiting it read "Straighten all 200" and took seven presses. With more waiting than it shows, the page now has **Straighten all 1,475** (less any shown photograph clicked to skip), which asks once and turns every one as one batch that Undo puts back; the button for the shown ones reads **Straighten these 200**. `tests/test_straighten_faster.py` keeps it.
- **Ninaivu Viewer: the family app in a Mac window, with its pictures kept on the Mac.** A new app for a Mac that reaches Ninaivu over the home network or Tailscale (a laptop, not the server itself). It shows the same family app as the browser, and fills a store on the Mac's disk, in the background, with every thumbnail the signed-in person may see: the small ones for the whole library first, then the sharper ones, a hundred to a request. After that, scrolling anywhere in the timeline or an album shows photographs at once instead of waiting a round trip for each (about 20 a second over HTTP/1.1 from far away). The store is kept per server and per person, follows the library (a turned, hidden or deleted photograph is cleared at the next fill), pauses on a metered connection, and stays under a size limit (20 GB unless changed). Links copied to send name the server, not the Mac. Two new reads serve it, `GET /api/thumbs/index` and `GET /api/thumbs/pack`, gated exactly as a thumbnail is. Built by `installers/macos/viewer/build.sh` and released beside the server app as `Ninaivu-Viewer-<version>-macos-arm64.zip`; see `docs/mac-viewer.md`. `tests/test_thumb_store.py` keeps the server side.
- **Straightening covers the whole library, not only photographs with people in them.** The survey used to leave a sideways landscape, meal or sign alone, because the orientation model alone was not trusted to rewrite a library unattended. Now a photograph with people in it is turned as before, when a face is found the way up the model proposes, and one with nobody in it is turned only when the model gives the same answer shown the picture turned each of the four ways (`orientnet.agrees_all_ways`, three more looks, only for a photograph it already wants to turn). A picture with no way up of its own (coins on a table, a pattern, a page shot from above) gets a confident answer from the model each time, but not the same one, and is left alone. On 400 camera-size photographs (235 sideways), the model's turns at its own bar were 214 right and 12 wrong, every wrong one a top-down picture of coins; with the check, 214 right and none wrong. The check makes a survey slower in proportion to how many photographs are sideways: on that set, where more than half were, 47 s instead of 21. `straighten_requires_face` is now off by default and only turns photographs with people when switched on. The first survey after the update looks at the whole library again, once, because photographs passed over before for having nobody in them were only remembered as looked at; what waits for review and what was turned are kept. The page counts what was left alone as "could be either way up". `tests/test_straighten_faster.py` keeps it.
- **Straightening is quicker, puts back in the background, and carries on after a restart.** Timed on 400 camera-size photographs (4,000 pixels, a third of them sideways) on four processor cores, with the same 228 turns found before and after: looking at them took 40 s instead of 63 with two readers and 21 s instead of 43 with eight; with eight, turning them took 3.6 s instead of 11.4 and putting them back 3.2 s instead of 28.8.
  - **The orientation model runs through ONNX Runtime** where it is installed (any of the AI extras), with OpenCV as before where it is not: 154 ms a photograph on one core instead of 356, the same four scores to 1e-7. On a Mac with Apple silicon it runs on Core ML's processor and graphics processor under `ai_image_device` auto, as the face models do, and falls back to the processor with a line in the log if Core ML will not take it. One copy of the network is shared by every reader instead of one each.
  - **Turning and Undo use several workers**, as many as the survey reads with (half the scan workers, at most 8); what goes into the index is still written in order on one thread, and a photograph whose thumbnails were already turned when somebody pressed Stop is still recorded, so no thumbnail is left turned behind an index that says it is not.
  - **Undo runs in the background** with its progress on the Straighten page and on the Activity list ("Putting straightened photographs back"); before, a large batch was put back inside the web request and held the page for minutes. Stop stops it, and a restart carries it on from what is still turned. It decodes each photograph only as large as its thumbnails, as turning does, and makes the blur placeholder and grid colour again, which it used to leave as they were while turned.
  - An apply handed more photographs than SQLite takes in one statement (the survey after a scan of a whole library can find tens of thousands) failed; it now chooses them after reading.
  - **The Straighten page's buttons**: while a pass runs only Stop shows (the others could only answer "already running"); every button waits while a press is on its way, so a double press does not start twice; **Start over and look again** asks first, as it means hours on a large library; **Undo last straighten** says how many it will put back and asks first; the progress says what is happening (looking, turning or putting back), how many a minute and about how long is left; the page notices a survey the scan or the daily catch-up starts; and a turn that finished no longer says "found nothing sideways". `tests/test_straighten_faster.py` keeps all of this.
- **Old photographs that showed under the day they were copied can be given a better date.** A photograph with no camera date was shown under its file's clock, which is often the day it was copied: on one library 61,024 of 203,644 photographs and videos had no camera date, and 5,078 of them sat on one day in May 2007. The console has a new **Dates** tab (under the review queues, beside Straighten). **Look for dates** looks at every photograph with no camera date, leaving out screenshots, wallpapers and icons, and works out a date on this computer, the surest evidence first: a copy of the same picture that kept its camera date; a year in its folder or file name, today's or the one it was imported from; the photographs the camera numbered either side of it (`IMG_0982` between two dated ones); the years its camera was used; a named person's face compared with their faces in dated photographs (and nothing before a known year of birth); and the dated photographs it looks most like, from the SigLIP 2 vectors search already keeps, with the decade it looks like for one that looks old. Photographs numbered in a run on a copy day share their run's year. Each date is offered with how sure it is and why, beside the date it has now; a photograph alone on its day needs more evidence than one on a day hundreds share. Nothing changes until an administrator presses **Accept** (or accepts every date 80% sure or more); the file, its EXIF and its `YYYY/MM/DD` folder are never touched. An accepted date is kept in the index, marked as estimated (the viewer says "(estimated)"), outlives every rescan as a date set by hand does, and **Undo** puts back the date it had. A turned-down date is not offered again until asked. English and Tamil. `tests/test_old_dates.py` keeps it.
- **A RAW photograph's date and camera are read from the RAW itself.** The picture a scan reads from a RAW is the preview the camera put inside it, and a Canon's carries no EXIF of its own, so 10,695 Canon .CR2 photographs on one library were indexed with no camera and dated by the file's clock (on the right day only because the copy kept the file times). The date and camera are now read from the RAW's own TIFF header when the preview has none (CR2, NEF, ARW, DNG, ORF, RW2 and the rest laid out like TIFF). New scans read them as they go; **Look for dates** reads them again for the RAWs already in the index, as a rescan would.
- **Facebook's saved pictures are dated by their names.** `FB_IMG_1589090906747.jpg` is named after the moment it was saved, in milliseconds: 10 May 2020. It is now read as the date in the file name, like WhatsApp's.

## 5.3.3 — 30 November 2026

- **The sign-in card keeps its icon while the server is away.** When the server stopped, the console's sign-in card said "Ninaivu is offline. Reconnecting automatically…" beside a broken picture where the icon should be: the card asked for the icon at a different address from the page's header, and with no server there was nothing to fetch. It now shows the icon the page already has, and shows none rather than a broken picture if even that is missing. The family app's sign-in card does the same. `tests/test_app_images.py` keeps it.
- **A share that says it is 64 KB is no longer believed about its room.** The second copy on a router's SMB share (ksmbd on a Linksys MX5300, mounted at `/Volumes/drives`) said "64 KB free of 64 KB; the copy needs about 2.3 TB more" and "There is not room for the whole copy there" in red, while 2 TB of the copy sat on that disk and the copy carried on at 97%. The share told macOS its 12 TB disk held 64 KB, all of it free, and Ninaivu took that as it was; each file the copy went to write would also have been refused for want of room. Free space is now taken as not known when a disk says it is smaller than what the copy's record already has on it, says more is free than there is, or says a disk under a gigabyte has nothing on it; the page then says the disk does not say how much room it has, and the copy writes on and stops, as before, when a write is really refused because the disk is full. The copy's own folder typed with a trailing slash or `~` is also known as its own, so the page says what is still owed rather than the whole library. `tests/test_second_copy_place.py` keeps both.
- **Faces and colouring use a Mac's graphics processor.** On a Mac with Apple silicon, ArcFace's face detector and recogniser and the DDColor colouring model ran on the processor alone, because nobody had timed them on Core ML; the search model and the description model's image encoder already used Core ML. Timed on a Mac Studio (M5 Max) with photographs from the library, Core ML's processor and graphics processor gave the processor's output (to 1e-5, the face vectors at cosine 1.000000) and were much quicker: the recogniser 2.9 ms a face instead of 18.7, the detector 27 ms a photograph instead of 36, DDColor 169 ms instead of 556. They now run there under `ai_image_device` auto; `cpu`, or the graphics processor switched off (`ai_gpu`), keeps them on the processor, and a model Core ML will not take falls back to the processor with a line in the log. DDColor is given its one size (Core ML would not take it with its sizes left open) and compiles once, about two minutes on the first colouring, kept in `coreml-cache`. OpenCV's face pair (SFace) and the other ONNX tools still run on the processor.

## 5.3.2 — 29 November 2026

- **Scrolling an album far from home: the pictures go where the screen will be.** On a phone reaching the Mac over a long link (the family in India over Tailscale), each thumbnail takes a third of a second and only a few come at once, and the grid asked for one for every tile as it was made: a fling filled the queue with pictures for tiles it had flown past, and came to rest on a screen still waiting behind them. The grid now watches how long thumbnails take (the browser's own copies do not count, nor the time a request waits for a free connection), and when they come from far away it asks for a few at a time, for the tiles that will be on screen when they arrive, nearest first. Tiles that will be gone by then ask for nothing and show their blurred preview, as before. A fling that is slowing down is followed to where it will stop, so that screen is fetched first. A tile that has nothing yet gets the small picture first, even at rest, and the screen sharpens once every tile on it has a picture. Measured with `tools/bench_scroll.py` on a phone over a 300 ms link: the screen where a fling comes to rest had every photograph 0.33 to 0.53 s after it stopped, and now usually has them as it stops (0 to 0.35 s in the runs measured); after a jump, every tile has at least its preview after about 0.37 s instead of 0.56 s; fewer bytes go over the link for the same scroll. At home nothing waits its turn: a fling on the house Wi-Fi has the next half second of it fetched on the side, and shows about 93% photographs, up from 75 to 89%. The bench now also lets a fling go and times how long the screen takes to fill where it stops, and runs the phone at home as well as far away. `tests/far_scroll_ui.mjs` and `tests/adaptive_preload.mjs` keep it.
- **The second copy's monthly check no longer takes a whole day.** Reading a 1.9 TB copy back over a share from a router took the best part of a day, all on one day. Left to itself, the check now reads a share of the copy each day, sized so the whole copy is still read within the month (`mirror_verify_days`), and a day missed is made up on the days left. Each day's share starts with a quick look, one folder listing at a time, that every file is still there at the size it was written, so a file gone or cut short is found the same day, in minutes. **Check now** still reads the whole copy at once.
- **A file that could not be read while a share dropped is no longer called bad.** It was counted as no longer matching and copied again. Now it is tried again after 20 seconds, up to three times, and if the copy's disk is still away the check stops there and carries on from that file later. A file that will not read on a disk that is there is still copied again. `tests/test_second_copy_daily_check.py` keeps both.

## 5.3.1 — 27 November 2026

- **Mugil says how each copy stands at a glance.** The second copy, the originals sent to the Secondary and the Secondary's update each have one status card: a word and a colour first (Up to date, Copying, Checking, Sending, Behind, Waiting, Needs you), then what it means, a bar for how far it has got, and the rest one fact to a line, where before every sentence ran together in one paragraph. Each now says when it runs again by itself.
  - **The originals' last run said 0 sent after every run that finished.** Its counts were copied before the run made them. It now says what was sent and what was there already, and while sending, which library folder of how many it is on.
  - **The second copy says what a copy or a check came to** (it worked that out and never showed it), says Checking, not Copying, while it reads the copy back, with how many files it has read of how many.
  - **The Secondary's update shows its four steps** (Send, Unpack, Switch, Running), says so while the Secondary is away switching instead of showing nothing, and is asked about every few seconds while under way, not once a minute.
  - The setup check and the second copy shared an id on the console, so a copy under way disabled the setup check's **Check again** too.
- **Folders → Second copy looks like the library.** Its folders have a picture from inside, how many of the library's files they hold and their size (from the copy's record, not by walking the disk), the folder has the same summary line, and its files are tiles with the library's thumbnails, marked when one was there already, has changed, or is not from the library. `tests/test_mugil_status_clear.py` keeps all of this.
- **Sudar can mirror a photo.** Under **Composition**, beside Straighten, **Flip left to right** and **Flip upside down** mirror the photograph; press again to put it back, and Undo takes it back too. The flip is in the preview, the Compare view, the download and the copy saved to the library; the original file is never changed. Typing "flip it", "mirror the photo" or "flip it upside down" in AI Assist does the same, and the local AI planner may set them. English and Tamil. `tests/ai_playground.mjs`, `tests/ai_playground_ui.mjs` and `tests/test_advanced_ai.py` keep it.
- **A photograph turned in the file itself is not doubled on the second copy.** After **Rotate the files themselves**, the older copy on the second copy's disk (found there, or copied by Ninaivu) is the same picture turned the other way, and the library's turned file went beside it as `name (2).jpg`. Now a file that differs only in which way up it goes (a JPEG's or TIFF's orientation tag, a PNG's or BMP's pixels a quarter turn apart, a video's streams packet for packet) is set aside as `name (before …).jpg` and the turned one takes the library's name. A file that really is different is still left exactly as it is. Straighten and the viewer's rotate button never change the file, so their photographs match the copy as they are. `tests/test_second_copy_turned.py` keeps it.

## 5.3.0 — 27 November 2026

- **The second copy has the library's own folders, and a library already copied there is recognised.** The copy put each library folder in a folder of its own name inside the folder chosen, so a share that already held the library (`…/Ninaivu Archive/2024/05/01/…`) was expected at `…/Ninaivu Archive/Ninaivu Archive/2024/…`, and the page said none of it was there. Now the folder chosen stands for the library folder: `2024/05/01/a.jpg` in the library is `2024/05/01/a.jpg` on the copy. Before the first copy the page says when the folder already holds the library in the same folders, and **Copy now** reads each file there, compares it with the library and keeps the ones with the same bytes exactly as they are (not renamed, not even their times touched); only files missing there are written. A copy Ninaivu began before, in a folder named after the library folder, keeps that layout; with more than one library folder, the others still go in folders of their own names.
- **"Every file matched" is said only when files were checked.** **Check the copy** before anything was copied read nothing and said every file matched; it now says there is nothing on the copy yet to check. Choosing another folder also forgets when the old one was last checked and copied. `tests/test_second_copy_same_layout.py` keeps both.
- **A page on the second copy opens as a download, not as the console.** **Open** on a file in Folders → Second copy showed it in the browser whatever it was. The copy's folder may be a share other programs write to, and an HTML or SVG file there, opened inside the console, could run its scripts as the signed-in administrator. Only pictures, videos and sounds open in the browser now; anything else is handed over as a download, and none of it is kept by the browser's cache.
- **Second copy: choose its folder with Browse, see what is there, and look at the copy from Folders.**
  - **Browse** opens the console's folder picker (disks and network shares under `/Volumes` among its shortcuts) instead of typing a path. A folder chosen or typed is described at once: room free and how much the copy still needs, whether Ninaivu can write there, whether it is a network share, whether it is on the same disk as the library (then it guards against mistakes, not against the disk failing), and whether it already holds this copy or another one.
  - **A share that is not connected is called one.** The page says the network share at `/Volumes/…` is not connected and how to connect it again, and the copy carries on by itself within ten minutes of it coming back.
  - **A share whose disk dropped behind it is never written to.** A Linux VM sharing a USB disk over SMB keeps sharing its empty mount point when the disk drops (after the Mac sleeps, say); the copy used to take that for a new disk and fill the VM's own small disk. Now nothing is written there; if it really is a new disk, **Start afresh here** says so. A copy whose disk goes away while it is copying, or while it is being checked, stops at once instead of carrying on or calling every file missing.
  - **Choosing a new, empty folder for the copy works.** The record made against the old folder was kept, and an empty folder on the Mac's own disk was refused as an unplugged disk. It is now let go of when the folder changes, unless the new folder holds the same copy (a share mounted under another name).
  - **Folders → Second copy.** While the second copy is on, the Folders screen switches between the library and the copy. The copy lists its folders and files as they are on the disk, each file marked as Ninaivu's copy of a library file, a file found there already, one a check found changed, or one not from the library; a file opens read-only. **Show in second copy** (on a folder, or on a file in the viewer) and **Show in library** lead to the same place in the other.
  - **Delete on the second copy, by hand.** An admin can delete chosen files there after their password. The library is not touched; a file the library still has is copied again on the next run, one it no longer has stays gone. The automatic copy still never deletes anything.

- **Fixes for what went wrong in real use (26 November 2026).**
  - **Restore from the second copy no longer brings a re-dated or moved photograph back at its old place.** The second copy's record followed the file by its place in the library, and a date change or a move in Finder left it at the old one, so a restore put the photograph back there too: twice in the library, on two dates, the second shown to the family even when the first was hidden. The record now follows the file (the copy on the disk stays where it is, and `NINAIVU-NAMES.txt` says where), so it is put back at its new place, not copied again, and once deleted stays deleted.
  - **A phone backup waiting for an administrator is no longer called safe.** It is one copy in a holding folder, in no second copy and not in Drive. The phone now counts it as waiting, not safe, and says to keep those photos on the phone until they are in the library.
  - **Erase for good says where copies remain.** It said there was nowhere left to put the files back from; a copy already made on the second copy disk, in Google Drive or in the off-site copy stays there (Ninaivu never puts it back into the library).
  - **Hidden things now go to Drive while the backup is encrypted, by default.** The default was never, so the scanned documents, voice notes and call recordings Ninaivu hides had no copy outside the house at all. Encrypted, Google cannot read them. Every household moves to the new default (never was the default, so it was never written down); choose never again on the Cloud page to keep them at home.
  - **Explicit photographs are held back from Drive like hidden ones.** Only hidden things were held back, so with encryption turned off, adult photographs went to Drive in the clear. They now follow the Hidden things setting.
- **A photograph removed on purpose is no longer listed as missing, and nothing brings it back.** Deleting in Ninaivu already left a record; removing a file in Finder or another program left none, so the storage check called it missing, the automatic repair put it back from the second copy or Drive, and the Secondary could bring it in again. Now:
  - The automatic repair still fixes damaged files but never puts back a missing one by itself.
  - The Storage check offers, for files it could not find, **I removed them on purpose** (one at a time, or all) and **Put back from a copy**. Removed on purpose, a file is recorded as deleted, as emptying the bin records it, and leaves the index. A file whose drive is away, or that is back at its place, is not taken.
  - A scan that finds a file gone and forgets it records it the same way, so the Secondary's bring-in leaves it where it is.
  - Every place that could put a photograph back asks the same question first (`storage/on_purpose.py`). The second copy keeps its own copy, untouched.
- **Photographs just imported are straightened without waiting for the night.** With the daily catch-up on, the straightening survey after a scan was kept for the catch-up's stretch, so the photographs an import or a phone backup had just brought in stayed sideways until 02:00, and for days on a Mac in use then. The survey after a scan now looks at what that scan added straight away; the rest of the library still waits for the catch-up. The Straighten page also has **Only new photos (last 30 days)**, which looks at the photographs added lately that have not been looked at, without going through the whole library first.
- **Fixes from the external audit of 26 November 2026.**
  - **An encrypted restore no longer calls a photograph damaged in the middle "already there" (R1).** A file on disk with the backed-up size, timestamp and both ends was taken as intact. It is now checked whole against the original's own SHA-256 (recorded with each upload since 5.2); for an older encrypted upload, which has none, the backup is fetched, decrypted and compared, and the good copy is put beside the damaged one.
  - **An older encrypted upload whose file changed is sent again (R2).** With nothing recorded to compare the middle with, the cloud backup took the file as it is now for the one that was sent. It now goes up again, which records its digest. A file whose size and timestamp both stay the same is still not read on every pass; the monthly scrub is what finds silent damage.
  - **A Debian first start killed at the wrong moment no longer blocks every later one (R3).** Starts take turns under `flock`, which the system lets go of when a start dies; without `flock`, an empty lock a minute old is taken as left behind.
  - **On a drive without hard links, a restored or imported file never shows under its name half-written (R4).** The copy is written and synced under a hidden name first and only then takes its real name. What a copy cut off by a crash leaves is cleared by the next one.
  - **A phone backup is not called safe when its folder could not be synced (R5).** A folder sync that fails with an I/O error now fails the backup, and the phone keeps its copy to send again. A drive that cannot sync folders at all still works.
  - **The dependency audit checks the versions the release ships (R6).** It installed whatever was newest; it now installs under `requirements/constraints-tested.txt`, as the release builds do.
  - Not changed here: the audited Mac's `.venv` has older packages than the tested pins and an installed Ninaivu of 4.3.0 (recreate it); socket, Tk and FSEvents test failures there are the audit machine's sandbox.
- **The second copy leaves what was on its disk as it was.** A backup folder or network share chosen for the second copy often holds the photographs already. A file there with the same bytes (read and compared) is now taken as the copy and not written again, whether it is at the library's own place or anywhere else on that disk, laid out by year or under another folder; the disk is looked over once for this when it is new to Ninaivu. A different file at the library's place is no longer renamed "(before …)": it is not touched at all, and the library's file goes beside it as `name (2).jpg`, listed in NINAIVU-NAMES.txt. Only a file Ninaivu wrote itself is ever set aside, and a file that appears at that name while one is being written is never written over. The second copy's page says how many files were already there. `tests/test_second_copy_existing_media.py` keeps it.

## 5.2.0 — 26 November 2026

- **Fixes from the external audit of 25 November 2026.**
  - **A restore or import onto a drive without hard links never replaces a file (F1).** On exFAT and FAT, putting a restored or imported file in place checked the name was free and then renamed onto it, so a photograph that arrived in between was replaced. It is now a rename that refuses an existing name (Linux, macOS, Windows) or a copy into a name made exclusively; a restore puts its copy beside the newcomer, an import takes the next name. The same for a date change and for bringing files back from the second copy.
  - **The Debian package's first start is safe to run twice (F2).** Two starts at once took turns preparing `~/.ninaivu/runtime` only by luck, and one cut off part-way left a runtime without pip or the package's own libraries that every later start used. Starts now take turns under a lock, and a runtime counts as ready only once checked and marked; one that is not is finished in place (keeping Extras), or made again.
  - **A phone backup is on disk before the phone is told it is safe (F3).** The file and its folder are synced before the backup is recorded as held for review, so a power cut cannot lose a file both the phone and Ninaivu had let go of.
  - **Passwords are hashed with more work (F7).** New passwords and PINs use scrypt at N=2^14, r=8, p=5 (an OWASP profile, same memory as before, about five times the work). Older hashes keep working and are remade when they next sign someone in. A stored hash that asks for an unreasonable amount of memory is refused.
  - **The cloud backup sees a same-size edit in the middle of a big file (F9).** When a file's time moved and its size did not, only both ends were compared, so an edit in between was never sent. Files bigger than the ends are now compared whole against the file's own recorded SHA-256 (kept for each upload from now on). A copy that only lost its timestamps is still not sent again.
  - **A stale approval never sends a file again (F10).** Approving or declining from a list that was minutes old could put a file already on Drive back in the queue. Only a file waiting for a decision, or declined before, is decided on.
  - **The upload window refuses 24:30 (F11).** 24:00 still means midnight; anything later after 24 is refused rather than read as just after midnight.
  - **Tests (F5, F8, D1).** The CI apt helper's tests run on Linux only; the "Secondary away a day" test no longer depends on how full the test computer's disk is; tests that open a real Tk window each run in a process of their own, so a native Tk crash fails one test by name instead of ending the run.
  - Not changed here: F4 is the local `.venv` on the audited Mac (recreate it from `requirements/build-tools.txt`), and F6 (wider type checking) is longer-term work.
- **Quicker pages on a big library.** Timed on a real library of 216,000 photographs on the Mac. The face review queue (**People**, someone's suggestions) is kept until a face, a group or a rejection changes, where before every open read every unnamed face (about a second). Which face recogniser made most of the faces is counted from a narrow index (`idx_faces_model`) instead of every face's row, and the duplicates review no longer copies every group on each ask. Pages that stay over a second the first time (Then and now, Young faces, Segments) are one cached piece of work each and are next.
- **Download all also installs the Extras.** On the AI models page, **Download all** now brings in the Home & extensions packages that are missing (one after another), then the models they unblock. The PyTorch image engine is left out, and so is `transformers` unless Letters read aloud is on.
- **Seven more switches go from Advanced settings.** `scrub_repair`, `young_faces` (now on by default) and `describe_photos` (follows the AI models page) are always on or follow their model; `ai_gpu`, `cloud_full_speed`, `notify_smtp_tls` and `tailnet_https` move to the Tuning page. A saved value keeps working. `cloud_encrypt` and `cloud_autostart` stay.
- **Colour, search and faces are model plugins (P16).** Each lives in a package of its own under `ninaivu/models/` (`colour`, `search`, `faces`), and every import names the new place. An ONNX Runtime session, which more than one of them opens, is in `runtime/ort_session.py`. Nothing changes for a household; the core stays free of model code.
- **Memories and On this day leave out the documents the search model could not judge.** Which pictures are screenshots or documents was the hiding rule's judgement alone, and with SigLIP 2 searching (which `clip_model = "auto"` picks once downloaded) that is the file name and nothing else: a passport or receipt photographed with the camera, or a chat saved from WhatsApp as `IMG-…-WA0001.jpg`, stayed in Memories and On this day. Those views, Documents and its count now also read the tagger's words (screenshot, document, receipt, chart) and a score the measured model stored earlier. Nothing is hidden by this; it only decides where an item is listed.

## 5.1.0 — 25 November 2026

- **A run that Windows failed can be released.** The release check wanted the whole test run to end green, so a Windows failure stopped a release even though the Windows tests are not a condition (5.0). It now accepts a finished run and names any job other than Windows that failed.
- **Memories shows a burst as one tile again.** The new first view of the family app asked for "no screenshots", and a listing with that filter showed every frame of a photo stack. It now shows the top photograph with its count, as the timeline does.
- **The Creative Studio's print layout is styled again.** Since 5.0's stricter page policy (no inline styles), the window **Print** opens kept that policy and refused the layout's own `<style>` block, so the page printed unstyled: full-width pictures, no cards, and every slide of a slideshow but the first left out. Its rules now go in as a stylesheet built by script, and the before/after line through the element's style, both of which the policy allows. The browser tests that serve the studio and the share page now use the app's own policy rather than one that still allowed inline styles, which is how this was missed.
- **A NUL in a folder name is a 400, not a 500.** Adding a library folder, adding the archive to the library and restoring an off-site copy into a folder answered a name with a NUL character in it with a server error (Python refuses such a path before the route's own checks). It is now refused with "That folder or file name has a character no folder can have." in English and Tamil. Found by a sweep of every write route with odd bodies.
- **`db.py` is a third smaller (P12).** The writes to `assets` (upsert, update, delete-missing, the scan runs and renaming a file in place) moved into `storage/db_assets.py`. Every name is still read as before (`db.upsert_asset`, `db.PruneRefused`, and the rest). Nothing changes for a household.
- **`Services` is smaller (P12).** The questions start-up asks before it reads a library (which folders the drive says changed, whether a walk is worth it, whether analysis is still owed) moved into `ninaivu/scan_plan.py`. Nothing changes for a household.
- **The gallery says what it is to a screen reader.** Its container was marked `role="grid"` with no rows, which the accessibility rules do not allow (a grid holds rows of cells). It is now a list of items, which is what a gallery of pictures of this kind is. Nothing looks or moves differently.
- **On this day is about people.** The family app's On this day leaves out screenshots, documents and photos of screens (for an administrator too, and also the ones shown to the family by hand), shows each group of near-duplicate photos once, by the frame with the most faces and then the sharpest, and puts photographs with people in them before the rest. The frames under a photo stack's top one are left out as well.
- **A Documents view in the family app.** An administrator's left pane has **Documents**, listing only screenshots, documents and photos of screens, by the same judgement the hiding rule makes, with a count beside it. Family members are not offered it: those items stay hidden from them (`?screens=1` on the gallery's questions; a family member asking is shown none of the hidden ones).
- **Memories opens the family app.** A new first view, **Memories**, is where the family app starts: photographs and videos only, without screenshots, documents or sound recordings (`?no_screens=1`), with its own count. All media is still one click away.
- **The family app's left pane is grouped.** Under Memories, the views sit under **Library** (All media, Photos, Videos, Live Photos, Audio), **Kept close** (On This Day, Favourites, Only to me) and **Tidy up** (Documents, Duplicates, Hidden, Public); Years now comes before the AI's tags. In Tamil too.
- **Sign out sits in its row in the console.** Once About joined the round buttons at the bottom of the console's sidebar, Sign out no longer fitted and sat alone on a row of its own. The six buttons now share one even row under Family app (two rows of three on a touch screen).

## 5.0.0 — 24 November 2026

- **Docs follow the 5.0 decisions.** The administrator guide, roadmap and index say Docker is built from the checkout (no published image) and that 5.0 ships as one release.
- **One more switch is gone (P2).** `video_thumbs` (poster frames for videos) was on, hidden and cheap, and is now always on; a saved value is ignored. The switches that stay are the ones with a real choice in them.
- **Release decisions for 5.0.** A release no longer publishes a Docker image (the compose file stays for running from source), the Windows test job is no longer a condition of releasing (the Windows download is still built and opened), and the arm64 build is the Mac's only. 5.0 ships as one release, without betas.
- **A closed console tab frees its progress stream sooner.** The progress stream (`/api/events`) wrote a keep-alive every 20 s when idle, so a page that had gone held one of the few streams the console allows for up to 20 s, and a refresh or a quick move between screens could be refused with a 429 (the page then polled, but the browser logged an error, which failed the Archive browser test now and then). It now writes every 3 s, as the Archive stream already did.
- **Models as manifests, and a quicker Setup check (P16, P18).** `tests/test_model_manifests.py` checks that every model in the catalogue says what it is for, its source, licence, what runs it and which packages it needs, and that every file is pinned to its size and a SHA-256 (or the git blob id of a pinned revision). The Setup check page now looks at its four areas (ports, drives, Tailscale, permissions) together instead of one after another, so a command that hangs holds up only its own area.
- **Two big files made smaller (P12, first steps).** The library's totals, facets, timeline and years moved out of `storage/db.py` into `storage/db_stats.py`, and the gzip of text answers out of `__init__.py` into `server/compress.py`. Every name is still read as before (`db.library_stats`, `ninaivu._gzip_text`). Nothing changes for a household.
- **Accessibility and Tamil leftovers (P10).** The family app no longer switches off zoom on a phone (the viewer handles its own pinch on a stage that takes no browser gestures), has a top-level heading, and the coloured status dots on the console's Overview name their state in Tamil (Fine, Needs attention, Problem, Off). Graphics card, Hardware, Workflows and Port are translated. The gallery's `role="grid"` without rows is left as it is: it needs the virtual grid rebuilt.
- **No inline styles, and a stricter page policy (P8).** The pages' Content-Security-Policy no longer says `'unsafe-inline'` for styles. Every `style="..."` attribute in the templates and in the HTML the scripts build (the AI playground, the editor, the sidebar) is now a class in a stylesheet; the share and ask pages keep their CSS in `static/css/share.css` and `ask.css`; the two pages the server builds around their own CSS (the handover sheet and the maintenance notice) carry a one-request nonce (`server/csp.py`). Values only known at run time go through the style object, which the policy allows. `tests/test_no_inline_styles.py` fails a change that writes a new one. Nothing looks different.
- **The core is checked to need no model package (P16, first step).** `tests/test_core_without_models.py` fails a change that imports `torch`, `onnxruntime`, `open_clip` or any other model package at the top of a module, and starts both the family app and the console with every such package made unimportable. The rules are written down in `docs/development/model-plugins.md`. Moving faces and search into packages of their own comes after this, one at a time.
- **Dead upgrade code removed (P5).** `db._migrate`, the step-by-step repair of a 3.x index (visibility levels, per-user favourites, live photos, place names), is replaced by the baseline step, and is gone, with the places that read its source for the index's shape.
- **Speed budgets in the tests (P18).** `tests/test_page_budgets.py` runs `tools/bench_app.py` on 20,000 made-up rows and fails a pull request when any page of the family app or the console takes over 3.5 s the first time or 400 ms when asked again, or answers with a server error. The budgets are about five times today's slowest and will be tightened as pages get faster.
- **An About box in the console (P17).** The console has an **About Ninaivu** button beside Sign out, as the family app already had. It shows the version, the computer and Python it runs on, where the settings and index are kept, the library folders and the AI models installed here with their licences. It reads only what Ninaivu already knows (`/api/admin/about`, administrator only) and sends nothing.
- **Fixed on main:** `ninaivu/static/js/api.js` was out of date with the AI models Delete route (#488), and the tests that build a toy index now mark it as opened by 4.3 or later.
- **A `tools/release_prep.py`** bumps the version in the five places that repeat it and folds Unreleased into the changelog (`--check` says whether they agree); CI type-checks the upgrade path with mypy.
- **Six switches are gone (P2).** The picture fingerprint for the duplicates finder (`perceptual_hash`), re-checking files whose size or date changed (`rescan_on_change`), the focus and exposure measurement (`quality_scan`), grouping into occasions (`occasion_scan`), reading a date out of what is searched (`date_phrase_search`) and reading people and places out of it (`phrase_search`) were on by default, hidden from the Advanced page and cheap, and are now always on. A value saved for one in `config.json` or an environment variable is ignored. Nothing the household sees changes unless somebody had switched one off by hand.
- **Ninaivu 5: every older index is upgraded, and the steps are one baseline (P1).** An index from any earlier version, a 3.x one or 4.0 to 4.4, is opened and brought up to date: the state folder is copied first, as for every update, and the places of the photographs it already holds are filled in. An index 4.3 or 4.4 has opened starts as it is. The numbered steps 1 to 4 are folded into one step, "what 4.4 has" (number 4), safe to run over an older index; the archive's list is unchanged. A database a newer Ninaivu wrote is still left alone.
- **Upgrade tests from every release line.** `tests/golden_indexes/` keeps the index schema of 3.7, 4.0, 4.2 and 4.4 as those releases made it, and a test opens each with the current version and checks (all four, 3.7 included) it ends up with the same tables, columns, indexes and triggers as a new index, keeps its rows, records the last migration, and is unchanged by a second opening. Tests only; nothing a household sees changes.
- **AI models: one click for everything needed, and Delete on every model.** The AI models page has **Download all**, which fetches every model the features that are switched on need, one after another so the first works soon: the face and straightening models, search, one size of the description and voice-story models (the larger one from 24 GB of memory), colour, the writing model and the Playground's tools. The experimental generative model is left for somebody to ask for, and a model whose Python packages are missing is named rather than downloaded to sit unused. A restart carries the list on. Every model has **Delete** beside **Download again** (and **Update** when a newer version comes with Ninaivu); a model waiting its turn has **Cancel**. Deleting leaves everything else working: the model hosts let go of it, its setting is taken out so its tool says "not installed", a file another model shares is kept, and when it was the search model the search engine is loaded again (another model, or the light engine with every search vector kept). A search whose picture model is gone answers by names, tags and words instead of a server error. English and Tamil. `tests/test_ai_models_manage.py` keeps it.
- **An empty view says what is missing.** Opening Videos, Audio, Favourites, Live Photos, Hidden or Public in the family app with nothing in it said "Nothing to show / This filter has no items yet" and offered **Clear filters**, though there was no filter; the button reloaded the same empty view. It now says "No videos yet" (and so on, in Tamil too) and offers **Show everything**, which goes back to every photograph. A search inside a view that finds nothing still says "No matches".
- **The week's health card steps aside while you search.** The administrator's *This week* card stayed above every search, filter and view, half a phone screen above the results. It now shows on the plain gallery only, and comes back there.
- **The Overview and the Import page in Tamil.** *Is everything safe?* said every line with a count, a name or a date in English inside a Tamil page ("46 files are in two places or more…", "Sent 3 days ago", "Mostly: 46 not yet offered to the cloud backup"), and the Import page's toasts after Start, Retry, Add to library and the rest were always English. Each line is now sent with its template, and a date inside it ("3 days ago") as a template of its own, so the page says it in the reader's language with the numbers in place. "The last run interrupted" now reads "The last run was interrupted".
- **Odd input is told what was wrong instead of a server error.** A sweep sent every write route, as a family member and as an administrator, each key it reads set to a word, a negative number, a number past 64 bits, null, a list and an object, and every page its query arguments the same way. It found Import's check, count and start failing on a destination or a list of folders that was not text or a list; naming a person on the Faces page with a photograph removed while the dialog was open; numbers too large for the index on undo (visibility, straighten), putting duplicates back, confirming or rejecting a face and *Forgot password*; and the folder picker, the Folders page and Large files on a NUL byte or a huge number. Each now answers 400 with a sentence in English and Tamil. `tests/test_odd_input_2026_11_20.py` keeps them.
- **Suggested albums no longer fail on a festival with no cover photographs.** *GET /api/event-albums* answered with a server error when a festival year held enough photographs but its answer named none to show on its tile; the whole list was lost with it. Such a year now takes its covers from its own photographs (never the bin or an explicit one).
- **The People page counts once, not on every opening.** *What each person sees* counted the whole library several times for every profile (0.6 s on 200,000 items, on every opening of Admin → People). The counts are now kept until the library changes (or five minutes), keyed on the family app's own visibility gate, so a hide, an explicit mark or a bin shows on the very next opening. Measured with `tools/bench_app.py`.
- **Ninaivu says it is offline, and shows nothing else.** When the server stops, the family app no longer says "Can’t reach Ninaivu" beside a gallery it can no longer load: it shows only "Ninaivu is offline … Reconnecting automatically…" with *Check connection* and *Retry now*, and returns to the gallery when the server answers. The console, if it is open when the server stops, replaces the page with its sign-in card and an "offline" line instead of the stale Overview, and reloads by itself once the server is back. The Tamil strings are added in both places.
- **Small corrections from a walk through every page in Tamil.** Three fields on Mugil → Two computers (a password, and the library and folder of *Rebuild a library from the Secondary*) used a translation marker the page does not know and stayed English, and the Secondary's update file, the Google client ID's hint and the CPU chart were not marked at all. Sentences the server sends were English inside a Tamil page: archive health ("No archive has been created yet.", "4 sampled files matched."), what the off-site copy still needs, why face grouping is not running, and the Performance page's advice about the drive the index and the library are on. In the viewer, *Location*, the file's kind ("picture"), how a photograph was turned, *Searching…* for similar photographs and a failed favourite were English, as was "No existing albums yet." in *Add to album*. Each now has its Tamil.
- **An empty library says so.** The family app on a library with nothing in it (or nothing this person may see) said "Nothing to show / This filter has no items yet" with **Clear filters**, though there was no filter. It now says "No photographs yet" and offers an administrator the console.

## 4.4.0 — 15 November 2026

- **Signing out wipes what the phone kept, over plain HTTP too.** The family app's *Log off*, the console's *Sign out* and a session ended from the console (a profile disabled or signed out elsewhere) now each tell the device to drop its kept thumbnails and its Saved albums. Before, only the gallery's own switch button did; the others relied on the server's `Clear-Site-Data`, which browsers honour over HTTPS only, so on a home network over HTTP the next person on a shared tablet could open the last person's Saved albums with no signal.
- **A phone backup's last step is not abandoned.** For an administrator or a trusted family member the home computer files the batch while answering *finish*, which takes minutes for hundreds of photographs on a slow drive. The phone gave it the same half minute as a small answer, then sent it again and again while the first was still filing; it now waits up to fifteen minutes.

- **Phone backup on a slow or patchy link.** *Back up this phone* now sizes each piece to the speed it measures, from 256 KB to 8 MB (starting at 1 MB, or 256 KB on a link the phone calls 2G), so a dropped connection costs seconds. A piece that stalls is given up on and sent again, with a longer allowance after each drop in a row. With no connection it waits for one and carries on as soon as the phone is online again or the page is back on screen. One file the server turns away is marked and the rest carry on; only being signed out or a full disk ends the run. The check and the finish ride out drops too, and Stop abandons the piece on its way at once. Closed part-way, the screen says next time how many files did not finish. Nothing changes on the server: pieces still carry on from its own count.
- **The backup drill runs every week by itself.** *Verify my backup* on Admin → Health now also runs on its own once every seven days, when nobody is using the library (`backup_drill_days`, Advanced settings → Backup; 0 is never), and the Health page says when the next one is due. The week's health digest on the Overview gains a fifth line, **Backup drill**: passed, failed (something to act on), or no drill for more than nine days. A scheduled drill that fails is sent to the notification address as the copies' names and counts, never a path (new event `backup_drill`).
- **No empty tiles, however fast you scroll.** Every tile now shows a blurred preview of its own photograph, its shapes and colours, before the photograph itself arrives, and the photograph fades in over it. The previews are a couple of dozen bytes each and come a few hundred to a request, asked for further ahead the faster the scroll goes, so a fling on a phone far from home no longer runs past bare coloured squares. Over a 300 ms, 2 Mbit link a phone showed an empty tile for 87 to 97% of a scroll before and none after. The previews are made from the smallest thumbnails, the first time a part of the library is opened and then quietly for the rest in the background, and kept in `placeholders.db` beside the thumbnails (made again from them at any time; not in the index or its backup). Who sees a preview follows the same rule as the thumbnail: admins see everything, a family member nothing hidden or explicit. Thumbnails the previews have just been allowed for are shown from the phone's own copy without asking the server about each again. `python tools/bench_scroll.py` measures a scroll through 200,000 items on a desktop and on a slow phone.

- **Screen readers name every field.** An axe-core check of the family app and fifteen console pages found the gallery's Sort menu with no name, the search box not saying it opens a list of suggestions, the viewer's filmstrip reachable only with a mouse, and twenty console fields (Google client ID and secret, passphrases, mail settings, the AI server's address, folder paths and more) named only by a placeholder that goes silent once something is typed. Each now has a name in English and Tamil. The console no longer stops a phone from zooming, and its fields are 16px on a touch screen so Safari does not jump in when one is tapped. `tests/test_accessible_names.py` fails on a new field added without a name.
- **A sweep for hidden and explicit items.** A new test asks every family-app address that takes an item number for a photograph an administrator hid or marked explicit, as a family member, and fails if any answers. All 38 refused; the one address allowed to answer (whether you sent an item for screening) says only that.
- **The Control Panel stops only Ninaivu.** Stopping a stuck start ended any process whose command line said "ninaivu" anywhere, and a portable copy's own Python, its ffmpeg, or an editor with a file open in the Ninaivu folder all do. If such a program had taken over the process number of a Ninaivu that had already ended, it could have been stopped. Now only `python -m ninaivu` (or one of its modules), the installed `ninaivu` command or the Ninaivu program itself counts. This also fixed a test that failed whenever the tests were run from a folder called Ninaivu.
- **Every address answers on an empty or a damaged library.** A new test asks all 240 GET addresses as an administrator, a family member, a guest and somebody not signed in, on a library with nothing in it and on one holding an empty file, a JPEG cut short, a video and a HEIC that are noise, a PNG whose header claims 3.6 billion pixels, a silent WAV, a Tamil file name with punctuation and a folder link that loops. It found the editor's **Auto** failing with a server error on the enormous PNG; it now says there is nothing to suggest. *Show in folder* on a computer with no file manager (a Linux server, Docker) answers "not available here" (503) instead of a server error.
- **Three console pages answer faster** (measured with `tools/bench_app.py` on a made-up library of 200,000 photographs, best of two): *Copies* from 661 ms to 69 ms on every opening, the check that each photograph's place in the library is where its row says from 580 ms to 288 ms, and *Performance* no longer holds each opening and Refresh for 0.3 s to measure the processor when it was asked within the last two minutes.
- **Inside the code:** the gallery's queries (`query_assets`, the clauses that narrow it and one item by id, 700 lines) moved from `storage/db.py` into `storage/db_query.py`; `db.py` re-exports every name, so callers are unchanged. `db.py` is down from 3,705 lines to 3,031.
- **Hairstyles that keep the face.** Sudar's Magic tools gain a **Hairstyles** card: short crop, bob, long straight, long wavy, curly, braid, two plaits, jasmine plait, bun, fringe, oiled side parting and a neat beard. Choosing one finds the faces the way the retouch studio does, marks that person's hair and the room the style needs (past the shoulders for long hair, above the head for a bun, the jaw for a beard) in pink, and their face, every bindi or sindoor and everybody else in green. With more than one person, *Whose hair* picks who. Only the pink goes to the AI server's *Paint and ask* workflow, and after every drawing the green is put back from the photograph byte for byte, so the face cannot drift however the model behaves. The marked area can be painted larger or smaller before drawing, and **Draw it** again gives another try. Without a face model it says so and the hair is painted by hand. The card is always there; until the Creative Studio extension has a Paint and ask workflow it says what is needed. The hairstyle ideas under the prompt and typed requests such as "give her a bob" take the same path when that workflow exists. Every style name is in Tamil. No new model is downloaded.
- **What each person sees.** Admin → People has a new block that shows, for every profile, how many items the family app lets them open and why the rest is withheld: outside their folders or dates, somebody else's *Only to me*, explicit, screenshots and documents, hidden, or recordings. The administrator's line says they see everything, and a last line shows what anybody sees with nobody signed in. It counts with the family app's own visibility gate, it is for administrators only (`GET /api/privacy/people`), and it changes nothing.
- **Saved albums for when there is no signal.** The family app on a phone keeps the last six albums a family member or administrator opened (their order and screen-sized thumbnails, up to 240 photographs each, for thirty days). When Ninaivu cannot be reached, the offline bar offers **Saved albums**: the albums, a grid of each, and a photograph at a time. Kept for that person only and wiped on sign-out or when somebody else signs in on the device; hidden and explicit photographs, originals and guests are never kept, and each album opened while connected is kept again from what that person may see now. `offline_albums` in config.json switches it off for the household.
- **Who, where and when in one search, in Tamil too.** The search box already read "Amma at the temple, 2019" as a person, a year and a picture to look for; now "அம்மாவுடன் கோவிலில், 2019ல்" reads the same way. Tamil months and years with their endings ("2019ல்", "மே") are dates, a name or a place written in Tamil is found with the endings Tamil puts on it, and the family's words for each other cross scripts: a person named Amma is found as அம்மா or Mom, Paati as பாட்டி or Grandma, whenever only one person this viewer can see is named by that word. Tamil words for what a photograph shows (கோவில், கடற்கரை, கல்யாணம், பொங்கல், தீபாவளி and about forty more) lose their endings for the caption and voice-story search and go to the image model in English. Nothing is downloaded; the chips under the search box say what was understood.
- **Suggested albums for trips and festivals.** An administrator in the family app sees **Suggested albums** in the left column: trips (several days away from home, home being the town most of the library was taken in, with the day's occasions a night apart joined into one trip) and festival years (as the festival albums find them). **Make album** makes an ordinary album, which each person sees with only the photographs they may open; the bin and explicit photographs are never put in. **No thanks** turns a suggestion down for good. Nobody else sees a suggestion before it is made an album (`GET /api/event-albums`, admin only). Dates and places only, nothing downloaded; `event_albums` in config.json switches it off.

## 4.3.1 — 14 November 2026

- **Desktop startup and Linux integration.** Startup failures show a visible error dialog, right-clicking the Linux tray icon offers Quit, and all three desktop shortcuts launch the installed application directly. Fresh-install checks use an isolated user environment and validate the packaged behavior.

- **A better-fitting Control Panel.** The window measures its content and returns the space used by startup progress when it finishes, while preserving a size you choose.
- **Less background work and a responsive panel.** Hidden logs are not read until opened, background events yield to the interface in batches, and temporary power-sensor failures no longer stop future readings. The Linux installer checks the packaged sizing and event-handling behavior before release.

## 4.3.0 — 14 November 2026

- **Straighten also turns a Live Photo's moving preview.** The gallery reads the still's saved correction for its companion clip, including after Undo. Both original files stay unchanged.
- **A Debian installer for Linux.** Install the `.deb` on Debian or Ubuntu and open Ninaivu from the applications menu. The package includes Python; your library, models, logs and optional extras stay in your home folder through upgrades and removal. Windows and Mac keep their portable downloads.

- **Easy view, for a grandparent (a trial, off until switched on).** With `easy_view` on under Advanced settings, a profile can see the family app calmer and larger: the biggest photographs, bigger words and buttons, and the add, make and rearrange buttons out of the way. The person turns it on in Your profile, or an administrator turns it on for them on the console's People page, and it follows the profile to every device. Under each photograph the viewer says, in large letters, who the family named in it, where and when it was taken and how long ago, and a caption the family wrote; **Tell me** reads that aloud in Tamil or English, in the voice letters are read in or the device's own. Made only from what the index already knows; nothing is guessed and nothing is sent anywhere.
- **Young faces, older names is styled again.** A missing brace in `moments.css` had put its whole page's styles inside a reduced-motion rule, so on most devices the page drew unstyled.

- **Verify my backup.** A Backup drill on Admin → Health restores five photographs chosen at random from every copy (the second disk, the off-site copy, Google Drive and the Secondary) into a temporary folder, and checks each one against the library's content fingerprint rather than against the copy's own record. It also unpacks the newest index backup. The page says passed or failed for each copy and lists any file that did not come back intact. Nothing in the library or in a copy is changed, and the temporary folder is removed afterwards.

- **Every picture in the guides is the app as it is now.** All 29 screenshots were retaken after the premium restyle, the flat buttons, the new menus and icon, the Folders screen, the console pass and the Import changes, and the Tuning, Screening and Handover pages have pictures for the first time. The console guide gains a Screening section in English and Tamil, the tour of the screens describes the first day's seven steps, and the three guide PDFs are rebuilt. `python tools/take_screenshots.py` takes them all again from a sample household, so the next restyle can do the same in a few minutes.

- **A setup check in the console.** *System → Setup check* looks at ports, drives, Tailscale and permissions and says, line by line, what is fine and what to do about what is not, in plain words, in English and Tamil. It names a port another program took (so phones' saved addresses stopped working), whether Network access is on and the address phones use, and what the Mac's, Windows' or Linux's firewall does, with the command to allow the port. It names a drive that is not plugged in, a disk that is nearly full, and copies of the index kept on the index's own disk. With Tailscale it says whether it is installed, connected, given HTTPS certificates, and whether Funnel is on. It says when macOS keeps Ninaivu out of a library folder (Full Disk Access), when a folder can be read but not added to, when Ninaivu's own folder is open to other accounts, and when Ninaivu runs as root. It only looks: nothing is changed and nothing outside the computer is contacted.

- **Review duplicates side by side.** The Duplicates view's *Review & clean up* opens a screen with every copy of a photograph in its own column: name, folder, when it was taken, size, pixels and sharpness, with whatever differs between the copies highlighted, and *Zoom in together* to compare the same corner of each at full size. Exact copies (the same bytes, by content fingerprint) and look-alikes (a burst, a resized or re-sent copy) are one list, filterable by either. An administrator keeps one and chooses *Hide the others*, *Merge into the kept one* (each person's favourite and stars, every album and a written caption carried onto it first) or *Not duplicates*; keys 1–9 choose, ← → move between groups. **Nothing is deleted and no file is touched**: hidden copies stay on disk, admins still see them as every hidden item, and *Set aside* lists each decision with *Put back*. A family member can compare but not decide, and only ever sees copies they are allowed to see. The old "Keep only the best" buttons, which sent copies to the bin, are gone from this screen.

- **A weekly health digest for administrators.** The console's Overview has a new **This week** block under "Is everything safe?": the last seven days' damaged files (found by the storage check, unopenable when added, scan errors), free space on each library and index disk compared with a week ago, failed jobs (photographs the job engine set aside, archive runs, test restores, scans, background work failing now) and drive status (library folders not connected, drives logging errors). The last twelve weeks are kept under it. An administrator signed in to the family app sees the same four lines at the top of the gallery and can hide them until next week; family members and guests see nothing (`GET /api/health/week`, admin only). With notifications set up, each finished week is sent on Monday as counts only (new event `weekly_health`). Ninaivu notes the free space every six hours in `health-week.json` in its state folder; nothing in the index changes.

- **The family app opens faster on a phone far from home.** The photo editor and Creative Studio load the first time **Edit** is pressed instead of with every page, a phone that has opened the app before shows the home page from the copy it kept when the server is slow to answer (and checks it against the server's own as soon as that arrives), and the app's files are fetched ahead quietly once the page has settled. Over a 300 ms, 2 Mbit link the first opening went from 5.4 to 4.8 seconds and a later one from 1.6 to 1.4.

### Audit and clean-up

Several things were removed because they are no longer wanted; nothing here touches an original.

### Removed

- **Making videos smaller.** Compress & Replace, Tidy copies and the smaller-videos trial are gone from the console's Large files page, with their routes (`/api/admin/large-files/compress`, `/api/admin/large-files/extra-copies`, `/api/admin/video-trial`). The page keeps Keep and Delete, and still marks a video that is damaged at its source. A compression waiting in the queue from an earlier version is dropped at start; a video already replaced stays as it is, with its original in the bin as before.
- **Display copies.** The code that made the smaller copies of the two-computer set-up (not made since 4.0.1) is gone, and anything it left in the state folder (`display/`, `mugil-display.db`, `video-trial/`) is removed at start. An original that is on the Secondary only is still sent for and shown as it is, and **Bring every original back** is unchanged.
- **The light-library estimate.** `ninaivu space` and `/api/admin/space` say where the bytes are by kind of file, year and folder; they no longer estimate what smaller copies would save.
- **The stand-alone read-only replica.** `--replica-of`, `--replica-primary`, `--replica-wake` and the `ninaivu replica` command, which a Raspberry Pi ran, are gone. The Secondary of two computers serves the family as before.
- **Debian 12.** The Linux download is opened on Debian 13 before a release and no longer on Debian 12. (Python older than 3.14 went in 4.1.)

### Fixed

- **The console loaded its opening page twice.** The first progress message after it opened, describing a scan that had ended earlier, drew everything again: six requests asked twice at every opening (23 down to 17).
- Two tests that failed one run in many on a busy machine.

### Housekeeping

- 74 strings no page asks for any more are out of both languages.
- The Tamil guide's *Remote access* page had no *Speed away from home* section; it has now, in both languages, with the phone's kept home page.
- Comments in the two-computer family view no longer say the removed `--replica-of` and `ninaivu replica unit` still work.
- The guide pictures and PDFs were retaken: the Large files picture still showed Tidy copies and the smaller-videos trial.
- Pictures of pages written by a browser test (`page-shots/`) had been checked in; they are removed and ignored. Two functions nothing called are gone.
- The roadmap described 0.1.0; it now says where Ninaivu stands, what is open and what is not planned. The front pages of the guide said 3.5.1 and 0.1.0.

## 4.2.0 — 13 November 2026

4.2 improves the family app on phones and makes dialogs, sharing, uploads and photo editing more consistent. It also includes the Control Panel activation fix from 4.1.1. Library, profile, storage and server logic are unchanged.

- **Dialogs keep focus where it belongs.** Opening, dismissing and returning from dialogs follows the same keyboard and touch behavior across the family app and Admin. Escape and backdrop dismissal restore focus, and phone dialogs follow the visible viewport when the keyboard opens.
- **Search fits the phone.** Mobile search stays within the available screen, with clearer loading and empty states instead of moving beyond the viewport.
- **Uploads report their actual progress.** The upload dialog shows bytes sent and the server's finishing stage, prevents duplicate submissions, and allows the same file to be selected again after a failed attempt. Touch devices get a direct photo-picker prompt.
- **Sharing works more naturally on iPhone.** A generated link can open the device's share sheet where supported. Clipboard failures offer a selected link to copy manually, and results from an older dialog no longer overwrite the current one.
- **The photo editor fits touch screens and landscape layouts.** Controls have larger touch targets, the preview and tools fit the available viewport, and editing, saving and downloading give clearer feedback.
- **Viewer gestures handle interrupted touches correctly.** A cancelled pointer gesture no longer changes photographs, and secondary mouse buttons do not begin a swipe.
- **Browsing and actions are more consistent.** Gallery, album, archive and editor interactions share clearer feedback and responsive layouts. Browser regression checks cover these journeys in Chromium and WebKit, including phone-sized layouts.

## 4.1.1 — 12 November 2026

- **Opening Ninaivu again restores the existing Control Panel.** The desktop event queue keeps running after a callback or tray error, and another launch is acknowledged only after the window has been shown. The panel is briefly raised to the foreground, then returns to its original window level. Library, profile and server logic are unchanged.
- Regression checks cover repeated window activation, callback recovery and delivery acknowledgements, including a real Tk window where a display is available.

## 4.1.0 — 12 November 2026

- **Clearer logos for each app.** Ninaivu Album uses a strong-blue home and photograph, Admin uses orange controls, and the Control Panel has its own N mark. Logos inside the app are larger and transparent; desktop and phone icons keep their background tiles. Startup images and installer artwork follow the same designs.
- **The source launcher reuses its workspace Python.** A checkout already set up with a supported `.venv` starts with that interpreter before looking for a system Python, including a workspace set up with the portable installer's bundled runtime.
- **CI no longer fails on its own tooling or leaks package imports between tests.** The root-layout check recognizes ESLint's configuration, and the no-Flask launcher checks run in separate interpreters so later Windows tests keep their package imports intact.

- **The JavaScript is linted.** ESLint's recommended rules run in the Lint job over the front end and the browser tests, as Ruff does over the Python. Nothing is installed on anybody's computer and there is still no build step. The first run found no mistakes that reached anybody; the variables and parameters nothing read are removed.
- **The old import paths are gone.** The features that moved into `ninaivu/features/` in 4.0 kept their old module names for that release (`ninaivu.api.api_films`, `ninaivu.media.films`, `ninaivu.storage.films` and 49 more, each a small module standing in for the moved one). 4.1 removes all 52; every import, test and comment names the place the code lives. Nothing changes for anybody using Ninaivu. An extension that imported one of the old names must import the new one.
- **The downloads carry Python 3.14.** The Windows, macOS and Linux downloads bundle Python 3.14.8 in place of 3.12.15, with the same pinned packages (every one has a 3.14 build on each system), and every test job now runs on 3.14 with those exact versions: one Python tested and shipped, where two were tested.
- **Running from source needs Python 3.14.** The floor was 3.12. The Windows and Mac launchers install Python 3.14 when the computer has none new enough (winget or Homebrew first, python.org's signed installer otherwise), and a `.venv` made by an older Python is made again on the first start, so updating a checkout needs nothing done by hand: start Ninaivu with its launcher. On Linux, install Python 3.14 from the distribution first. The portable downloads carry their own Python and are not affected. The Docker image is on Python 3.14 too: it had moved to 3.15, which nothing is tested on.
- **In a new library, family members and guests see what is dated on or after the cutoff; admins see every date.** The cutoff starts at 1 January 2014 and is changed in the console, under Family app date visibility, with each role's range. Undated photographs are then with admins only, who can date them. A library already in use keeps what it had (nobody limited by date) until an admin chooses a range there: updating never hides photographs by itself.
- **The Primary of two computers keeps and shows its originals.** Freeing space on the Primary, and the smaller "display copies" it showed in place of originals it had let go (an AVIF of at most 2560 pixels, a 1080-line video), are removed: they were poor to look at. Nothing is let go any more and no smaller copy is made. If originals were let go before, the Two computers page says how many are on the Secondary only and offers **Bring every original back**: it copies each one back to its place, checked against its fingerprint, with its progress on the page, and stops before the disk is full. Until then such an original is sent for from the Secondary when opened and shown as it is. Once every original is back, the smaller copies are deleted from Ninaivu's folder.
- **The Overview says so when the photographs are in one place only.** With photographs in the library and nothing switched on that copies them (no second copy on another disk, no Secondary, no off-site copy, no Google Drive copy), the first line under *Needs you* is "Your photographs are in one place only", and it opens the page where a copy is set up. It goes as soon as any copy is on. Mostly for a home with one computer, where a failing disk would otherwise take everything unnoticed.

## 4.0.0 — 10 November 2026

4.0 is one program to open, with an icon for each of its three faces; two computers that can be paired, moved and replaced with proof that nothing was lost; and a count of how many photographs are in at least two places. Underneath, the app is put together from feature modules, one work plane and one visibility gate. An index 4.0 has opened is not opened by 3.x: read **Before you update**.

### One program to open, and its tray icon

- **Each download has one thing to open**: `Ninaivu.exe` on Windows, `Ninaivu.app` on a Mac, and `ninaivu` at the top of the Linux folder. It opens the Control Panel and starts Ninaivu. Opening it again brings the window that is already open to the front instead of starting a second one.
- **The tray icon belongs to the Control Panel.** Closing the window puts it in the tray, the icon brings it back, and **Quit** leaves Ninaivu running for the family. The tray used to be a program of its own beside the panel; `--tray` now opens the same program, minimised. Where the desktop has no tray (some Linux desktops), closing the window closes it, Ninaivu keeps running, and opening Ninaivu again brings the window back.
- **The Linux folder holds `ninaivu`, `app` and `logs`.** `ninaivu` is a small program, so a file manager runs it on a double-click where it used to open a script in a text editor. `./ninaivu --server`, `--where`, `--bring` and the rest work as before. *Open Ninaivu* is gone.
- **The Setup scripts are retired.** `Setup Ninaivu.command` and `Setup Ninaivu.sh` are removed. A checkout starts with `python -m ninaivu`, and its other starters (`start.cmd`, `start.sh`, `Ninaivu.command`, the Control Panel double-clicks) are in `launcher/`.
- **Every release is checked by opening its one starter**, as a double-click does: the panel must come up and start Ninaivu, and the check then sees Ninaivu answering. A missing tray icon on a build machine with no desktop is reported to check by hand.
- **Updating has a window of its own.** **Update…** in the Control Panel (**Update or go back…** when this copy came from an older one) opens it: the three steps, with **Open the downloads page** and **Show the folder** a press away, and going back to the older version when there is one. Ninaivu still never looks for updates by itself; the page opens only when you press the button. When a newer copy opens beside an older one, it asks in the same look: which versions, what comes across and where, and then ticks off each step as it is done (the older one stopped, the library brought here) before saying what to do next. A move that fails says why and can be tried again. These replace the line of small print at the foot of the panel and the plain message boxes.
- **Three app icons, one for each face.** A rounded roof over a photograph card, in the same cream on each: a sunrise on the blue family app, three sliders on the violet console, and a green power sign on the dark Control Panel. The Control Panel's is the one `Ninaivu.exe` and `Ninaivu.app` show (the Dock, the taskbar, the tray and the Linux menu), since that is what they open. Phones pick up the new home-screen icons the next time the app is added to the home screen; a browser may keep the old tab icon until its cache clears.
- **Ninaivu, Ninaivu Console and Ninaivu Control Panel on the Desktop.** The first time the Control Panel opens it puts the three on the Desktop, each with its own icon. The first two start Ninaivu if it is stopped and open the page once it answers; when Ninaivu is already open they only open the page. On a Mac, told that Ninaivu may not use the Desktop folder, it places nothing and does not try again at every start. A shortcut you delete is not put back, and a newer copy that brings the library across takes over the ones still there. `python -m ninaivu.desktop.shortcuts --add` or `--remove` puts them back or takes them away. `Ninaivu.exe --open family` (or `console`) does the same from a terminal.
- **On Linux, `--add-to-menu` is for the application menu only.** It used to put *Ninaivu* (the Control Panel) on the Desktop as well, which would now sit beside the family app's shortcut of the same name; the copy it left there is taken away the next time it is run.
- **A proof cut short can be made again.** A proof on the Two computers page may read a whole disk. One stopped part-way, or cut short by a restart, left its record as "proving" and the proof was refused from then on ("Make a plan first"); after moving the Primary there was no way to make that plan again. A stopped proof now goes back to planned, and one a restart cut short is taken up as planned.
- **One oddly named file no longer ends a census.** A Linux disk can hold a file name in bytes that are not UTF-8 (an old camera's, a zip made on another system). One such file anywhere in a library or in the Secondary's originals ended the census with an error, so nothing on that computer could be planned or proved. It is now listed, planned and proved like any other, and named in a list of missing files if it is lost.
- **An occasion's number is what opening it shows.** The occasions list counted a Live Photo's clip and a RAW+JPEG pair's RAW file as items of their own; it now counts a pair once, like the gallery, albums and On This Day.
- **Searching by picture is immediate for a profile whose library folder is gone.** It was ranked over the whole library and then narrowed to nothing; now there is nothing to rank. What anyone may see has not changed.
- The console's Stop dialog no longer says to start Ninaivu again with `start.cmd`: it says to use the tray icon, or to open Ninaivu again (`Ninaivu.exe` in its folder on Windows).

### The Secondary shows the family app while the Primary is off

- **A paired Secondary serves the family's view from its own Ninaivu**, on its own family app, with nothing to set up there: no service file, no `--map` and no sudo. While the Primary does not answer, the family browses the read-only copy the Primary last sent, and the page says so. While the Primary is awake, a page opened on the Secondary is sent to the same page on the Primary. The photographs are the Secondary's own originals; nothing on the originals disk is written.
- **Untick it on the Primary and it is withdrawn.** The Primary tells the Secondary over the pairing, and the Secondary stops serving the view and removes its copy (`mugil-handover/` and `mugil-family-view/`), never the originals. If the Secondary is away, the Primary asks again every five minutes. The Secondary also stops on its own once the Primary has not been heard from for 7 days.
- **The read-only copy names the household's computers.** Its banner and its refusals speak of the Primary and of this computer by their names ("the main computer" when the Primary gave none), not of a Pi and a Mac mini.
- **A family setting changed on its own reaches the Secondary.** Changing only the content filter or open browsing now makes a new hand-over.

### Switching to two computers, with proof that nothing was lost

- **A census, a plan and a proof** are on the Two computers page. *Take a census* lists every photograph on this computer with its fingerprint, with its progress shown. On the paired Primary, *Plan* says what will happen to each file, with totals and a filter by outcome. *Prove nothing was lost* checks that every fingerprint seen before the change is on at least one of the two computers after it, says passed or failed, and names every missing file. Only a passing proof marks the change done. None of it moves or changes a file.
- **The two-computers guide gives the safe order** for making a pair of two one-computer Ninaivus: a census on both computers with the disk plugged in, then pair, plan, bring the photographs in, and prove.
- **Moving the Primary to another computer, and unpairing, are planned and proved the same way.** Moving the Primary lists what only the old Primary holds; the plan and both censuses travel in the full export, so the new Primary proves every photograph is on it or on the Secondary. That holds whether the export is brought in from the console or with `ninaivu restore`. Unpairing says what each computer keeps, and each then proves its own side.
- **An unplugged drive's empty mount folder counts as away, not as an empty library**, so a census taken with the disk unplugged can never let a proof pass having checked nothing.
- **Replacing the Secondary's disk is planned and proved too.** On the paired Primary, **Plan** has a list of the changes it can plan: pairing, replacing the Secondary's disk, moving the Primary and unpairing. For a new disk, the plan says how many files, and how much, only the Secondary's disk holds, names each by its path, and says to bring them in before the disk goes; after the new disk is in and the originals are sent again, the proof checks nothing was lost.

### How many photographs are in at least two places

- **Every copy is counted the same way.** The second disk, the Secondary, the off-site copy and Google Drive each record, as they confirm a copy, which photographs (by fingerprint) they hold. From that record Ninaivu says how many photographs are in at least two places, of all of them, and each copy's own status and counts. A photograph not fingerprinted yet is counted in the total but never as in two places, since nobody can say where its copies are.
- **Each copy can be test-restored.** The off-site copy brings three random files back into a temporary folder and compares their fingerprints; the Secondary is asked to read three kept originals back from its disk and report theirs.
- **On the Health page, under Copies:** how many photographs are in at least two places, of all of them, with a line for each copy (the second disk, the Secondary, the off-site copy, Google Drive) saying how many it keeps and when it last finished, or that it is off or has a problem. Opening it only reads the record; nothing is sent or checked.

### Two computers with HTTPS on the Secondary

- **A Secondary with Use HTTPS on can be paired.** The Primary always knocked at `http://`, so a Secondary on HTTPS hung up and the Mugil page said it "answers, but its family app cannot be reached". It now says it speaks HTTPS when the Primary looks for it, and the Primary uses `https://`.
- **The Primary trusts the Secondary's own certificate, and only that one.** A Secondary on HTTPS serves a certificate from its own home authority, which no other computer knew, so even `https://` was refused. The Secondary now hands over that authority when it is found. The six-digit number both screens show covers it, so a computer in between would show another number. When pairing with a code typed on the Secondary, the authority is part of the code's proof. From then on the Primary trusts that authority alone for the Secondary. The system's authorities are not used for it, and a certificate from anyone else is refused.
- Both computers need this version for a Secondary on HTTPS. A Secondary on plain HTTP pairs as before, with the same numbers.

### Two computers: the Secondary keeps the originals in its library folder

- **The library folder itself can be chosen as the place for the originals.** On the Secondary, *Where should the originals be kept?* used to refuse a library folder ("Keep the originals in a folder of their own"). Choosing it now keeps the originals there: the folder above it becomes the originals folder, so the library is `<originals folder>/<library folder name>`, the layout the Primary sends into. It works for the Secondary's own library (asked first, as before; that computer then stops showing it as a library) and for the Primary's library copied onto the big disk by hand, even under another folder name: the copy carries the library's id (`.ninaivu-library`) and is known by it. A library that is a whole disk is refused with what to do instead.
- **Photographs already in the chosen folder are checked at once, and the Primary marks them as in sync.** Each is read and fingerprinted on the Secondary; the Primary then sends nothing for a file at the same path with the same size and fingerprint, only puts back its modified time, and sends what is missing or different (a different file is set aside, never written over). No *I have finished copying* is needed for a folder that already holds the library.

### The Raspberry Pi publisher is retired

- **The Primary no longer writes a hand-over into a shared folder for a Pi.** The Secondary is the always-on computer now. `ninaivu replica publish`, the hand-over folder routes, and the `replica_dir` and `replica_every_minutes` settings are gone, with the Pi page of the guide. A Pi or a Secondary already serving the view as a service of its own (`ninaivu replica unit`) keeps working, and the guide marks that as the old way.

### Underneath

These change nothing a household sees; they make the next changes smaller and safer.

- **Numbered migrations.** A change to the index's shape is a numbered step, applied once, in order, in one transaction, and recorded in the database itself. Step 1 is what 3.7 has, so a 3.7 index is up to date as it opens. Step 2 adds where each photograph is, step 3 the record of copies. A failed step changes nothing and stops the start; an index a newer Ninaivu has stepped further is never stepped back.
- **Settings declared once.** Each setting's environment variable, range and precedence is written beside it, and the settings page of the docs is made from those declarations. All 62 variables give the same settings as before.
- **The route manifest and one visibility gate.** Every one of Ninaivu's routes says who may call it, and the app will not start with one that does not. The list of all of them is kept with the tests, so a change to who may call what shows up in review as a changed line. What a person may see (private items, folders, date limits, the shields) is decided in one place for every gallery list, single photograph, album, person, place, story and share, with each answer the same as before, request for request.
- **The supervisor.** The background jobs (the backups, the drive watch, the second and off-site copies, the sidecars, the AI passes, the two computers' keepers, the family app's copy sent to the Secondary, the family view served there, the nightly storage check's schedule, the tailnet certificate's refresh, and others) run on one supervisor that says what each needs of the computer, how far it has got and its last error. Still on their own threads, as workers rather than schedules: the scan, the archive job, the cloud upload, the job engine and the model host, and the old `--replica-of` process's keepers.
- **Feature modules.** Each of the 26 features outside the core (photo books, memory films, letters read aloud, the family tree, time capsules, the photo frame, voice stories, Then and now, Our Year, festival albums, smart albums, stacks, sent for screening, the handover plan, Ask Ninaivu and the rest) has a manifest saying its routes, tables, settings, switch and the computer it needs, and the app is put together from those manifests. Twenty-four of them are packages of their own under `ninaivu/features/`. Descriptions of photographs and the change journal have a manifest and stay where they are: the core's search, engine and history read their stores directly. The old import paths of the moved ones still work in 4.0 and go in 4.1.
- **Fingerprints and locations.** A photograph up to 64 MB is fingerprinted while it is being indexed, from the bytes already read for its thumbnails, instead of in a later pass. Large videos, and every photograph of an index made before 4.0, are still fingerprinted by the later pass. The new locations record says where each photograph is, kept up to date by the database itself; for now the only place it records is the library.
- **The copy contract and the ledger.** The four kinds of copy answer to one contract, and each writes the ledger as it confirms a copy, without changing how it copies. A failure to write the ledger never stops a copy. The ledger is also filled from each copy's own records every half hour.
- **Front-end page modules and the generated `api.js`.** `api.js` is now made from the route manifest, one function per route. The console's Folders, Visibility, Large files, Health, Library settings, People and Uploads pages, the extensions and the Gemini key, and the recycle bin, and the family app's map, upload, sharing and duplicates review, are page modules fetched the first time they are opened. So are the family's moments and the things it makes (the frame, time capsules, books, films, Our year, Then and now, a life story, festivals, young faces, Ask Ninaivu, asking the family and the family tree): the gallery now fetches about 200 KB less before the first photograph, a fifth of what it fetched, which a phone away from home notices. The gallery's always-visible parts are modules of their own too (the sidebar and filter bar, the selection bar, the search box), so `app.js` is the gallery's wiring: 2,800 lines where it was 3,900. The console's Overview stays in `admin.js`, as the page it opens on.
- **New photographs come before the AI passes.** Descriptions, voice stories and the moments in videos wait while the library is being scanned, and carry on once it is done; the console says "new photographs are being added first". They never make the scan wait.
- **The analysed count is of what that person may see.** The library counts sent to the family app included how many items had been analysed, counted over the whole folder: hidden, flagged and other people's "Only to me" items too. It now counts only what that person may see, like every other number there.

### Before you update

- **The first start copies the index first.** 4.0 adds two steps to the index, so its first start makes the usual copy in `backups/before-update` before changing anything. Leave room for it on the index's disk: a start that cannot make the copy does not go ahead.
- **Going back means restoring the copy made before the update.** Once 4.0 has opened the index, 3.x does not open it: it stops and says which copy to restore. *Go back* in the Control Panel does that restore for you and gives the older folder its library again, as the copy before the update left it; without the panel, `ninaivu list-backups` and `ninaivu restore` do it. Nothing done in 4.0 since is kept, and the photographs are not touched either way. Every 3.x index still upgrades to 4.0 and to every later version.
- **Both computers of a pair must be on 4.0.** Serving the family view from the Secondary, withdrawing it, the census and proof, and the Secondary's test restore are asked for over the pairing, and a 3.x Secondary does not answer them.
- **Remake the Mac apps the old Setup made.** The *Ninaivu* and *Ninaivu Control Panel* apps that `Setup Ninaivu.command` put in Applications point at files that are gone and no longer open: delete them and use the portable download's `Ninaivu.app`. On Linux, `sh launcher/start.sh --remove-from-menu` and then `--add-to-menu` replace the menu entries.
- **Turn off an old replica service on port 80.** If a Secondary served the view as a service of its own (`ninaivu-replica`), stop it with `sudo systemctl disable --now ninaivu-replica` once the Secondary is on 4.0: both would answer on port 80.

### Going in 4.1

- **The old import paths of the moved features.** Code that moved into `ninaivu/features` (for example `ninaivu.api.api_films`, `ninaivu.media.films`, `ninaivu.storage.films`) can still be imported by its old name in 4.0. 4.1 removes those names; an extension that imports one should import from `ninaivu.features` instead.

## 3.7.0 — 5 November 2026

### Searching and the gallery, quicker (sweep of 5 November)

Measured on a library of 200,000 made-up photographs:

- **A search answers sooner.** A gallery search for a common word went from 630 to 427 ms, a two-word one from 75 to 51 ms, and a page of the Creative Studio's picker from 155 to 73 ms. The words are matched against the index, the descriptions and the voice stories as one list (`UNION`) rather than three tests on every row.
- **A list is not counted when its page already says how many there are.** A page shorter than was asked for holds the rest of the list, so its length is the total; most searches fit in one piece of the gallery, and every one of them counted every match a second time. A search too long for one page is counted once while it is scrolled, not once per page.
- **The gallery's layout is built without a dictionary for every photograph.** After a change to the library the whole layout is worked out again; on 200,000 photographs that went from about a second to three quarters of one. Byte for byte the same answer.
- **Opening a log or a file from the tray no longer waits for the program that shows it**, which on some Linux desktops kept the tray's menu waiting until that program closed.

### Quicker copies and checks, and background work that keeps going (audit of 5 November)

- **The copy before an update, and every bundle, is compressed on several cores.** It stays level 9 and within about 0.2% of the old size, and is still one ordinary gzip file, so every Ninaivu, older ones too, restores it. On one core this was most of the update copy's eight minutes.
- **Checking a bundle reads it once instead of three times**: the daily check, *Go back*, and restoring the index from Google Drive. Checksums during a check are worked out on several threads, a few files per thread at a time (a million-file export no longer queues every file at once), and the first mismatch stops the rest.
- **A restore from Google Drive that fails its check leaves nothing behind**, where a retry used to take the half-checked index for a checked one.
- ***Go back* says "Nothing was moved" for a damaged bundle** instead of crashing.
- **Background checks no longer stop for good on one bad answer.** On the Pi, one garbled reply from the Mac mini ended its checks on whether the mini was awake; an unexpected error in the archive health check ended every later daily check, silently. Both now log it and try again.
- **A model download cut off part-way removes its `.part` file** (77 MB left behind), and **a garbled reply from the notification webhook no longer stops the email** going out.
- **Two computers:** the Primary no longer keeps a lock in memory for every original it ever fetched from the Secondary, and tidying fetched originals no longer removes a folder another download is still writing into, or gives up when a folder goes from under it.

### A progress card in the Control Panel

- **Whatever holds up a start shows how far it has got**, in a card under the Control Panel's buttons: the step, a bar and a percentage, how long so far and, once it can be judged, the time left. It covers a restart (the old server finishing what it has in hand, then the new start), an index moved or switched to another folder, one brought in from another computer, the copy before an update, and a check or repair of the index, whose bar now moves within each database rather than only between them. A start or restart begun from the console, the tray or at sign-in is followed as well as one begun in the panel. Where a step cannot say how far it has got, the bar moves without filling rather than showing a made-up figure. It replaces the thin line that only moved.
- **A start that is stuck can be stopped.** One that has not moved on for 15 minutes is shown as stuck, the panel stops waiting on it, and **Stop this start…** ends it after saying what that does at its step (a move is tried again at the next start, a check done again, a repair keeps the original). Only a Ninaivu process is ended; one waiting on a disk that does not answer is said to be. A start stopped this way never counts as a failed start after an update.
- **The Control Panel window no longer freezes or refuses to close.** It read the run file, the server's settings and the log on its own thread every second, so an index on a drive slow to answer made it "not responding"; all of that now runs on threads of their own, and the window only draws. It closes at any time: a start or stop carries on without it, and a restart left half-way is finished by the restart helper. Saving the panel's settings from more than one thread is done one at a time.
- **Checking the index is much quicker on a hard disk.** The check read a database in the order of its tables, which on an index on a USB hard disk was a great many small reads far apart, and a large index took an hour or more with no sign of progress. Each database is now read straight through first, at the disk's full speed and on a thread of its own a database ahead, while there is memory free to hold it, and the check then reads from memory; the bar shows the reading by the byte. After a move, which already compared every file with the original, the databases are only opened and their tables listed.

### The index folder in Advanced settings

- **`state_dir` can be changed from Advanced settings** on a one-computer Ninaivu and on the Primary: Ninaivu reads the index already in the folder given, from the next restart. It shows what is in that folder first and asks for the administrator's password. Nothing is copied or moved; the index used until then is kept as it is, and deleting the forwarding note (`index-location.json`) beside it goes back. Refused for a folder with no index, an index in use, one a newer Ninaivu opened, or one that moved away. Never written into `config.json`; not offered on the Secondary or on a copy following another computer.

### Two computers run apart, then paired

- **What only the Secondary has comes into the Primary's library.** A household that ran the two as separate one-computer Ninaivus, and imported more on the one that becomes the Secondary, pairs them and presses **Look on the Secondary** (Mugil → Two computers, on the Primary). The Secondary lists every file in its originals folder the Primary never had, and its own versions of photographs the Primary also has. **Bring them in** copies each into the Primary's library at the same path, checked against its fingerprint, with its own date. A version that differs from the Primary's goes beside it as `<name> (from <Secondary>).<ext>`, so neither is lost. Not brought in: what the Primary has under another name, the Secondary's recycle bin, photographs somebody deleted on the Primary, and folders that are no library of the Primary's (listed, to move into a library folder). Nothing on the Secondary is changed, moved or removed, and the next run does not send any of it back.
- **A one-computer Ninaivu can keep its own library as the originals when it becomes the Secondary.** Choosing a folder that holds its library (an N300 with `NinaivuMaster/Ninaivu Archive`) asks first, then stops showing it as a library without moving or changing a file. It waits while sidecars are still being written.
- **Sidecars Ninaivu wrote are read back** for photographs new to an index: names on the faces where they were, albums, stars and favourites, a written description, a corrected date and the place. Only Ninaivu's own sidecars, only to fill in what nobody here has said, and a face somebody here confirmed is never renamed. Turn on XMP sidecars on the computer whose work should travel, before bringing the photographs over.

### Moving the index

- **A move that meets one bad file no longer starts over.** A file that reads back differently from the new folder is copied once more; if it still differs, the console says whether the current disk or the new drive is at fault. What was copied is kept, and moving to the same folder again continues from it.
- **An empty folder made beforehand, or a copy made by hand, is accepted.** Only what is missing or different is copied; out-of-date files in the copy (an old journal, a run file) are removed. Moving back to the folder the index came from works too.
- **Permissions, free space and links are checked before Ninaivu restarts**, so a restart is not spent on a move that cannot work.
- **Safe while other programs write.** Ninaivu's own work (describing, scanning, consolidating, backups, sending to the Secondary) does not run during a move and resumes after it. On Linux a program still writing in the index folder is waited for, up to five minutes; files that change during the copy are copied again.
- **The move says how far it has got**: the Control Panel shows copying and checking with a percentage, and no longer gives up on a long move after an hour. Every step is in the server log.
- **After a move every start uses the new folder**, for the AI models and the Control Panel's files too, not only the start that moved it. The stop command finds a moved index.
- **The console's status is right**: the current folder and its free space, what forwards to it, a waiting move, the last move with its date, or a failure with where it tried. It waits through the restart and shows the result by itself. Records copied in from another folder are ignored.

### Checking and repairing the index

- **A damaged index is found and repaired at start.** After a move, after an error such as "database disk image is malformed" was logged, or when asked from the console (Migration → Check now and restart), Ninaivu checks its databases before opening them. A damaged one is copied aside unchanged, then repaired: its indexes rebuilt, or the whole database rebuilt from everything still readable, keeping photo ids. A repair is used only if it passes SQLite's full integrity check; otherwise the original is put back as it was and the console points to Backup & health. A backup is never restored without the administrator.

## 3.6.0 — 4 November 2026

### Moving the index

- Move the index from the browser administration console. Moves verify the copy, restart the server, and keep the old folder as a recovery copy with a forwarding note.
- Review and clean up verified recovery files from the console. Added or changed files stay, and the forwarding note keeps old launchers working.
- Portable upgrades and **Go back** follow a relocated index and preserve shared library locations. Startup locks and ownership checks prevent inactive program copies from opening the same library.

### Linux

- Linux opens as an application with a Control Panel, application-menu entries, and optional sign-in startup. New installations keep the index in `~/.ninaivu` in the user’s home folder; existing libraries and explicit locations are preserved.
- **Go back to an older version gives it its library again.** A library brought from an older portable folder into `~/.ninaivu` is moved back on Go back, so the older version opens it instead of an empty one. An update whose library would have to move to another drive now says so before anything is moved.
- **One download, for x64, checked on Debian.** Every release's Linux download is opened and used on Debian 12 and 13, as well as Ubuntu, before it is published. The arm64 (Raspberry Pi) download is no longer made.
- **A low battery is the computer's own.** A consolidation paused for "battery is low (0%)" on a laptop at 94%: the first battery Linux listed was a touchscreen pen's. Only the computer's batteries count now, and "on battery" means no charger is plugged in.
- Drives and folders whose names have a tab, a newline or a backslash are matched to where they are mounted.
- **View logs** shows the server started from the menu: the launcher writes where the Control Panel reads, and its log is readable by its owner only.

### Updating

- **The copy before an update says how far it has got**: copying, checking, verifying, packing. On a large index it takes several minutes, and a start that only said "copying" looked hung and was stopped.
- **A copy left by an interrupted start is cleared at the next backup**, instead of being kept for a day: three stopped starts had left 7.7 GB.

### Mac

- **Exporting the index from the Mac app no longer runs out of open files.** A Mac lets an app opened from Finder hold only 256 files open at once. A full export of a large library (961,507 files) failed with "Too many open files" about 700,000 files in, and the console's own pages failed with it. Ninaivu now asks for up to 10,240 when it starts, and says in its log how many it may hold.

### Smaller things

- Improved Control Panel mode switching, unavailable-drive messages, and stop helpers after index relocation.
- Fixed HEVC compression on computers with many CPU cores and updated build dependencies; the Extras page installs the same versions of torch, transformers and sherpa-onnx as the tests use.

## 3.5.1 — 2 November 2026

This release includes the changes prepared for 3.5.0 below. The 3.5.0 tag
was created before the macOS build and test fixes; its release gate stopped
publication, so 3.5.1 uses a new tag without moving the old one.

- Fixed the macOS build check for pure-Python wheels and allowed 90 minutes
  for the Apple-silicon test suite.
- Corrected macOS test expectations for equivalent Unicode filenames and
  the Control Panel’s available screen height.
- Updated the guide build dependency pypdf to 6.21.4.

## 3.5.0 — 1 November 2026 (not published)

### Bringing the index to another computer

- **One start at a time.** Bringing in an index is done as Ninaivu starts, and on a large library it takes a while. Opening Ninaivu again meanwhile started a second one, which opened the old, empty folder and began indexing the whole library from nothing while the first went on unpacking. A second start now waits: the Control Panel follows the start already at work, and a second window says what it is doing and stops.
- **Faster.** The export is unpacked and checked in one pass, every file against its checksum as it is written, instead of reading it three times over. Import no longer waits for the separate check first; it checks everything itself and keeps the index that was there if anything is not right. Export works out its checksums several files at a time, and once instead of twice.
- **It says how far it has got,** unpacking and checking in percent, and every import ends with a line saying the index is in place, or why it is not.
- **The library is found on this computer.** An index from a Mac names its library at `/Volumes/…`, which a Linux or Windows computer does not have; it is now looked for where this computer mounts its disks, and the folder chosen here is used when it carries the library's id or holds the index's own photographs.
- **The first day asks first:** start a new library, or bring the index from another computer. Bringing one in chooses the photographs folder without indexing it and goes on to Import, in three numbered steps.

### Two computers

- **Originals are sent four at a time.** Each one used to wait for the Secondary to write it to its disk before the next began.
- **The Primary can move with its index.** Bring the Primary's index to a new computer and it carries on as the Primary, sending to the same Secondary with no pairing again; the computer it left is told that another has taken over and becomes a single computer again, its library as it was. An index cannot be brought onto a Secondary.
- **Addresses that change are followed.** A Secondary that is no longer at its address is looked for on the house network and Tailscale, and taken only when it answers with the pairing's own key; the Secondary follows the Primary's address the same way.
- **Mac and Linux.** The Secondary finds its originals disk again when it is mounted at another path or moved to another system. Names with accents or Tamil vowel signs, which a Mac's older disks write differently, are no longer lost in a rebuild or sent twice after a copy made by hand.
- **On Windows, originals arriving together into a new folder are all kept.** Windows sometimes answers a path that does not exist yet in its long form (`\\?\C:\…`), and one original in each run was refused as a path no library holds; the same check in the second copy and the recycle bin is fixed with it.
- **Pairing on the Secondary starts with nothing to type:** tap it on the Primary when both show the same number. The address and a code are still there, folded away.

### Smaller things

- **AI models finish downloading when the connection drops for a moment,** carrying on where they stopped; a model cut short is no longer called damaged.
- **Files this computer's user may not read are said to be that,** once, with how to let Ninaivu read them, instead of being named one by one as files that could not be read.
- **A stop no longer names every part as stuck** when the scan took all of its time.
- Voice stories and letters read aloud use sherpa-onnx 2.
- **The Mac download says macOS 14 (Sonoma) or newer,** which its packages already needed (it said 12). It is built on macOS 15 now, since GitHub retires its macOS 14 machines, and a package that would need a newer macOS than 14 stops the build.
- The guide site asks search engines not to list it, and the release workflow can publish to a separate public releases repository.

## 3.4.0 — 27 October 2026

### Phones back themselves up

- **Sync apps that send under a temporary name now work.** FolderSync on Android (by default) and several other apps send each file as `IMG_0001.HEIC.tmp` or `.IMG_0001.HEIC.part` and rename it once it has all arrived. The phone inbox used to refuse such a name, so those apps never backed anything up. Now the file is held as sent, answered about while it waits, and filed when the app renames it, with the same checks as every phone backup (recognised by its content if the library has it, kept byte for byte). The app may delete its own unfinished file; one it never renames is let go after two days. Works on the always-on computer too.
- **The Overview says when a phone has gone quiet.** A new check, **Phones back themselves up**, names any phone with a key that has neither checked in nor sent a file for two weeks (Tailscale switched off, the app closed for good, a new phone), so a backup that stopped is noticed before a phone is lost.
- **Step-by-step setup for iPhone and Android**, in English and Tamil, under Backup → Backing up by itself: Tailscale left on, PhotoSync sending every night while the phone charges, FolderSync on a schedule, the settings that keep originals exact, and sending years of old photographs once over the resumable backup screen.

### Faces waiting for a name

- **The Faces tab no longer says "99+" for good.** It counted every unnamed group of three or more faces, and a library with hundreds of thousands of faces always has hundreds of those, mostly strangers in the background. Now **Needs you**, the Faces tab and the People & access dot count only the unnamed faces seen in **25 photographs or more**, somebody who keeps turning up and is worth naming, and the Overview calls them **Faces seen often, without a name**. The Faces page still lists every group, largest first.

### Every screen checked

Every screen of the family app and the console was opened on a computer and a phone, light and dark, in English and Tamil, and checked by machine and by eye.

- **Fields no longer fold flat.** The password fields in Your profile and the format and size choices in Export had squashed to the height of their text.
- **Faint text reads.** In the light look the palest grey and the blue under white button labels were below the contrast a reader needs; both are a shade deeper, so every primary button, hint and count now reads at WCAG AA. Amber and green words in the console (Performance, Activity, AI models, Server) are deep enough to read on white.
- **Tamil labels are readable.** The small spaced capitals that head groups in English (the sidebar's People and Albums, the menus, the console's sections and table headings) came out in Tamil as tiny letters pulled apart. In Tamil they are a readable size and set solid. The search suggestions, the "selected" count and the no-match message are in Tamil too.
- **On a phone:** the viewer's heart, share, details and voice buttons keep their full width instead of squeezing to 21 px; a filter's remove cross is a 24 px target; the console no longer scrolls sideways on Health, Visibility and Move to another computer in Tamil; and the console's guide card steps aside so each page starts with what it is for.
- **The sign-in picker** is as wide as the household: two or three faces sit together instead of at the far ends of a wide card.
- Every field in Advanced settings and the AI server workflow form has a name a screen reader can say.

### Quicker console pages

- **Pages that read the whole library on every open now remember or read less.** Measured on a library of 210,000 items: the folder picker for a profile's folders and the suggested locations were each most of a second on every open and are now remembered until the library changes; the duplicates review and the sidebar's count of duplicates read only the duplicates instead of every item (a quarter of the time or less); the largest-files list counts through the size index instead of reading every item; and the Space screen works out how fast the library grows in one read instead of three. Nothing they show has changed.

### Fourteenth audit

The fixes for the project audit of 26 October (docs/development/audit-2026-10-26.md):

- **A sign-in on the Pi belongs to one account.** When an account was deleted on the Mac and another made before the Pi's next copy, the new account was given the old one's number, and a family member still signed in on the Pi became that account there, an administrator included. The Pi now keeps a sign-in only for the same account (number, username and when it was made), still turned on.
- **A new password or "Sign out everywhere" on the Mac now signs the Pi out too**, as does turning a profile off. Sign-ins begun on the Pi after it are kept.
- **An upload no longer fills the space kept free for the index.** The space was checked by the size the browser gave for the file, which is usually none; the file is now written a piece at a time and refused before the disk falls under 2 GB free, also when several arrive at once.
- **A setting changed on its own reaches the Pi.** The content filter, open browsing and the other family settings travel with the hand-over, but only a changed index made one due, so the Pi kept the old setting until something else changed.
- **Video copies no longer run Python in the moment between starting ffmpeg and ffmpeg running**, which is not safe in a server with threads and was seen to crash a trial copy; ffmpeg is lowered in priority once it has started instead.

### Fixed

- **Maintenance mode shows family members the downtime notice again.** A signed-in family member got an empty, broken gallery instead of the notice, both on a page already open and after a refresh, and the gallery did not come back when maintenance ended: the screen lock's watch on the page's requests replaced the notice's own. The two now work together. An open gallery also asks every minute, and whenever it comes back into view, whether maintenance has started, and once it ends (or another mode is chosen) the gallery comes back by itself within ten seconds.
- Install on the AI models page and in Home & Extensions no longer fails with "No such file or directory" for the app's own Python after Ninaivu was moved or renamed while running: it follows the app to where it is now, and when it cannot (the app replaced or in the Trash) it says to quit and open Ninaivu again instead of failing.
- Stop in the Control Panel works after Ninaivu.app was moved, replaced or put in the Trash while running. It had failed with "No module named 'ninaivu.server.stop'", because what it needed was only looked for when the button was pressed.
- After such a move the console's **Restart** (and an index import's restart) runs from where Ninaivu is now instead of failing on the folder that is gone, and a package installed then says it is used once Ninaivu is opened again.
- An index import keeps this computer's **Maintenance mode** as it was: an export made in Maintenance mode no longer shuts the family out of the computer it is imported on, and leaving Maintenance there no longer brings back the other computer's mode and Tuning profile. A read-only Pi's own settings (which hand-over it serves, the Mac's address) are kept too.
- **An index import keeps this computer's own settings.** A full import used to bring along the other computer's ports, address and HTTPS, so the Mac came back on HTTPS and the import page, still on http, counted for ever. Ports, network, console, HTTPS, Tuning and the AI models folder now stay as this computer had them, and the page notices a server that has gone away: after a few minutes it says Ninaivu has not come back and names restart.log and server.log.


## 3.3.0 — 26 October 2026

Ninaivu 3.3 takes what a family member sends for screening out of every family member's view at once, until an administrator decides, and open galleries catch up by themselves within ten seconds. The index can be moved to another computer more safely: the export answers at once, goes only into an empty folder, and is read through and checked before any import is offered. On a phone, a dot on a console section always has a count behind it. The Control Panel reads cleanly on Linux (no boxes, dark on Xfce and KDE, sharp on scaled screens), sample paths are this computer's, Tamil shows on Linux desktops, and the thirteenth audit's fixes are in.

### Console on a phone

- **A dot on a section now always has a number behind it.** On a phone the console's sections (Review, People & access, Backup & health) wear a dot when something is waiting, but the dot followed a list of its own: **Backup & health** was lit by a handover plan nobody had written yet, and **People & access** by faces without a name, while no tab inside either showed a count, so the dot could not be traced to anything. Every page that **Needs you** points at now shows its count on its tab (People, Faces, Straighten, Health, Handover, as Uploads and Screening already did), and a section is marked only when one of its tabs shows a number.
- **The dots and counts keep up on every page.** They were only brought up to date while the Overview was open, so after approving uploads or clearing problems on their own pages the dot and the Screening count stayed as they were. They now follow the same ten-second clock everywhere, and approving an upload or clearing the problems list updates them at once.
- **One count of problems.** The Health page's pill counted at most the twelve it lists while **Needs you** counted up to fifty, so the two could disagree; both now give the same number.

### Sent for screening, at once

- **What a family member sends for screening leaves the family's view straight away.** It used to stay in the gallery until an administrator decided. Now it is gone for every family member the moment it is sent, the sender included: the gallery, albums, search, smart albums, films, the photo frame and share links, everything that follows who may see what. Administrators still see it, and it waits in the console's Screening queue. **Ignore** puts it back exactly as it was; **Hide**, **Mark explicit** and **Delete** apply on top of that. While it waits, what the AI read of it is kept, so an item that comes back has lost nothing. The Folders page shows such an item as hidden, "held while an admin screens it".
- **Open pages catch up by themselves.** When an item is kept "Only to me", sent for screening, or hidden, flagged or deleted by an administrator, every family member's open gallery brings itself up to date within ten seconds, with nobody reloading. The page that made the change does it at once.

### Thirteenth audit (26 October)

- **A live photo's clip stays held with its still.** Sent for screening, a live photo's still and its clip both leave the family's view; but another family member could take back a request for the clip alone and the clip came back while the still still waited. Taking back a request now brings back only what that person asked for, and only once nobody is still asking about anything in the group: the still, its clip and its RAW come back together.
- **Keeping a stack apart takes only true or false.** The text `"false"` kept a stack apart, and a list for a body was a server error. Anything but `true` or `false` is now refused before anything is written.
- **Search inside videos counts only what the viewer may see.** How many clips had been looked into, and how many scenes they held, were the whole library's, so a guest learnt how many clips there were in folders and dates they cannot see. They now count only the clips that viewer may find.
- **Compress knows its own copy on FFmpeg 9.** FFmpeg 9 writes a video's filming date twice, and the copy was then taken for one whose tags had changed: a second **Compress** made a second copy, and **Replace** encoded the video all over again. The same date written twice is now the same date; a date that really changed still counts as changed. The smaller-videos trial's "tags kept" is right on FFmpeg 9 too.
- **Tests that failed on the Mac for the wrong reasons.** The Control Panel's log-height test on a screen with no room to grow, rapidocr 3.10 asking for the headless OpenCV that is already there, a video test pattern too small for the Mac's encoder to shrink, a film test counting years in UTC, the real-model tests picking up an earlier test's empty model folder, untracked files in the checkout's root, and an upgrade test stopped by a newer trigger before it reached its repair.

### Moving the index to another computer

- **Export says "Preparing…" the moment it is pressed.** Before anything else, the export measures every thumbnail and face crop to see whether the drive has room, and on a large library that takes about half a minute; until now the page said nothing at all while it did. The console now answers at once with **Preparing: measuring what goes in and checking it fits…** as step 1 of 5, and the room check runs in the background. A drive that is too small is said as the export's result.
- **An export goes only into an empty folder.** A folder with anything in it already, an older export included, is refused before anything is written, with what is in it and a request to choose a different, empty folder. The server checks it, not only the page. What a computer leaves in a folder by itself (`.DS_Store`, `._` files, `Thumbs.db`, `desktop.ini`) does not count.
- **Checking an export reads every file in it before the import is offered.** **Check** still says at once what the export holds, from its list; then it reads each file in it against the size and checksum written when it was made, with a progress bar, files and percent, while nothing is changed. **Import and restart** is offered only when that has passed, and the server refuses an export whose check failed. An export cut short on its way to the drive, or with a damaged file, is now found before the restart rather than after it, and the damaged file is named.
- **Room to unpack is checked before the import.** An import unpacks the export beside Ninaivu's folder and keeps the old folder too; when that drive has too little room, the check and the import say how much is free and how much is needed, and nothing is asked for.
- **Clearer words when an export cannot be used.** A folder holding only an export that never finished says so, and asks for the export to be made again. The import button says **Preparing the import…** at once, and while Ninaivu restarts to do it the page says how much it is unpacking. Every message about exports and imports, the ones with a folder or a file name in them included, is now in Tamil too.
- **An export that this computer may not open is no longer called damaged.** An export is private to the account that made it. Carried from a Mac to a Linux computer on a drive that keeps owners, it arrives whole but belongs to the Mac's account, and the import said it "cannot be read as a Ninaivu export… may be damaged". It now says the file is there but this computer will not let Ninaivu open it, and gives the one command that fixes it (`sudo chmod a+r "<the file>"`). An empty file, one cut short on its way to the drive, and a drive that cannot be read each have their own words too.
- **The import page no longer counts for ever.** While Ninaivu restarts to import, the page cannot ask it anything, and it used to say "Waiting for it to answer again" however long that lasted. Now any answer, a request to sign in again included (the imported index has its own sign-ins), counts as Ninaivu being back. No answer for longer than the import should take (five minutes, plus time for the size of the export) says **Ninaivu has not come back**, how to start it again, and where the restart and the server wrote what happened on that computer. The page keeps checking and shows the result if it does come back. A restart that never happened, with the same server still answering and the import still waiting, is said too.
- **An import keeps how this computer is reached.** A full export carries the old computer's settings, and with them its ports, its network and console switches, HTTPS, its tuning and where its AI models are. After the import's restart Ninaivu could answer on another port or address than the page waiting for it. The household's settings and library folders still come across. This computer's ports, network, console, HTTPS, tuning, hardware and models folder settings now stay as they were here. That includes a computer that never chose between HTTP and HTTPS: its next start would have switched to HTTPS because the other computer's certificate came with the import, and the page waiting on `http://` never heard from it again.
- **The console's restart starts Ninaivu even without a `.venv`.** Where the launcher ran Ninaivu on the Python it found, because it could not make a `.venv` there, the restart helper refused with "Ninaivu's Python environment is missing" and left Ninaivu stopped. It now starts the server on the same Python it was running on.

### Control Panel

- **Headings read cleanly on Linux.** The small-caps headings (THIS COMPUTER, RESOURCE MODE, the card titles) set their letters a hair space apart, and a Linux desktop's font may not have that character, so Tk drew a box between every letter. On Linux they are now plain upper case, and **Restart** loses the arrow that drew as a box there too. The Mac and Windows look is unchanged.
- **No boxes on the Linux download.** Its Python's Tk draws with X's own fonts only, with no fallback to another one, so the shapes on Start, Stop and the status (▶ ■ ● ○ ✕), the password dots and curly quotes and dashes could all come out as boxes. Where the panel finds such a Tk it says those in plain letters instead (**Start**, **Running**, `...`, `*`). A Linux Python with the desktop's own fonts, and the Mac and Windows, are unchanged.
- **Dark on Xfce and KDE.** Set to follow the computer, the panel only asked GNOME whether it was dark, so on MX Linux and Xubuntu (Xfce) and on KDE it stayed light. It now reads Xfce's theme, KDE's colours and a theme named in `GTK_THEME` too.
- **Sharp on a scaled Linux desktop and on older Windows.** A Linux desktop scaled up for a high-density screen says so in `Xft.dpi`, which Tk does not read; the panel now does, and grows its fonts to match. Windows before 10 version 1703 is told the panel draws for the screen's real density, as later ones already were, instead of getting a blurred enlargement.
- **The last lines are no longer cut off.** A notice that wrapped onto a second line, or the update advice below it, came after the window had measured itself, and stayed cut off at the bottom however long the panel was open. The window now grows for them.

### On every computer

- **Sample paths in the console are this computer's.** The hints in the folder boxes (adding an import source, the library, the second copy, restoring, rebuilding from the Secondary, a keepsake drive) showed `D:\Photo Archive` or `/Volumes/Backup` whatever Ninaivu ran on. They are now written the way the computer Ninaivu runs on writes them: `/media/you/…` on Linux, `/Volumes/…` on a Mac, `E:\…` on Windows, in English and Tamil. The refusal of a system folder gives this computer's example too.
- **Tamil letters on Linux desktops.** The Linux download now carries the same Noto Sans Tamil as the Windows one, so a browser on a Linux computer without a Tamil font of its own shows Tamil instead of boxes. Macs keep Tamil Sangam MN.

## 3.2.0 — 26 October 2026

Ninaivu 3.2 keeps family members to clean content everywhere: screenshots, documents, near-explicit items and photographs of people in only their underwear stay out of their search and smart albums, and explicit items are kept from them by one rule on every page. Family members can send photos and videos to an administrator for screening, and a Screening queue on the console lets an administrator ignore, hide, mark explicit or delete them, one or many at once. The first day asks whether one computer or two will keep the library, and a Secondary can be copied to by hand. Search results can be picked on a phone by holding a finger on a photo, the whole index can be exported and imported from the console, a slow start is no longer called a failure, the slowest pages on a large library are much faster, and writing down what is said in videos is gone.

### One computer or two, from the first day

- **The first day asks how many computers will keep the library.** One computer has the steps it always had. **Two computers: this one is the Primary** adds **Pair with the Secondary** after the library folder: it finds a waiting Secondary by itself (tap it when both screens show the same number), or shows a code for the Secondary to type. **Two computers: this one is the Secondary** has no library steps: it asks for the originals folder on the big disk, how the originals first arrive, and the Primary's address and the code it shows. **Mugil → Two computers → Set up step by step** opens the same steps again later.
- **The Secondary can pair with the Primary's code.** Until now the code was shown on the Secondary and typed on the Primary. Now either computer can be set up first: the Primary shows a code (`POST /api/admin/mugil/code`), and the Secondary is given it with the Primary's address (`POST /api/admin/mugil/join`; `mac-mini` or `100.64.1.2` will do). A Primary that is off or out of reach is said in words, and the Secondary keeps waiting to be found.
- **Copying the library by hand.** For a large library, *I will copy them myself* lets the household copy each library folder onto the Secondary's disk (`mugil_copy_mode` `manual`). The Primary waits until **I have finished copying** is pressed; then the Secondary reads every file copied and writes down its fingerprint, with progress on the page, carrying on after a restart where it was. The Primary then sends only what is missing or different: a file found at the same path with the same size and fingerprint is kept without crossing the network and given the Primary's modified time, and a different one is set aside, never written over.
- **The first copy starts about a minute after pairing**, not at the next day's run. Before it starts, the Primary compares what is still to send with the room on the Secondary's disk and says so when it will not fit (on the console and in the notifications); what fits is sent. The Secondary's console lists the Primary's library folders and their sizes, and both say when the two run different versions.

### Sent for screening

- **Family members can ask an administrator to look at photos and videos.** **Send for screening** is in the viewer and on the selection bar, so one item or a whole selection goes at once, from the gallery or from search results. The family member says what it is (a screenshot or a document, not suitable for everyone, or something else) and can add a short note. Nothing about who sees the item changes when it is sent: it stays in the family's gallery until an administrator decides, and pressing the viewer's button again takes the request back.
- **A Screening queue on the console.** Under the queues, beside Uploads and Straighten, with its count on the tab and under **Needs you** on the Overview. Each item shows who sent it and why, opens full size, and can be **Ignored** (left as it is), **Hidden** (documents and screenshots), **Marked explicit** (adult content only, set by hand so no later pass undoes it) or **Deleted** (moved to the bin, which Recently deleted on the Folders page puts back). Choose several, or all, and decide for them at once. Each decision is written to the Activity log. Administrators do not get the button themselves, since they can hide or delete straight away.

### Twelfth audit

- **A smart album of words or a tag leaves out for a family member what their search does.** A smart album is a search kept under a name, and opened by a family member it still showed the screenshots, near-explicit items and underwear pictures their search leaves out; so did its count and cover in the sidebar, and a photo book or memory film made from it. Now all of them leave those out. A smart album of people, places, dates or kinds only is browsing, as before, and administrators still see everything.
- **Raising the underwear threshold, or setting it to 0, takes back the flags it gave.** Pictures the underwear check flagged explicit stayed flagged for good, and nothing told them apart from the content check's own flags. Each one it flags is now marked as its own, and a higher line, or the check turned off, shows again the pictures that no longer reach it. One the content check would flag on its own stays flagged, and so does one an administrator marked by hand.
- **Raising the explicit threshold takes back what the lower one flagged.** The scan that flags every score at the line flagged more when the line was lowered, but raising it again left those photos and videos flagged for good. Now the next scan shows again the ones whose score no longer reaches it, with their live clip or RAW. An administrator's own verdict stays, and so does a picture the underwear check flags.
- **After a change of picture model, old scores are not flagged at the new line.** Until a picture is tagged again it keeps the old model's score, on that model's scale (CLIP's run far over SigLIP 2's line of 0.005), and the new scan flagged nearly all of them explicit, emptying the family app until re-tagging caught up. Only scores from the model in use are flagged now.
- A live photo's clip and a RAW's twin are flagged with their photograph at once, instead of at the next scan. A screenshot that is already hidden is no longer flagged and unflagged again each time the library is checked. How much a hidden picture looks like underwear is forgotten with the AI's other readings of it.

### Picking several search results

- **Hold a finger on a photo to pick it, in search results and everywhere else.** On a phone or tablet, a search's results could only be picked all at once: there is no mouse to bring up each tile's tick, and the one **Select all** above **Best matches** took every result. Holding a finger on a tile for about half a second now picks it, without opening it, and each tap after that adds or takes away a photo until the cross on the bar ends it. The bar is the gallery's own, so adding to an album, favourites, download, export, who sees them and deleting work on search results exactly as they do in the gallery, for whoever is allowed each one. On a computer, the tick on each tile and Shift-click already worked in search results and are unchanged.

### Only clean content for family members

- **Explicit items are kept from family members everywhere, by one rule.** The fragment every family-facing query and the single-photo check already carry now leaves out explicit content too, so a page that forgot its own `nsfw = 0` (a new one, or one opened by its id) can no longer show it. Administrators see everything as before.
- **The explicit check flags more of what it was unsure about.** On the SigLIP 2 picture search the line moves from 0.01 to 0.005 (**Explicit threshold** in the AI settings, `explicit_threshold`). A family library had about 3,900 photos and videos scored between the two, shown to the family until now; the next scan flags them from the scores already there, without reading any photograph again. Screenshots and documents stay hidden rather than explicit, and a photo an administrator marked "not explicit" stays as it is.
- **The underwear check looks at videos too,** by the frame their search vector was made from.

### Family members' search

- **Search no longer brings up screenshots, documents or near-explicit items for family members.** Words typed or spoken into the search box, a tag picked from its suggestions, the picture search, **Similar photos**, Ask Ninaivu and moments in videos now leave out every screenshot and document, even one an administrator showed to the family file by file, and every photo or video the explicit check scored at half its line or more (0.005 on the SigLIP picture search). These were the items search brought to the top: a family library had 285 WhatsApp screenshots shown by hand and about 3,900 photos and videos scored just under the line. Browsing the gallery is unchanged, an item an administrator marked "not explicit" by hand is found again, and administrators still see everything.
- **Photographs of people in nothing but their underwear are flagged explicit.** A photograph of somebody in only a bra, only boxers or lingerie is flagged explicit, so family members see it neither in the gallery nor in search, the way adult content is kept from them. Swimwear at a beach or a pool is not. The check reads the picture vectors the library already has, so no photograph is opened again, and it runs with the SigLIP 2 picture search while **Flag adult content as explicit** is on. How sure it must be is **Underwear threshold** in the AI settings (`underwear_threshold`, 0.005; 0 turns it off): on a family library of 153,765 pictures 0.005 flagged 1,292, 0.02 flagged 328 and 0.05 only 130. Marking a photograph "not explicit" by hand keeps it shown. `python tools/try_revealing.py` shows how many pictures each line catches, and `--list` writes their paths to look through.

### Removed

- **Writing down what is said in videos is gone.** Ninaivu no longer listens to the family's videos, the **Said in videos** strip above search results and the subtitles in the viewer are gone, and the **Writing down what is said in videos** job no longer runs or shows on the console. Voice stories, speaking to search and the moments inside videos are unchanged. The words already written down, and the video frames kept for them, are deleted the next time Ninaivu starts.
- **Finding moments in videos is off.** Ninaivu no longer looks through long videos for their scenes, the **Moments in videos** strip above search results does not show, and the job is not listed on the Activity page. The moments already found are kept. `"video_moments": true` in `config.json` turns it back on.

### Restarting without a false timeout

- **A slow start is no longer called a failure.** The Control Panel, and the console's **Restart** behind it, gave up on a start after one minute and said "Startup is taking longer than expected". The first start after an update copies the settings and the whole index before it changes anything, and on a library of 210,000 photographs that copy alone takes about a minute, so every update ended in that alert while Ninaivu was fine. While it starts, Ninaivu now says which step it is on (bringing in an index from another computer, copying the index before an update, opening the index), the Control Panel shows that step and how long it has taken, and the wait lasts as long as the start keeps moving. Only a start that has gone quiet for a minute and a half, or that is still going after an hour, is reported, with the step it was on. A stop is waited on for up to 20 minutes instead of one, as the console's restart already did. The restart log names each step a slow restart waited on.

### Faster pages on a large library

Measured on a copy of a family index of 210,612 files with `tools/bench_app.py`, which asks every page of the family app and the console for itself.

- **Duplicates opens in a fraction of the time.** The review sends what it draws, each photograph's thumbnail, name, shape and size, instead of every member's whole record: the answer on a family library was 49 MB and 2.2 seconds, every time the view was opened.
- **A person's review queue on Faces** scores every unnamed face against that person in one step instead of one face at a time (1.3 s each time it opened). **The groups waiting for a name** and the **"Who is this?"** picker are kept until a face, a group or what is hidden from naming changes, instead of being counted from every face on every visit.
- **Exact copies and Fingerprints on the console** read what they need in a few statements. Exact copies asked ten thousand questions of the index on a family library, one handful for each group.
- **Then and now** scores only the photographs it compares, and **festival albums** have every year's festival days worked out while Ninaivu starts, which the first visit after a start waited a second for.

### Tidier code

- Six functions nothing called are gone.

### Moving to another computer

- **Export and import the whole index, from the console.** The Migration page has a new block, **Export and import the whole index**. **Export** writes one file to a folder you choose (a USB drive, say) with everything Ninaivu knows and has worked out: the index with names, albums, stories, hidden rules, the AI's descriptions, search vectors and faces, the settings and keys, and beside it the thumbnails, face crops, memory films, letters, photo books, coloured photographs and working copies. Ninaivu carries on while it is made. **Import** on the other computer reads the file first and says what it holds (made by which version and when, how many items, people, albums and stories), and then **Import and restart** has Ninaivu restart and put it in place before it opens anything, with the same checks as `ninaivu restore`. The index that was there is kept beside the new one, and an import that fails leaves it in use and says why on the same page. Nothing is worked out again on the new computer. The photographs and the AI models are not in the file: copy the library folders as they are, and download the models again from the AI models page.
- **The block shows exactly where an export or import stands.** While an export runs it says which of its four steps it is on (copying, writing a checksum for every file, reading them back, packing), with a bar, the files and bytes done of the total and how long it has run, and Ninaivu goes on as usual. It ends with **Exported** (when, how long, the file, its size and how many files are in it) or with why it failed. During an import the page says Ninaivu is restarting to put the export in place and how long it has waited, then shows the result: when, how long it took, and how many items, people, albums, stories and thumbnails came in. The last export and the last import are still shown after the page is reloaded or Ninaivu restarts.
- `ninaivu backup --full --out <folder>` makes the same file from the command line, and `ninaivu restore <file>` imports it.
- **Every backup now carries the thumbnail keys** (`thumb-keys.json`), which the thumbnails made since 3.0 are named by. Without them, thumbnails copied to a new computer by hand did not match the index restored there and were all made again. A backup from before this keeps the keys the computer has.
- A restore unpacks next to Ninaivu's folder instead of in the system's temporary folder, which on a Pi is memory.

## 3.1.0 — 25 October 2026

Ninaivu 3.1 gives memory films soft music of their own, written on this computer while the film is made, and shows where the long jobs over the library stand: a Background jobs list on the Activity page says, for each one, whether it is complete, how many are left, or what it is waiting for, and the photo viewer shows the description the on-device AI wrote. Compress & Replace makes HEVC and keeps 4K at 4K, the Advanced settings page has 33 switches instead of 71, and moving to a smaller computer keeps the AI's work. Photos are described several at a time, and on a Mac with Apple silicon the image encoder runs on Core ML beside the processor, more than twice as fast. Faces gains "Not bothered" for groups nobody will name and pages past the first sixty groups, and the eleventh audit's fixes keep a moved or folded library's let-go originals, settle a stuck update of the Secondary, and stop a second-copy name being taken twice.

### Seeing where the long jobs stand

- **Background jobs, on the Activity page.** One line for each job Ninaivu works through the whole library with: describing photographs, writing down voice stories and what is said in videos, finding moments in videos, the image model's tags, naming places, reading text in photos, finding faces, describing videos and fingerprinting files. Each says **Complete** with how many were done, **Left to do** or **Running** with how many are done of how many, **Off**, or **Not available** with what it is waiting for (a model to download, say), and how many photographs could not be done. The activity strip shows a job only while it runs, so a job that finished overnight, such as describing 180,000 photographs, left nothing on screen to say it was done. It is counted from the index itself, so it holds after a restart and between passes, and **Count again** counts afresh.
- **A photo's description in the viewer.** The details panel (**i**) shows what the on-device AI engine wrote about the photograph, under **Description**. The descriptions were only used by search before, with no page that showed one.

### Music under memory films

- **A memory film plays soft music of its own, as an iPhone memory does.** Ninaivu writes the music on this computer while the film is made (`media/film_music.py`): four gentle pieces (Morning light, Courtyard veena with a tanpura's drone, Together and Festival day), the one for the film's pace unless another is chosen. Nothing is downloaded and nothing is borrowed, so there is no song licence to keep. Then and now films get it too.
- **It fits the film.** The piece is written to the film's length and ends on a last chord that rings out with the closing card, the cuts land on its beat, each film gets its own tune (the same moments give the same one), and it fades in and out and gives way under every voice story and every clip's own sound, as a song always did.
- **Listen** beside the music plays a piece's opening before choosing it. **No music** still makes a silent film, and a song from the library or one somebody brought is used as before.

### Fewer switches

- **The Advanced settings page shows 33 on/off settings instead of 71.** The 2.x trials that proved themselves are simply on: the photo frame, time capsules, memory films (the writing model only drafts nicer chapters when it is there; without it the dates and places do, and the music needs nothing), Our Year, Then and now, A life in photographs, festival albums, photo stacks, Find this print, content fingerprints and the change journal, along with perceptual hashes, video poster frames, picture quality and occasions, which were on already.
- **The features that need a model follow the AI models page.** The on-device AI engine, voice search, colour photos, Talk about this photo, words spoken in videos, moments inside videos and Ask Ninaivu are on once the model each needs is on this computer, and not offered without it (`server/features.py`). There is one place to decide instead of two.
- **Fifteen tuning settings leave the page** (the folder lock, symbolic links, songs on import, the straightening and orientation settings, rescans and watching, the search phrases, letters read aloud and debug). They still work from `config.json`, the environment and the pages that own them, such as the Straighten page.
- Nothing a household turned off comes back on: a `false` saved in `config.json`, or the setting's environment variable at 0, still turns each one off.

### Large files

- **Compress & Replace makes HEVC, and 4K stays 4K.** The smaller MP4 is now HEVC (the Mac's own video engine, or libx265 elsewhere), at the video's own size instead of at most 1080p, tagged `hvc1` so Apple's players, Safari, Chrome, Edge and phones play it. It is about half the size H.264 was for the same picture, as the smaller-videos trial measured. An ffmpeg with no HEVC encoder makes H.264, also at the video's own size.
- **Only the size and the format change.** The date, place and camera tags, each stream's own tags and the rotation go into the smaller file as the original has them, the picture is not turned, and the file keeps the original's modified time. Replace no longer writes a tag of Ninaivu's own into the file, and a turn made in Ninaivu stays on the item. Tidy copies tells which library a video was replaced in from the Replace line in the audit log instead.
- **A video without sound can be compressed.** Screen recordings, and many drone and dash-camera clips, have no sound, and Compress and Replace failed on every one of them ("Stream specifier a does not match any streams"). The same was true of the Mac's display copies and the smaller-videos trial. They now copy the sound's tags only when there is sound.
- **Replace puts a copy in the original's place only when it is the copy this build makes.** A copy Compress made before this version (at most 1080p, turned upright, its rotation tag gone) is no longer used by Replace, which now compresses the original again instead, so a 4K video stays 4K. A copy that is used goes in without the tag that marked it as a copy.

### Two computers

- **The nightly wake follows the Mac's clock.** The Primary now sends its time zone with the time it wants waking, so a Secondary set to another zone (or to UTC, as a server often is) still wakes the Mac five minutes before its catch-up. A Secondary paired with an older Primary goes by its own clock, as before.
- **The Space page opens faster on a Primary.** The Optimize Mac storage figure in its forecast is kept for five minutes instead of being worked out again over the whole library on every visit.

### Moving to a smaller computer keeps the AI's work

- An index brought from a bigger computer keeps its descriptions, search vectors and faces, and only new photos are looked at. A computer with only the smaller description model never describes again what the large one described (that was already so).
- **Search vectors are no longer thrown away** when SigLIP 2 is not downloaded on the new computer. Ninaivu used to fall back to the older search model, delete every vector and tag the whole library again with it. Now it uses the light engine meanwhile and keeps the vectors, and search by description comes back as soon as SigLIP 2 is downloaded (AI models page).
- Photos tagged while the search model was missing get their search vectors once it is back. Until now they were marked as done and never found by description.
- A PC without PyTorch, with the on-device AI engine on and SigLIP 2 downloaded and 8 GB of memory or more, now counts as Full, so the vectors in the index are used for search there.
- When nobody chose the face model on this computer (an index brought without its config.json), faces are found with the model the index's faces were made by, so new faces are still matched to the people already named.

### Faces

- **"Not bothered" on a group waiting for a name.** A stranger in the background or a face in a crowd steps aside with one press, and the next group moves up. Nothing is deleted. The faces stay out of the groups waiting for a name, the review queues, Young faces and the "Who is this?" picker, and are never given to a named person by a regroup. New photographs of the same person stay hidden too: a regroup hides the new faces in a group made mostly of hidden ones. **Hidden from naming**, below the groups, lists them with **Show again** and **Bring them all back**, and naming a hidden face shows it again. A new search for faces keeps a face hidden, as it keeps a confirmed name.
- **Show more groups.** The groups waiting for a name stopped at the sixty largest, so on a large library the person you were looking for was often not there at all. The list now goes on a page at a time.

### Describing photos, faster

- Photos are described several at a time. Florence-2 writes a word for every photo of a batch in one run of its decoder instead of one run each, and a photo whose description has ended leaves the batch, so a long description does not hold up the short ones. Each description is word for word what describing the photo alone would write. A batch that fails together is described again a photo at a time, so one bad photo is still its own failure.
- The task's words ("Describe in detail what is shown in the image") are worked out once when the model loads, not for every photo.
- On a Mac with Apple silicon, Florence-2's image encoder, three quarters of each photo's time, now runs on Core ML on the processor and graphics processor (**AI image device** Automatic), handed to it at its one size. Left open-sized, Core ML split the model into 207 pieces and took 8 s a photo on the Mac mini; at its one size it takes 0.61 s, against 1.37 s on the processor, with the same output. The first start compiles it (about 4.5 minutes), kept in the compiled-model cache after that. Choosing Processor keeps it where it was.
- With the image encoder on Core ML, the graphics processor and the processor now work at the same time: the graphics processor looks at the next photos while the processor writes the words for the ones before, four at a time. The server hands the model 16 photos a call instead of 8, so the graphics processor is rarely left waiting. The words are the same.
- `tools/try_captions.py --batch N` describes N photos a call, as the server does, and says where each photo's time went: the image encoder, the text encoder and writing the words.

### Eleventh audit

- **A library that moves keeps the originals the Secondary holds for it.** With two computers and Free space on, a library folder that came back under another name (macOS mounting the disk as "… 1", another drive letter, a move to another disk) left the record of its let-go originals at the old name. The next scan found them missing and removed their rows, names and albums with them, and opening one found nothing to send for. That record, and what the Secondary confirmed, now move with the library.
- **Folding a folder inside another brings its let-go originals back first.** Removing one of two nested library folders, or adding a folder around one, moves the rows of the inner one to the outer; a let-go original could not follow and could never be sent for again. They are brought back to this computer first, and when the Secondary is away nothing is changed and the console says so.
- **An update of the Secondary that stopped half-way no longer refuses every later one.** One that took longer to start than the helper waits for, or a computer that lost power during the switch, left it "under way" for ever.
- **A second-copy name given to another file is not written over.** On an exFAT, NTFS or FAT32 disk, "what?.jpg" is kept as "what.jpg"; a real "what.jpg" added later went under its own name, set the first one's copy aside and took its place. It now gets a name of its own.
- **Removing a library folder warns when some of its originals are only on the Secondary.** With two computers and Free space on, removing a folder (not one inside another, which brings them back first) forgot its let-go originals, and the console said only that your files were not touched. It now says how many are kept only on the Secondary, points to **Bring every original back**, and asks before going on.

## 3.0.0 — 25 October 2026

Ninaivu 3.0 is the two-computer release. A household can now give one computer the library (the Primary, such as a Mac) and another the originals (the Secondary, an always-on Linux PC with a big disk): the Mac keeps display copies, the Secondary keeps every original and the copy out of the house, wakes the Mac for its night's work, takes phones' files while the Mac sleeps, is updated by the Primary over the pairing, and can rebuild a new Mac's library. Every scan now runs one way, on the job engine, and its switch is gone. Every download carries the same Python 3.12.15, Linux opens with a double-click and gets an arm64 download, and every download is used before a release. It also brings a library that keeps its thumbnails when it moves, a second copy that goes onto any kind of disk, a space report and forecast, a trial of smaller videos, Maintenance mode, photo stacks to try, explicit videos checked across their whole length, drives found as they are plugged in and taken out, and two audits' fixes.

### Starting from a checkout on Linux

- **`sh launcher/start.sh` says what to do when it cannot set itself up.** A checkout on a drive that takes no links (FAT, exFAT or NTFS, such as a USB stick or a live system's storage partition) used to end on "Ninaivu needs Flask, Pillow and NumPy to run"; the launcher now says to move the folder onto the computer's own disk, and on Debian, Ubuntu or MX Linux without venv support it names `sudo apt install python3-venv`.

### Scans

- **One way to run a scan.** Every scan now works on the job engine, which was the `job_engine` switch under Advanced settings in 2.x; the switch is gone. Text, faces, pictures for sound files, video moments and fingerprints are one list of tasks that carries on after a stop or a restart, and a file that crashes a worker is set aside instead of stopping Ninaivu. A handful of new photographs, as the watcher finds them, is worked through on threads of the server, on the same list, without starting a process per core first. Faces, and videos on a computer without ffmpeg, always use worker processes.

### One library, any path

- **A library that moves keeps its thumbnails.** Until now a thumbnail was named after the library folder's full path. When the library moved to another disk, or a drive came up under another name or letter, or the library was opened on another computer, every thumbnail was renamed: 366,000 files on a large library. Each library folder now gets a name of its own for its thumbnails at the first start of this version. It is kept in the state folder (`thumb-keys.json`) and goes with the library when it moves (**Migration**, `ninaivu reroot`, or a confirmed relocation). So new thumbnails are never renamed again. Thumbnails made before keep their names until the library is next moved, when they are renamed once. A copy of a library added as a library of its own gets its own thumbnails, even though it carries the same `.ninaivu-library` marker.

### Copies that survive any kind of disk

- **The second copy goes onto any disk.** A library on a Mac or Linux disk holds names that an exFAT, NTFS or FAT32 drive or a Samba share will not take, such as `Diwali: day 2.jpg` or `what?.jpg`. Until now each of those failed on every run of the second copy, and Samba quietly stored some under stand-in characters. Before copying, the second copy now works out the kind of disk (the same rules **Will it fit?** reports with). It writes a file whose name that disk refuses under the name Will it fit? suggests, and adds `(2)` when another file already has that name. The record keeps where each one went, and a plain text file at the top of the copy, `NINAIVU-NAMES.txt`, lists every such file beside its place in the library, so the copy can be read back by hand. **Restore from this disk** and **Check the copy** find them where they are and put them back under their own names. On a disk that keeps every name (APFS, ext4), nothing changes.
- **A file too large for the disk is said, not retried.** A file over 4 GB on a FAT32 drive is left out and counted, with a few named, instead of failing again on every run. The Mugil page says how many and that an exFAT disk takes them. It also says how many files are kept under other names.

### Two computers, on the console

- **A photo on the Linux PC only is shown from its display copy.** Opening a let-go photo used to fetch the whole original from the Secondary every time, and showed nothing while the Secondary was away. Now the Mac shows the display copy it already keeps, at once. A let-go video is still fetched, and shown from its display copy when the Secondary is away. A download, an edit or a share is always the original. Family members still get photos taken at home without their place.
- **A file the Secondary set aside is still found.** When a different file came to the same path, the one that was there was moved to `.ninaivu-set-aside` and nothing recorded it. Its fingerprint and place are now kept, and the Primary asks for originals by fingerprint, so it is sent back when wanted. A phone's MOVE onto a file still waiting no longer leaves the old file on the disk. The Secondary's checks of signed requests no longer slow down over a long run of small ones, and two requests writing the originals record now take turns.

- **The Primary updates the Secondary.** When the Secondary runs an older Ninaivu, the Primary's Mugil page offers **Update the Secondary**: choose the Linux portable download of the version the Primary runs, and it is sent over the pairing, signed. The Secondary keeps it only if it arrived as signed, checks that it is one portable Ninaivu for its processor with nothing outside its folder, unpacks it beside the folder in use, and waits until no originals are arriving. A helper outside the server then moves the library across, points the `ninaivu mugil setup` service at the newer folder and starts it. If the newer version ends twice before it serves, the library goes back to the older folder by itself, as the older version left it, and the older Ninaivu is started again. Each step shows on the Primary's page. Nothing is fetched from the internet.
- **The copy out of the house, on the console, and from the always-on computer.** The Mugil page has **Copy out of the house** for the encrypted off-site copy: Backblaze B2 or another S3 service, or a folder. It has Test, Send now and Stop, and shows how much of the library is in the copy. On a Secondary the copy is sent from the originals it keeps, so it goes every night while the Mac sleeps, and restores into the same folders as a copy the Primary sent. A computer without the household's backup key can bring it from the recovery file on the same page. The Mugil checklist knows which computer sends the copy.
- **Phones send while the Mac sleeps.** Once the two computers are paired, the phone-key page gives the always-on Secondary's address for sync apps such as PhotoSync. The Secondary keeps what phones send, whole and fingerprinted, signing them in with the Mac's own phone keys. Only their hashes are handed over, and a revoked key stops working there too. The next time the Mac copies to the Secondary, it collects each file, checks it, and files it as a phone backup, to the review queue or straight into the library. The Secondary then drops its copy.
- **`ninaivu mugil setup`, on any system.** Run once on each computer, it makes Ninaivu start with it: a LaunchAgent on a Mac (and it says whether *Wake for network access* is on), the sign-in start on Windows, and on Linux a systemd user service that restarts it if it stops, carrying this copy's folders. It is enabled for the next start, not started now, and it prints the `loginctl enable-linger` line for a start at boot. `ninaivu mugil status` prints the Mugil checklist. No setting is changed.
- **The Mugil checklist ticks itself.** The Mugil page lists what the two-computer setup needs and reads, each time, whether it is true now. On the Primary: paired, the Secondary answering, the same version on both, every original confirmed, the Secondary's disk healthy and with room, an off-site copy, display copies made, the daily catch-up, the nightly wake and starting at sign-in. On the Secondary: its originals folder, the pairing, the Primary sending, its disk and the wake. Something that stopped working (a Secondary silent for a day, a failing disk) is marked as a problem, and the Overview's "Is everything safe?" includes it.
- **The Linux PC wakes the Mac for its night's work.** With the daily catch-up on, the Primary tells the Secondary its network addresses, and the Secondary sends it a Wake-on-LAN packet five minutes before the catch-up starts, once a night. No `pmset` schedule is needed. The Mac needs *Wake for network access* on (System Settings, Energy), which the checklist reads. The Secondary's Mugil page also has **Wake the Primary now**.
- **A new Mac gets its library back from the Secondary.** On a newly paired Primary, the Mugil page has **Rebuild a library from the Secondary**. Choose one of the libraries the Secondary keeps and an empty folder, or the folder it was at, and press Rebuild. Each original is copied back exactly as kept, checked against its fingerprint and size, with its own modified time, and written under a temporary name first. The folder keeps the library's id, so nothing is sent to the Secondary again, and it is added as a library and indexed. Nothing is removed on either computer, a file already in the folder is left as it is, and a Secondary that goes away is waited for. Unpairing is refused while originals freed from the Mac are on the Secondary only.
- **Mugil → Two computers.** Choose this computer's part on the Mugil page: one computer (as always), the Primary, or the Secondary. On the Secondary, choose the folder on the big disk. The screen shows what is kept, the free space, and on the Primary, the sending progress and how many originals the Secondary has confirmed.
- **They find each other by themselves.** Once its part is chosen, the Secondary waits for its Primary, and the Primary looks for it on the house network and over Tailscale. It lists the Secondary by name with a six-digit number that both screens show; one tap on Pair finishes. No address or code to type. A code by address is still there for a network that blocks the search.
- **The second copy on another disk has a screen.** The Mugil page now has the second copy (until now only reachable through the API): choose the folder, switch it on, choose how often, then Copy now, Check the copy and Stop, with how far it has got, free space, the last whole copy and the last check. **Will it fit?** says, before the first copy, what that kind of disk (exFAT, NTFS, FAT32, APFS, ext4) could not keep as it is: names it refuses, two names it sees as one, files too large for it, each with a name that would work. Choosing a new folder asks by itself.
- **An exact copy is not sent to the Secondary twice.** When the Secondary already keeps the same content at another path (the same photo in two folders), the Primary asks it to copy its own. The bytes are checked as if they had been sent, and the copy gets its own modified time. Nothing crosses the network for it.
- **The family app while the Primary is off.** With **Let the family browse on the Secondary while this computer is off** ticked, the Primary sends the family app's read-only copy (the slimmed index, thumbnails, faces, stories, films) to the Secondary every hour when the library has changed. It is the Pi replica's hand-over, sent over the pairing, with only changes sent and each file checked. `ninaivu replica unit --map …` on the Linux PC serves it while the Mac is off.
- **Optimize Mac storage, the plan.** The Primary's Mugil page says how much of the library could live on the Secondary only, and how much more will qualify once it has been on the Secondary and off site for 30 days. It also says how much stays here in full: the last year and everybody's favourites. An original qualifies only when the Secondary has confirmed it as it is now, the off-site copy holds it, 30 days have passed, and it has a display copy. This only reads. An iPhone HEIC with no separate display copy stays.
- **Freeing space on the Mac, off until it is turned on.** Tick **Allow freeing space** on the Primary's Mugil page, then press **Free space** and confirm. Each original the plan calls ready is checked again before it goes. The file here and the Secondary's copy are both read end to end and must match. The off-site copy and the display copy must be there. Anything that fails a check stays, and nothing more goes while the Secondary is away. Let-go originals keep their thumbnails, names and albums, are sent for when opened, and are not counted as missing by a rescan or the integrity check. **Bring every original back** puts them back with their own times.
- **Told when the always-on computer is in trouble.** The Primary asks after the Secondary every hour. It sends a notification (by the webhook, ntfy or email set under Notifications) when the Secondary has not answered for a day, or when its originals disk reports a failing health check or has less than 5% free.
- **The two computers, side by side.** Once paired, the Mugil page lists both computers with their part, Ninaivu version, system and free space. For the Secondary it adds when it was last seen, its originals disk (free space, originals kept, last kept) and, where `smartctl` can be asked, the disk's own health. When the two run different versions it says so.
- **Display copies.** Once the Secondary has confirmed an original, the Primary makes a smaller display copy of it in its state folder. Photos become AVIF at most 2560 px on the long side, with the EXIF, colour profile and XMP byte for byte and the orientation tag kept. Videos become HEVC at most 1080 lines, with their tags and rotation. iPhone HEIC photos and videos get none. Each copy has the original's modified time, and it is checked (same metadata, same length, smaller) before it is kept. Nothing in the library changes and no space is freed.
- **An original that is not on the Primary is sent for.** Opening, downloading or playing an item whose file is not on the Primary's disk fetches it from the Secondary. It is fingerprint-checked, kept read-only in a 20 GB cache, and then shown as usual.
- **The Primary waits when the Secondary is down.** After pairing, a Secondary that is switched off, restarting, off the network or without its originals disk no longer ends a run. The Primary pauses, shows since when the Secondary has not answered, asks again (after 30 seconds, then less often, at most every 10 minutes), and carries on from the same file once the Secondary is back.

### Downloads and checks

- **One Python on every download.** Windows, the Mac and Linux (x64 and arm64) now carry the same Python, CPython 3.12.15 from python-build-standalone, named once in `installers/python-version.txt` and checked by SHA-256. Windows leaves the embeddable Python, which had no pip: on Windows every install from the AI models page and Extras failed. It now carries the full Python, with pip, Tk for the Control Panel and the whole standard library. Packages somebody installed for themselves with `pip --user` are no longer picked up by any download.
- **Linux opens with a double-click.** The Linux download has **Open Ninaivu** beside the `ninaivu` script: file managers open a script in a text editor, but run a program, so this is a small one that runs the script. `./ninaivu --add-to-menu` puts Ninaivu in the application menu and on the Desktop, trusted so one click opens it, with its icon (`--remove-from-menu` takes it out). From a checkout, `sh launcher/start.sh --add-to-menu` adds Ninaivu and the Ninaivu Control Panel the same way.
- **Two computers keep what they are sent.** On a real server the Secondary refused every original as "too large", so a two-computer copy kept nothing (the tests had passed because their stand-in for the network ended each file early). Each original, and each file of the family app's copy, is now taken whole.
- **Search works after updating from 2.2.0.** The Python in 2.2.0's downloads had no full-text search in its SQLite, and the new one has. Meeting an index made without it, Ninaivu made the search table empty and never filled it, so search by name found nothing, and the first caption edited failed with "database disk image is malformed". It is now filled from the index on that first start.
- **Every download is used before a release.** On each system's own runner, the release workflow unpacks the build and uses it as a household would (`tools/check_portable.py`). The first start on a library with Tamil and accented names, an iPhone photo and a video, the first administrator, every file indexed with its EXIF date and thumbnail, the bundled ffmpeg with none on the computer, the Control Panel drawn, ONNX Runtime installed from Extras and an AI model downloaded and run, and a second start with no photograph changed. Then two copies are paired as Mugil's two computers and every original is checked byte for byte on the Secondary. With the Tailscale secrets set, the same is done between two systems: a Mac and a Linux PC, a Windows PC and a Linux PC, and a Mac and a Windows PC (docs/development/portable-checks.md).
- **An update that cannot start goes back by itself.** When a newer portable Ninaivu has brought the library across and then fails to start twice, before it was ever serving on that library, the Control Panel gives the library back to the version it came from, as it was before the update, and opens it. A version that has served even once is never taken back without the person's word.
- **main is tested every night.** The test workflow also runs at 02:23 UTC each night, and can be started by hand, so a moved dependency, a new advisory or an occasional failure shows up the next morning. It has a queue of its own and never delays a push run the release waits for.
- **Linux on arm64.** Each release adds `Ninaivu-<version>-linux-arm64-portable.tar.gz` for a Raspberry Pi 4 or 5 with a 64-bit system, or an arm64 server, built natively on an arm64 machine. It carries its own Python and packages like the x64 one; install the system's ffmpeg (`sudo apt install ffmpeg`) beside it. The Docker image is published for arm64 as well as x64 under the same tags, and every change builds and starts the arm64 image on an arm64 machine.

### Where the space goes

- **Smaller videos: a trial first.** The Large files page has **Start the trial**. It tries HEVC (the Mac's own video engine, or libx265 elsewhere) on up to 500 of the library's videos, spread from the smallest to the largest, at their own size. iPhone videos are left out because they are HEVC already. Each copy is measured: how much smaller it is, how long it took, whether it runs as long and keeps its tags and rotation, and how alike its picture is (SSIM over the first 30 seconds). The page then says what the library's videos would save at that rate. **Compare** plays each original beside its copy so you can mark it *Looks the same* or *Looks worse*, with the least alike first. The copies live in Ninaivu's own folder (`video-trial/`). Nothing in the library is changed or replaced, and **Clear the trial** removes them. Compress & Replace still makes H.264 until you decide. Also `/api/admin/video-trial`.
- **Exact copies set aside before the first copy.** With content fingerprints on, the Primary's Mugil page says how many files are byte-for-byte copies of others and how much they take, and **Set the spare copies aside** moves the spares to the recycle bin, with your password, so they are not kept twice on the Secondary and off site. One copy of each stays: the one in an album, a favourite or rated, otherwise the one that came first. A group where more than one copy has been cared for, or where a copy is part of a live photo, is left for you. Nothing is erased; the bin can put them back. Also `GET /api/admin/exact-copies` and `POST /api/admin/exact-copies/set-aside`.
- **A space forecast.** The Space report (`ninaivu space`, `/api/admin/space`) now says how fast the library grows and when each library disk is full at that rate, with how many months each step would add: setting exact copies aside, light copies, and on two computers, Optimize Mac storage. The rate counts the household's new photos and videos from the last year, not an old archive imported at once. With less than two months of history it says so instead of guessing. The Overview's *Is everything safe?* asks for a look when a disk has less than six months left.
- **A Space report, for the two-computer Mugil.** `ninaivu space` (and `/api/admin/space` for the console) shows where the library's bytes are, by kind of file, by year and by largest folder, and what a light library would take: JPEG photos as AVIF, RAW photos as an AVIF rendition, PNG as lossless WebP, H.264 and older videos as HEVC, with iPhone HEIC photos and iPhone videos kept as they are. The figures are estimates from each file's kind, labelled so; nothing is opened, converted or changed. It also counts exact copies (when content fingerprints are on) and groups of similar photos, and measures Ninaivu's own state folder (index, thumbnails, playable video copies, backups, models). It is the first step of the plan that keeps every original untouched on a second computer.
- **"Will it fit?" before a copy to another disk.** `ninaivu fit <folder>` (and `/api/admin/fit`) works out what kind of disk the folder is on (APFS, exFAT, NTFS, FAT32, ext4, a network share) and lists every file of the library that disk could not keep as it is: names with `: ? * " < > |`, names ending in a dot or space, Windows device names, names too long for that disk, two names that differ only in case or in how their accents are spelled, and files over 4 GB on FAT32, each with a name that would work. It reads the index only and copies nothing.
- **Two computers: a Primary and a Secondary.** A household with two computers can give each one a part: the Primary runs the library, and the Secondary (always on, with the big disk) keeps every original exactly as it was sent. They pair once with a ten-minute code shown on the Secondary. Then the Primary sends every original the Secondary does not have yet, daily or when asked. Each file goes byte for byte, with its EXIF and its modified time, and is kept only when its BLAKE3 fingerprint matches at both ends. Nothing on the Secondary is ever overwritten or removed: a changed file is kept beside the older one. Nothing is taken off the Primary. They talk to each other as two Ninaivus over Tailscale or the house network, every request signed, so either can be Windows, macOS or Linux. One computer stays as it was.

### Maintenance mode

- **A fourth choice under Activity → Sharing this computer: Maintenance.** It gives the whole computer to the library's own work, as downtime for the household: indexing, analysis, faces, descriptions, voice stories, video moments, the straightening survey, the cloud upload and the storage check all run at once and flat out. Nothing makes way, the daily catch-up's stretch and its wait for an idle computer are lifted, the analysis still owed starts straight away, and the Tuning profile is Peak (every core) while it lasts.
- **Family members see a "Down for maintenance" notice** in the family app instead of albums, and share links answer the same. It goes by itself within half a minute of the end. Administrators keep the console and the family app.
- **End maintenance puts back the mode and the Tuning profile from before.** Nothing is changed or lost. The Background work mode is now set only on the Activity page, not on Advanced settings, so the swap cannot be missed.

### Photo stacks, to try (`photo_stacks` on the console's Advanced settings page)

- **A burst is one tile.** With `photo_stacks` on, the ten frames of one moment, and a photograph with the copies edited from it, show in the timeline as the sharpest frame with a small stack and how many there are in its corner. Near-identical photographs of the same day in the same folder are stacked, from the picture fingerprint every scan already keeps.
- **Every frame in the viewer.** A bar above the filmstrip shows the stack, the top frame starred; pressing a frame opens it and the arrows walk through them. **Put on top** makes another frame the one the timeline shows, **Show separately** gives each frame its own tile again and **Stack again** puts it back; family members and administrators can, guests cannot, and the choice outlives every rescan.
- **Nothing hidden behind a stack.** Only photographs everybody sees alike are stacked together (same visibility, explicit flag and "Only to me" owner), every frame is read through the gallery's own check, and hiding, flagging or binning one frame shows its stack's frames again at once. Search, people, albums, places, favourites and the duplicates page still list every frame; nothing is moved or deleted.
- The first start after this update rebuilds five gallery indexes once (a few seconds on a large library), whether or not stacks are switched on, so the frames under a stack's top one are left out without reading any photograph's row.

### Seven profiles a row on the sign-in page

- **The family app's "Who's watching?" page fits seven profiles in a row** on a wide screen, up from five. Narrower windows and phones wrap to fewer a row as before.

### Explicit videos are caught

- **Every video is checked again, across its whole length.** The explicit check looked at five moments of a video, and since the change to the newer search model most videos had been judged by their first second alone: the model change read every video's poster frame again and never went back to its other moments. Videos are now read again once, in the background, at about one moment every ten seconds (at least 8, at most 24, as well as the five that describe it), and a video is explicit when any one of them is. Videos marked explicit or not explicit by hand keep that mark; hidden videos are still not read by AI.
- **A later change of model, or a photograph pass that reads a video's poster again, reads its moments again too**, so the verdict on one frame never stands in for the one on the whole video.
- **The check runs with "Moments described per video" turned down to one.** That setting decides how much of a video is described for search; turning it down no longer turns off the explicit check of videos.
- **Old AVI, FLV and WMV files without a seek index** are read moment by moment from the start when a quick jump finds nothing, instead of handing back their first frame for every moment.

### Saving a photo on an iPhone keeps you in the app

- **Download on an iPhone or an iPad opens the share sheet.** Saving a photograph from the family app opened it in Safari's own preview, and Ninaivu added to the Home Screen has no back button, so the only way back was to close the app. A photograph, a RAW file, a short video or a book now goes to the share sheet, where **Save Image**, **Save Video** or **Save to Files** saves it and closes back onto the app. When a large photograph takes too long to arrive for Safari to open the sheet, a small **Save** button appears for one more tap. A ZIP of several photographs, an export, and a video over 300 MB open in a new tab instead, which has a **Done** button. Computers download as before; the console's Folders viewer does the same.

### Drives plugged in and taken out

- **A library drive plugged back in is read again at once.** A library folder on a drive that was unplugged at start-up, or pulled out and put back while Ninaivu ran, was neither watched nor read until the next restart or a press of Rescan, so photographs copied onto it meanwhile did not appear. Ninaivu now looks every 15 seconds: a library drive that comes back is watched afresh (the watcher it had was left looking at a mount point that had gone) and what changed on it is read, on a Mac only the folders the drive says changed.
- **A library drive with a new name is found while Ninaivu runs.** When a Mac mounts the library's disk as "SSD 1", the folder carrying the library's mark is now noticed within a minute, not at the next restart, and the console asks about it at the top of the page: **Use** that folder, then **Restart now** to move the library there with its albums, names and thumbnails. Until now that choice could be made only on the command line. A backup copy carries the same mark, so nothing is used without the choice.
- **An empty folder in /Volumes is never the library.** Anything that writes to an unplugged drive's path on a Mac makes a plain folder of that name on the Mac's own disk. Such a folder, where no disk is mounted, no longer counts as the library being there; and an import whose destination or source is on a drive that is not plugged in is refused with the drive's name, rather than copied onto the Mac's own disk.
- **The Import page lists every drive plugged in now.** Each with its free space and what it is to Ninaivu (the library's drive, one with sources on it, one being imported from), and **Use the whole drive**, **Choose a folder on it…**, **Eject** and **Ask again**. Before, a drive whose notice was closed could be reached only by typing its path or browsing /Volumes; the folder picker now names each plugged-in drive too.
- **Eject from the console.** A drive can be let go from the Import page, or from the dialog once a copy to it ends, so it can be pulled out safely. Never the library's own drive, its second copy or the import's destination, and not while an import reads it or a copy writes to it; when the system will not let it go, the console says why.
- **Importing from a drive whose folders are sources already** keeps those folders, rather than adding the whole drive beside them, which the import then refused as "already covered".
- **A copy to a drive pulled out part way stops once, saying so**, instead of counting one more error for every file left to copy.

### The console goes back to port 3000 once it is free

- **Restarting from the Control Panel asks for the ports you set, every time.** If port 3000 was busy when Ninaivu started (another program's server, for example), the console moved up to 3001, and the panel then remembered 3001 and asked for it on every restart, so it never went back to 3000. The panel no longer keeps the port a start ended up on: each restart asks for the configured ports and steps up only while they are still taken.

### Jump to: five years tall, scrolling to the rest

- **The year list is five years tall and scrolls to every other year.** It opens with the year you are looking at in the middle, two years either side, and fades at the top or bottom where there are more years to scroll to, since a Mac hides its scroll bars until you scroll. It is held to that height in every browser; in Safari it could stand only as tall as the months beside it. The months are as they were.

### Describing photographs carries on its count after a restart

- **No more "0 of 150,000" after a restart.** Photographs already described were never described again, but the console's **Describing photographs** count started from 0 each time Ninaivu started, so it looked as though the work began afresh. It now counts every photograph described before, on this run or an earlier one, as done ("28,000 of 176,000"), and the percentage carries on from there.

### Audit after the 3.0 work

- **An unplugged originals disk is not the system disk.** On the Secondary, a disk that is unplugged under a `nofail` mount leaves an empty folder at its place, and Ninaivu took it for the originals folder: its record of what is kept started again there, and the Primary sent every original once more onto the Linux PC's own disk. The originals folder now carries an id the Secondary remembers. An empty folder where it was is the disk being away, and the Primary waits for it, as it does for a Secondary that is switched off. The phone inbox there waits too.
- **Deleting a photograph whose original is on the Secondary only.** Deleting a photo whose original had been let go to free space removed it from the library with nothing in the recycle bin, and the record of the let-go original stayed. Unpairing was then refused for good, and **Bring every original back** put the deleted photo back in the library. The original is now brought back from the Secondary first and goes to the bin like any other; when the Secondary cannot send it, the delete says so and leaves the photo as it is.
- **A Secondary that keeps originals waits for a Primary only when asked.** An unpaired Secondary opened its half-hour wait for a Primary at every start, and the first computer on the house network to tap Pair was paired with nobody asked on the Secondary. It could then read every original kept there. A Secondary that keeps originals now waits only when somebody presses **Wait for a Primary** on its console; a new one still waits by itself.
- **Phones' files are collected past the ones that stay.** Files sent with a phone key revoked since, or by somebody whose library is not plugged in, stay on the Secondary. Two hundred of them stopped the Primary from collecting anything sent after them. It now goes past them.
- **The drives screen knows the originals disk.** On the Secondary, the disk holding the originals was offered for import (every photograph in again) and could be ejected from the console. It is now treated like the second copy's disk.
- **Exact copies: who sees them, and voice stories.** **Set the spare copies aside** could bin the copy family members see and keep a hidden or "Only to me" one, or the other way round. Such groups are now left for a person. A copy with a voice story or in a time capsule counts as cared for, so it is the one kept.
- **The Mugil checklist counts the library as it is now.** "Every original confirmed" counted files in the recycle bin, and files deleted long ago that the Secondary had confirmed once, so it could be ticked while new photos were still to be sent.
- **Freeing space stops when it is turned off.** Turning **Allow freeing space** off while a Free was running did not stop it. It now stops before the next original. The switch and **Let the family browse on the Secondary** are set on the Mugil page only, where each change is written to the activity log.
- **`ninaivu mugil setup` on Linux, from a source folder.** The systemd service started in the home folder, where `python -m ninaivu` found no Ninaivu unless it was installed, and a folder with a space in its name was cut at the space. It now starts in the program's folder and quotes the folders it carries.
- **A let-go original keeps its row.** With content fingerprints on, an exact copy of a let-go original turning up in another folder was taken for the original having moved, and took its row with its names and albums.
- **The copying to the Secondary closes its connection to the index** after each run instead of leaving one more open every time.

### Audit after 2.2.0

- **A hidden letter is never read by AI.** With Letters read aloud on, **Read the words** read a hidden photograph with the text reader when an administrator asked, though nothing hidden is ever read by AI. It now says the photograph is hidden and that its words can be typed instead; typing them still works.
- **Words read off a photograph go when it is hidden.** Hiding a photograph takes back everything AI read off it; the words the text reader read off a letter were missed. They go now too. Words somebody typed or corrected stay, as a caption does.
- **A letter's reading does not outlive its words.** The sound of a letter read aloud stayed in Ninaivu's own folder after its photograph was erased or its words were removed. Such readings are now cleared at start-up and whenever the bin is emptied.
- **A new date limit is in force at once.** After an administrator narrowed what family members or guests may see by date (People & access), Our year, A life in photographs and the festival albums went on showing the photographs now outside it for up to five minutes, or an hour for the festivals. They follow the new limit straight away.
- **Moments in videos: the best of what you may see.** A search for a moment in the home videos dropped a family member's own good matches when a hidden video matched better. Results are now measured against what that person may open.
- **Talk about this photo leaves nothing behind.** The small picture handed to the model is removed as soon as the answer is back; one left by a crash or a power cut mid-answer is now cleared the next time somebody asks.
- **Two people opening the same video scene at once.** The picture of a scene or a spoken line in a video was written under one temporary name, so two people opening it together could each move the other's half-written file into place. Each now writes its own.
- **A life in photographs opens faster.** The list of people with a life to tell counted every face in the library each time it opened; it is now kept until faces or the library change.
- **A big share link no longer slows the family app.** With Share without strangers on, the first visit to a share link made a blurred copy of every photograph in it at once, each running the face model, and the family's own browsing waited behind them. Now two are made at a time. A tile that would wait is shown blurred all over for the moment while its real copy is made in the background, so the link shows the right picture when it is opened again. A photograph opened full size waits for its own copy.
- **Young faces, older names opens once for everybody.** It read every face in the library once for each family member, every hour. Everybody who may see the same photographs now shares one reading.
- **Long AI answers leave room for browsing.** A life story, a letter read aloud, a question about a photograph and the words for a year each wait for the model on one of the server's request threads, and together they could take most of them. Together they now take at most a quarter (two of the usual eight); one more is asked to try again in a moment.

## 2.2.0 — 22 October 2026

Ninaivu 2.2 is the release of seven new trials on the Advanced settings page, each off until it is switched on: a life in photographs, festival albums, share links that blur strangers, find this print, young faces with older names, letters read aloud and talking about the open photograph. It also brings a more modern feel to the family app (photographs that grow, colour while loading, glass menus, a fuller command bar), easier password boxes, one Compress & Replace button for large files, Core ML for photograph analysis on a Mac with Apple silicon, scrolling back to 300 photographs each way, and a fix for a Mac where another program has port 3000, which stopped Ninaivu starting.

### Share without strangers, to try (`share_blur_strangers` on the console's Advanced settings page)

- **Faces nobody has named are blurred on share links.** With `share_blur_strangers` on, every photograph a share link shows (the picture, its browser copy and an album's tiles) has the faces nobody in the family has named blurred past recognising, and the people named on the People page stay clear. Name somebody and the next visit shows them clear. The share box in the family app says so before the link is made.
- **The faces at the back too.** Each shared photograph is looked at again with the face model at a lower bar than the face pass keeps, so the small and soft faces in the crowd are blurred as well. A photograph that cannot be looked at (no face model and never seen by the face pass, or hidden, which AI does not read) goes out blurred all over, never as it is. Videos are shared as they are. On this computer; nothing is sent anywhere. In English and Tamil.

### Find this print, to try (`find_print` on the console's Advanced settings page)

- **"Do we already have this one?"** With `find_print` on, **Find this print** in the family app's **Add photos** menu takes a phone's photograph of a framed print on the wall or a print in an album and shows the photograph in the library it was printed from, marked **The same photo**, with any it **might be**; a tap opens them in the viewer.
- **Found two ways, on this computer.** The print is cut out, flattened and stood up as Scan old prints does, then compared with the picture fingerprint every photograph keeps (also tried without the frame or mount, in every quarter turn) and, where it is running, with the picture search. The phone's picture is sent nowhere.
- **No copy yet? Take it in.** When nothing is certainly it, **Take it in** opens **Scan old prints** with the print already found, to be cleaned up, dated and saved like any scanned print.
- **Only what each person may open.** Matches are narrowed with the gallery's own check, so a family member is never told that a hidden or explicit photograph matched; an administrator sees every match, marked. For family members and administrators, not guests. In English and Tamil. How close counts as "the same" is a guess until it is tried on the family's real prints.

### Talk about this photo, to try (`photo_talk` on the console's Advanced settings page)

- **Ask the open photograph a question.** With `photo_talk` on, **Talk about this photo** in the viewer's menu opens a panel beside the photograph: "What does the banner say?", "Which temple is this?", "என்ன விழா இது?". The on-device writing model looks at the photograph itself and answers in a few sentences, in Tamil or English, as the question was asked; four suggestions start it off and a follow-up carries the talk so far.
- **Gemma 3 12B's own eyes.** It uses the writing model already behind Ask Ninaivu and the films, with its vision part (**Seeing photographs** on the AI models page, about 850 MB, from the same pinned repository), loaded into the same model rather than as a second copy. `ai_runtime` must be on.
- **Only what the asker already sees, and nothing kept.** The model is told the date taken, the town, the names the family gave the people in it, the engine's description and the family's caption, and nothing else, and not to name anybody else. The picture it is shown is removed at once; neither the question nor the answer is stored. Hidden photographs and photographs marked explicit are never shown to the model, even by an administrator. For family members and administrators, not guests. In English and Tamil.

### Young faces, older names, to try (`young_faces` on the console's Advanced settings page)

- **Who the child in an old photograph may be.** With `young_faces` on, **Young faces, older names** in the family app's **Create** menu shows unnamed faces in older photographs that may be somebody the family has named in later years, the girl in a 1962 print who may be Paati, each beside that person's earliest named face, with why: the year, how old they would have been, how many years before their earliest named photograph, and a parent, brother, sister or husband or wife named in the same photograph on the family tree. Two people who fit nearly as well (sisters) are both offered.
- **An allowance for age.** Each person is compared by their youngest named faces, not their average, and the further back a photograph is the more a face may have changed, never below the recogniser's own same-person line. Nobody is suggested for a photograph from before the year they were born (asked for on the page, the same year Then and now keeps) or one they are already named in.
- **Yes, no, or ask a relative.** **Yes** names the face as a "Who is this?" answer does; **No** is kept and not asked again; **Ask a relative** makes a "Who is this?" link for the face, which never shows the name Ninaivu thought of. Only photographs each person may open are looked at, and only people in their People row are suggested; administrators see everything. For family members and administrators, not guests. In English and Tamil; nothing is sent anywhere.

### Festival albums, to try (`festival_albums` on the console's Advanced settings page)

- **Every Deepavali, every Pongal, side by side.** With `festival_albums` on, **Festival albums** in the family app's **Create** menu shows Pongal, Tamil New Year, Krishna Jayanthi, Vinayagar Chathurthi, Navaratri, Deepavali, Karthigai Deepam and Christmas, each a card with its latest photograph, the years found and when it next falls. A festival opens on its years side by side, oldest on the left, each with its day and best photographs; a tap opens that year in the viewer, and **Make a book** keeps every year in one book.
- **Nobody tags anything.** Each festival's day is worked out on this computer from the Tamil calendar (the sun and the moon's positions that year), and the picture search keeps only the days whose photographs look like the festival: lamps, kolam, golu dolls, sugarcane and the Pongal pot. Without the picture search a year is found from its dates alone and says so. Dates the camera did not record never count.
- **Only what each person may see.** Family members never see hidden photographs or other people's "Only to me" items; administrators see everything, explicit photographs included; guests see what their own limits allow. Nothing is sent anywhere. In English and Tamil.

### Letters read aloud, to try (`letters_aloud` on the console's Advanced settings page)

- **An old letter, written out and read aloud.** With `letters_aloud` on, **Read aloud** in the viewer's menu opens a photograph beside its words: a letter, a recipe card, the back of an invitation, a note in a grandparent's hand. **Read the words from the photo** asks the text reader already in the app (Extras) for them, photograph turned upright and read larger than the scan reads it; the family checks them against the photograph, corrects them (handwriting is often misread) or types them from the start, and keeps them. Nothing is kept until somebody keeps it.
- **A calm voice, never anybody's own.** Kept words are read aloud in Tamil or English by Meta's MMS voices, downloaded from the AI models page (the English voice runs on sherpa-onnx, like voice stories; the Tamil one on transformers and PyTorch, **Letters read aloud in Tamil** under Extras). The sentence being read lights up, and pressing a sentence plays from there. A Tamil letter's English words are read by the English voice when it is there; numbers and years are said as words. No voice is made to sound like a member of the family.
- **Kept for next time, and for a film.** The reading is kept beside the words, so a letter plays at once the second time, and a memory film narrates a letter with it when nobody recorded a story about that photograph, with its sentences as subtitles. Changing a word makes a new reading. For family members and administrators, not guests, on photographs they may see. In English and Tamil. On this computer; nothing is sent anywhere.

### A life in photographs, to try (`life_story` on the console's Advanced settings page)

- **One person's life, told decade by decade.** With `life_story` on, **A life in photographs** in the family app's **Create** menu (or **Life story** beside **Make a book** when the gallery shows one person) opens somebody's life full screen: their best photograph with their name, the years and a few opening words, then a chapter for each decade with a title and a few sentences, the best photographs of those years as a mosaic, who joined their photographs then (a husband, a daughter, a grandchild, named with how they are related on the family tree), who was most often beside them, where they were, the trips, and the stories the family told, their own voice first, to play where they are. A rail of the decades follows the reading. It ends with **Make a book** and **Make a film** of them.
- **Written on this computer.** With the on-device writing model downloaded, each chapter's title and sentences are written in Tamil or English from the library's facts only, and kept, so the next visit opens with them; until then, and without the model, the page writes plain sentences of its own. The year somebody was born is asked once on their page, and every chapter then says how old they were.
- **Only what each person may see.** Hidden photographs, folders somebody is kept out of and other people's "Only to me" items never count, and only people the viewer may see on the People page are named. Words are kept for exactly the facts they were written from, so nobody is shown words written from photographs they cannot open. For family members and administrators, not guests. In English and Tamil.

### A more modern feel: photographs that grow, colour while loading, glass menus, a fuller command bar

- **A photograph grows out of its tile when it opens, and shrinks back into its place when it closes**, the way a phone's photo app does. Only the one picture moves, on its own layer, for a quarter of a second, so scrolling is no slower. A zoomed photograph, the ambient frame and sound recordings simply close as before.
- **Tiles wait in their photograph's own colour** instead of grey. While the gallery first loads, softly lit tiles are drawn in the colours and shapes of its first photographs last time, in rows as they will be. Each person's colours are kept for them alone on that device.
- **The menus are frosted glass** (Add photos, Create, the view and profile menus, search suggestions, the month picker and the viewer's More menu), blurring the photographs behind them. **The left pane is glass too where it slides over the photographs**, on a phone, a tablet or a narrow window. The bars along the top stay solid, as Safari on the iPhone needs.
- **One spacing and corner scale for both apps**: every menu, popup and toast has the same rounded corners and inside spacing, every card the same corners, and every dialog, sheet and the command bar the same, with the rows inside a menu rounded to match it.
- **The command bar (⌘K / Ctrl+K) finds people, trips and searches**: everyone with a name and every trip in the family app, and a first line that searches for whatever was typed. It offers only what that person may see: a family member is never offered someone who appears only in hidden photographs; an administrator sees everyone. **In the console it also runs the everyday jobs** (Rescan all, Add a folder, Add someone, Look for faces, Back up now, Check every file and others), opening the page and pressing the button so the page's own questions come first. Nothing that erases, moves or restarts is offered.
- **New keys in the gallery:** `Home` and `End` for the first and last photograph, `[` to show or hide the left pane, `H` to go back to all photos from any view, person or search. All are on the `?` list.
- **Every scroll bar stays out of sight until it is used**, in both apps: it shows while its list or page scrolls and fades a moment after. The side panes, dialogs and lists also show theirs under the pointer, so it can be found and dragged; the gallery and the page itself only while they move.
- **Smoother scrolling in the gallery:** tiles no longer each work out a drop shadow that was never seen (a tile clips everything outside its own edge), which was hundreds of blurred shadows in a fast scroll on a phone.
- **Gentle motion:** menus open from their button, toasts sink away, a tick grows into its box, and the side pane's rows answer a press. **Anyone who has asked their device to reduce motion gets none of it**, nor the photograph's flight, and *Reduce transparency* makes the glass solid. In English and Tamil.

### The family app's left pane hides its scroll bar until it is wanted

- **The scroll bar beside the filters in the family app's left pane is clear until you use it.** It appears, thin and in the pane's own colours in the light and dark looks, while the pointer is over the pane, while the pane scrolls, or while the keyboard is in it, and fades away again once it rests. The pane still scrolls on a short window as before. Chrome, Edge, Firefox and Safari.

### Password boxes that are easy to type into

- **Every dialog that asks for your password has the same, plain box.** Deleting or turning photographs in the family app, and Erase for good, Delete and Compress & Replace in the console, now show the label above a 44 px box with 16 px text (so an iPhone does not zoom in when it is tapped), a thin ring when it has the focus and a **Show**/**Hide** link inside it. It is the same height in Safari as in Chrome. A note appears under the box when Caps Lock is on. The box has the focus as the dialog opens, Enter tries the password, and a wrong password is said in red under the box, ready for another try. Light and dark looks both.
- **Reset password, giving someone a PIN and making someone an administrator ask in Ninaivu's own dialog** instead of the browser's plain prompt box. The suggested temporary password is filled in, shown and selected, so it can be read out or copied; a PIN must be 4 to 8 digits before it is saved.
- **The lock screen's password box has Show/Hide too.**

### Scrolling goes back to 300 photographs each way

- **The thumbnails kept ready when a scroll stops are the nearest 300 each way again, on every device.** 2.1.0 sized this to the device, up to 1,000 each way on a strong computer. Fetching that many at once made tiles flicker and stay empty for a moment on a fast machine, so it is back to the fixed 300 (150 on a device with 2 GB of memory or less) that 2.0 had.

### Large files: one Compress & Replace button

- **Compress and Replace are one button.** On the console's Library → Large files list, a ticked video now has **Compress & Replace**, which makes the smaller MP4 and puts it in the original's place in one step, after the same checks as before; the original is still kept in `_deleted/_originals` and the password is still asked for first. The separate Compress button, which only saved a copy beside the original, is gone. A copy it left before is still used instead of encoding again, and **Tidy copies** still clears extra ones. In English and Tamil.

### Ninaivu starts on a Mac where another program has port 3000

- **A port another program holds on every address is passed over.** macOS lets a program bind 127.0.0.1:3000 beside another one listening on every address (a development server on `*:3000`), so the check before start-up read 3000 as free, the console's own bind then failed with "Address already in use", and Ninaivu did not start. The server and the launcher now ask on every address too, and move on to 3001 or the next free port as they do for any busy one.

### Photographs are analysed on Core ML on a Mac with Apple silicon

Measured on a Mac mini with an M4 Pro, 40 photographs: the processor took 141 to 160 ms a photograph, Core ML 15, with the same vectors.

- **`ai_image_device` on the console's Advanced settings page** says where the on-device engine runs its image models: `auto`, `cpu`, `coreml` (the Neural Engine and graphics processor) or `coreml-gpu` (the graphics processor only). `auto` is Core ML for search on a Mac with Apple silicon, the processor for the description and colouring models until they are measured there, and the graphics card elsewhere as before. Switching the graphics processor off (`ai_gpu`) still means the processor. It takes effect at the next start.
- **Core ML compiles a model once.** Compiling took 77 to 125 s on the M4 Pro, and it used to happen every time the model host started, which is after each half hour without a search or a photograph. The compiled model is now kept in the state folder (`coreml-cache`) and used again. A model downloaded again is compiled again.
- **Searching by words never waits for Core ML.** The words half of the search model stays on the processor, so a search is as quick as before while a big analysis run uses Core ML.
- **The Performance page says where the engine's model runs.** It used to read "model host" and, on a Mac, ask for a restart to move the model to the graphics processor, which a restart could never do. It now shows where the model is set to run, then where it loaded once it has analysed a photograph, and says so if Core ML handed the model back to the processor. Its notices say "On a Mac" rather than naming one chip.

## 2.1.0 — 22 October 2026

Ninaivu 2.1 is the release of the days after 2.0: a console Folders screen where every file is seen and acted on, a reworked Import page (one count, a dry run that says what the run will do, several files copied at once, non-media files skipped unopened), a premium dark look, flat buttons and a Create menu, a new app icon, jobs that carry on after a restart, a faster family app on a large library, and three new trials on the Advanced settings page: words spoken in videos, then and now, and moments inside videos. It also carries the eighth audit's remaining findings and the ninth audit's fixes.

### Scrolling looks further ahead on a strong device

- **The thumbnails kept ready when a scroll stops are sized to the device.** Until now it was always the nearest 300 photographs each way. Now it is a number of screens of the device's own tiles. A phone gets 8 screens (about 240 photographs each way) and a computer 10 (up to 600). A device with 8 GB of memory or more on a quick link gets 12 screens on a phone (up to 600) and 15 on a computer (up to 1,000). A device with 4 GB or less, or on a 3G or slow link, gets fewer. Data Saver and 2G stay at half a screen. Safari reports neither memory nor link, so an iPhone counts as an ordinary phone.

### Importing: a live photo's clip keeps its still's name again

- **A still and its clip land with the same suffix when a stranger's file already holds the name.** With several files copied at once, the clip treated the name its own still had just reserved as taken, so the pair arrived as IMG_0001_1.jpg and IMG_0001_2.mov and did not pair. Both now take the same suffix, as they did when one file was copied at a time.

### The family app opens faster on a large library

Measured on 200,000 photographs: the first tiles now come after about 1 second instead of 2.3, and the page is settled after 5 seconds instead of 8. On a second phone, a new tab or after the browser's cache is cleared, it is 0.4 and 1.6 seconds.

- **The gallery's layout is kept once worked out.** Reading and shaping the layout of a whole library takes about two seconds. It is now kept in memory under the same tag the browser already uses, so every other device and tab gets it at once. Any change to the library, or to who may see what, makes a new one.
- **The sidebar's counts no longer read the whole library.** Counting a profile's "Only to me" items walked every photograph on each open (about 120 ms at 200,000). The index it should have used is now one SQLite will choose. It is rebuilt once at the first start after the update.
- **An administrator's page no longer loads everything twice.** The first activity tick asked for the counts, People, Albums, Occasions and the tags again, straight after the page had read them.

### Describing photographs has a switch of its own

- **`describe_photos` on the console's Advanced settings page** turns the on-device engine's descriptions off while leaving search, voice stories, films and the rest of the engine running. Descriptions already written stay and are still searched. Switched back on, it carries on where it stopped. Until now, the only way to stop it was to remove the description model.

### The ninth audit (2026-10-22)

- **A screenshot shown to the family file by file keeps its explicit flag.** The tidy-up that moves screenshots and documents from Explicit to Hidden cleared the model's flag even when it could not hide the file (one an administrator had shown to the family on its own), which would have let it into the family app. Such a file now stays explicit.
- **The console stays responsive while a drive is being counted.** Every console page opened during a long count (a big drive takes most of an hour) joined it and held one of the console's few request threads until the count ended, so after a few reloads the console stopped answering. A page now gets "still counting" every 20 seconds and asks again, while its progress keeps updating as before.

### A new icon, and pictures to go with it

- **A new app icon.** A house whose walls frame a photograph of a sunrise over two hills, on a deep blue tile for the family app and a violet one for the console. The same drawing is now everywhere the old house-and-picture, the plain house outline and the orange tab icon each stood in: the home-screen and installed-app icons, the browser tab, the top bar, the sign-in card, share and Ask pages, the Windows and macOS app icons (the Mac one drawn to Apple's grid, so it sits the size of every other icon in the Dock) and the Control Panel and tray. Phones pick the new home-screen icon up the next time the app is added to the home screen; a browser may keep the old tab icon until its cache clears.
- **Start-up screens on the dark theme's warm charcoal,** with the icon on a soft glow and the name under it, instead of the icon alone on a cool grey.
- **Empty pages show a picture that says why.** In place of a small outline of a photo, an empty gallery shows a little stack of prints in the theme's own colours (so it sits right in light and dark), wearing a badge for the reason: a magnifier when a search found nothing, a lock when a guest has nothing shared with them, a plus when there is no library yet, a filter otherwise. When the server cannot be reached the prints fade and the badge shows the connection cut.
- `tools/generate_icons.py` now draws every one of these from one SVG (`pip install resvg-py` first) and replaces `tools/generate_splash.py` and `tools/generate_admin_assets.py`.

### Importing a drive: one count

- **The count happens when asked for, and Start carries on from it.** The Import page no longer walks the drive by itself whenever the form changes. **Count files** counts without copying (new files, room needed, time); **Start consolidation** counts first and then copies, and pressed while a count of the same folders is going, the run takes that count over (its card shows it as the run's own, from where it had got to) instead of calling it off and counting the drive again.
- **Keeping or leaving out a folder no longer counts the whole drive again.** A decision about a folder of films, songs or a course changed what the count covered, so the page walked the drive from the start (over an hour on a large USB drive) and Start then took over that new walk. Films and music are listed with their own files and sizes, so keeping or leaving them out now adjusts the finished count in a moment, and Start uses the adjusted count; leaving out a course folder that was already held back changes nothing. Only putting a course folder back in, or taking a reviewed one out, still counts again, since a course folder's size covers every file in it, not only the photos and videos the count would find.
- **A count no longer stops at 200,000 files.** The count before an import gave up at 200,000 files and said "at least"; a count that stopped short could not stand in for the run's own, so Start counted the whole drive again, which on a large drive read through a slow driver is an hour or more. It now counts every file. The log also says when a count finishes, and why one was stopped (the page called it off, a run started, or nobody was watching it).
- **A finished count lasts twelve hours and survives a restart.** It was kept for half an hour and only in memory, so counting in the evening and pressing Start the next morning, or restarting Ninaivu for an update in between, meant counting again. It is now kept in the archive database for twelve hours, and dropped once a run has copied something, since what it said was already in the archive is then out of date.
- **Going to another screen and back no longer loses the count.** Leaving the Import page called the count off, and coming back started a new one from nothing. The count now carries on while another screen is open and is shown where it has got to on return, at any width.
- **A refresh or a screen change finds a live status stream more often.** A quiet stream wrote a keep-alive every 15 seconds, which is also how soon the server noticed a page had gone; until then that page's stream held one of the few the console allows, so a refresh or a screen change often fell back to polling. It now writes one every 2 seconds.

- **A drive is counted once, however many are watching, and the count is not lost on a refresh.** The Import page's estimate and a run's own count before copying each walked the drive for themselves, so pressing Start while the estimate was still looking left two counts of the same drive on the page, out of step with each other (one line said 9 files, the card 17) and both reading the same slow USB drive; refreshing the page then started the estimate's walk again from nothing while the old one went on, for nobody, to the end. Now a request for an estimate the server is already making joins that walk, so a refreshed page or a second tab shows the count where it has got to; a walk whose page has gone is stopped after half a minute; and pressing Start or Dry run calls off any estimate under way, since the run counts for itself.
- **A refreshed Import page shows its count again at once.** The page asked for a count only when the form was edited, so after a refresh the line under the destination stayed empty, and the folders added since the last Start were gone with it. The form is now remembered as soon as it is counted, and opening the page asks for the count of the saved folders: the server hands back the count under way where it has got to, or the one it just finished (for up to twelve hours, and until a run copies something), without walking the drive again.
- **The run's count says as much as the estimate did.** While a run counts, the card shows the files found so far, their size, how long it has been counting and the folder it is in, as the line under the destination did; that line clears when a run begins, so there is one number on the page.

### Importing a drive: fewer things to set

- **The Deep scan switch is gone from the Import page, and an import no longer opens files it can tell are not media by their name.** A file called `.jar`, `.dll`, `.zip`, `.pdf`, `.txt` or one of about a hundred other program, code, archive and document types is counted past without being read; a file with no extension, an unknown one, or an ambiguous one such as `.dat` or `.ts` is still identified by its first bytes, as are all the usual photo, video and sound names. The deep scan read the first bytes of every one of those files too, to find a photo saved under the wrong name, and on a slow USB drive a folder of Java libraries alone held the count up for minutes while the Mac sat idle; such a photo is now missed, which is the trade. The engine's `deep_scan` option is gone with the switch.
- **import_copy_workers** (how many files an import copies at once, 0 for the engine's own choice) takes effect from the next estimate or run, like **import_voice_audio_only**, not the next restart, and is bounded 0 to 16 on the Advanced page.

### Importing a drive: several files at once

- **An import copies a few files at once** (half the cores, between two and four; the new setting **import_copy_workers** under Library sets it, 1 being the old one-at-a-time run). The copy was one file at a time on purpose, because two things did not survive several workers: identical photos could both be archived, since neither had verified when the other looked, and which of two same-named photos got the plain name depended on which copy finished first, so a dry run stopped predicting the real run. Both hold now: every decision (already done, duplicate, folder, name) is made on the walk, in walk order, and the workers only copy, verify and record; a same-sized file still being copied is waited for before its possible twin is judged. On a fixture of 400 photos of 1 MB with 8 twins, on a 4-core machine and a local disk, the copy went from 6.4 s with one worker to 3.3 s with two and 2.1 s with four, with the same files, names and duplicates as one worker and as the dry run. On a slow USB drive the reads are the limit, so the gain is smaller; the setting is there to try.

### Importing a drive: what the run will do, said before it starts

- **The Import page predicts the run.** Once a source and a destination are chosen, the line under them says how many of the files found are new and how many are already in the archive, how much room the new ones need, about how long copying them should take (an assumed USB speed until the first run, then the last run's own speed), and how many files are held back as course folders, films, TV or music. Before, it gave one total and a space figure worked out from the whole archive rather than this drive, so a drive brought back a second time asked for room it would never use.
- **Dry run is quick.** It used to read every byte of every file, to see duplicates among its own predictions, so on a whole drive it took as long as the copy it was meant to foretell. It now reads only a file whose size matches a file already archived or already predicted, exactly as a real run does; on a fixture of 400 photos of 1 MB with 8 twins the dry run went from reading all 408 files to reading 16, 1.9 s to 0.4 s on a local disk, and it predicts the same paths and duplicates as before; on a slow USB drive the reading is nearly all of the time.
- **Not enough room is no longer the end.** The free-space check counts only the files not yet in the archive (the count before copying now knows their bytes, and the estimate hands it over). When the destination still looks short, the run stops before copying anything, says so in its own words, and the page offers **Continue anyway**; the drive-full stop still guards a drive that really fills, keeping everything copied so far. In Tamil too.

### Old phone videos play on the Folders screen, and the folder opens on disk

- **3GP, MKV and other videos a browser cannot play now play in the Folders viewer.** The viewer streamed every video through a live conversion that could not seek and often showed nothing for these formats. A file the browser plays (MP4, MOV, WebM) now plays straight from the library; any other plays from a copy Ninaivu converts once and keeps, with a bar while it is made, and the original is not touched. If the copy cannot be made, the viewer says so and offers **Download**, which is there for every file.
- **On the Ninaivu computer, the Folders screen points at the real disk.** Each file in the viewer shows its full path on disk, and **Show in Finder or Explorer** at the top of the screen opens the folder you are looking at (the library folder itself at the top level). Seen from another device, neither appears. The check for "this computer" also recognises the computer's own network addresses, such as its Tailscale one, not only localhost. In Tamil too.

### Importing a drive: quicker to look through, and only your own recordings

- **Looking through a drive before an import uses the computer instead of waiting on it.** Before an import, every song on the drive is listened to, to tell a voice note from music. That was one song at a time, with three ffmpeg starts each, so a drive full of music went at 30 to 70 songs a minute while the computer sat about 93% idle. Songs in a folder are now heard several at a time (half the cores, between two and eight), and each song takes one ffmpeg start instead of three. On 200 test songs, with the six at a time a 12-core Mac gets, the survey went from 78 to 14 seconds in a test (the verdicts are the same); a slow USB drive gains for the same reason.
- **Only voice recordings come in from a drive, not songs or film soundtracks** (new setting **import_voice_audio_only**, under Library, on by default). Every song is listened to. One that sounds like continuous music is held back on the Import page with the downloads found by name, even when it is plainly named and has no tags, and **Keep** still brings that folder's songs in. Voice notes, call recordings, speech, anything a phone or recorder made (by its name, its format, or mono and voice-note quality), and anything that cannot be told either way are always copied. Off, only songs whose names or tags give them away are held back, as before.
- **The "._" files macOS leaves on exFAT and FAT drives are passed over.** "._IMG_0001.MOV" is a few kilobytes of Finder details, not a video. These files filled the log with OpenCV errors, and large ones were counted (and copied) as media.

### A lighter, tidier admin console

- **Each console page starts with its work, not a poster.** The "Your guide" card at the top of every page was a 200-pixel illustration that filled the first screen (and all of a phone's) before anything could be done. It is now one row: the page's icon in a small tinted tile, one line on what the page is for and a sentence on how to use it. The list of topics under it, which repeated the sections below, is gone.
- **Two things that looked broken now don't.** On People, an administrator's greyed-out *Library folder* menu drew its arrow a dozen times across the box; it shows one. On Health, the *Webhook address* and *where to send it* boxes for notifications were squashed to a sliver; they are full-height fields again.
- **An empty list no longer looks like a warning.** "Nothing has been deleted", an empty folder and the Import page's empty source list sat in the same amber box as a real caution; they are plain grey now, and "Nothing has gone wrong" on Health is green with a tick.
- **AI models and Extras read as lists, not boxes in boxes.** What each model or extra is for is the row's own sentence instead of a grey box inside the row, *Installed* is a small green badge, and the long install command of an extra is folded under *What Install runs* for whoever wants to run it by hand.
- **Advanced settings' closed groups are slim rows** instead of six full-height cards with nothing in them.
- **The storage check can be stopped, and shows how far it has got.** Its button on Health is now *Check every file* (it was *Start Bitrot Check*), a *Stop* button appears beside it while it runs, with a bar and "Checked 1,200 of 39,000 files" under it; a check stopped part-way offers *Carry on checking*, which picks up from the file it had reached. The seven counts sit in one row instead of leaving *Unreadable* alone on a third.
- **Library changes say which library folder each line is in**, when there is more than one, as a small label at the end of the line.
- **Adding a library folder that contains others says so.** The message names the library folders inside it that are now part of it ("nothing moved or lost") instead of only "Indexing the library…", so a folder leaving the list does not read as one lost.
- **On a phone, *Family app* in the console's top bar is its icon alone**, so the bar's round buttons are not pushed to the edge of the screen.
- Light and dark, desktop and phone; Tamil strings added for everything new.

### Delete on the Folders screen asks no password

- **Deleting from the console's Folders screen, one file in the viewer or the ticked ones, now asks only to confirm.** The files go into the bin, and **Recently deleted** just below puts them back; going through hidden and explicit files one after another, a password for each was a chore. Deleting from the family app's gallery still asks for the password, and so does **Erase for good** in the bin, the step that cannot be undone.

### A plugged-in drive offers to import, in words

- **The notice for a drive, memory card or phone plugged into the Ninaivu computer now says Import media from the device.** Clicking the notice already opened the Import page with the drive as its source, but the only button written under it was *Export media to this drive*, so it read as an offer to copy the library out. **Import media from the device** is now the first button, in the accent colour; *Export media to this drive* (the family archive copy onto a USB drive) is still there beside it and works as before, and a phone a Mac cannot read still offers Image Capture instead. In Tamil too.

### Erase for good is quick again

- **Erasing files from the recycle bin takes a moment, not minutes.** After erasing, Ninaivu removes the face close-ups cut from those photographs, and it looked for them by reading the whole faces folder once for every file erased. On a large library that folder holds a close-up for every face found, so erasing a full page of 500 files read it 500 times over while the page waited. It now reads the folder once: 500 files with 20,000 face close-ups went from 14 seconds to under half a second in a test, and the gain is larger on a bigger library and an external drive. The emptying of the bin after its retention days, at start-up, is quicker for the same reason.

### Screenshots and documents are hidden, never explicit

- **Explicit now means adult content and nothing else.** The content check compared every picture with a few descriptions of ordinary photographs and of nudity; a screenshot or a scanned document matched neither well and often came out "explicit", so passports, receipts and chat screenshots sat under **Explicit** on the Folders screen. The check now names screenshots and documents on the safe side, and any picture the screenshot rule recognises (by its name, or by the search model's picture of it) that the model flagged is moved from Explicit to **Hidden**, marked "screenshot or document". This happens on the next scan of each library folder, with the screenshot setting on or off, so a library flagged by an earlier release is tidied by itself; nothing becomes visible to the family on the way. A flag an administrator set by hand is left as it is.
- The console switch reads **Flag adult content as explicit (admins only; screenshots and documents are hidden, not explicit)**.

### Work a restart stopped carries on

- **"Analysing with AI" comes back after a restart on a Mac.** With the change journal on, start-up asked the drive what had changed while Ninaivu was off, and when the answer was nothing, it did nothing for that library: the analysis a stopped scan left (describing photographs and videos, text, faces, place names, fingerprints) stayed stopped until somebody pressed Rescan. It now carries on without reading the folder again, with the job engine on or off. A library with nothing owed is still left alone.
- **A memory film or photo book being made is made again** after a restart, from the choices it was started with, instead of being shown as failed with "Ninaivu was restarted while this film was being made". One somebody cancelled is not.
- **An import from a Google Photos, iCloud or WhatsApp export carries on** after a restart, passing over what it had already copied. One somebody stopped stays stopped; one whose folder is on a drive not yet plugged in is tried again at the next start.
- Analysis held for the daily catch-up stays held after a restart and runs in the next stretch, as before.

### The Folders screen: every file, seen and acted on

- **Every file in the library is on the console's Folders screen, hidden and explicit ones included, and none of them reaches the family app.** A file now opens full size in the console itself (a video plays), wherever the console is opened from, with arrows to step through the folder. Clicking a file used to try to open Finder on the Ninaivu computer, so from a phone or another computer nothing could be seen larger than its tile; **Show in Finder or Explorer** is now a button in the viewer, offered only at that computer.
- **Hide, show to the family, flag explicit and delete from the same screen**, one file in the viewer or many ticked at once (**Choose all**). Explicit files carry their own badge; a flag set by hand is never put back by the model.
- **Hidden and Explicit chips**, with counts, beside Photos, Videos, Audio and Screenshots, and **Include files in folders inside**: every hidden or explicit file in a year, or in the whole library, in one list, each saying which folder it is in. A folder of more than 600 files used to stop at 600 without saying so; files now come 200 at a time with **Show more**.
- **Hide this folder and Stop hiding this folder** on a bar above the files, which also says when a folder is hidden because of a folder above it, and opens that one. Folder cards with their own hidden rule are labelled.
- **Stopping hiding a folder now shows its files again.** Taking a folder's rule away removed the rule and left every file it had hidden still hidden. Its files now follow whatever rule covers them without it (a rule further up, or the default); files hidden one by one, hidden on disk, kept "Only to me", screenshots and audio keep their own setting. Anything that would become visible is asked about first, and Visibility's **Undo** puts it back.

### A premium dark look

- **The dark look is warm charcoal, with depth.** The near-black base has a touch of brown instead of grey, the page, the cards and the raised controls step up through three surfaces, and depth comes from a hairline edge with a lit top rather than a shadow nobody can see against black: cards, sheets, dialogs, menus and toasts carry a faint light down their top. Fields sit a step sunken. The accent is a softer sky blue that reads against photographs without shouting; the lavender, the red and the gold follow. Text comes in three tiers (primary, secondary, muted) and none is pure white; every tier meets WCAG AA on every surface it sits on (`tests/test_dark_theme.py`). Thumbnails sit in the dark with no pale halo, so the photographs stay the brightest thing on the screen.
- **Everywhere the dark look reaches**: the family app and the console, the sign-in and set-up screens, the share and Ask pages, Sudar and the photo editor (their warm gold accent stays, on the same charcoal), Creative Studio and the pages it exports, the offline page, the Home Screen colour on a phone, and the Control Panel's dark look. The light look, the layout, sizes and words are unchanged, and buttons stay flat.

### Making something has one place: the Create menu

- **Two menus on the top bar where there were six buttons.** **Create** opens a menu in two parts: *Make something* (Creative Studio, Books) and *Look back* (Our year, Then and now, Time capsules, Photo frame), each shown only when it is switched on and the person may use it; with none, the menu is not there. **Upload media**, **Back up this phone** and **Scan old prints** are one **Add photos** menu beside it, and Ask Ninaivu now sits next to the search box it answers for. On a phone the same items sit in **More** under the headings *Add photos*, *Make something*, *Look back* and *View*. The command palette (Ctrl+K) finds every one of them.
- **Creative Studio opens where the photographs are chosen**, not only from Sudar's Magic tools at the foot of their panel: from **Create → Creative Studio** (it opens at its library picker), from **Create** on the selection bar (the chosen photographs, up to twelve, videos left out), from **Make a collage** beside Make a book on an album, a trip or a person (their first twelve photographs), and from **Make a card** in the viewer's menu (that photograph as a postcard, which can be saved into the library beside it). Several photographs start as a collage and one as a postcard. The restoration story is offered only from Sudar, where there is an edit to tell it about. Guests, who may not take copies away, are not offered it.
- **Creative Studio's "Then & now" is now "Side by side"**, so it is not mistaken for the Then and now screen in the same menu.

### The "not connected" message goes when the drive is back

- **The gallery's banner saying a library folder is not connected now clears by itself within about forty seconds of the drive being plugged in again.** It was only checked when the page was opened, brought back to the front or a scan finished, so a tab left open kept saying the folder was away after it was back. The background check every open tab already makes every ten seconds now carries the same answer, and the counts are asked for again when it changes.

### Buttons sit flat

- **No more shadow or glow under buttons.** The raised look from the premium finish (a layered drop shadow, a lit top edge, a coloured glow under the main button that grew on hover) is gone from every button in the family app, the console, the sign-in pages, the share and Ask pages, the photo editor, the AI Playground and Creative Studio. Buttons are one flat colour with a hairline border; under the pointer the face and border deepen a step (the main button moves a step towards the text colour: darker in the light look, lighter in the dark one), a press deepens it once more, and the keyboard still gets the focus ring. Chips, segmented controls, the console's shortcuts and the chosen check box lose their glow too. Sizes, colours and layout are unchanged. `tests/test_premium_finish.py` now checks no button rule brings a drop shadow back.

### Words spoken in videos, to try (`video_words` on the console's Advanced settings page)

- **Search finds what was said in the family's videos.** With `video_words` on, a search's results open with a strip, **Said in videos**: the lines said in videos that hold the words, each with its time and the words marked, so "cake" or "பாட்டி" finds the second of the birthday video where it was said. A tap opens the video in the viewer at that second with the words under it.
- **Subtitles for every home video**: the viewer's player offers what was said as subtitles, in the language it was said in and, for Tamil, in English too; opened from a search, they show in the page's own language.
- **Written down once, in the background, on this computer**, by the on-device engine's speech model that already writes down voice stories (Whisper, from the AI models page): ten minutes of sound at a time, silence and music left out, Tamil or English as the household set, Tamil translated into English when the large model is downloaded. Voice stories go first, it waits for the household as the other analysis passes do, and it shows as **Writing down what is said in videos** on the activity strip. Needs `ai_runtime`, a speech model and ffmpeg; nothing new to download and nothing sent anywhere.
- **Only what the viewer may see**, through the gallery's own limits; a video hidden from AI keeps no words, and a video changed on disk or a better speech model is listened to again. The words Whisper writes for music with no words ("Thank you for watching") are left out.

### Skin and hair, more exact: the face-parsing model is a download

- **AI models has *Skin and hair, more exact (face parsing)*.** The Photo Studio's Skin and Hair tools have used a face-parsing network when one was placed by hand as `faceparse/face_parsing.onnx`; the catalogue now fetches one: yakhyo/face-parsing's BiSeNet on a ResNet-34 (MIT; trained on CelebAMask-HQ), 94 MB, pinned by SHA-256 and run by OpenCV, so nothing new is installed. Without it everything works as before, and a face it gets wrong is still done the built-in way.
- **The network's real answer is the one read.** That export keeps BiSeNet's two coarse helper outputs beside the real one, and OpenCV's plain `forward()` answered with the coarsest of them, so every edge of hair and skin was blurred to a 16-pixel grid. The output named `output` is asked for by name when there is more than one.
- **No hair tint on the wall round a head.** A real network is a fifth or a quarter sure of hair in a haze a head wide round it, and that haze was recoloured with the hair, in a box the shape of the face's window. Hair now takes only what the network leans towards calling hair; its own edge is unchanged.
- **A model downloaded again, or replaced by hand, is used without a restart**, even after one that did not load: the file is known by its size and time as well as its name.

### Then and now, to try (`then_and_now` on the console's Advanced settings page)

- **The same place, the same person, years apart.** With `then_and_now` on, **Then and now** in the family app's top bar opens pairs of photographs at least five years apart: the same place (the same small square of the map that also looks like the same view to the picture search; an old print with no place only when it looks like the very same view), each named person early and late, and **a parent beside their child at the same age**, from the family tree and the years they were born (asked for once, on that screen).
- **A slider between then and now.** A pair opens large with the newer photograph drawn over the older up to a handle that follows a finger, the mouse or the arrow keys, or the two side by side; a face is held by the eyes in both photographs so only the years change.
- **This week, years ago**: a strip above the gallery shows the pairs whose older photograph was taken this week.
- **Ticked pairs become a memory film** (with `memory_films` on), side by side, faces held by the eyes and places whole.
- **On this computer, from what the library already knows**: search vectors, faces, places and dates, through the viewer's own limits; screenshots are left out, and a guest sees no names or places. Nothing is downloaded or sent anywhere. The likeness thresholds are a first guess, to be tuned on the real library.

### Moments inside videos, to try (`video_moments` on the console's Advanced settings page)

- **Search finds the second inside a long video.** With `video_moments` on, a search's results open with a strip, **Moments in videos**: the scenes of videos that match the words, each with its time, so "candles" finds 14:32 of the twenty-minute birthday video. A tap opens the video in the viewer at that second.
- **Read once, in the background, on this computer.** Every video of 20 seconds or more is read at a frame every two seconds (at most 400 frames, from its keyframes where it has them), each frame becomes a vector of the gallery's own picture search, and frames in a row that look alike are folded into one scene that keeps the second it starts at. It waits for the household as the other analysis passes do and shows as **Finding moments in videos** on the activity strip. Needs ffmpeg and the picture search; nothing new to download and nothing sent anywhere.
- **Only what the viewer may see**, through the gallery's own limits; a video hidden from AI keeps no moments, and a video changed on disk or a different search model is read again.

### The eighth audit's Lows and leftovers (2026-10-20)

- **The recycle bin's page erases nothing just by being opened** (D-23). Entries whose files were taken out of `_deleted` by hand are left out of the list; they are forgotten at start-up and on the next restore or erase, which are writes and pass the cross-origin guard.
- **A delete that is still moving files is left alone** (D-27): while one runs, the bin's repairs neither undo its entries nor take them as erased by hand, and an entry whose photograph is still indexed is never counted as erased.
- **The index copy in Drive carries no words of binned photographs' voice stories** (D-26), no more than it carries the stories themselves.
- **The job engine drops tasks for photograph numbers the index never gave out** (D-28), as after restoring an index or going back a version, so a "failed" mark cannot land on a new photograph. An index upgraded from before the high-water mark takes it from the bin's numbers.
- **"What is new" in Ask Ninaivu counts the newest additions the asker may see** (D-29), not the newest 2,000 across the library before asking. A "since" date before 1970 no longer fails on Windows (D-30).
- **The change journal is trimmed to a year while switched off too**, and one refused prune no longer stops the Mac's change marks until a restart (D-31).
- **The extras installer's list of held versions has a name nobody can guess** and is removed once the install ends (D-32). Creative Studio's local editing asks for diffusers 0.41, as the pins do (D-33), and the text model's llama-cpp range matches its requirements file.
- **The daily catch-up remembers which stretch it has started across a restart**, and names the stretch from the local day, so the night the clocks change does not start the analysis twice (D-34).
- **A stopped or crashed memory film leaves nothing behind**: the hidden part file and old scratch folders are swept before the next film, and deleting a film removes its hidden part file too (D-35).
- **Folding nested folders keeps both of two different hand-typed captions** (rest of D-06); other values set by hand in both folders keep the folder kept's and are noted in the log.
- **Adding a folder that holds library folders takes a copy of the index first**, as Remove does, and its answer names the folders taken in (rest of D-08).
- **The pinned packages install together again** (D-15): mpmath is back at 1.3.0 (a routine bump had moved it to 1.4.1 again), Dependabot holds it there, and a CI step now resolves the whole pinned set with both extensions.

### The eighth audit's remaining findings (2026-10-20)

- **Ask Ninaivu tells the writing model nothing of an administrator's hidden or private matches** (D-05). The count still includes them, and so does the administrator's own plain answer, but the dates, years, places and people handed to the model are worked out over only the photographs it may be told of.
- **Tamil questions are read better** (D-12): மே is May only as a whole word or with a date ending, so மேரி, மேகமலை and மேடை are left alone; சேர்த்து ("together") no longer turns a question into "what is new".
- **"What is new" without the change journal counts what arrived, not what was edited** (D-16): a new `added_at` time is kept for each file when it is first indexed and never moves on a rescan, a turn or a redrawn tile. An older index takes it once from the time each file was last indexed.
- **Removing one of two nested library folders carries the bin and the waiting uploads** (D-09): their entries move onto the folder kept, a restore puts the photograph back under it (the file stays in the bin it went to), and an entry whose library folder is no longer listed is refused instead of walking that folder again.
- **Relatives' "Who is this?" answers waiting for a review survive the faces being found again** (D-10) by a new face model, a turned photograph or a fold; they move to the face found in the same place, as names and "not this person" already did.
- **Deleting a profile hands on a time capsule sealed for them by somebody deleted earlier** (D-11): it goes to an administrator, letter and all, instead of being deleted.
- **A photo frame or a family-app tab left open no longer keeps the daily catch-up from running** (D-17). The frame's pictures and the hand-over banner's check are a page asking on its own; they still count for the workload modes.
- **The daily catch-up starts the straightening survey once a stretch** (D-19), and again only after one that made way. An automatic survey leaves out a photograph it could not read until it is indexed again; one somebody starts reads it again.
- **One Ask Ninaivu question no longer waits about four minutes** (D-13): a question whose reading call failed or ran out of time is answered plainly at once. Loading a model is not counted against a model host call's time; the first call is given five minutes more for that.
- **A library folder replaced while Ninaivu was off is read whole on a Mac** (D-14): the drive's change mark now records the folder's own identity. The first start-up after this update reads every library folder once.
- **Ninaivu's own short ffmpeg and ffprobe runs count as Ninaivu's** in the daily catch-up's reading of how busy the computer is (D-18), on a Mac and Linux.
- **The job engine gives the machine back when it makes way** (D-20, D-36): before a hold it ends its worker processes and puts the tasks they had back on the list, and starts a fresh pool when the turn comes back. Held, the workers used to finish up to two tasks each, and a run held until the next night or catch-up kept every worker and its models all day.
- **A stopped scan does not wait for a hung file on its way out** (D-21): its worker processes are ended, and a thread still reading is left to finish on its own.
- **A job engine run grows when the other run hands its workers back** (D-22), instead of keeping the one process it started with.
- **A fold also carries the second copy's, the off-site copy's, the erased and the upload-approval records, and renames the thumbnails** (D-24), so moved files are not copied or uploaded again, an erased photograph cannot come back from the second copy, and the thumbnails are not made again. Adding a folder around a library folder now also removes the thumbnails the fold leaves unused.

## 2.0.0 — 20 October 2026

Ninaivu 2.0 brings in the 2.0 plan: a job engine that runs the analysis in worker processes, content fingerprints so a moved photograph keeps what the family did with it, an on-device AI engine (descriptions, search without PyTorch, voice stories written down, a writing model), the program kept apart from the library so an update is a new folder beside the old one, and a read-only copy of the family app on the Pi. Around them come memory films, Ask Ninaivu, Our Year, speaking to search, colour for black-and-white photographs, the photo frame, time capsules, the change journal and the daily catch-up. **Every one of these is a switch on the console's Advanced settings page and is off until it is turned on**, so the family app looks as it did in 1.12 until then. None has yet run on a real household's library; try them one at a time.

### Our Year: the family's year in photographs, to try (`our_year` on the console's Advanced settings page)

- **A year told in cards, like a year-in-review on a phone.** With `our_year` on, **Our year** in the family app's top bar opens a year full screen, one card at a time with the year's segments along the top: the next card comes by itself after a few seconds, a tap on the right or the right arrow goes on, a tap on the left goes back, a press held stops to read, Escape closes. It opens on the newest year, or in January on the year just finished, and any year with at least twenty photographs can be chosen.
- **What the cards tell**, each only when there is something to say: how many photographs and videos on how many days, and how that compares with the year before; the Live Photos, the minutes of video and the camera that took most of it; the photographs in each month, the busiest month and the busiest day; who is in the most photographs, with their faces; **who appears for the first time** in the family's photographs that year ("Welcome, Arun"), and who is always in photographs together; how many places, the top five, and the furthest from home (with the home zone set); the trips and the days away; the family's favourite photograph and how many favourited it; the voice stories told about the year, with the first words of one; and the best photograph of every month, each opening in the viewer.
- **It ends with Make a book of this year and Make a film of this year** (the film with `memory_films` on), which open the book and film screens already set to the year.
- **A few warm opening words by the writing model** when the on-device AI engine is on and the writing model is downloaded (the same Gemma 3 model as Ask Ninaivu and the films' chapters), in Tamil or English as the page is, from the year's counts and names only; otherwise the first card says it plainly. What the model wrote is kept, so opening the year again is instant.
- **Counted on this computer from what the library already knows**, a second or two for a year of twenty thousand photographs, and only from what the person looking may see: a hidden photograph, a folder they are kept out of, or somebody's "Only to me" items never count, and a person seen only in hidden photographs is not named. A guest sees the counts, months and photographs, never who, where or what was said.

### Speaking to search, to try (`voice_search` on the console's Advanced settings page)

- **A microphone in the search box.** With `voice_search` on, family members and administrators can press it and say what they remember, in Tamil or English ("Paati lighting the lamp at the temple festival", "பாட்டி கடற்கரையில்"). It stops by itself a moment after they stop talking, or when pressed again. What was said is written down on this computer by the voice-story model (Whisper, on the AI models page, with **Voice stories as words** under Extras) and searched exactly as if it had been typed, so the picture search, the descriptions, the stories' words, names, places and dates all answer it.
- **A Tamil search is searched in English too**, when large-v3 is the model, because the picture search reads English best; the Tamil that was heard is shown beside the results. With only turbo downloaded it is searched in Tamil.
- **Nothing is kept and nothing leaves the computer.** The recording is written to a private file, read and removed. It is heard in a second model host of its own (the **quick host**, also used by Add colour below), so a search never waits behind a long voice story or a night of descriptions; that host lets its models go after five idle minutes. The browser allows the microphone only over the secure (https) address, and says so on the plain one.

### Colour for black-and-white photographs, to try (`colour_photos` on the console's Advanced settings page)

- **Add colour in the viewer**, on a photograph with no colour of its own: grey, or one tint all over such as a sepia print or a toned scan (read from its preview). DDColor colours it on this computer, in the quick model host, and the result is laid over the original with a line to drag between them, **Before** on the left and **After** on the right (the arrow keys move the line too). **Keep the colour copy** saves it as a copy beside the original, through the photo editor's own save, carrying the original's date, camera and place; the original file is never written to. A family member's copy waits for an administrator, as an edit does.
- **Before and after, any time later.** A colour copy remembers the photograph it came from, so the viewer offers **Before and after** on it, and **Show the colour copy** on the original.
- **The colour is DDColor's, the light is the photograph's own.** The model sees the photograph's lightness at 512 pixels and answers with colour; that colour is laid under the full-size picture's own lightness, so the grain, the edges and the faces are untouched. A new entry on the AI models page, **Colour for black-and-white photographs (DDColor)**, downloads it (980 MB, Apache-2.0, FaceFusion's ONNX export from GitHub, pinned by size and SHA-256); it needs ONNX Runtime under Extras. The same file is what Sudar's **Colourise** looks for, so it no longer has to be placed by hand.
- Measured on four cores of a cloud machine: about 5.5 seconds a photograph after the model has loaded (8.5 seconds, once).

### Creative Studio, in step with Sudar and the library

- **The Creative Studio looks like Sudar, which it opens from**: the same frame, colours, light and dark (and the explicit theme toggle), buttons, sliders and status line under the picture. The ten creations are cards with a picture of each, the controls are grouped under small headings and only the ones the chosen creation uses are shown, and **Download**, **Save to library** and **Print** stay at the foot of the panel. The creation's photographs are a row of small prints to tap, move earlier or later, or remove.
- **On a phone** the preview sits at the top, the creations are a strip to swipe along, the buttons that finish a creation stay in reach above the home bar, and it turns into a phone screen at the same width Sudar does.
- **Photographs bring what the library knows**: the one being edited and each one added from the library arrive with their day and caption, and the day is written on postcards, slideshows and albums the way the rest of the app writes it, in Tamil or English.
- **Add from library finds photographs the ways the grid does**: Recent, Favourites, an album, a person, or a search ("last summer" works as it does in the gallery), through the app's own requests, so what a person may not see is not offered. A photograph already in the creation is ticked, and pressing it again takes it out.
- **Tamil written into a picture uses Ninaivu's Tamil face**, as the rest of the app does, rather than whatever the browser's canvas picks. Downloaded albums, slideshows and comparisons follow their reader's light or dark setting.
- The brush in **Selective color** now paints where it is pressed on a square or 9:16 sheet too (it was placed for the 4:3 sheet), and the zoom and position sliders, which only move the second photograph, are shown for **Then & now** only.

### The daily catch-up, to try (`daily_catchup` on the console's Advanced settings page)

- **The heavy work once a day, while the computer is idle.** With `daily_catchup` on, the image model's look at what is in each photograph, finding faces, reading the words in photographs, describing photographs and videos, writing down voice stories, fingerprints and the survey for photographs that are the wrong way up wait for one stretch of the day: from `daily_catchup_at` (02:00 unless changed) for `daily_catchup_hours` (6; 24 means whenever the computer is idle). In that stretch they run, flat out, only while nobody has used the family app for five minutes, no video is playing and the computer's other programs use under 15% of the processor for three minutes. Ninaivu's own work is left out of that reading, so it does not stop itself. New photographs still appear straight away.
- **It stops the moment somebody opens the app or the computer gets busy** (other programs above 35% for half a minute), carries on when it is quiet again, and what is left when the stretch ends waits for the next day from where it got to. When the stretch opens it starts the analysis a library still owes, without walking it again, and then the straightening survey; a scan or survey somebody stopped is not started again that day. The Activity page's **Sharing this computer** says why the analysis is waiting.
- **The computer has to be awake at that time; Ninaivu cannot wake it.** On a Mac that sleeps, `sudo pmset repeat wakeorpoweron MTWRFSU 01:55:00` in Terminal wakes it a few minutes before 02:00 every day, with **Start Ninaivu when I sign in** ticked in the Control Panel (see the admin guide). Off, analysis follows the Background work choice as before.
- With `job_engine` on, a pass that waits for its turn (the catch-up or the night) no longer starts its worker processes first, which held about 350 MB each while it waited.

### Memory films: chapters, growing up, then and now, and the photo frame (`memory_films`)

- **Ninaivu drafts the chapters.** On the Make a film screen, **Draft the chapters** splits the moments where the film turns (a new place, the next day of a trip, a new season) and heads each chapter; the film shows each heading over the first photograph of its chapter. With the writing model downloaded (above) and `ai_runtime` on, the model reads each moment's date, place, who is in it, its description and the first words of its story, and writes the title, the headings, a line under each and a closing line, in Tamil or English as the page is; its answer is checked (chapters in order, inside the film, short headings) and the dates-and-places draft is used when it does not hold up. Every word is a draft to change before the film is made.
- **Growing up**, for a person: their photographs over the years, the face held by the eyes so it stays in the same place and size, level, while the years go by, each photograph quickly over the last, with the year under it, or their age when the year they were born is given. One or two photographs from every year rather than many from a few, and only ones where their face is big and clear enough to hold.
- **Then and now**, for a person: up to six pairs, each a clear early photograph beside a clear late one at least five years apart, the eyes level across the two, the second opening beside the first, each year written under its half.
- **Films on the photo frame.** With `photo_frame` on too, "Play our films" on the frame plays the films the signed-in profile made, one after another with their sound; Escape or the end of the last goes back to the photographs, and the arrows move between films.

### A language model on this computer, for writing (`ai_runtime`)

- **One model for everything that writes in Tamil or English.** A new entry on the AI models page, **Writing in Tamil and English (Gemma 3 12B)**, downloads Google's Gemma 3 12B, instruction-tuned and trained for 4-bit use, as llama.cpp's project republishes it (one 7.1 GB file, not gated, pinned by revision, size and SHA-256), and **Writing in Tamil and English** under Extras installs llama.cpp to run it (built for the computer when installed; on a Mac it runs on the graphics processor and needs Apple's command-line tools). Its licence is the Gemma Terms of Use. It runs in the model host like the speech and image models, and nothing is downloaded unless asked for.
- The memory films' chapters use it first; Ask Ninaivu and the interview mode will use the same model, so a household downloads and holds one. `tools/try_writing.py "a question"` (or `--tamil`) asks it something and says how long the answer took, to try on the Mac before relying on it.

### Ask Ninaivu, to try (`ask_ninaivu` on the console's Advanced settings page, under People)

- **Questions about the family's own photographs, in Tamil or English.** With `ask_ninaivu` on, family members and administrators get **Ask Ninaivu** in the family app's top bar: "When did we last go to Ooty with Paati?", "பாட்டியுடன் கடைசியாக ஊட்டிக்கு எப்போது போனோம்?", "How many photos of Arjun from 2019?", "What's new this week?". A question ending in "?" in the search box is carried over.
- **Answered from what the library already knows**: people, places, dates, the on-device descriptions, the words read in photographs and what was said in voice stories, found the way the gallery's search finds them and inside the asker's own limits. The answer names how many, the first or the most recent with where, the years, the places and who else is in them, and shows the photographs it comes from, which open in the viewer.
- **Written in a few warm sentences by the writing model** when the on-device AI engine is on and the writing model is downloaded (the same model as the memory films' chapters). It also reads Tamil questions, held to the names and places the asker can already see. It is told to use only the facts, points at the photographs it means, and any photograph it names that is not among them is taken out. Without the model, the answer is the same facts as plain sentences in the page's language.
- **Nothing leaves the computer**, and a photograph only administrators may see is never described to the model, even in an administrator's answer (it is still counted). Guests are not answered.

### Library changes: the change journal, to try (`change_journal` on the console's Advanced settings page)

- **The library now remembers what happened to its files.** With `change_journal` on, every file added, changed, renamed, moved, put in the bin, taken out of it or gone is written down with when, by triggers on the index, so a scan, an upload, the date editor and the bin are all recorded alike. A file that is gone keeps its content fingerprint in the record (with `content_fingerprints` on), so it can be found again by its bytes in a backup or the mirror. Kept for a year.
- **Health → Library changes** shows the last 30 days a line for each day, kind of change and folder, and warns when hundreds of files went or were written over in one folder within minutes, which is what a folder replaced by an older copy looks like. It only says so; it never acts.
- **Other parts can follow it instead of looking at everything again**: `GET /api/admin/journal/changes?after=N` is a cursor over the changes, and Ask Ninaivu's "what's new" comes from it.
- **On a Mac, start-up reads only what changed while Ninaivu was not running.** The drive keeps its own record of changed folders (FSEvents); Ninaivu remembers where it had got to after reading the whole library, and at the next start reads only the folders the drive names, or nothing at all when nothing changed, instead of walking 208,000 files. Whenever that record is not complete (events dropped, another drive under the same name, a drive with no record such as exFAT, too many folders) or the whole library was last read more than 7 days ago, the library is walked as before.

### The living photo frame, to try (`photo_frame` on the console's Advanced settings page, under People)

- **A tablet on the wall or a television's browser becomes a photo frame.** With `photo_frame` on, "Photo frame" in the family app's top bar (or Ninaivu opened at `/#frame`, for a home-screen bookmark) shows the library full screen, one photograph at a time, each coming in slowly over the last and drifting towards the faces in it.
- **It shows the photographs worth looking at.** Each batch mixes this day in past years, photographs somebody told a story about, the viewer's favourites and a shuffle of the rest, through the same judgement the weekly digest uses: no screenshots, documents, blurred or badly exposed frames, and one frame of each burst.
- **It says what the family would say:** "14 years ago today", or the month and year and how long ago; where; who is in it; and the first words of a voice story, with who told it (in English where the on-device engine translated a Tamil story and the page is in English).
- **Made to run for days:** a clock and the date in the corner, the screen kept awake where the browser allows, dimmed from 10 at night to 6 in the morning, a new shuffle each day, and it carries on by itself after a dropped connection. Controls appear on a touch, a mouse move or a TV remote's arrow keys: back, pause, next, how long each photograph stays (15 seconds to 5 minutes), full screen and close.
- **Only what the signed-in profile may see**, through the gallery's own limits; each photograph is the upright, metadata-free viewing copy (at most 2560 px).

### Time capsules, to try (`time_capsules` on the console's Advanced settings page, under People)

- **Seal photographs and a letter for somebody until a day you choose.** With `time_capsules` on, select photographs and choose "Seal in a time capsule" (or write a letter on its own from the envelope beside Albums): a name, who it is for (one person, or everybody in the family), the day it opens and the letter.
- **Sealed means sealed.** Until that day the capsule is a closed envelope saying who it is from, who it is for and how long until it opens; the server sends nobody its letter or photographs, not whoever it is for, not whoever sealed it, not an administrator. Whoever sealed it, or an administrator, may take it back.
- **On the day it opens with a small ceremony**: the family app says once that a capsule is ready, the wax seal breaks, the flap lifts and the letter rises out with the photographs under it, which open in the viewer.
- **Never more than the reader may see**: photographs are sealed only from what the sealer may see, and shown when it opens only where the reader may see them now. Capsules stay at home: the copy of the index kept in Drive leaves them out, like the voice stories.

### A second pair of face models, to try (`face_model` on the console's Advanced settings page, under AI)

- **InsightFace's SCRFD and ArcFace beside OpenCV's YuNet and SFace.** A new entry on the AI models page, **Finding and grouping faces, more accurate (ArcFace)**, downloads InsightFace's `buffalo_l` pack from the project's GitHub release (289 MB, pinned whole by size and SHA-256; only the detector, 17 MB, and the recogniser, 174 MB, are taken out of it) and runs both through ONNX Runtime (the local AI tools' package). The detector finds the small, turned and shaded faces YuNet misses; the recogniser describes a face in 512 values instead of 128 and places a family far more finely: siblings, parents and children, and one child across ten years. Their licence is InsightFace's, non-commercial research use only, and the page says so; they are offered for a household's own library.
- **One setting chooses the pair.** `face_model` is `sface` (as before, the default) or `arcface`. Switching has the next scan look at every photograph again, since the two recognisers' values are not comparable; the faces already found stay on the People page until each photograph's turn comes, a name already confirmed is kept by the face's position (as a re-detection always has), and grouping only ever compares faces found by the same recogniser. Each recogniser has its own thresholds, placed with the same care: a face is given to a person without asking only well above where strangers land, and asked about otherwise.
- `tools/try_faces.py <photos>` runs both pairs over the household's own photographs and prints what each found, how long it took and, with `--pairs`, how alike every two faces are against each recogniser's bars, to try before switching.

### Try-outs for two generative models (tools only, nothing in the app yet)

- `tools/try_image_edit.py photo.jpg "instruction"` edits a photograph with Qwen-Image-Edit (Apache-2.0), which keeps faces and lettering intact far better than MagicBrush: the 20-billion-parameter model from a 4-bit file and its text encoder in half precision, about 30 GB in all, minutes an edit on Apple silicon. `tools/try_living_photo.py photo.jpg` turns a photograph into a few seconds of video with Wan 2.2 (Apache-2.0): the 5B model by default, comfortable on a 48 GB machine, or the 14B pair of experts from 4-bit files with `--model a14b`. Both download their models from Hugging Face only when run, and the photograph never leaves the computer. What they make of the family's photographs, and how long they take, decides whether either joins the Playground or the memory films.

### The job engine, to try (`job_engine` on the console's Advanced settings page)

- **A new way for a scan to do its work, off unless switched on.** With `job_engine` on, a scan indexes new and changed files in worker processes instead of threads, and reads the words in photographs and finds faces as one list of small tasks worked on side by side by those processes, instead of one pass after the other. With it off, scans run exactly as in 1.12. It takes effect at the next scan, and a scan with it on leaves the same index, thumbnails, text and faces as one without (checked file by file on a test library).
- **Every core, not one at a time.** Threads take turns on Python's interpreter lock, so the parts of each photograph's work written in Python (reading its metadata, working out its date, building its record) ran on one core at a time however many the computer has. Worker processes each have their own. The number of processes is the Tuning page's scan workers, held to what half the free memory allows at about 350 MB each; a rescan with fewer than 32 new files still uses threads, so a photograph landing in a folder does not start a process per core.
- **A file that crashes a decoder no longer stops Ninaivu.** In 1.12 a damaged photograph that crashed Pillow or OpenCV took the whole server down with it. On the engine only a worker process dies: the files it may have had are tried again one at a time on fresh workers, so the culprit is told apart from the photographs that only shared the pool with it, and a file that brings a worker down on its own twice is set aside (a face pass marks it looked at, as 1.12 marks a file it cannot read) while the scan carries on.
- **Text and faces carry on where they were.** The tasks are kept in `engine.db` beside the index, filled from what the index already says is owed, so switching the engine on analyses nothing again. A stop, a restart or a power cut loses at most the answers in hand; anything left running is queued again at the next start. Each task carries the version of the reader or face model it was made for, so a newer model makes only its own results owed again.
- **What is found is written in groups.** The engine's one writer gathers the answers and writes up to 64 photographs' text and faces under one hold of the index's write lock and one commit, so a family member saving a caption during a scan waits behind one short group, not a queue of single commits. Face crops are written before the group, outside the lock.
- **Sound-file pictures, videos and fingerprints on the engine too.** With `job_engine` on, the pictures drawn for sound files that have none, the description of each video from several of its moments, and the content fingerprints (`content_fingerprints`) are tasks in the same list. Each sound file's picture is drawn and its thumbnails written by a worker process; a video's probe and decodes run on a worker (so a damaged clip that crashes the decoder takes a worker with it, not the server) and the image model describes the moments in the server, where it is; fingerprints are taken two files at a time, however many workers there are, since the drive is the limit and not the cores. All three carry on after a stop or a restart from the file they reached, and leave the same rows, vectors, fingerprints and thumbnails as the passes they replace (checked on a test library with sound files and videos).
- **Grouping faces into people on a worker process.** Matching every loose face against every named person and grouping the rest is minutes of Python on a large library, and it shared one interpreter with every gallery request while it ran. On the engine it is worked out on a process of its own and only written by the server; a stop ends that process at once instead of waiting for the grouping, and if it dies the grouping is worked out in the server as before. Worked out in one go, the groups are the ones 1.12 makes.
- Still as before with the engine on: describing photographs with the image model (it runs on the graphics processor or Neural Engine one batch at a time, or already on every core; it moves into the on-device AI engine's process instead), naming places (a minute's lookup in memory per 20,000 photographs), imports, the storage check, the Pi mirror and backups (each limited by a drive or the network rather than the cores, and each already carrying on where it was after a restart). The engine stays off by default until it has run on the real library.
- **Measured on the four-core cloud machine this was built on** (`tools/bench_engine.py`, 80 twelve-megapixel photographs, text and faces on): the whole scan 31.8 s off and 30.5 s on, cores busy 3.75 and 3.90 of 4, the index's write lock taken 160 times during text and faces off and 43 times on, and the longest wait of a caption saved meanwhile 72 ms off and 16 ms on. Four cores were already nearly full with threads, so the time barely moves there; the gain the engine is for, the Python share of the work no longer queuing on one core, grows with the number of cores and has not yet been measured on the 20-core computer.
- `tools/bench_engine.py` scans a test library with the engine off and then on, and prints the time, the cores kept busy, how often the write lock was taken, how long the fingerprints took and how long a stand-in family member's saves waited.

### Updating, checked on every build

- **Every Linux and Mac build is now updated to before it can be released.** The release workflow unpacks the latest release's download beside the new build, lets the old version index a small library and a family caption, brings the library across with the new build, opens it, goes back, and opens it in the old version again; the photographs, the caption and the version each one finds are checked at every step (`tools/check_bring_across.py`). Run against the real 1.11.0 Linux download, the 1.12 bring-across and Go back held.
- **Bringing the library across works without the Control Panel:** `./ninaivu --bring <older folder>` and `./ninaivu --go-back` on Linux, and the same through `Ninaivu.app/Contents/MacOS/ninaivu` on the Mac, for a machine reached over ssh.

### A Mac app that can be signed and notarised as it is

- **The Mac app no longer writes into itself.** Its Python modules are compiled when it is built and its launcher tells Python not to cache them, so a signed app stays the app Apple notarised after its first start; every Mac build checks that nothing in `Ninaivu.app` changed while it ran.
- **The app says why it asks** for Documents, Desktop, Downloads, the library's drive and network drives, in macOS's own question.
- **Four secrets sign and notarise it:** `MAC_SIGN_P12_BASE64`, `MAC_SIGN_P12_PASSWORD`, `MAC_NOTARY_APPLE_ID` and `MAC_NOTARY_PASSWORD`; the certificate's name and team are now read from the certificate. Apple's Developer ID intermediate is fetched so the certificate is valid to `codesign`, a wrong password or certificate says which, a certificate without notarisation is signed with a warning (the release notes then say so too), and a notarised build must pass Gatekeeper's own check before it is released. `docs/development/signing-releases.md` says how to make each secret.

### Content fingerprints, to try (`content_fingerprints` on the console's Advanced settings page)

- **A photograph moved or renamed in Finder or Explorer keeps its faces, story, albums, favourites and edits.** With `content_fingerprints` on, every file in the library gets a fingerprint of its bytes (BLAKE3), and a scan that finds a file gone and a new file with the same bytes keeps the old row under the new name instead of dropping it and indexing a new one. A renamed folder keeps every photograph in it. A date that came from the folder or the file's name follows the move. The library on disk is untouched: the year/month/day folders stay as they are and the fingerprints are only an index over them. Off by default; off, a moved file is indexed as a new one, as in 1.12.
- **Exact copies are found across every library folder and drive**, by their bytes: `GET /api/admin/fingerprints` lists them, most space first, with how far the fingerprints have got.
- **Every file is read once to fingerprint it**, as the last pass of a scan after places, text and faces, about the time a storage check takes; a stop or a restart carries on where it was. The downloads carry the `blake3` package for it.

### The on-device AI engine, to try (`ai_runtime` on the console's Advanced settings page)

- **The first step of Ninaivu 2.0's AI engine, off unless switched on.** With `ai_runtime` on, the newer models run in a process of their own, the model host, instead of inside the server: a model that runs out of memory or a library that crashes on one odd recording costs one answer, not the gallery; the host lowers its own priority so the family's pages come first; and after ten minutes with nothing to do it exits and gives its memory back. Off, nothing of it runs and nothing changes.
- **Voice stories become words, in Tamil and English.** Every voice story is written down on this computer by Whisper (exported to ONNX and run through sherpa-onnx's ONNX Runtime): the words in the language it was told in, an English translation of a story told in Tamil, and the start and end of each piece, for subtitles. A Silero speech detector finds where somebody is talking, so silence is not handed to Whisper (which invents words for it) and a long story is cut at its pauses. Whisper sometimes hears Tamil as Malayalam; a language outside the household's (`speech_languages`, Tamil and English unless changed) is taken to be the first of them. Repeated loops Whisper falls into on a piece it cannot make out are cut back to one.
- **What was said is found by the gallery's search**, with the words typed beside a story, in either language, for whoever may hear that story; the story's API gives the words to the page (showing them is the next step for the viewer). They go with their story, and are left out of the copy of the index sent to Drive, as the stories are.
- **Two speech models on the AI models page, downloaded only when asked for**: Whisper large-v3 (1.07 GB download, about 1.8 GB on disk), which also translates, and Whisper turbo (564 MB, about 1 GB on disk), several times quicker with no translation. Both are pinned by size and SHA-256 like every other model; the archive they come in is checked whole, only the three files the reader loads are taken out of it, and the archive is not kept. The speech reader itself is under Extras (Voice stories as words, sherpa-onnx, about 45 MB with its own ONNX Runtime). The portable downloads do not grow.
- **New stories are written down shortly after they are told**, older ones in the background; it gives way to the household like any analysis. A story that cannot be written down is tried once more, then left until a newer model; downloading large-v3 after turbo writes every story down again, which brings the translations in. Progress is on the activity strip.
- **Which part of the computer each model runs on** is chosen per model: Core ML (the Neural Engine and graphics processor) on a Mac, DirectML on Windows, CUDA where it is installed, and the processor always as the last resort. The 8-bit speech models run on the processor on purpose, where they are fastest. The image models below are what the accelerators are kept for.
- `tools/try_speech.py` writes down a recording with the downloaded model and prints what it heard and how long it took, to try on the family's own voices before relying on it.
- **Search without PyTorch.** With the engine on, finding photographs by what is in them, their tags and the explicit-content check come from SigLIP 2 run by ONNX Runtime in the model host, instead of PyTorch in the server. It is the same model in the ONNX export Immich publishes, with photographs prepared and words tokenised exactly as PyTorch's open_clip does, so its vectors are PyTorch's within rounding and share their model id: changing between the two engines does not index the library again. The image engine under Extras is ONNX Runtime and a tokenizer, about 25 MB, against about 2 GB for PyTorch, so a portable download can have search without growing. The model is on the AI models page as **AI search without PyTorch** (about 1.5 GB, pinned by revision and SHA-256). Search has a model host of its own, so it never waits behind a story, and it runs on the processor on a Mac (quicker there than Core ML on an M1, with the same vectors) and the graphics card on Windows where ONNX Runtime has it. Search moves to the engine at the next start.
- **AI search with SigLIP 2 prepares photographs as the model was trained.** Loaded from its downloaded weights, PyTorch's open_clip prepared SigLIP 2's photographs as CLIP's (CLIP's colours, the shorter side cropped square) rather than SigLIP's (the whole picture squashed square, colours scaled to [-1, 1]); the real-model check of search without PyTorch found its vectors only 0.80 to 0.95 alike the correctly prepared ones. Both engines now prepare them as SigLIP 2's own settings say, under a new model id, so a library indexed with SigLIP 2 before is indexed once more after the update, in the background.
- **A description of every photograph.** Florence-2 (MIT licence; base, about 550 MB on the AI models page, or large at full precision, about 3.3 GB, suggested for a computer with 24 GB of memory or more and used whenever it is downloaded) writes a sentence or two about what is in each photograph and video, on this computer, from the gallery's preview, newest first, in the background and giving way to the household. Descriptions are found by the gallery's search with every other word an item has, and come first among the search model's answers when they hold every word typed; `GET /api/asset/<id>` gives one as `description` (showing it is the next step for the viewer). They never replace a caption somebody wrote, an item hidden from AI keeps none, and the copy of the index sent to Drive carries none.
- `tools/check_onnx_search.py` compares the engine's search vectors with PyTorch's on the household's own photographs, and `tools/try_captions.py` describes a few and says how long the whole library would take. A new workflow (`ai-engine.yml`) runs both with the real models on Linux and on Apple silicon whenever a pull request changes how they are run or pinned.

### Memory films, to try (`memory_films` on the console's Advanced settings page)

- **"Make a film" beside "Make a book".** For an album, a trip or a person, Ninaivu picks the best photographs and about one clip in seven (the same choice as a memory book: sharp, faces of the family, the ones somebody told a story about), and makes an MP4 on this computer: nothing is sent anywhere. The picks are shown first, every one ticked, to untick any. The films made are listed in Books, to play, download again or delete; each belongs to whoever made it, and only the moments they may see go in.
- **Moves like a film, not a slideshow.** Each photograph eases slowly towards the faces in it (or away from them, every other one), a group is panned across, and a tall photograph sits over a blurred copy of itself instead of being cropped. Clips play with their own sound under the music; a Live Photo moves for up to three seconds. Three paces (gentle, steady, lively, as on the iPhone's Memories) and four looks (natural, warm, faded, black and white). A title card, the month written in when it changes, and a closing card.
- **Voice stories are the narration.** A photograph with a voice story stays on screen while the story is told (up to 45 seconds), the music dips under it, and the words are written underneath when `ai_runtime` has written the story down: what was said, in English, or both. The same words go in the MP4 as two subtitle tracks, in Tamil and English, that a player can turn on or off.
- **Cut on the beat.** The music's beat is found on this computer, and each cut moves to the nearest beat within 0.6 seconds. Music is a song from the library (administrators) or one anybody brings for their own films (up to 40 MB, kept for them alone).
- **Quick on a large Mac.** The film is made in up to eight parts side by side at low priority, then joined: a 35-second 720p film took 22 seconds on four cores. Full HD (1080p) or HD (720p). Films need ffmpeg (under Extras). `python -m ninaivu.media.films spec.json film.mp4` makes one from a written description, for trying.

### The Pi keeps the family app up while the Mac sleeps (first stage)

- **A Raspberry Pi can serve a read-only copy of the library.** `ninaivu --replica-of <folder>` serves the family app from a hand-over the Mac writes, with the photographs read from the mirror the Pi already keeps. The family sees everything they may see on the Mac, signs in with the same names, passwords and PINs, and gets a line at the top saying it is the Pi's copy. Every change (a caption, an album, a deletion, an upload, the phone inbox) is refused with a sentence saying why; only signing in and out works. Its systemd service, which `ninaivu replica unit` writes, mounts the library read-only at the Mac's own path, so nothing on the Pi can change a photograph. There is no console, scan or analysis on the Pi, and searching by description waits for the smaller on-device model. Setup: docs/pi-replica.md.
- **The Mac hands the library over by itself.** With `replica_dir` set (Advanced → Backup), every 30 minutes when the library has changed (`replica_every_minutes`), Ninaivu writes a snapshot of the index, taken while it runs, with the thumbnails, face pictures, profile pictures and stories, copying only what changed. Sign-in sessions, share links, "who is this?" links, the sign-in record, the handover code, the image-search vectors and every secret stay on the Mac. A folder inside the library or Ninaivu's own folder is refused. `ninaivu replica publish --to <folder>` writes one now; the console has `GET`/`POST /api/replica/handover` and `POST /api/replica/handover/settings`.
- **The Pi takes up each new hand-over within a minute, without signing anybody out**, and only when its size and checksum match and its index is not newer than the Pi's Ninaivu reads. A damaged or too-new hand-over is left alone and the Pi carries on with the copy it has, saying why in its log and in `GET /api/replica`.
- **One bookmark for the family.** Given the mini's address (`--replica-primary`), the Pi sends each page opened on it to the mini while the mini answers, and serves its copy while it does not. `?pi=1` keeps one browser on the Pi. Given the mini's network address (`--replica-wake`), a change refused on the Pi, or `POST /api/replica/wake`, wakes the mini over the network, at most once a minute, for a signed-in family member.

### A library folder inside another library folder

- **Removing one of the two no longer loses what the family did with the photographs they share.** With a folder and a folder inside it both listed (after a move from another computer, "NinaivuMaster" and "NinaivuMaster/Ninaivu Archive"), every photograph in the inner one was indexed twice, and names, favourites, albums, captions, shared links and voice stories landed on whichever copy somebody opened. Remove deleted its copy and everything on it. Now each photograph the other folder also holds is folded into the other folder's copy with everything on it, and the second set of thumbnails is deleted. Whatever only the removed folder held goes as before. Someone given a folder that is still covered is no longer warned about.
- **"Add a folder" refuses a folder inside a library folder** (its photographs are there already; give it to one person under People instead), and **a folder around a library folder takes that one in**, its photographs and everything on them moving across, rather than listing both. `--root` and `--allow` leave a nested folder out with a note.

### Fixed, from the seventh audit (19 October)

- **A voice story's recording is no longer deleted when its photograph is moved or renamed in Finder.** The scan sees a moved file as one gone and one new, and the old row's stories went with it; their sound was then deleted. Now only a story somebody deleted, or one whose photograph was erased from the bin, loses its sound. Any other is kept in `stories/_orphaned/` in the state folder, with a note beside it of the photograph it was about.
- **Changing `face_model` takes effect without a restart.** The scan kept the face models it had loaded, so after choosing ArcFace the whole library was looked at again with SFace and counted as done. With the job engine on, a worker without the chosen models leaves the photograph for later instead of marking it as having no faces.
- **Job-engine workers and film workers end when the server does.** After a crash or a force quit each one stayed alive (about 350 MB each) and more piled up at every restart; each now leaves within a couple of seconds of the server going.
- **Go back keeps a copy first.** Before the index goes back to how the older version left it, a copy of the library as it is now is taken in `data/backups/before-go-back`, and the dialog says what is not carried back. A go-back cut short by a file held open is finished by pressing Go back again, and a bring-across whose move fails part of the way puts back what it moved, so trying again works.
- **A new profile no longer inherits a deleted one's private things.** Profile numbers are reused, so the next profile took over capsules sealed for the deleted person (letters included), their "Only to me" photographs and their private smart albums. A capsule sealed for them goes back to whoever sealed it, their private photographs stay hidden for administrators only, and their private smart albums go.
- **Films play on the Pi.** Finished films are part of the hand-over now, and listing films on the Pi no longer marks one being made on the Mac as failed.
- **A photograph restored from the bin is back in its time capsule**, with its description, fingerprint and any upright turn waiting for review, instead of quietly leaving the capsule for good.
- **The photo frame tells a guest no names or places**, as nothing else does, and turned portraits keep their shape instead of being cropped as landscapes.
- **A model that will not load is not blamed on the photographs.** A damaged model file, or one that crashed while loading, made every batch count its photographs as failed until the whole library was set aside; now the engine says the model is unavailable and waits before trying it again. A text reader that will not load leaves photographs for later instead of marking each as having no text.
- **Drafting a film's chapters or asking Ninaivu a question waits at most 10 seconds** for the model to finish something else (a long voice story being written down), then gives the plain draft or answer, instead of holding the page.
- **Failed engine tasks are tried again after 14 days**, and go with their photograph when it is deleted; a crash no longer counts against a file. The scan notices a Stop even while one file's build hangs.
- **A model download cut off by a restart is cleared** the next time, instead of leaving up to 7 GB behind each time, and a download is stopped as soon as it passes its pinned size.
- **Long films get the writing model's chapters.** A film of more than about 80 moments no longer overflows what the model reads, so it is not quietly given the dates-and-places draft. Months, years and ages in films follow the household's clock, not UTC, and Tamil headings are never cut between a letter and its vowel sign.
- **One unreadable photograph or missing story no longer fails a whole film**: it is a dark frame, or silent, and the rest of the film is made.
- **Removing a library folder asks first when its photographs carry the family's work.** The console says how many have voice stories, albums, favourites, names or captions that would be forgotten, and takes a copy of the index into `backups/before-remove` before anything goes. A file renamed to the name of one already indexed keeps that one's stories and capsule places too.
- **A moved photograph's thumbnails go with it.** They were named after its old place, so the next file to arrive there drew over them. Two identical copies moved together (a renamed folder) now each keep their own row, stories and albums.
- **Turning a photograph turns its face boxes** and looks for its faces again, so growing-up films hold the right spot and confirmed names carry across.
- **A family member whose session was ended** (signed out everywhere, profile turned off) is asked to sign in again, instead of being shown an empty library while open browsing is on.
- **Films:** one just started is no longer called interrupted for a moment; English subtitles are labelled English; a film is not started with less than 2 GB free; each person keeps up to 30 songs; then-and-now pairs stay paired when a photograph is in two; Cancel stops the sound mix too.
- **A model download that would fill the disk is not started**, with 1 GB kept free.
- **On the Pi, `/api/replica` tells only the family** where the Mac is and how the hand-over went. The Pi guide says who may write the hand-over folder.
- Story transcription reads local files only, like every other ffmpeg call. The model host opens no console window on Windows. A loaded OpenCV takes the Tuning page's thread count. Archive manifests never let a spreadsheet run a cell as a formula. Probe caches stay bounded on a server up for months. A failed save of the family archive's settings, or of the off-site list after Stop, is logged. The real-model check runs when the model host changes. The admin guide says how much memory the AI models hold together.
- **In the family app:** a book's progress no longer starts again after its dialog is closed; Ask the family and the family tree raise the sign-in screen when the session has ended, a quick tab change no longer shows the wrong tab, and an add that worked is no longer reported as failed; Log off reloads even when the server cannot be reached.
- **Names survive a new search for faces** (a new face model, a turned photograph). Each confirmed name goes to one new face only, the closest; a box drawn tighter round the same face still takes it; "this is not that person" answers and a person's cover face go with the face; and a name that fits no face found now is kept and tried again next time instead of being dropped. `GET /api/faces/not-carried` lists those still waiting.
- **Library folders inside one another are found on Windows too.** The check that refuses a folder inside a library folder, and folds a covered folder's stories and names onto its twin when it is removed, compared paths in a way that never matched on Windows, so there it let the inner folder in and Remove refused to fold.
- **A photograph's number is never given to another file.** With the newest photograph erased, the next file indexed took its number, so a film made with the old one could play the new one, and the job engine's "could not be read" for the old file fell on the new. Numbers now go on from the largest ever given, as they would with AUTOINCREMENT, without rebuilding the index.
- **The job engine:** each run owns the tasks it holds, so tasks a finished run failed to hand back are taken up by the next run instead of waiting for a restart, and a run still going never loses its tasks to another. Two runs of one scan (text and faces beside video moments) share one budget of worker processes instead of starting a full set each, which was 40 processes on 20 cores.
- **Installing an extra never moves what Ninaivu runs on.** The console's Install button for an optional part (writing in Tamil and English, voice stories as words, search without PyTorch, reading the words in photographs and the rest) now holds every package already installed at its version, so it can add what it needs but cannot upgrade numpy, Pillow or the ONNX runtime under the app; when a part truly needs a newer one, pip stops and says so before changing anything. The versions it asks for are now the ones in the requirements files (the ONNX runtime is 1.24 or later everywhere), and the dependency check on every push also looks at the writing model's runner and the image engine, with the one known advisory there (diskcache, in a cache Ninaivu never turns on) written down and dated.
- **The Pi's copy survives a power cut.** The files that say which copy of the index the Pi serves are now written through one shared helper that syncs the file and its folder before it counts as written, so pulling the Pi's plug mid-update leaves the old copy or the new one, never an empty file.

### Fixed, from the eighth audit (20 October)

- **A photograph dragged back out of the bin's `_deleted` folder keeps its voice story's recording.** Opening the bin cleared its entry and deleted the recording with it; now the recording is kept in `stories/_orphaned/` like any other whose photograph left the index.
- **Removing a library folder asks first when its photographs were hidden one by one or made "Only to me"**, and keeps a copy of the index. Those decisions are forgotten with the folder, and the photographs would come back to the family if it were added again.
- **Folding a library folder inside another keeps its folder rules.** After Remove (or adding the outer folder), a new photograph put in a hidden folder was shown to the family. The fold now also keeps a name somebody confirmed over the matcher's guess on the other copy, keeps films and photo books made from the folder going playable, re-points phone backups, and takes a copy of the index first.
- **On a Mac, a scan stopped while indexing is read again at the next start.** The drive's record of what changed was kept before the new files were indexed, so the next start heard that nothing had changed and the files stayed out until the weekly full read.
- The pinned versions install together with the AI search packages again (mpmath 1.3.0, which sympy needs).

### Fixed

- **Files taken out of the bin's `_deleted` folder by hand no longer stay in the list.** The console's Recycle bin kept them as "Moved or erased", with their boxes greyed out, so neither Choose all nor Erase for good could clear them. Opening the bin, and starting Ninaivu, now drops them and their kept thumbnails; a file moved back into the library by hand is indexed again by the next scan. While a drive is away its entries stay, since their files come back with it.

### Tests and builds

- **The gallery's scrolling test no longer fails when the test machine pauses.** A pause of more than a seventh of a second between two turns of the mouse wheel is, to the gallery, the scroll stopping, so it sharpened the pictures on screen and the test read that as sharp pictures mid-scroll. The test now notices such a stop and scrolls again.

## 1.12.0 — 19 October 2026

### Updating without moving folders by hand

- **A newer portable Ninaivu brings the library across itself.** Unpack the newer download beside the folder in use, on the same drive, and open it: its Control Panel finds the older folder and asks whether to bring the library, the settings, the AI models and the Control Panel's own settings across. It stops the older Ninaivu first if it is running, and moves everything with renames, so a library of 200,000 photographs moves in a moment and nothing is copied. The older folder keeps its program and a `LIBRARY-MOVED.txt` saying where the library went; a sign-in start set up for the older folder moves to the newer one. A folder on another drive is refused rather than copied.
- **Go back to the older version from the Control Panel.** While the older folder is still there, **Go back to …** stops Ninaivu, puts the index and settings back from the copy the newer version's first start took, and moves everything back, so the older version finds its library as it left it. What was done in the newer version since is not kept. `python -m ninaivu.desktop.portable --status`, `--bring FOLDER` and `--go-back` do the same from a terminal.
- **What Ninaivu keeps is apart from the program on every computer.** Windows and Linux now keep the index, settings and models in `data` beside `app` (they were in `app\data`, `app\ai-models` and `app\.ninaivu-control`), as the Mac already did in `data`. A 1.12 folder that finds them in the old places moves them on its first start.

### Tamil in photo books on the Mac and Windows

- **The Mac and Windows builds carry FriBiDi, so Pillow lays out Tamil correctly and books print Tamil titles and captions there too.** Before, Tamil was left out of books on those two computers rather than printed with its vowel signs in the wrong place. The build stops if Pillow cannot find it. On the Mac the copy is made for the macOS the release is built on (macOS 14), so an older macOS still leaves Tamil out.

### ffmpeg in every portable build

- **Each portable build comes with ffmpeg and ffprobe**, the same pinned, checksum-checked 9.0.2 builds Settings → Extras downloads, so videos have posters, play and convert from the first start with nothing to install. They sit in the program (`app\tools\ffmpeg`, inside `Ninaivu.app` on a Mac) with `ABOUT-FFMPEG.txt` saying where they and their source come from; an ffmpeg installed on the computer or downloaded from Extras is still preferred. The downloads are larger for it.
- **The downloads grow by roughly 55 to 80 MB for it**: the Windows zip from 97 MB to about 175 MB, the Apple-silicon Mac zip from 100 MB to about 154 MB, and the Linux download from 211 MB to about 273 MB.

### Memory books Ninaivu makes by itself

- **Books opens with "Ready for you": the best of each year, of each trip and of each person the family has named.** "Make it" is one tap: Ninaivu picks the 36 best photographs, chooses the template and the title ("The best of 2025", "Amma through the years", the place and dates of a trip, "Pongal 2026" for a trip in mid-January) and builds the PDF. "Choose…" opens the usual steps for anybody who wants to look first. A book is only offered where there are at least 24 photographs to choose from, and only of a year, a trip or a person the viewer can find themselves.
- **"The best photographs" now means more than sharp and large.** Where the search model is on, Ninaivu compares each photograph with what "a beautiful, well composed photograph" and "a happy family smiling together" look like next to "a blurry, badly lit snapshot", using the vectors it already made when the library was tagged: no photograph is opened again and nothing leaves the computer. It also prefers clear faces, people the family has named, photographs somebody recorded a voice story about, and photographs put in an album. Every book made from an album, a trip, a person or a smart album picks this way too.
- **A year can be a book**, from the family app's API as well as from "Ready for you".

### Mac

- **The Control Panel says so when macOS keeps it out of the Ninaivu folder.** Opened from Finder with Ninaivu inside Documents, Desktop or Downloads, a Control Panel that macOS had not been allowed into that folder closed without a word. It now explains what to allow and opens Privacy & Security at Files & Folders.

### ffmpeg from the console, on every computer

- **Settings → Extras installs ffmpeg itself when there is no package manager to do it, the way the AI models arrive.** A Mac without Homebrew, Linux (where apt needs administrator rights) and a Windows PC without winget showed "Not from here" and a link to ffmpeg's website. Install now downloads ffmpeg 9.0.2 with ffprobe for that computer (gyan.dev's build for Windows x64, Martin Riedl's signed build for Apple-silicon Macs and his static build for Linux x64), checks it against a size and SHA-256 pinned in Ninaivu, makes sure it starts, and keeps it beside the AI models (in a portable copy, `data/ai-models/tools/ffmpeg`). Nothing needs a password, and video poster frames and Compress use it at once. Where Homebrew or winget is there it is still used, as before.

### Quicker rescans of a large library

- **A rescan that finds nothing new is about three times quicker, and the rescan the watcher makes when photographs land in one folder takes a few hundredths of a second instead of about one second.** Measured on a test index of 200,000 files: the whole library 4.7 s to 1.4 s, one folder 1.0 s to 0.03 s. The walk no longer works out each file's path and kind the slow way; a rescan that sees every indexed file again skips the two reads of the whole index that look for missing files; and the checks every scan makes again (sound files without a picture, files never read, photographs scored by older rules, the halves of live photos and RAW pairs) read small indexes made for them. Hiding screenshots by name and grouping occasions are skipped when nothing they read has changed since they last ran. What the index holds, and which files are removed from it and when, is exactly as before.
- On the first start after the update the index gets five small new indexes and one counter, which takes a few seconds on a large library.

### More of a large computer used during the analysis

- **With the image model on a graphics processor, reading the words in photographs and finding faces now run beside it instead of after it.** Describing a library on a Mac's or a graphics card's graphics processor is hours in which the processor was nearly idle, and the text and face passes, which are the processor's work, waited for all of it before they began. They now start at the same time, on their own connection to the index, and the scan shows the model's progress and then theirs. Measured on 160 twelve-megapixel photographs with a stand-in for the model on four cores: the analysis took 136 s before and 89 s after, with the cores 2.5 of 4 busy before and 3.8 of 4 after. On a twenty-core machine the text and face passes are five times quicker again, so on most libraries they now finish inside the time the model takes. On a computer without a graphics processor nothing changes: the model already has every core the tuning gives it, and the passes still run after it.
- **Helper pools stop at sixteen instead of eight.** Reading text, opening photographs for the image model, describing video moments and drawing pictures for sound files used at most eight threads however large the machine; a twenty-core computer in Performance mode read text on sixteen of its cores. They are still half the scan workers, and the workers are still held to the computer's memory.
- `tools/bench_cores.py` times each pass of a first scan and says how many cores it kept busy.

### Jobs that no longer wait for each other

- **On a library whose disks are all solid-state, an import and a storage check no longer stop a scan that has already walked the library.** It carries on making thumbnails for what it found and analysing (describing, text, faces) beside them, and only the walk of the folders waits until they finish, as before, so nothing half copied is read and nothing is called missing. The import used to stop the thumbnails always, and the analysis unless the image model was on a graphics processor; the storage check stopped the analysis for the whole check. On a first scan these jobs took turns for hours. On a spinning or unknown disk nothing changes. Measured with `tools/bench_jobs.py` on four cores, a scan of 300 new photographs with an import of 300 and a storage check started together: everything done in 26.8 s before and 20.0 s after, and 56.5 s before and 46.8 s after with a stand-in image model on a graphics processor. The saving is the thumbnailing and analysis that used to wait, so it grows with how long the import or check runs: hours on a large library.
- **Filing a phone's backup and approving a family upload leave the thumbnails running too**, where before only an analysis carried on through them. They add a few files and move none.
- **An import starting during a scan no longer fails a batch of thumbnails.** The first import on an index made its table while the scan was writing, and the batch being written failed with "no such table: assets"; those photographs were left for the next scan. The table is now made when Ninaivu starts.
- A scan carrying on beside an import or a check says what it is doing, not "Queued", when another scan is asked for meanwhile.
- `tools/bench_jobs.py` starts a scan, an import and a storage check together and says when each finished.

### Fixed

- **Closing the viewer straight after changing who can see a photograph brings the gallery up to date.** Closed in the moment before the change was saved, the viewer left the gallery as it was, so a photograph made visible to the family stayed in the Hidden view until the next reload.

## 1.11.0 — 16 October 2026

### Portable, for three computers

- **Ninaivu now comes as one folder per computer, and nothing is installed.** `Ninaivu-1.11.0-windows-x64-portable.zip` for Windows, `Ninaivu-1.11.0-macos-arm64-portable.zip` for a Mac with Apple silicon, and `Ninaivu-1.11.0-linux-x64-portable.tar.gz` for a 64-bit Linux PC (Ubuntu, Debian and the like). Each carries its own Python and every package; the index, the settings and the AI models stay inside the folder, so moving or copying the folder takes them along, and deleting it removes everything it made. Open `Ninaivu.exe`, `Ninaivu.app` or `./ninaivu` and the Control Panel opens; on a Linux machine with no desktop, `./ninaivu --server <photos>`.
- **The Mac app works both ways.** In its folder it keeps everything there; dragged on its own into Applications it keeps to `~/.ninaivu` and Application Support as before, so it replaces an app installed from an earlier `.dmg` without losing anything. When macOS first runs it from a hidden copy (as it does with a downloaded app), Ninaivu finds its real folder and opens itself again from there.
- **No longer built:** the Windows `.exe` installer and its winget manifests, the Mac `.dmg`, the Intel Mac build and the Homebrew cask, the Linux `.sh` installer and the Raspberry Pi (arm64) build, and the arm64 Docker image. The Docker image is x64. An installed Ninaivu from 1.10 keeps working; the install guide and the technical administrator guide say how to move its data into a portable folder.
- **Updating** is unpacking the newer download beside the old one and moving the data folder across; the Control Panel, the tray, the console and each folder's `README-PORTABLE.txt` say which folders.

### The gallery

- **Dragging the date rail is smooth.** While the handle moves, the gallery shows the screen under it, each photograph in its own colour, and fetches nothing; let go, or hold still for a moment, and the screen it stopped on is fetched first, then the usual 300 photographs either way. It used to start downloading four or five screens of photographs for every month it passed and throw them away the next moment.
- **The date rail spans the whole library at once.** A large library arrives in pieces of 25,000 photographs so the first screen is quick, and the rail used to cover only the first piece, then fold itself to a longer timeline when a scroll near the end fetched the next. The rest is now fetched as soon as the first screen is up, so every year is on the rail from the start; it is never redrawn under a hand dragging it.
- **People, Albums and Folders appear on the first sign-in.** Each list in the sidebar is now asked for on its own and asked again if the first answer fails; one failed or slow answer used to leave the family app without People, Albums and Folders until the next sign-in. The counts and On This Day are asked again too.
- **Hiding a photograph from the viewer shows on its thumbnail at once**, as hiding a selection already did; closing the viewer brings the Hidden and Public views up to date.
- **More of the family app speaks Tamil:** messages after an upload, a move to the recycle bin, a change of who can see a photograph or a scan, the album and share titles, the offline banner, the editor's labels, and On This Day's "3 years ago".

### Audit

- **What the server says is in Tamil too.** A refusal or an error from the server — a wrong PIN, a folder that is not there, a link that has expired — reached a Tamil page in English. All of them, about 570, are now translated, with names and numbers put where Tamil puts them.
- **Temporary passwords are harder to guess:** three words and three digits from the browser's cryptographic generator, instead of two words and two digits from a predictable one.
- **A phone left open over Tailscale no longer fills the log with errors.** Closing a connection that sat idle is deliberate, and is no longer reported as a problem.
- **An administrator's first sign-in after a start is quicker:** the sidebar's lists are worked out at start-up for administrators and guests as well as the family.
- The gallery's list of thumbnails it has already fetched ahead stays bounded in a long session of fast scrolling; it grew without limit before.
- Unused code in the sign-in screen was removed; the tests that ran out of memory on a 2 GB machine use a smaller picture.

## 1.10.10 — 12 October 2026

### Scrolling like a phone's own photo app

- **The next 300 photographs either way are ready.** When the gallery stops, the nearest 300 thumbnails below and the 300 above are fetched, two the way it was going for every one behind, counted in photographs so large tiles get as many as small ones. Resting the mouse on the date rail, or on a month in Jump to, does the same for the place it would go. A device short of memory gets half; Data Saver or a 2G link a screen and a half on and nothing behind.
- **Smarter fetching ahead.** Fetches ahead can be called off when the scroll truly turns round (not on a trackpad's wobble), are never made twice, wait while any picture on screen is still loading, and go up to eight at a time over a single HTTP/2 connection. After a stop, the photographs in the middle of the screen are sharpened first.
- **Going back finds the pictures there.** More tiles are kept with their pictures (1,200 on a computer, 600 on a phone or tablet), and over HTTPS a thumbnail seen in the last ten minutes comes straight from the browser instead of a round trip to the server.
- **Each view remembers its place.** All media, an album, a person or a search returns to the same photograph after leaving it, reloading or reopening the app.
- **The viewer opens sharp**, on the gallery's own picture in exactly the place the full photograph takes, instead of a blurred sketch; a neighbour let go of is prepared again on the way back.

### Faster away from home

- **Opening the gallery through Tailscale takes about half as long.** The app's own files are kept by the browser under addresses that change only when they do, so they are no longer asked about one layer at a time on every visit, and after an update they arrive all at once. Two of the questions asked at start-up now go out together. Measured through a 200 ms, 5 Mbit/s link: 3.1 s before, 1.6 s now.
- **An unchanged gallery comes back as "not modified" over HTTPS too.** The offline helper made the browser download the whole layout of the library on every visit; it now asks with the copy it has. Originals are still never stored by it.
- **Large photographs open as a viewing copy away from home.** Over 1.5 MB, the viewer is sent the 2560-pixel copy without camera details, a fraction of the size; **Download** still gives the original. At home, nothing changes.

## 1.10.9 — 12 October 2026

### Only to me

- **Keep a photograph to yourself.** A family member can select photographs or videos, or use the viewer's **More** menu, and choose **Keep only to me**. They leave every other member's and every guest's gallery, search, counts, people, places, albums and share links, and appear for their owner under a new **Only to me** entry in the sidebar, after Favourites. **Show to family again** puts back exactly the visibility they had before. A link already made to one of them stops working, and a phone sending the same photograph again does not file a second, family-visible copy.

### HTTP by default, HTTPS when you choose it

- **Ninaivu serves plain HTTP unless HTTPS is turned on.** Nothing has to be installed on any phone, tablet or computer to open it at home. HTTPS is one switch on the console's Server page, which saves the choice and restarts Ninaivu on it, however Ninaivu is started: the tray, `start.cmd`, `launcher/start.sh`, a service or Docker. `--https` decides only the first start; `--http` and `--cert`/`--key` still decide on their own, and the switch says so.
- **An installation that already served HTTPS keeps it**, so the phones and bookmarks pointed at its `https://` addresses go on working. New installations start on HTTP.
- **Certificates appear only on HTTPS.** The console's certificate section, `/cert`, the family app's "Download Ninaivu's HTTPS certificate" and **Trust the HTTPS certificate** in the tray and the Control Panel are shown only while Ninaivu runs on HTTPS with its own certificate. The family app's port follows the scheme, so `http://ninaivu.local` and `https://ninaivu.local` both work without a port number.

### Jump to a month

- **A Jump to button in the gallery.** A small calendar button in the corner beside the date rail, faint until pointed at so it never hides a photograph, opens the years the view has and, for each, the months with photographs in them. Choosing one goes straight there. It follows the current view (a filter, a search, an album) and every year can be reached, however many there are; the arrow keys step through them too.

### Albums open faster

- **Opening an album starts from the album.** It walked the whole library and looked each photograph up in the album: on a library of 200,000, an album of 2,000 took 360 ms to open and now takes 30; one of 30,000, 780 ms and now about 400.
- **An album opened again comes from the browser's cache** until a photograph joins or leaves it: a couple of milliseconds instead of working it out again.

### Sign-in screen and About

- **An administrator can leave the family app's sign-in screen.** A **Show on the sign-in screen** switch, on by default, in the console's People card and in an administrator's own profile. Off, the profile picker shows nothing of them, not even their picture, and they sign in with **Sign in with a username instead**, username and password as before.
- **About Ninaivu says what it is**, in three lines, and the licence line is now simply "Free software under the MIT licence."

## 1.10.8 — 11 October 2026

### Audit: speed while scanning, upgrades and uploads

A sixth review on 11 October looked at everything since the fifth (the
scrolling rounds, the Open buttons, the offline helper, the first-scan
changes) and went over the whole app again for security and speed, on a
test library of 208,000 photographs.

- **The gallery stays quick while a scan is busy.** Reading a page of the gallery handed the Python lock back and forth once per photograph, and a busy scan held it each time: the first page took 4 to 10 seconds during a scan instead of a third of a second. The page now comes out of SQLite in one piece, and takes under 0.3 seconds even beside a busy scan.
- **Ninaivu starts up properly again.** One start-up step closed the database connection that the steps after it used, so the warm-up never ran, every start walked the whole library as if a scan were owed, and the first visits were slow (a second for the search suggestions, three for the first search by meaning). The connection is no longer closed, and a closed one is reopened.
- **Updating a copy from git keeps a backup first.** A before-update copy of the index was taken only when the version number changed, and a git checkout keeps the release's number while its index changes. Ninaivu now notes the shape of its index too, and copies the state first whenever that shape changes.
- **Uploads that are really playlists are refused.** A file that is in fact a DASH or IMF playlist, named like a video, made ffmpeg read another file on the server, a hidden video included, as if it were the upload. Every upload, from the browser, a share link, phone backup or the phone inbox, is now refused if it starts like a text document.
- **The weekly email keeps to the family's date limit.** It could pick a photograph from the years the family cannot open.
- **A RAW photographed at home leaves without its location.** A camera RAW keeps its place in a part of the file Ninaivu did not read, so with "remove the location of photographs taken at home" on, such a RAW was downloaded with home's position in it. A RAW whose place is not known now leaves as a copy without location, as videos already do.
- **A text reader per core, but only as many as memory holds.** Each reader of words in photographs holds its own copy of the model, about 500 MB at its peak; on a machine short of memory there are fewer readers, and the face pass no longer queues eight full-size photographs for one finder. Readers loading together no longer switch Ninaivu's log off for the rest of the run.
- **Pairing photographs with their RAW or clip waits its turn.** The pairing steps of a scan wrote without the lock other writers take, in one long transaction, and one left a transaction open; they now write in short batches under the lock.
- **A pair binned together comes back together.** Binning a JPEG through the API split it from its RAW at the next scan, and restoring it left the RAW in the bin.
- **Favourites, search suggestions and the album list are quicker.** The favourites view took 0.4 seconds to start on a big library, now 0.04 to 0.2; the first search suggestion 1.2 seconds, now a few milliseconds; the album list 0.7 to 0.9 seconds every visit, now a millisecond or two after the first; adding to a 50,000-photograph album half the time.
- **The database's log shrinks after a burst.** A burst of changes grew it to a gigabyte and it stayed that size on disk; it is now cut back to 64 MB.
- **Large answers are compressed.** The console's full layout of a big library went out as 8.6 MB; it now goes out as 1.5 MB.
- **The first visit after an update runs the new app throughout.** The offline helper served the app's parts from its own copy first, so the first visit after an update mixed new and old parts. It now asks the server first, which answers "unchanged" in a moment, and uses its copy only when the server cannot be reached.
- **Thumbnails are not downloaded again on every visit.** The offline helper refused the browser's own cache, so each visit fetched every thumbnail in full. The browser now keeps them and asks the server, which checks who is asking, whether each is still the same.
- **The gallery measures the screen once per frame.** It asked for the scroll position once per tile it made, which made the browser lay the page out again each time; scrolling a 50,000-photograph album spent a quarter of the time it did on long pauses.
- **Paging quickly in the viewer no longer queues downloads.** Holding the arrow key through 40 photographs left 43 full-size pictures downloading ahead of the one on screen; pictures no longer needed are let go.
- **A Live Photo stops when you let go.** A clip slow to arrive started playing, without sound, after the hold was released or the LIVE button pressed again to stop it. Where a phone refuses sound on a hold, the clip plays muted and stops on release; a tap on LIVE plays it with sound.
- **The next person to sign in starts with a clean viewer.** When a session ended under an open page, the viewer kept what the previous person had seen, such as a photograph's place and download link.
- **A ZIP download never carries a folder path in a name**, and the sign-in and other forms answer a deliberately malformed request with an error rather than a server fault.

### New passwords typed twice, and a way back in for a forgotten one

- **A new password is asked for twice.** Creating the administrator's profile on the first run and changing your own password now ask for the password twice and refuse to go on until the two match, so a typo cannot lock the administrator out on the first day. The server checks too.
- **Show, Hide and Caps Lock.** Every password box on the sign-in screens has a Show button inside it and says when Caps Lock is on.
- **"Forgot your password?" on the sign-in screens.** Ninaivu sends no email, so the link opens a page that asks an administrator instead: **Let an administrator know** marks the person *asked for help signing in* on the console's People page and on the Overview, until a new password or PIN is set for them. The answer is the same whether or not the name is somebody's, and requests are limited. The page also tells an administrator how to reset their own.
- **Reset a password from the Control Panel.** A new **Reset a password…** button sets a new password for anyone, the only administrator included, on the computer Ninaivu runs on, with the new password typed twice. It does what `ninaivu reset-password NAME` does: that person is signed out everywhere and their profile is turned back on. Phones backing up with a phone key carry on, as before.

### From the external audit of 11 October

- **A backup written to another disk no longer carries the household's passwords or the HTTPS keys.** A scheduled backup to a folder outside the state folder (a USB disk, a NAS) already left out the cloud key, the Google sign-in and the Gemini key. It still carried the mail password and the notification webhook in the settings, and the private key of the certificate authority every phone was told to trust, readable by anyone holding the file. Those are now left out too, and the bundle's manifest says exactly what was left out. Restored onto the same computer, a bundle keeps that computer's own passwords and certificates. Restored onto a new one, it asks for them again, and phones are told to trust the new computer once. A bundle in the state folder, and `ninaivu backup --out`, are still the complete ones; `--out` says so when its folder is elsewhere, and `--without-secrets` writes the other kind.
- **Stop still answers on the smallest number of web threads.** At two web threads (the lowest the Tuning page allows), two console tabs held both with their live progress, and nothing else, Stop and Pause included, was answered. Live progress now takes at most half the threads at every setting; a tab beyond that checks every few seconds instead.
- **Passwords and tokens are masked in the log.** A password in a NAS or S3 address, a signed link, a sign-in code or the notification webhook could reach `ninaivu.log` and the Activity tab inside an error message. They are now shown as `***`, with the rest of the line kept.
- **A power cut and the index, written down.** The backup guide now says what a power cut can take from the index (the last moments of indexing, never a photograph), and that the state folder belongs on a local disk. `NINAIVU_DB_SYNCHRONOUS=full` makes every commit wait for the disk, at some cost in indexing speed.
- **For the people building Ninaivu:** an advisory against an installed dependency now blocks every push to main, so it cannot reach a release unseen. An accepted one is written in `requirements/audit-exceptions.toml` with an owner, a reason and an expiry. The Docker image is built and started on arm64 as well as amd64 on every change and published for both. The critical browser flows run on WebKit, Safari's engine, as well as Chromium.

### More of a big computer used during the first scan

- **Reading the words in photographs uses the whole machine.** The text reader read one photograph at a time, spread over every core, and a photograph is too small a job for that: most of the cores waited on each other. Several readers now work side by side, each on a share of the cores, as many as the Tuning page's helper threads allow. On a four-core test machine 480 photographs took 130 seconds instead of 193, with the same words found; a machine with more cores gains more.
- **Faces are found on every scan worker at once.** The face pass opened photographs on several threads but found the faces in them on one, behind one lock, and after the scan's orientation check OpenCV runs on a single core, so on a twenty-core machine the face pass used about one. Each worker now finds the faces in the photograph it opened, with its own copy of the face models, on as many workers as indexing uses, fewer when the free memory would not hold their models (about 140 MB each). On the four-core test machine 480 photographs took 37 seconds instead of 89 (or 47 when OpenCV had every core). The faces are written in the same order as before, and the console's own face tools still share the one engine.

### Scrolling like a film roll

- **Small pictures while you scroll, sharp ones when you stop.** Every tile made while the gallery scrolls now takes the small 256 px picture, a quarter of the bytes of the sharp one and usually fetched ahead already, and is sharpened in place once the scroll stops. On an iPhone every tile asked for the 640 px picture (a Retina screen makes a small tile a large picture), so a scroll at any pace outran the network and met its tiles still empty, each picture fading in at its own moment: the flicker. The pictures fetched ahead of a scroll are the small ones too, so the look-ahead reaches further for the same bytes.
- **A picture that arrives at once is simply there.** A picture that reaches its tile within a frame or two no longer fades in; only a tile that genuinely sat empty for a moment fades its picture in, as before.
- **Tiles are no longer drawn as separate layers.** Each tile was promoted to a layer of its own, which on an iPhone meant hundreds of GPU textures that Safari dropped and redrew while scrolling. A tile never moves while the grid scrolls, so the layers bought nothing; they are gone.

### "Ninaivu is Offline" no longer shown while Ninaivu is running

- **A browser that cannot refresh Ninaivu's offline helper lets it go.** The family app and the console each install a small helper in the browser that shows "Ninaivu is Offline" when the server cannot be reached. When the browser no longer trusts Ninaivu's certificate (a new portable copy makes its own, as does a new installation), the helper cannot reach the server either, so it showed the offline page on every visit while Ninaivu was running. Reported on the console from the Windows portable zip. A page that cannot refresh the helper now removes it, and the offline page itself checks the server every few seconds and reloads without the helper once the server answers. The same check brings a page back on its own when Ninaivu really was stopped and has started again.

### The Open buttons on Windows load the app

- **Open the family app and Open the console open this computer's address.** The Control Panel sent the browser to `https://ninaivu.local`, the name phones and other computers use. On Windows that name has to be found over mDNS, which the firewall, a VPN or a network marked Public can stop, and then the page never loaded, most noticeably from the portable zip. The buttons, and the tray's, now open `https://127.0.0.1`, which always answers on the computer Ninaivu runs on; the panel still shows `ninaivu.local` as the address for the other devices.
- **Pressing Open on a stopped Ninaivu starts it first.** The Control Panel opens with Ninaivu stopped, and Open sent the browser to a server that was not running. It now starts Ninaivu and opens the page once it answers.

### No more blinking tiles while scrolling

- **A tile keeps its picture until the next one is ready.** After a brisk scroll the gallery swapped each tile's small picture for the sharp one by pointing the tile at the new address, and Safari (on the Mac and the iPhone) blanks a picture the moment its address changes, so the whole screen blinked and came back sharp. The same happened to a tile refreshed in place, such as one just marked a favourite. The sharper picture is now fetched and decoded on the side and put in the tile only then, so nothing on screen goes blank in any browser. A tile given back its own small picture after a relayout keeps showing it rather than sitting on its colour while the sharp one is fetched again, and a relayout no longer drops tiles it is about to mount again.
- **Hover comes back when the mouse moves, not when the scroll stops.** Brought back at the stop, the tile under a resting pointer lit up, zoomed and showed its tick between every notch of a mouse wheel and dropped it again on the next, which read as flicker. It now waits for the mouse to move (or a click), and a Live Photo under it waits the same way.
- **Pictures fetched ahead no longer hold up the ones on screen.** The server speaks HTTP/1.1, so a browser opens six connections to it; the look-ahead held several of them through a scroll and the tiles coming on screen queued behind it, arriving late and fading in one by one. The look-ahead now runs only while every tile already made has its picture.

### The guides show the app as it is now

- **Every screenshot retaken.** The tour of the screens, the household guide in English and Tamil, and the README now picture this version: the console's sidebar with Handover and Tuning, the sign-in screens with Forgot your password, Sudar, and the first day as a new install sees it. The guide PDFs are rebuilt from them, in the Noto fonts the guide was designed for.

## 1.10.7 — 11 October 2026

### Smoother scrolling in the gallery

- **Pictures no longer zoom as they pass under the mouse.** A pointer resting on the gallery hovered every tile that slid beneath it during a scroll, and the hover enlarges the picture inside its frame, so each one swelled and shrank as it went by and the pictures looked as if they were being fitted into place. Hover now waits until the scroll stops (a tenth of a second or so), and a Live Photo does not start playing under a passing mouse either.
- **Pictures are fetched ahead in both directions.** When a scroll stops, the next two screens in the direction it was going and one screen back the other way are fetched, nearest first, so carrying on or turning round to look again finds the pictures already there. While scrolling, the next two seconds of the scroll are fetched ahead, and at least a full screen of tiles is kept ready beyond the edge on a tall window. Pictures already on their way are no longer stopped when the plan changes, only when the results change.
- **No blur-then-sharp after an ordinary scroll.** Only a really fast fling (5,000 pixels a second, not 2,500) shows the small thumbnails first, so a brisk scroll no longer ends with every picture on screen sharpening a moment after it stops.

### Live Photos and RAW+JPEG shots, one item each

- **A Live Photo is one item that moves.** Its clip no longer sits in the gallery as a three-second video beside the photograph. The tile has a Live badge, and on a computer it plays where it sits when the mouse rests on it. In the viewer it plays once when opened (not for anyone who has asked their system for less motion); press and hold the photograph, or the LIVE button, to play it again with its sound, and it fades back to the photograph when it ends or is let go. The clip is drawn exactly over the picture rather than over the whole screen.
- **Live Photos play in every browser.** An iPhone's HEVC clip only ever played in Safari; Chrome, Firefox and Android showed nothing. When the browser cannot open the clip, Ninaivu converts it (a moment, once) and plays that, without the place it was taken.
- **Live Photos filed in different folders are paired again.** An iPhone dates the clip in UTC and the photograph in local time, so an evening's clips were often filed under the next day and never paired. The first scan after updating finds them by name and by being the same moment (a whole number of quarter hours apart, give or take three seconds, at most fourteen hours); nothing on disk is moved or re-imported. The Archive now files a clip in its photograph's folder.
- **RAW+JPEG shots are one photograph.** A RAW (CR2, CR3, NEF, ARW, DNG and the rest) beside a JPEG or HEIC of the same name is kept with it: the gallery and the counts show the JPEG once with a RAW badge, the viewer's More menu has **Download RAW**, and the details show the RAW's type and size. Hiding, flagging or deleting the photograph takes its RAW along. A RAW on its own is an ordinary photograph as before.
- **A photograph whose clip has gone stops showing a Live badge** that played nothing.

### Audit: Live Photos, RAW pairs and the phone inbox

A review on 11 October looked at everything since the last one — Live Photos
and RAW+JPEG pairs, smoother scrolling, the tuning changes — and went over
the whole server again for security, speed and anything that could lose a
photograph.

- **Searches stay quick after updating.** The update that reshaped the gallery's indexes for Live Photos and RAW pairs threw away SQLite's measurements of them, and they were taken again only once the library doubled or halved in size; on a test library of 208,000 photographs a search then ran for minutes and opening a big album took four seconds. Any index that has lost its measurements is measured again when Ninaivu starts.
- **Phone backup apps can send again.** The check that refuses a form posted from another web page also refused every sync app, which sends a photograph with none of a browser's headers, so PhotoSync and its kind were told "refused" and stopped trying. The phone inbox signs in with its phone key on every request and never with a cookie, so the check no longer applies to it.
- **A Live Photo's clip is shown only to whoever may see the clip.** A clip filed in another folder could be joined to a still of the same name and played to anyone who could open the still, even when the clip was kept for administrators or flagged. The clip is now checked as well as the still, and a still is joined to a clip in another folder only when both are kept the same way.
- **A guest's converted Live clip is a Live clip.** Converting an iPhone clip for a browser that cannot play it is offered to guests (they cannot convert other videos) only for a clip of a few seconds, at most sixteen conversions wait at once, and a film that shares a name with a photograph is no longer taken for its clip: it stays in the gallery and the Videos view.
- **"Keep only the best" no longer bins a RAW+JPEG shot.** A RAW's preview looks like its JPEG, so the two were offered as duplicates; the RAW, being bigger, was kept as the best and the JPEG binned, which took the RAW with it. A pair's two halves are no longer each other's duplicates.
- **A RAW is joined to a JPEG only when they are one shot.** Same folder and name as before, and now the same moment and camera where both files say, so a phone's IMG_0042.JPG and a camera's IMG_0042.CR2 in one event folder stay two photographs.
- **Hidden or flagged on one half means both.** Hiding a JPEG before 1.10.7 never touched its RAW; each scan now gives both halves of a pair the stricter state, and "Download RAW" is offered only when the RAW itself may be had.
- **Shown once everywhere.** On This Day, the map, search by meaning, Similar and the family archive on a drive listed a RAW or a clip beside its photograph. An album that held a RAW or a clip (added when they were tiles of their own) now holds its photograph too, and counts what it shows.
- **Hiding, flagging or deleting many photographs at once is quicker.** Finding each one's RAW or clip read the whole library for every 500 chosen; it is now a lookup.
- **Changing a photograph's date moves its RAW with it**, as it already moved a live photo's clip.
- **A clip is joined to a still in another folder only when both carry the time their camera wrote**, never one taken from a file's own date, which lined up with a stranger's to the quarter hour too easily.
- **Restoring a photograph from the bin brings back its RAW or clip** deleted with it, and one restored alone is a tile of its own until the next scan.
- **Opening a photograph with a RAW is quick on a big library.** Finding the RAW read every row of the library (25 ms on 210,000), once for each photograph of On This Day and Duplicates; it is now a lookup.
- **The Archive takes only a short clip for a live photo's**, never a film beside a photograph of the same name, which kept the photograph's date rather than its own.
- **A share link or a "Who is this?" link keeps to its maker's date limit** as well as the visitor's: a member limited to earlier years could share an album an administrator had added a later photograph to.
- **The LIVE button in the viewer answers a click and a tap.** The picture took every press for itself, so a click only seemed to work (the clip played muted when the mouse came back over it), a second click could not stop it, and on a phone a tap did nothing; on a phone the button also sat under the title bar. A click or tap now plays the clip with its sound, and another stops it.
- **A slideshow of Live Photos no longer piles up clips.** Each photograph's clip and its listeners stayed in memory until the mouse next moved, so an evening's slideshow, or arrow keys, kept adding them; each is let go of when the photograph changes.
- **A clip follows the picture when it is zoomed**, and two fingers starting a pinch no longer start the clip with its sound.
- **A gallery tile does not play its clip under the mouse for anyone who has asked for less motion**, and a right-click on a Live Photo in the viewer offers "Save image as" again.
- **A click just after a scroll opens the photograph.** Tiles ignored the mouse while the gallery was still moving, which a trackpad's glide stretches to a second, so the click went nowhere; now only the hover look waits for the scroll to stop.
- **A Live clip the browser cannot play is fetched once, converted.** Waiting for the copy downloaded it twice, and every hover first tried the original again; the browser now remembers it cannot play them, and a copy that also fails turns the LIVE button off rather than leaving it spinning.
- **With Data Saver on, or on a 2G connection, the gallery fetches less ahead.**
- **Signing someone out everywhere also ends their phone keys**, so a stolen phone's sync app stops sending. They make a new key on the phone they have.

## 1.10.6 — 10 October 2026

### On This Day steps aside while you look for something

- **The On This Day strip shows only on the plain gallery.** Searching, picking anything in the left pane (a view such as Favourites or Videos, a year, a folder, a tag, a person, an album) hides it, so the results you asked for start at the top. Clearing the search and the filters brings it back.

### Tuning

- **Performance mode uses every core.** It planned 95 % of them (17 of 18); it now plans all 18, with 16 indexing workers and 2 for the orientation survey where it runs beside the scan. Memory still stops at 95 %, so the operating system is never starved of it. While a scan runs in Performance mode the family app and the console share the cores with it and may answer more slowly.
- **Standard mode uses half the cores.** It stopped at eight workers whatever the machine, and on a large computer the server sized itself as Powerful computer (80 %) instead; Standard is now Everyday computer, half the cores with no fixed maximum (9 of 18). A Small box stays as it is. A profile chosen on the Tuning page still wins over the Control Panel's mode.

## 1.10.5 — 10 October 2026

1.10.5 was never released: a few tests failed on the Mac and Windows test machines on that commit (a random key could end in the very letter a test changed it to, and a closed connection reads differently on each system). Everything below, listed for 1.10.5, ships in 1.10.6.

### A finer finish on every screen

- **Buttons, fields and cards have depth.** One new sheet, `static/css/premium.css`, is loaded last by the family app and the console and built on the same colours as before, in light and dark. Buttons have a lit top edge and a soft layered shadow; the main button on each screen glows faintly in its own blue. Text boxes and lists show a ring when you are in them, and lists draw the same chevron in every browser. Cards and the console's sections sit on a finer edge with a wider, softer shadow, and lift a little under the pointer. Nothing has moved, and the top bars stay solid for Safari on the iPhone.
- **The shared-album page, Ask the family, the photo studio and Sudar have the same depth**, each in its own colours, so a family member opening a share link sees the same finish as the app.
- **Check boxes and round choices are drawn in Ninaivu's blue** in both looks, rather than each browser's own.
- **Progress bars have a soft track and a sheen that runs along them**, which stops for anyone who has asked their computer for less motion.
- **The console's top bar fits a 390-point iPhone.** The sign-out button was cut off at the right edge; the round buttons there are 4 px narrower on a phone.

### Family photo archive on a drive

- **The photographs on a USB drive, readable with nothing but a web browser.** Backup & health → Handover can now make a family photo archive on a drive: the photographs and videos under their own names, an `Open me.html` page that shows them by month with the people, albums and places and a search box, and a `Read me first.html` with a letter from the household. Nothing on the drive needs Ninaivu, the internet or a server, so a family member who never ran Ninaivu can still open the photographs ([the details](backup-recovery.md#the-family-archive-on-a-drive)).
- **Only what the family sees, unless asked.** Hidden photographs go in only when chosen; flagged items, sound recordings and the bin never do. Smaller copies (2048 pixels) fit a small drive. Made again on the same drive, only what is new or changed is copied, and a stopped run keeps the last whole page until it finishes.
- **The handover sheet names it.** Once made, the archive is listed with the other backups on the handover page and sheet, with when it was last made, and the sheet's restore steps say how to open it.

### TV album

- **One album can be shown on the televisions at home.** An administrator chooses the album, and Ninaivu answers as a DLNA media server, so a smart TV's own media player, VLC or Kodi finds it on the home network and the remote walks through its photographs and videos, newest first. It is off until an album is chosen in the console, under System → Server → TV album, which also says whether it is showing and lists the addresses to give a TV by hand ([the details](admin-guide.md#the-tv-album)).
- **The TV sees that album and nothing else, and only at home.** Nothing hidden, flagged, in the bin or a sound recording is offered even when the album holds it, a device outside the home network (a public address, Tailscale or WireGuard) is refused, and every address carries a secret that a new one from the console makes worthless.

### Phones back up by themselves

- **A phone can back itself up, with a sync app and a phone key.** The backup screen only sends while somebody keeps it open, because a web page cannot read a phone's library or keep going in the background. Apps made for that (PhotoSync and its kind) can, and they speak WebDAV, so Ninaivu now has a phone inbox at `/dav/` for them. A family member makes a key for each phone on the backup screen (*Back up automatically → Make a key for this phone*), which shows the address, username and key to type into the app once, and the app sends new photographs on its own, for example whenever the phone gets home. Each file goes through the backup screen's own checks: it is recognised if the library already has it, waits in the review queue unless phone backups are trusted (and is then filed a minute after the phone stops sending, one pause of the indexer for the lot), and is filed by the date it was taken.
- **A phone key can only add photographs.** It cannot list, open or delete anything in the library, it is kept as a hash and shown only once, it stops working when its profile is switched off, made a guest or deleted, and its owner can revoke it on the backup screen, or an administrator under Review → Uploads → Phone keys, which lists every key with what it has sent. The inbox does not answer the internet: only home, Tailscale and WireGuard.
- **A file sent whole can be up to 8 GB** (`phone_upload_max_gb`), about eighteen minutes of a phone's 4K video. The web server holds such a file until it has all arrived, so its body limit is raised to match; uploads from the gallery keep their own limit.

### Audit: the phone inbox, the TV album and the drive archive

A second review on 10 October looked at what had landed since the morning's
audit — the phone inbox, the TV album, the family archive on a drive and the
leftovers of the first review — with a close eye on what answers on the
network and on speed with a library of two hundred thousand photographs.

- **The TV album answers only devices on this computer's own home subnets.** Any private address counted as home, so a 10.x address two routers away (an office floor, a cloud network, a VPN Ninaivu was not told about) could find it and play the album. A WireGuard range set on the console while the album runs is now away from home at once rather than from the next restart. DLNA has no sign-in, so a laptop on a café or hotel Wi-Fi still offers the album to that network: turn the TV album off on a computer that travels.
- **The TV album keeps one listing for a TV walking it page by page.** Each page sorted the whole album again; on a 50,000-photograph album that was about half a second a page. Each page's items are still checked afresh, and every file request is too.
- **The TV album holds its ground on a busy network.** At most 32 connections and two photograph conversions at a time; a flood of searches from one address is no longer answered (each reply is thirty times the size of the search, so it could be aimed at somebody else); a request body sent in chunks is refused rather than read as the next request; an absurd `Range` header or a control character in a file name no longer breaks a page; a video still playing stops when the album is turned off or given a new secret; and a network joined after start-up is listened on at the next announcement.
- **The family archive never writes through a link it finds on the drive.** A drive that comes back from being handed around could hold links where the archive's files go, and the next run would have written over whatever they pointed at. The archive's folders must be real folders inside the chosen one, and every file is written fresh, never through a link.
- **Two libraries with the same folder name get folders of their own on the drive**, rather than writing over each other's photographs on every run, and the layout no longer changes with which options are ticked, which copied everything a second time.
- **A drive that fills stops the run**, keeps the last whole page and is not listed on the handover sheet as made; the space needed now counts the little pictures and the smaller copies too. A run with any problem is not counted as made until one copies everything.
- **The archive keeps to the family's date limit, and never takes screenshots or papers hidden automatically**, even when hidden photographs are included. "Saved" is said only when the letter was saved.
- **The archive is quicker to make and to make again.** The drive is read once a folder rather than five times a photograph, little pictures and smaller copies are made on several cores while the copying goes on, little pictures go a thousand to a folder (a FAT32 stick holds about 65,000 in one; an archive made before is rearranged, not made again), and the page's search waits for the typing to stop.
- **A sync app over its person's allowance is told to try later.** A phone sending in chunks, or two files at once, could pass the allowance and be answered as if the file were unwelcome, which a sync app takes as "never send this again".
- **A phone that keeps everything in one folder sees all of it.** Its folder listing stopped at ten thousand files and read every file the phone had ever sent to answer for one folder.
- **The album list is quicker.** Each album was counted, dated and given a cover by four separate passes; one album of 50,000 photographs made the whole list take over half a second.
- **Sign-in pauses for real profiles outlast a flood of made-up names.** When the table of pauses was full, the ones ending soonest went first, which was a real profile's earlier pause rather than the flood's fresh ones.
- **A Replace interrupted by a restart is carried on only for the same file, asked for by somebody who is still an administrator.**
- **The production guide says to set `NINAIVU_IN_CONTAINER=0` with host networking**, which the TV album needs; otherwise every device at home is taken for the internet.

### Audit: security

A review of the whole of Ninaivu — sign-in and sessions, who may see and
change what, file paths and commands, the pages in the browser, what leaves
the machine, and how it is installed — found nothing that lets one role past
another, nothing that sends a photograph or a name away unasked, and no
known-vulnerable dependency. What it did find is below.

- **Behind Caddy or nginx, Ninaivu is told where the visitor really is.** The shipped Caddyfile answered any name on port 443 and 8443 (so a page from elsewhere could reach Ninaivu under a borrowed name), and both proxies hid the browser's own address and name; the production guide said to leave `trusted_proxies` at 0. Together that meant the session cookie went out without its `Secure` mark, the rate limits and the home-or-internet judgement were made about the proxy rather than the visitor, and the console refused honest writes from older Safari. The Caddyfile now answers only the names you give it and closes everything else, both proxies forward the browser's name and address on every route (the console's included), both say `trusted_proxies` must be 1, and the guide agrees. The session cookie, and the one a password-protected share sets, are marked `Secure` for the household's public name and for Tailscale names whatever the connection says.
- **In a Docker container, a visitor is the internet until a proxy says otherwise.** Docker Desktop and Docker's own port forwarding hand every connection to Ninaivu from the container's gateway, a private address, so a router port forwarded to the image made the whole internet look like home: tap-to-enter profiles opened, and browsing without signing in was allowed. Inside a container a private address is now the internet unless a proxy named in `trusted_proxies` says who is really asking; the console reached from the host itself is left as it was. The same question for an IPv6 address on this computer's own network is now asked only of networks that are also home networks, not a shared block at a hosting company.
- **The AI server address, the notification webhook and the off-site store agree on what is never a target.** The AI server accepted link-local and `.internal` names over plain HTTP (a cloud machine's metadata service among them); the webhook looked a name up once to check it and again to connect, so a name that changes its mind could point elsewhere; the off-site store accepted `http://` to anywhere and showed whatever text the far end sent. One rule now serves all three: loopback, home and tunnel addresses are home, globally routable addresses are the internet, and link-local, unspecified, multicast and reserved addresses are refused. The webhook connects to the very address it checked; the store needs `https://` unless it is on the home network, and shows at most a line of what it was told.
- **Turning photographs on disk asks for the administrator's password**, as deleting them and emptying the bin already did. A family member who found the administrator's device open on the family app could have turned the whole library.
- **Recently deleted never moves a file outside the library.** Putting a file back, and moving one to the bin, now check that where it is going is inside the library, as every other place Ninaivu writes already did; a linked folder inside the library pointing elsewhere could otherwise carry a file out.
- **An import cannot fill the disk from a damaged or hostile export.** Each file inside a Takeout or WhatsApp export is stopped at the size it declared, refused above the size any upload may be, and skipped when the disk is near full — the same margin every other arrival keeps.
- **Only safetensors model weights are ever loaded.** A cache holding an older pickled copy of a model was loaded as it was; such files can run code as they open. They are now ignored and the model fetched in the safe form.
- **A link from another site cannot start a video conversion.** The two addresses that start one on request now refuse a cross-site call.
- **A form posted from another page by an older browser is refused.** Ninaivu tells a write from its own pages apart by what the browser says about where the request came from; a few older engines and embedded browsers say nothing for a form post from another site while still sending the cookie. An upload, an avatar, a voice story, an edited copy or a phone-backup piece arriving with no such word and no body-marker of Ninaivu's own fetch is now refused; Ninaivu's pages send that marker. Pages are also marked never to be framed in the older header as well as the newer one.
- **Starting from a checkout installs the tested set of packages.** `start.cmd` and `Ninaivu.command` installed whatever PyPI had that day within the version ranges; they now hold to the same `constraints-tested.txt` the installers, Docker image and tests use, and refresh when a pin changes.
- **Guessing from the internet learns nothing about which names exist.** Twenty wrong passwords for a made-up name paused it for half an hour, and for a real name for longer each time; the difference told a guesser which was which. Both are now paused alike, pauses are forgotten after they have long ended, so made-up names no longer stay in the index for ever, and misses on names that are nobody's are written to the activity log at most twenty times an hour.
- **Taking over as administrator needs something of the successor's own.** A successor whose profile opened with a tap could claim with the printed code and any new password typed on the spot. A profile with a PIN now gives the PIN, and chooses its administrator password in the same step; a tap-to-enter profile is told to get a PIN or a password first. The plan page says which successors need one.
- **First-run setup makes exactly one administrator**, even when two browsers send the setup form in the same instant.
- **Private keys and the AI settings file are created private, not made private afterwards.** The local certificate authority's key and the AI models' settings file were written with the folder's default permissions and tightened a moment later; they now start at owner-only.
- **The Gemini key lives with the other credentials.** It was kept in the AI models' settings file, which sits beside the models — on whatever disk the administrator chose for them, outside the folder Ninaivu keeps private and outside the settings backup. It now lives in `gemini.json` in the state folder, written owner-only, carried by the settings backup (and, like the Google sign-in, left out of a backup written to another disk) and never in the copy of the index kept in Drive. A key already saved is moved there on the first read; if the models folder cannot be written the old copy stays and the log says which line to remove by hand.
- **Stopping Ninaivu from the control panel or `tools/stop.py` checks the server's certificate** against Ninaivu's own authority, instead of trusting any certificate on the port.
- **The Windows Python installer check matches the Python Software Foundation's name exactly**, not any certificate whose name contains it.
- **The Linux service is confined in both scopes.** The unit the installer writes now gets the device, kernel and privilege restrictions the shipped template had, in the system and `--user` scopes alike, and the system service may write only its state, its models and the library.
- **The Docker image pins its base by digest and publishes only the family app's port**; the console is reached through the compose file's loopback mapping, so `docker run -P` cannot put it on the network.
- **Each release, and the Docker image, carries a signed statement of where it was built.** `gh attestation verify` checks an installer or image against this repository.
- **The Mac setup clears the download warning only from the files it runs**, not from everything in the folder.
- **The repository ignores keys and certificates, and a pre-commit hook scans for secrets.**
- **The Mac disk image is made again when the build machine says "Resource busy"**, which GitHub's runners do now and then; a release no longer fails on the first such answer.
- The security notes now describe the Docker case and what the settings backup holds (the certificate authority's key, the cloud and Google credentials, the mail password — session tokens are stored hashed, so not those).

### Audit: what was left open

The audit of 10 October and the smoother-flow pass listed a few things they
did not get to. They are done here.

- **Stop no longer waits for the people to be grouped.** On a large library the grouping at the end of the face pass takes minutes, and Stop (or quitting Ninaivu) waited for all of it. It now stops part way, writes nothing half done, and the next scan groups them.
- **A scan that found nothing new no longer rebuilds every occasion.** Each scan ended by grouping the whole library into occasions again, most of a second on 200,000 photographs. It is now skipped when no photograph's date, place or town has changed, and when it does run, only the occasions that changed are written.
- **Faces, text and place names that were waiting for their turn carry on after a restart.** A pass that waits for the night, or for a video being watched, ends without stopping the scan, so the scan called itself done; start-up then skipped the library and the work waited for somebody to press Rescan. Start-up now carries such work on without walking the library again.
- **Compressions queued on the Large files page carry on after a restart.** The queue was kept in memory only, so a restart forgot every video still waiting. Ninaivu now writes it down and queues them again when it starts, each asked the same questions as the button asks (still in the library, not damaged, no copy made meanwhile). A Replace is carried on only within a day of being asked for.
- **The pages open without waiting for the name to be announced.** Announcing `ninaivu.local` on the network checks each name first, a second or more, and start-up waited for it. It now happens beside start-up.
- **Straightening never turns an edited photograph by an old verdict.** A suggestion made before a photograph was edited, or turned by hand, was still applied to it. Such suggestions are now dropped, and the survey looks at the photograph again.
- **Stop on the Straighten page stays stopped.** A survey waiting for the scan to finish could start anyway if Stop came at the wrong moment, and a survey stopped just as it began could come back at the next start. A clock that steps back while the computer starts (a Raspberry Pi setting its time from the network) no longer leaves the survey's automatic turning with nothing to turn.
- **The portable Windows copy keeps its logs and program files to your account.** On a USB drive or a second disk formatted NTFS, `logs\` (which holds the first-run setup code) and `app\` are now readable by your Windows account only, as `app\data` already was.
- **"Start when I sign in" on the portable copy starts that copy.** It now registers the very `Ninaivu.exe` that was opened, even renamed, and refuses with a message rather than registering a bare start that would open a second, empty Ninaivu. With two portable copies, each shows its own setting truly, and turning one off does not turn the other off.
- **One family member cannot fill the disk with uploads nobody has approved.** Each person may have up to 50 GB waiting for approval (uploads, phone backups, scanned prints and saved edits); more is refused with a plain message until some is approved or turned away. Administrators are not limited. The amount is `upload_quota_gb` under People on the console's Advanced settings page; 0 turns it off.
- **The Mac installer's package list names each package by its SHA-256**, as the Windows and Linux lists do and the release notes say. The packages are fetched first and installed from those very files.
- **"Don't ask about this drive again" is that drive only**, not every stick of the same make, size and name. Drives are told apart by their volume's serial number or UUID. A drive set aside before is asked about once more.
- **An album's date is the earliest photograph you can see in it.** It was the earliest of all of them, so a family member could learn the date of a photograph only an administrator may see. Who may open an album is decided as before.
- The portable copy's notes now say what reaches outside its folder (a trusted certificate, a tool installed from Extras, the Control Panel's settings when the folder cannot be written) and that an update should carry `app\.ninaivu-control\settings.json` across.

## 1.10.4 — 10 October 2026

1.10.3 was tagged but never released: a test that did not expect Windows' long-path form of a file name failed on that commit. Everything below, listed for 1.10.3, ships in 1.10.4.

### Faster pages

- **The faces review queue opens at once.** Suggesting faces for one person read every named person's confirmed faces, one query each; with 150 people and 150,000 faces that was 0.4 s for each person reviewed. It now reads only that person's, in one query.
- **The admin pages' whole-library figures are remembered until they change.** The storage report, the folder view, the copies pages and the face status read the whole library on every visit (a quarter to half a second each on 200,000 items). They are now kept until a photograph, a face or a copy changes, and the folder view is refreshed at least every five minutes.
- **The map is quicker to pan and opens on a remembered world view.** A pan over a country or a city is answered from the map's index rather than a row read for each photograph (where the computer's SQLite is 3.48 or newer), and the whole-world view is kept until the places change.
- **The family view's count stays on its index with newer SQLite.** On SQLite 3.53 the count of what a family member may see could read a row for every photograph; the date index now holds what that count filters on. Existing libraries rebuild these two indexes once, on the first start after updating.

### Smoother flow

- **A new photograph is in the library in seconds, not after a walk of the whole library.** When a photograph arrived — copied in from the Finder, filed from a phone backup, approved from an upload, imported, or moved to another day by changing its date — Ninaivu read every folder of the library again to find it: on a library of 200,000 files that is minutes, and it stopped whatever describing or face-finding was under way to do it. Now only the folders that changed are read. A folder dragged into the library is noticed too (on Linux and often on a Mac it was not, because its photographs arrived with no news of their own), and moving a photograph to the bin no longer sets off a scan at all. When reading a few folders cannot settle what has gone — a folder emptied all at once — the whole library folder is read, as before.
- **Describing, faces and text carry on through an approval, a phone backup and an import.** Each of these used to stop the analysis, which can have hours to run, and start it again afterwards behind a fresh walk of the library. They only add photographs, so the analysis now carries on while they do; on a machine without a graphics processor or with the library on a spinning disk, an import still pauses it, as before.
- **Photographs copied in while a scan was still reading are read straight after it, not after the whole analysis.** A scan that had already passed their folder used to describe the entire library (or wait for the night, in overnight mode) before it looked again.
- **A restart during the analysis carries on with the analysis.** If the last scan had read the library through moments before Ninaivu stopped, start-up no longer walks every folder again before describing the next photograph. Switching on place names, text reading or faces starts that work at once, rather than at the next scan.
- **Start-up no longer walks the library for photographs that cannot be described.** A few photographs whose thumbnails were missing stayed "owed" for ever, so every restart read the whole library to try them again. What the last full pass could not describe is now remembered until something new is owed.
- **A phone backup finished during an import or a consolidation is filed as soon as that ends.** It was left waiting, and nothing came back for it until another photograph was backed up. An import no longer holds phone backups up at all, and two family members finishing a backup at the same moment no longer get in each other's way. A phone backup with nothing to file no longer stops the scan.
- **The console says indexing is paused, and for what, while a consolidation or storage check has the disk.** The pause note was replaced by "Cancelled" a moment after it appeared. And a pass waiting for its turn (overnight mode, or a video being watched) no longer counts that wait in its time left, which put the finish days away.
- **Stopping Ninaivu no longer starts a scan on the way out.** Each job stopped after the scan let go of the disk, and each let-go started the scan it had queued.
- **An import stopped part way has what it copied indexed.** The files it had already copied waited for the watcher, which with watching off never came. A damaged part of an export that cannot be closed no longer leaves indexing switched off until a restart.
- **A video on a drive that dropped out, or slow to read, while it was being described is tried again.** A clip whose drive went away part way through, or one ffmpeg ran out of time on, was marked as described with nothing described, and so never turned up in search.
- **Photographs the straightening turned stay turned after a full rescan.** A Rescan with "re-read everything" put every photograph the survey had turned back the way the camera wrote it.
- **A storage check interrupted by a restart now repairs what it found, and its alert counts the whole check.** A check carried on after a restart (or started from the Storage page) ran to the end and then did nothing about the damaged files it found: only the nightly schedule handed them to automatic repair, so they waited up to a week. And the counts started again from nought when the check carried on, so damage found before the restart was left out of the "files changed on disk" message, or the message was not sent at all. Every check now hands over to repair when it ends, and the counts carry across the restart.
- **A storage check waiting for its turn no longer holds up new photographs, and Stop works while it waits.** With Ninaivu set to do heavy work overnight, a check started in the afternoon (or carried on after a restart) waited until night before reading its first file, and kept the indexer stood down the whole time, so photographs copied in that day did not appear. Stop did nothing until it was the check's turn. While it waits, new photographs are now indexed as usual, and Stop ends it at once.
- **New photographs found as the cloud backup was finishing are sent.** When a scan found new photographs in the moment a backup run was ending, the backup took note and then stopped anyway, and those photographs stayed on the computer until the next scan or restart. The backup now goes again for them.
- **A video made smaller from the Large files page goes to the cloud backup.** Compress and Replace update the library themselves, so the next scan saw nothing new and a backup that had caught up never sent the smaller video or its copy. They now tell the backup when they finish.
- **A restart in the middle of compressing a video no longer leaves gigabytes behind.** The half-made copy is a hidden file beside the video, and only a later Compress or Replace in the same folder removed it, so a restart part way through often left most of a film's size there for good. Ninaivu now clears such leftovers beside the library's videos when it starts.
- **The off-site copy tries again an hour after it could not run, not a day later.** A disk unplugged for the evening, or a service that would not answer, put the next try off by a whole day; any other failure was tried again every ten minutes. It now tries again after about an hour. And what it had already sent before the trouble is written into its list of files, so a restore from that copy knows about it.
- **An import or consolidation with several copies at once no longer copies the same photograph twice.** One copy could let go of another's hold on a photograph it was still copying, so a third identical photograph went ahead and was copied again.
- **One leftover temporary file that cannot be removed no longer makes every archive run look through the whole archive.** The clean-up of the hidden temporary files older versions left behind was meant to look through the whole archive once. But if even one of them could not be removed (still locked, or no permission), every later run looked through the whole archive again before copying anything, which on a large USB drive is minutes each time. Such a file is now remembered by name and tried again at the start of each run, and the whole archive is looked through only once.
- **A consolidation started straight after another keeps the library scan out of its way.** The first one's watcher, noticing a moment later that its job had ended, let the scan back onto the drive while the second one was copying, so both ran at once and each slowed the other. Each watcher now looks after its own job only.
- **A backup of Ninaivu's settings that fails its check is no longer remade every quarter of an hour.** A bundle that kept failing was rebuilt and checked ninety-six times a day, each time to fail the same way. After a failure Ninaivu now waits an hour, then longer each time up to a day, and goes back to the usual schedule once one succeeds.
- **The second copy starts straight away when its check makes way for it.** A check of the second copy steps aside when the nightly copy is due, and the copy then waited up to ten minutes before starting, with nothing happening. It now starts at once.
- **Ninaivu opens its pages a little sooner when it starts.** It worked out this computer's network addresses three or four times before the pages could be opened, which on a Mac can take seconds each time; it now does so once. And holding large files back for approval before they go to the cloud now happens with the rest of start-up's work, not before the pages open.

### Audit: Large files

- **Replace never puts another video's smaller copy in place of the original.** Two videos with the same name in one folder (`clip.mov` and `clip.mp4`) shared one "compressed copy", so Replace on one could put the other's picture in its place, with the real original kept only where no screen showed it. Every compressed copy now carries a note of the file it came from (copies made before are matched by their record or caption), Replace and Compress accept only a copy of that very file, and a video whose length was never recorded is measured before the copy is checked.
- **Replace gives the space back.** The original Replace keeps is now an ordinary entry in Recently deleted: listed, put back beside the smaller file if wanted, erased by hand or when the bin's time is up. Before, it stayed in `_deleted/_originals` for good, so a Replace made the library larger.
- **A video deleted while it is being replaced stays deleted.** Deleting a video with a Compress or Replace queued or running is refused with a plain message, and Replace checks again just before it swaps the files: a video deleted, changed or moved meanwhile, or Stop pressed during *Checking…*, leaves everything as it was and takes back the safety copy. A deleted admins-only video could come back as a new photograph the family could see.
- **Replace cannot fill the disk.** Its safety copy of the original is a hard link where the disk allows (no time, no room); where a real copy is needed there must be room for the whole original first, and a copy that fails part way leaves nothing behind.
- **Stop works on an ffmpeg that has gone quiet**, on a sleeping USB disk or a stalled share: it is ended, by force after a few seconds, and an encode with no progress for 10 minutes is ended with a message instead of holding up the queue. Half-written temporary files from a job that never finished (Ninaivu closed, a power cut) are removed when the next job starts in that folder.
- **Tidy copies only touches copies Ninaivu made**, per library. A file of your own named like `holiday-compressed.mp4` is never moved to the bin.
- **On Windows, Replace on a video another program has open** stops with a plain message, with no extra copy left and no second copy of the original in the library.

### Audit: drives

- **The plug-in notice no longer asks about the disk holding the second copy, the backups or a local off-site folder.**
- **"Don't ask about this drive again" on a phone is that phone only**, not every phone of the same model. Phones set aside before are asked about once more.
- **On a Mac, a disk whose check failed is asked about again a minute later**, instead of being taken for a plugged-in drive until it is remounted.

### Audit: privacy and sign-in

- **Guesses from the internet cannot lock the family out at home.** Twenty wrong PINs or passwords from twenty addresses on the internet paused that profile, or the administrator, for everybody at home as well, for up to 32 hours. Guesses from the internet now have an allowance of their own (still stopped when the home one is spent), and a tap from the internet on a profile with no PIN, which is refused, no longer counts at all.
- **Deleting a profile takes its place in the handover plan with it.** Profile numbers are used again, so the next profile made after a named successor was deleted was told it was the successor, could take over with the printed code, and a claim still waiting would have made it an administrator. Deleting a profile now takes it off the successors, ends its waiting claim, deletes its photo books and forgets who recorded its stories; a claim older than the profile never completes.
- **Making a book names no album or occasion you cannot open.** The book picker answered with the name of an album holding only admin-only photographs, or the place of an occasion outside a member's folders.
- **Accepting a "Who is this?" name never joins somebody only administrators can see.** For a family member the name matches only people on their own People page; otherwise a new person is made.
- **Straightening never looks at admins-only photographs.** The survey read them with the orientation model and the face detector, and could turn them.
- **A photo book is not downloaded again once one of its photographs is hidden or gone**; make the book again.
- **The copy of the index in Drive carries no "Who is this?" links or answers, and no handover code.**
- **The microphone is never left on.** Moving to another photograph while the browser was asking for the microphone started a recording with no Stop button.
- **The notification webhook cannot be used to look around the house's network.** It follows no redirects, the test button says only whether it answered and with which status, and link-local addresses are refused.

### Audit: family features

- **Voice stories and scanned prints leave 2 GB free on the disk that holds the index**, as uploads and phone backups already did.
- **Somebody not named in the handover plan cannot use up the household's handover attempts** before the real successor needs them.
- **Saving a batch of scanned prints twice at once saves it once.**
- **The family tree refuses a loop through a marriage** (a parent of somebody's spouse who is also their child), which made the tree's rows wrong.

### Audit: photographs and passes

- **Applying straightening no longer stalls the rest of Ninaivu.** Each photograph turned left a write open while the next was decoded, and a save from the web or the scan then waited 30 seconds and failed.
- **Undo waits until straightening has finished.** Pressed while photographs were still being turned, it put back the first ones and left the rest turned but marked as not applied, with nothing left to undo them.
- **A straightening run that fails says so** and carries on after a restart, instead of showing *surveying* for ever.
- **A library drive unplugged during the face pass loses nothing.** Every photograph after it was marked as looked at, with no faces, and never looked at again; the pass now stops and the next scan carries on.
- **ffprobe installed after ffmpeg is noticed without a restart.**

### Audit: release and tests

- **Releases run one at a time**, count only the test run on a push of that very commit, and refuse a tag on a commit that is not on main. `pip-audit` is pinned.
- **"Review & clean up" is in Tamil**: its translation key was stored with the `&` escaped, so it was never found.

### Tuning

- **Performance mode uses 95 % of every core, on any size of machine.** On an 18-core Mac it now plans 17 cores of work (15 indexing workers and 2 for the orientation survey running beside the scan, and 17 analysis threads), where it was seen using 12. Balanced on a large machine had a fixed maximum of twelve workers; it is now 80 % of the cores with at least two kept back (14 of 18). The Control Panel's Performance card said 16 at most; it now shows the same 95 % the server uses. Every kind of core an Apple chip has (Super, Performance, Efficiency) is counted, because macOS runs this background work on all of them.
- **The passes that read ahead use more of a large machine.** Reading originals for the face pass, the moments of videos, pictures for audio files and photographs for the image model each stopped at four threads whatever the machine; they now get as many as the scan workers up to four, and half of them beyond that, up to eight. The orientation survey judges up to eight at once (six before).
- **Balanced on a four-core computer with a graphics processor stays within its 80 %.** Such a machine with 16 GB measures as a powerful computer, and that profile gave at least four workers, so it planned all four cores. It now gives two (three on five cores), like any other machine of that profile.
- **The orientation survey beside the scan is part of the plan.** It ran beside the scan with its own readers on top of the scan's workers, so the two together could plan past the profile's ceiling. Its readers now come out of the same share: Peak keeps two cores for it, and a profile with no room left holds the scan while the survey looks, as it did before the two could run together.

## 1.10.2 — 9 October 2026

### New and changed

- **A portable Windows zip, for a computer where nothing is installed.** The release now carries `Ninaivu-<version>-windows-x64-portable.zip` beside the installer. Extract it anywhere that can be written to, a USB drive included, and open `Ninaivu.exe`: the zip holds `Ninaivu.exe`, `app` and `logs` and nothing else at its top. The program, its private Python, the library's index and settings and the AI models are all inside `app`, so the folder moves as one; the log is in `logs`, where it can be found and sent. Nothing is installed, and deleting the folder removes everything it made (turn *Start when I sign in* off first if you turned it on: it adds one registry value, named apart from the installed Ninaivu's). It is made in the same release job as the installer, from the same Python and packages.
- **A drive, memory card or phone plugged in is a notice at the top of the console, not a pop-up.** It used to open a centred dialog in the console and, on a Mac, a second window of the operating system's own, over whatever was in front and outside the browser. Now the console shows a notice at the top of the window: click it and the Import page opens with the drive as its source (nothing is copied until you press Start). *Export media to this drive*, *Don't ask about this drive again* and × (not now) are the buttons under it; a phone a Mac cannot read says so and offers Image Capture. The window on the Mac, and the setting that turned it off, are gone.
- **The family app says *Log off*, not *Switch profile*.** The button and the line in the profile sheet did sign the person out; the old name hid that.

### Fixed

- **ffmpeg installed outside Ninaivu is noticed, and the Install button goes.** Ninaivu looked for ffmpeg once, when it started, so an ffmpeg put on the computer with `brew install ffmpeg` in a Terminal (or winget, Chocolatey or Scoop in a prompt) while Ninaivu was running went on being offered for install on Settings → Extras, on the Overview and on the Performance page until Ninaivu was restarted. It now looks again when the page asks (at most every few seconds), the Extras page checks slowly while something is missing, and an ffmpeg that has been removed is offered again. On Windows it also looks in winget's, Chocolatey's and Scoop's folders and `Program Files\ffmpeg\bin`, which are on no PATH a running Ninaivu has.
- **The top bar is sharp on an iPhone on every page, not only the console and the family app.** 1.10.0 made those two bars solid so Safari on iOS 26 would stop drawing its own soft blur over the top of the page, but four other pages still had a see-through bar at the top and kept the smear: the page a shared album opens on, *Ask the family*, the photo editor (Sudar) and AI Studio. Their top bars are now solid too. Nothing scrolls behind them, so nothing else about how they look changes. A test now checks every top bar, so a new one cannot be made see-through again unnoticed.

## 1.10.1 — 9 October 2026

### Fixed

- **Release checks pass with the version-validation gate.** The gate tests now create matching changelog and extension metadata, so Linux, macOS and Basic/Full-tier checks can reach the existing release safeguards. Regression tests also check that a missing changelog section or a mismatched extension version prevents publishing.

## 1.10.0 — 8 October 2026

### New and changed

- **The Large files list has one row of buttons, for the files you tick.** Instead of Compress, Replace, Keep and Delete on every row, each file has a tick box (or tick it by clicking the row), *Choose all* ticks the whole list, and the four buttons sit once above the list, saying how many files are chosen. Compress and Replace act on the ticked videos that are not already being compressed and queue them one after another, each row still showing its own progress and Stop; Replace and Delete ask for your password once for all of them; Keep and Delete each go to the server in one request. With the sidebar the buttons stay in sight while a long list scrolls; on a phone they sit two by two.
- **Ninaivu no longer looks on the internet for a newer version.** The daily question to GitHub, its switch on the console's **Server** page and the tray's *Check for an update* are gone, so nothing about updates ever leaves the house. The Server page shows the version this is, and a household that wants a newer one downloads the installer and runs it when it chooses. A settings file that had the old switch on still loads; the setting is simply ignored.
- **Stop Ninaivu before updating, and every place says so.** The Server page, the Control Panel and the tray's new *How to update* all say to press **Stop** and wait until Ninaivu has stopped, then run the newer installer. The Windows installer, when it finds an earlier version, says that only the program is replaced and the photographs, settings, index, people and AI models are kept, and asks for Ninaivu to be stopped first (OK goes on, Cancel changes nothing); the Linux installer prints the same; the Mac disk image has a *Before updating* note beside the app. The guides' update sections say it too.
- **Large videos can be compressed or replaced, not only kept or deleted.** On the console's Library → Large files list, every video now has **Compress** and **Replace** beside Keep and Delete. **Compress**, marked as recommended, saves a smaller copy beside the original as an MP4 (H.264 video, AAC sound, no larger than 1080p), with the original's date, place and who-can-see-it, and leaves the original as it is. **Replace** makes the same smaller MP4, checks that it opens, gives a picture, runs as long as the original and is actually smaller, and only then puts it in the original's place; the original is first copied into `_deleted/_originals` at the top of the library, and if that copy cannot be made nothing is replaced. Replace asks for your password, as Delete does. The video keeps its albums, favourites and faces; a video in another format (AVI, MOV, WMV and so on) becomes an `.mp4` of the same name. One video is compressed at a time, with progress and a Stop button on its row, and a video that would not come out smaller is left alone. Without ffmpeg, or with an ffmpeg that has no H.264 encoder, the two buttons are greyed out and the page says why. In English and Tamil, and the buttons sit two by two on a phone.
- **Replace uses the smaller copy Compress already made.** On the Large files list, pressing Replace on a video that already has a copy from Compress now puts that copy in the original's place straight away, after the same checks, instead of compressing the whole video again; the copy is then no longer kept twice, and its albums and favourites move to the video. With no copy, or one that has changed or no longer plays, Replace compresses as before.
- **The Large files buttons run from mildest to strongest, each in its own colour.** Keep (green), Compress (yellow), Replace (orange), Delete (red).
- **One compressed copy per video, and a way to tidy the extras.** Pressing Compress on a video that already has a smaller copy now says so and points to Replace, instead of making `name-compressed-2.mp4` beside the first; a compressed copy itself is not compressed again. **Tidy copies** on the Large files list moves the copies that are not needed to the bin, after showing how many and how large and asking for your password: every copy but the newest of the same video, and every copy of a video that Replace has already made smaller. The only copy of a video is never touched, and anything moved can be put back from Recently deleted.

### Fixed

- **A video damaged at its source is marked on the Large files list and says so plainly.** A clip cut short where it came from (a camera that lost power, a copy that stopped part way) has no index, the part of an MP4 or MOV that says where each frame is, so nothing can play or compress it. Compress used to try anyway, on the Mac's video engine and then again on the processor, and showed ffmpeg's own words ("moov atom not found … Invalid data found when processing input"). Such a video is now found before anything starts: its row carries a *damaged* mark and one sentence saying it was cut short and can only be kept or deleted, Compress and Replace leave it out when it is ticked, and nothing is queued to fail. Only an older copy from elsewhere can bring it back.

- **Temporary files left by copies of locked photos are cleared, freeing the space they held.** Before 1.0.5, a photo or clip marked Locked in the Finder failed to copy, and its temporary copy (a hidden `.pam-partial-….tmp` file in the archive) was locked too, so neither the copy nor the next run's clean-up could remove it. Because those runs still ended as completed, no later run looked for them again: one archive kept 5,132 of them, 672 GB, and its next copy stopped for want of 0.3 GB. The next copy now looks through the whole archive once, unlocks and removes them, and then goes back to looking only where a run was cut short. The photos themselves were never lost: they are still waiting to be copied and go across on that run.
- **"No route to host" from the name announcer is no longer a warning with a traceback.** A Mac that has just signed in or woken sometimes refuses the first announcement of `ninaivu.local` on its own Wi-Fi address; the next one goes through and the name answers, so the warning was noise in the log and the console's problems.
- **On a Mac, the start-up message no longer calls the computer's own `.local` name a "built-in Windows hostname".** It now says "this computer's own name".
- **The selection circle no longer covers the video symbol.** In the photo grid the circle for choosing a photo and the mark showing that a tile is a video (or a sound recording) sat in the same top-left corner, so while selecting, or with the pointer over a tile, the circle hid the video mark. The mark now moves to the right of the circle whenever the circle shows.
- **Dragging a slider in Sudar with a mouse no longer highlights the panel beside it.** In Safari on a Mac, moving the Exposure slider or any other, or the Before/After slider, also swept a text selection across the editor as the mouse moved, which turned the Edited side of the picture a washed-out blue. Dragging now only moves the slider, and clears any highlight left over.
- **"Checking which way up" carries on from where it got after a restart, and says so.** The survey already kept what it had looked at, but after a restart the console counted from zero against only what was left, so it looked as if it had started again from the beginning. It now counts against the whole library, starting from the photographs already looked at, and the server log says how many that was. What it has looked at is now written down every ten seconds rather than every 500 photographs, so a restart that is not an orderly one (a power cut, a forced stop) loses at most a few seconds of work. And the automatic survey after a scan, carried on after a restart, now also turns what it found before the restart, instead of leaving those photographs waiting for review.
- **Hide logs in the Control Panel gives the window its size back.** Opening the logs made the window taller to fit them, but hiding them left it that tall with empty space where the logs had been. Hiding them now returns the window to the height it had before; if you resized it while the logs were open, it loses only the logs' height, never becoming too short to show the buttons at the bottom. The width and its place on the screen stay as they are.
- **The top bar is sharp on an iPhone.** In Safari on iOS 26, and in Ninaivu added to the Home Screen, the logo, buttons and avatar at the top of the console looked smeared, because Safari draws its own soft blur over the top of a page whose bar is see-through. The console's top bar, and the family app's, are now solid, so Safari carries the bar's colour up under the status bar instead.

### Faster

- **Compressing a large video on a Mac is several times faster.** Compress and Replace on the Large files list now use the video engine built into the Mac's chip, for reading the original as well as writing the smaller copy, instead of the processor, which stays free for the family meanwhile. The copy is still an MP4 (H.264, up to 1080p); because that engine has no quality setting like the processor's, it is given about what 1080p needs to look like the original, less for smaller pictures, and never more than half of what the original spends, so the copy comes out smaller. If the engine cannot do a particular video, that video is compressed again on the processor, as before. Windows, Linux and the Pi are unchanged.
- **"Checking which way is up" looks at several photographs at once on a machine with room for it.** It used one processor core however many the machine had; now it judges up to half the scan workers the Tuning page chose at the same time (six at most), and finds exactly what it found before, in the same order. On the Mac mini in Performance mode that is six at once. A Raspberry Pi, or any machine in Power saving, still looks at one at a time.
- **On a machine with room, "Checking which way is up" no longer pauses the scan.** It used to stop the scan's indexing and analysis while it looked, because both read every original and, on a processor alone, both want every core. Where the image model runs on a graphics processor, the library is on a solid-state disk and the Tuning page gives at least four workers, the two now carry on together; turning the photographs it found still pauses the scan for that moment. A spinning disk, a disk Ninaivu cannot identify, a machine without a graphics processor, a Pi and Power saving keep the old one-at-a-time behaviour.
- **Describing photographs opens the next batch while the graphics processor works on this one.** Only when the image model runs on a graphics processor (a Mac's, or a graphics card); on the processor alone it already has every thread the Tuning page gave it, so nothing changes there.
- **Finding faces follows the Tuning page.** It reads up to four originals ahead of the face detector as before, but no more than the scan workers chosen, so Power saving and a Pi read one or two.

## 1.0.7 — 8 October 2026

Family members can now record voice stories on photos and find them by what was said, send the elders a link to name unknown faces and build a family tree, photograph old prints so each one is cropped, straightened and filed by year, make a print-ready photo book for an occasion, and leave a handover plan so the library outlives its administrator. Plugging in a drive, card or phone now asks whether to import it, and describing videos is several times quicker.

### New and changed

- **The Control Panel has a dark look, and a calmer, more finished one in the light.** A switch at the top right picks **System**, **Light** or **Dark**. System is the default and follows the computer's own setting, changing with it while the panel is open; a choice of Light or Dark is remembered. The colours are the family app's and the console's, so the three look like one product, and on a Mac and on Windows the window's title bar follows too. The panel itself is quieter: headings in small capitals with a hairline, one small mark of colour per reading instead of a stripe, the readings and resource modes in evenly sized cards, the CPU chart and the status pill redrawn for both looks, and the log pane in the same look as the rest. Every button, reading and setting is where it was and works as before.
- **"Who is this?" questions for the elders, and a family tree.** From People in the family app (or Faces on the console) a family member chooses up to 20 unnamed faces and gets a link to send by WhatsApp; whoever opens it, with no account, sees only those faces — the whole photograph only if asked for, never an administrator-only one — and types a name and a note in English or Tamil. Answers wait for review, and accepting one confirms the face as the People screen does, so Ninaivu then finds that person across the library. Links last 30 days, can be withdrawn, take a limited number of answers, and drop any photograph hidden after they were made. Beside it, a family tree of parents and spouses, a generation to a row, holding only the people the viewer can see.
- **Photo books for occasions.** From an album, a trip, a smart album or a person, **Make a book** builds a print-ready PDF — Plain, Wedding, Pongal, Deepavali, Birthday or Holiday; A4 portrait or landscape, or a 20 or 30 cm square, at 300 dpi with optional 3 mm bleed — from the best photographs (blurred ones, screenshots and repeats left out, spread across the occasion), which you can untick before it is built on this computer. Finished books are listed under **Books** to download again or delete.
- **Scan old prints.** In the family app, **Scan old prints** takes a photo of one print or several laid on a table (or a flatbed scan) and turns each print into a photo of its own: found, flattened, turned the right way up and straightened on this machine, with faded colours fixed and, where their AI models are installed, faces restored and the print made bigger. The picture-search model, where installed, suggests the decade; the year or date you give is saved as the photo's date, in `Scanned prints/<year>`, with the phone's original kept in `Scanned prints/originals` unless unticked. Nothing is overwritten, a family member's prints wait for approval like any upload, and nothing is sent to an outside service.
- **A handover plan, so the library outlives its administrator.** Backup & health → Handover writes down who takes over (successors, in order, from the family's profiles), a message to them, where the backups are, and where the backup key's recovery papers and the computer's password are *kept* — never the passwords themselves; text that looks like the key is refused. Ninaivu fills in the computer, its version and folders, every backup with when it last worked, the backup key's fingerprint and how to restore, and prints it all as an A4 sheet in English or Tamil. A one-time handover code, kept only as a hash, lets a named successor take over from their own profile with their own password; every administrator sees the claim at the top of every page and can stop it during the wait (7 days unless set from 0 to 30), and nobody is demoted. The Overview nudges when there is no plan, when it is six months old, or when the backups changed since it was reviewed.
- **Voice stories on photos.** In the photo viewer a family member can record what they remember about a photograph or video, in Tamil or English (up to five minutes, or upload a recording up to 25 MB), with the words typed beside it if they like and who is speaking; the gallery's search finds the photograph by those words. A story is seen only by whoever may open its photograph, guests can listen but not record, and a share link carries its photograph's stories to listen to. Recordings are kept in the `stories` folder beside the index, are in the daily backup of the index, and are never sent to any outside service (the copy of the index in Drive leaves them out).

### Fixed

- **Plugging in a memory card, a drive or a phone asks whether to import it.** Ninaivu could already tell when a pendrive, a card or an external drive was plugged in (it came over from Ninaivu Lite), but the console never asked anything, so nothing happened. Now the console shows a pop-up while it is open: **Import media from this drive** opens the Import page with the drive already added as a source (nothing is copied until Start), **Export media to this drive** copies the library onto it, and **Not now** asks again next time it is plugged in. On a Mac the same question also comes up in a small window on the Mac itself, so it is asked even with no console open; its Import… button opens the console on the Import page. A disk that stays plugged in, such as a backup SSD, can be set aside with **Don't ask about this drive again**, and the Import page lists such disks with **Ask again**. On a Mac, disk images (an installer you opened), the Mac's own disks and Time Machine disks are never asked about. A phone or camera on a Mac's cable is now noticed too; a Mac does not let other programs read a phone's photos over the cable, so for one Ninaivu explains that and offers to open Image Capture, which copies the photos into a folder for the Import page.

### Faster

- **Describing videos is several times quicker.** To describe a clip Ninaivu reads five moments from it. Each was decoded at full size, a 4K frame written out as a lossless picture, read back, saved again and only then shrunk to the few hundred pixels the image model looks at, and one clip was read at a time while the rest of the processor sat idle. The moments are now shrunk by the decoder as they are read, and the next few clips are read while the model describes this one. Measured on twelve HD and 4K clips on a four-core computer, the pass went from 29.5 seconds to 5.5. Tags, search and the content check are worked out the same way, from a copy of each moment 768 pixels across, which is still more than the image model looks at.

## 1.0.6 — 8 October 2026

Sudar, Photo Studio and a photo's Details can be closed on an iPhone and the family app fills the screen, one stalled connection can no longer freeze Ninaivu over HTTPS or stop the Control Panel's Stop from working, and the guide PDFs are redesigned with a book's finish on every page.

### Fixed

- **Sudar and Photo Studio can be closed on an iPhone, and the family app fills the screen.** On a phone Sudar opened as a window 97% of the screen tall, so its header, close button included, sat under the clock and battery where a tap does not reach the page, and there was no way out. Sudar, its Portrait, Remove object, Recolor and Creative Studio windows, and Photo Studio now fill the screen on a phone and keep their header and buttons clear of the notch and the home bar. On iOS 26 a Home Screen app is told the screen is shorter than it is, so the app, the photo viewer and every sheet stopped about 60 points above the bottom over an empty band; they now reach the bottom edge. And the timeline's month marks no longer stay printed over the right-hand column of photographs after a tap: on a phone the date handle shows while the photographs scroll, and the month marks only while it is dragged. A photo's Details on a phone open as a page of their own, instead of under the viewer's bar, which covered their heading and close button.
- **One stalled connection can no longer freeze Ninaivu over HTTPS.** A device that opened a connection and then said nothing (a phone leaving Wi-Fi or Tailscale halfway through connecting, a browser connecting ahead of time) held up the whole port: pages stopped loading, and the Control Panel's Stop was answered with "Ninaivu did not accept the shutdown request". Each connection now introduces itself on its own and is given ten seconds to do it.

### Guides

- **The guides, as PDFs, are redesigned.** The household guide in English and Tamil and the technical administrator guide now have a full-bleed cover; a contents page with a page number for every chapter and section, each one a link; a coloured opener for every chapter; the Noto serif and sans faces, with their Tamil counterparts so the Tamil text is set properly; callouts for notes, tips and warnings with their own icons; screenshots in a window frame with a caption; command blocks with the comments and prompts picked out; tables that repeat their heading across pages; links between chapters that say which page they point to (a printed page cannot be clicked); the chapter name and the page number at the foot of every page; and a back cover with where to find the guide online. In the PDF reader there are bookmarks for every chapter and heading, document properties, and a tagged structure for screen readers. The pages are built from the same Markdown as before, and the version on the cover is read from the program rather than typed in. `python tools/build_guide_pdf.py` makes them; the look is in `tools/guide_pdf.css`, and the build now also needs `pypdf`.
- **Every page of the guide PDFs is finished like a book.** A tab in the chapter's colour sits on the page's edge, a step lower for each chapter, so the closed book shows where each one starts; a chapter opens with a drop cap and its first paragraph set in the serif; section headings sit under a short bar of the chapter's colour; tables have a small-capitals heading and hairlines instead of tinted bars, and a table without headings no longer prints an empty one; and the foot of each page carries the chapter in spaced capitals and the folio in the serif. The contents no longer shows a sentence from the middle of Troubleshooting as its summary.

## 1.0.5 — 7 October 2026

1.0.4 was prepared but not released, so its changes are here too. Imports say what they are doing after a restart, and protected camera clips now import on a Mac with every failure explained in plain words. Updates can no longer lose the index, the console stays closed to the internet unless you open it, the console and the family app are much quicker on a large library, and the server stays steady when scans, imports, backups and browsing all run at once.

### New and changed

- **Two console pages have names that say what is on them.** System → Settings, which holds this home's name, extensions, Extras and what this computer can do, is now **Home & extensions**. System → All settings, the full list of every setting with its meaning and default, is now **Advanced settings**. Nothing on either page moved or changed, and the Tamil names change with them.
- **An import says what it is doing from the moment Ninaivu starts again.** After a restart of Ninaivu or the computer in the middle of an import, the console and the activity strip said nothing for up to a quarter of an hour: start-up loaded the image model before picking the import up, and the import then counted every file on the sources before copying, showing 0 of 0 until the count ended. The import now carries on before the model has loaded, the Import page and the activity strip say "resuming after restart" with how many files were already done, the count shows how many files it has found so far, and the server log says when the import is picked up, how the count is going every 30 seconds, and how far the copying has got every five minutes. Stop works while it waits to carry on.
- **Refreshing the console stays on the page that was open.** A refresh always went back to the Overview, so somebody watching an import lost its numbers until they opened Import again. The open page is now kept in the address.
- **The home page of the guide site now describes Ninaivu Lite**, in English and Tamil.
- **filelock is updated to 4.0.10.**

### Fixed

- **Protected videos from a dashcam or camera card now import on a Mac.** A clip the camera protects is marked read-only on its card, which macOS shows as Locked. The import copied that lock onto its unfinished copy, and macOS will not rename a locked file, so every protected clip (dashcam event clips ending in `_E` among them) failed with "Operation not permitted" and left a hidden `.pam-partial` file behind that could not be removed. The archive copy is now never locked; the source is left exactly as it was. Leftover locked `.pam-partial` files are cleared at the start of the next import, the failed clips are copied when the import is run again, and if a rename is still refused the Import page says in plain words that the file may be locked, the drive read-only or the file held by another program. Copy to drive had the same fault and is fixed with it.
- **Every import failure now says why in plain words.** The Errors list showed the raw system error with both full paths, such as `PermissionError: [Errno 1] Operation not permitted: '…/.pam-partial-….tmp' -> '….MP4'`. Each failed file now gives the reason first (the file was locked or Ninaivu needs Full Disk Access, the file was gone by the time it was copied, the drive reported a read error, the name is too long or has characters the archive drive cannot store, the file is larger than a FAT32 drive allows, and so on) with the technical name after it; the run log still has the full detail. The finished import's message says how many files could not be copied and points at Retry failed.
- **A file that fails for a passing reason is tried once more in the same import.** A file still being written by a sync app, a file another program had open, a drive that was slow to answer, or a finished copy that something held for a moment is tried again 30 seconds after the rest of the import, instead of waiting for the next Start. Failures that will not pass by themselves, like a permission problem, are not repeated.
- **A full archive drive stops the import instead of failing every file after it.** The import stops with "the archive drive is full", keeps everything already copied and verified, and leaves the file it was copying queued rather than failed, so Start carries on once there is space.

### Updating safely

- **An update never touches the photographs, and now cannot lose the index either.** Every installer already replaced only the program and kept the library, the settings, the index and the AI models. The one thing an update did change was the index, when the new version first started and added what it needs; that could not be undone by installing the older version again. Now the first start of a new version copies the settings and the index into the state folder's `backups/before-update` before anything changes (the last three are kept), and does not start if the copy cannot be made.
- **An older version no longer opens an index a newer one changed.** It used to run its own setup over it and write its older schema number back. It now stops, says which copy to restore, and leaves the index as it was.
- **The guides say how updating works:** what each installer replaces and keeps, in English and Tamil, and how to go back to an older version in the technical administrator guide.

### Protection from the internet

- **The internet is recognised however it reaches Ninaivu.** Profiles that open on a tap, and browsing without signing in, were closed to the internet only when Remote access was set to "tunnel" or "proxy". A router forwarding a port, a Cloudflare tunnel set up without telling Ninaivu, or Tailscale Funnel counted as home, so anyone who found the address could open a profile with no PIN. Now any public address, any proxy Ninaivu was not told about, and Funnel count as the internet; the house's Wi-Fi (IPv6 included), Tailscale and WireGuard still count as home.
- **Ninaivu does not answer the internet over plain HTTP.** A connection straight from a public address without HTTPS (a forwarded port) is refused, because passwords, PINs, cookies and share links would cross the internet readable. Reach Ninaivu with Tailscale, or put HTTPS in front of it.
- **The console does not open from the internet.** It is used at home, over Tailscale or over WireGuard. The new setting `console_from_internet` (Advanced settings → Remote access) opens it to a tunnel or proxy on purpose.
- **Guessing the administrator's password is paused for longer each time.** After 20 wrong passwords in half an hour, sign-in by username is paused for 30 minutes, then an hour, then two, as the administrator's tile already was. Before, about a thousand guesses a day were possible indefinitely. The computer Ninaivu runs on can still sign in.
- **An upload that is really a playlist is refused.** A text file naming other files, saved as a video, could make an older ffmpeg build the preview from another video on the computer.
- **Uploads stop when the server's disk is nearly full,** keeping 2 GB free, as phone backups already did.
- **Signing out empties the browser's cache of thumbnails** over HTTPS, so the next person on a shared tablet cannot read them from it.
- **Error messages no longer name folders on the server** when a share-link upload or a location-free download fails; the reason goes to the log.

### Quicker console

- **The Cloud page and the activity strip no longer stall while a scan saves.** Each ask set up the cloud queue's tables again, and part of that waits for the database's write lock, so on a busy library the strip and the page froze for as long as the scan's save took. The tables are now set up once per start.
- **The Cloud page asks the database far less while uploading.** Its counts and its lists of recent, failed and set-aside files took about a third of a second at 200,000 files, every two seconds; they are now kept for five seconds, counted again at once after Retry, a rule change or an approval, and the three lists read twelve rows each instead of sorting the whole queue.
- **The Storage check page is lighter while a check runs.** The totals are worked out about four times faster, and while a check runs they are taken again every ten seconds, or at once when it finds a problem, rather than every two.
- **The Overview's "Groups of faces without a name" is counted once a minute,** or straight away after faces are named or merged. It read every face in the library every ten seconds.
- **The Server page no longer runs network commands every two seconds.** This computer's addresses and the remote-access lookup are kept for a minute; a changed remote-access setting is looked up again at once. The page's data now also carries the saved remote-access setting, network ranges and public name.
- **An open Archive tab no longer counts the whole archive every second when no job is running.** It counts every ten seconds then, and at once when a job starts or ends; during a job it still updates every second.
- **The Overview's folder totals are kept until the library changes,** and the count of analysed items until more are analysed, instead of being counted on every visit.
- **The scheduled storage check starts in the household's own night.** It always waited for one to six in the morning, whatever night was set under Workload; it now uses that night, and one to six only when none is set.

### Quicker browsing

Found by timing what the family app asks for on a 300,000-item library.

- **The gallery's layout loads about six times faster on a large library.** The database's sampled statistics took a library folder of 300,000 photographs for one of a thousand, so every 25,000-tile piece of the layout sorted the whole library (1.3 s instead of 0.2 s on a computer). The photographs' table is now measured in full.
- **The sidebar's counts, the timeline and the filters stay quick while the AI pass tags the library.** Every tag it wrote, even one that had not changed, made Ninaivu work out all of them again on the next request — over three seconds on every page load for the days a first tagging pass takes. Only a real change now counts, and a new tag only refreshes the tag list.
- **The People page, the occasions and the map's list of places open at once.** They were worked out afresh on every visit (up to a second and a half for the places); they are now remembered until faces, names, occasions or locations change.
- **Showing one person's photographs, or one tag's, is quicker.** The person filter read every photograph in the library to find theirs; the tag filter read every photograph's tags. Both now start from what the index already knows, and give exactly the same photographs in the same order.
- **A large gallery loads its later pieces sooner,** because the total is counted once rather than again for each piece. Coming back to a gallery that has not changed can be answered without sending it again.
- **Search no longer pauses for a second once a minute,** when the names and places a phrase is read against were looked up again; they are now kept until they change. Searching the same words again, or paging through them, no longer runs the AI's text model each time, or works out again which photographs the viewer may be shown.
- **Phones stop downloading photographs taken at home again every time they are opened.** The copy without the location was sent with a tag that changed each time it was used, so it never matched what the phone had kept. One person's photograph being copied also no longer holds up everybody else's.
- **A shared album's thumbnails come quicker** when no date limit is set, because the album's date is no longer worked out again for each one.
- **A library drive that is slow to answer holds up one request, not all of them.** Every request that found the "is the drive there" answer out of date asked the drive itself, at once; now one asks and the rest use the last answer.

### Steadier under load

Found by running a first scan, the second copy, repairs and a dozen family members browsing at once, on the Peak profile.

- **Asking for a scan while one runs answers at once, and no longer throws the running scan away.** Rescan, a finished import, a restored file or a photo arriving during a scan stopped the running one and waited ten seconds for it, every time; a full scan asked for again and again (by imports finishing one after another) could never finish. A scan still reading files now finishes and the one asked for follows; one that is analysing stands down at once, and the analysis carries on in the next scan.
- **Files copied in during the day are indexed straight away in overnight mode.** While a scan's analysis waited for the night, the watcher kept asking again and nothing new was indexed until the analysis had finished.
- **An item hidden while the AI passes are running is left alone by them.** A pass reads its list once and runs for hours; something hidden in the middle could still have tags, text, a search vector or faces written onto it a moment later.
- **Hiding a folder during a big first scan now covers the files the scan writes there afterwards.** They used to be indexed at the family level, and stayed there.
- **Photos hidden in iCloud or Google Photos are hidden as soon as an import has been indexed,** not after the whole scan's analysis, and the import's details are applied once per scan instead of several times at once.
- **One failed write no longer leaves a web thread showing an old library and failing every save.** The database connection is put right at the end of every request.
- **The cloud backup keeps sending during a big import.** Bringing its queue up to date failed with "database is locked" whenever the indexer saved, so it spent its time retrying; it also could start twice from a double click, and could stay off after a restore from Drive.
- **The off-site copy stops when its disk goes away,** instead of filling the system disk with a new copy, and Stop stops it in the middle of a large file.
- **Stopping a repair that is fetching a file from Drive stops at once.**
- **A playing or paused video no longer holds one of the web threads.** On a Raspberry Pi six of them left nobody's thumbnails loading.
- **The console's live progress streams leave at least half the web threads free;** a page that cannot have one polls instead. Location-free video copies are made two at a time at most.
- **AI search no longer re-reads every search vector on every search while a first scan is tagging,** and replaced vectors are no longer kept in memory when nobody searches.
- **A scan or a consolidation whose last write fails no longer stays "running" until a restart.**
- **New photos are indexed while the storage check runs.** The check reads the whole library, which takes hours on a Pi, and held the indexer for all of it. When a scan is asked for, the check now lets it index the new files and then carries on. The check can also be stopped (`POST /api/admin/scrubber/stop`; the console button comes with the next console update): it ends after the file it is reading, is not restarted by a restart, and Start carries on from where it stopped.
- **Moving the library (re-root) stops the second copy, the off-site copy, a repair, an import and the storage check first,** and waits for them and the cloud upload to let go. Before, only the indexer, the straightening pass and the upload were stopped, and the others could keep writing under the old folder.
- **With `--https`, the web server serves a bounded number of connections and closes ones left idle for 30 seconds.** It started a new thread for every connection, however many there were.

### Backups and copies do less needless work

- **The off-site copy writes its list of files every quarter of an hour, not every 200 files, and not at all when nothing changed.** The list is encrypted and sent whole each time, and for half a million files it is well over a hundred megabytes: over a home connection that was more time than the photographs themselves. A nightly run that finds nothing new now sends nothing, and the list from before is kept on the destination only when a new one replaces it.
- **The off-site copy no longer asks S3 or B2 about each file before sending it to a new, empty destination.** There is nothing there to find, and the question cost a request per file; every file is still checked after it goes up.
- **A restore from Drive over files that are still there no longer downloads the encrypted ones to compare.** A file with the size and date it had when it went up, and the same bytes at both ends as then, is taken as already there.
- **Cloud backup keeps every upload going while one large video goes up.** It used to wait for the whole group of files to finish before starting the next, so one film left the other uploads idle; now the next file starts as each one ends, and none is ever sent twice at once.
- **Looking for new files to back up takes far less time and memory on a large library.** The comparison with what has already gone is done in the database, and only new or changed files are looked at, rather than the whole record and the whole index every time the library changes.
- **The second copy no longer rewrites a file that is already on its disk.** A file whose date changed but whose bytes did not is now read and compared on both sides, and nothing is written; before, the whole file was written out again first, which on a slow USB disk was most of the run. Each folder on the copy is also listed once a run instead of once per file.
- **A check of the second copy carries on where it stopped, and steps aside for the nightly copy.** Reading a large disk back takes many hours; stopping it, or a restart, used to start it again from the first file, and while it ran the nightly copy waited.
- **A second copy that could not finish is tried again within the hour, not the next day.** A run cut short by the disk being unplugged, a full disk or Stop counted as the day's run.
- **An import no longer forces duplicates to disk, and reads a .tgz Takeout export without searching it for every file.** A file found to be already in the library is dropped without being synced first, and opening each file of a large .tgz no longer means looking through the whole export's list of files.
- **The archive's time left and copying speed leave out the count before copying and any pause,** so they are right from the start of copying and after a pause.
- **A nearly full archive disk is checked for space every five minutes without reading files back each time,** and copying to the archive on battery is slowed once for each file's bytes instead of again for the check before and the read-back after.

### Smoother hand-offs

- **The cloud backup sends new photographs after it has caught up.** Once everything was up, the backup stopped, and nothing started it again: photographs taken afterwards stayed on the computer until somebody pressed Start or restarted Ninaivu. A backup that was started stays on, and a scan that finds new photographs sends them. Pause still stops it until Start.
- **An import no longer fights the library scan for the disk.** While files were copied in, every pause in the copy set off a walk of the whole library and stopped the analysis. Indexing now waits for the import and then indexes the new files once. Imports also no longer wait for the night in overnight mode, or pause when somebody uses Ninaivu from outside the house: they use no internet.
- **WhatsApp stickers and voice notes no longer leave an import "indexing" for ever.** Files smaller than the library takes in are skipped and counted as skipped, so the albums and favourites are applied.
- **A scan queued for one drive scans that drive,** not every library folder, and a scan handed over to another one carries on with the folders it had not reached.
- **A restore from Drive is indexed in one walk instead of two,** and items put back from the bin are indexed in their own library folder even while a scan runs.
- **Ninaivu notices new photographs, and carries on an interrupted backup or storage check, as soon as it starts,** not after the image model has loaded, which on a Pi can take a minute. The scan says when it is waiting for the model.
- **A scan that found nothing new no longer re-matches the whole library's duplicates and live photos.**
- **People found by a face pass that was stopped near its end are grouped by the next scan.** Before, they waited for a pass that ran to the end, and one with nothing left to look at never grouped them.
- **Place names and sound-file pictures come before photo analysis,** which in overnight mode waits for the night. When the place-name list cannot be downloaded, it is tried again once a day instead of holding up every scan for up to two minutes.

### Steadier server, settings and shutdown

- **Stopping Ninaivu with `systemctl stop`, `docker stop` or the stop tool finishes what is in hand first.** The server was cut off on the spot, and in Docker it was killed after ten seconds. The service file and docker-compose now allow 45 seconds for the stop.
- **Stop and Restart from the console take effect in seconds.** An open browser tab held the server up for a minute or more; a video or download being sent still finishes.
- **Stopping Ninaivu keeps to its time limit and says what did not stop.** It could take minutes, and a scan still running was reported as stopped.
- **Numbers typed into config.json by hand are held within their limits.** "500 uploads at once" was used as given, and zero web threads gave a server that never answered.
- **Server settings from the environment that are out of range are corrected and named in the log.** `NINAIVU_MAX_UPLOAD_MB=0` refused every request, signing in included, without saying why.
- **The blur threshold can be changed on Advanced settings.** Every sensible value was refused, and the minimum score for reading text had no limit.
- **The desktop panel's choice of indexing workers is no longer saved as a setting.** It outlived the mode it came from when Ninaivu was started some other way.
- **Advanced settings explains Tailscale HTTPS and web threads correctly, and lists the right webhook formats.** Two settings showed another setting's explanation.
- **A setting of the wrong kind in config.json is set aside with a message, and Ninaivu starts anyway.** One wrong value stopped Ninaivu starting; another made the scan go through the recycle bin again.
- **Switching on "check for updates" works without a restart.**
- **A background task that fails with an error is written to the log.** It disappeared without a trace.
- **On Linux the computer can sleep again once Ninaivu has gone, even if it was killed.**
- **On a day with nothing to send, the weekly photograph looks once, not every 20 minutes, and a failed send is logged.**
- **The Windows firewall hint no longer mistakes a rule for port 8080 for one covering port 80.**

### Backups, Drive and the archive

- **Uploads no longer blame the disk when Google's answer is cut short.** A dropped connection while Google was answering was recorded as "could not read the file", counted against the photo, threw away its resume point, or stopped the whole backup.
- **Renaming the Drive folder takes effect for the upload already running.** The rest of that run kept filling the old folder, so one backup ended up split across two folders.
- **Stopping the off-site copy part-way through a file is reported as stopped.** It counted as a finished run, and the next scheduled copy waited a whole day.
- **An off-site copy that cannot reach its storage service stops straight away.** It read and checked every photo and video in the library first, only to fail each one.
- **A restore from Google Drive pauses if Google stops answering.** It marked every remaining file as "could not be restored" and sent a notification saying so.
- **An archive drive plugged back in is found again within minutes,** and a check that could not finish is tried again soon; an unplugged drive used to show as missing for up to a day.
- **Reading the copy of the index back from Drive retries a slow answer.** One slow moment from Google failed the whole restore-wizard step.
- **The weekly test restore checks downloads against the checksum saved when the file was uploaded,** not against whatever Drive reports at the time.
- **Disconnecting the Google account stays disconnected, and the log says if Google refuses to withdraw access.** An upload still finishing could quietly save the old permission back.
- **The backup no longer waits twice as long as intended after Google asks it to slow down** in the one-file-at-a-time mode.
- **Temporary files are cleaned up after crashes and failed writes.** Encrypted off-site copies, cut-off test restores, half-written archive status files and old unpacked index copies could stay on disk for good.
- **A damaged recovery file gets a clear message in the restore wizard** instead of a server error.
- **The Google connection is written to disk safely, and a damaged connection file is reported.** After a power cut the account could look signed out with nothing in the log.
- **A failed save in the archive database is logged.** Lost progress was redone on the next run with no explanation.

### Library, imports and visibility

- **Photos hidden in iCloud or Google Photos stay hidden from the moment they are imported.** They showed in the family gallery while the import was being indexed, and for longer if that scan was stopped. (Closes DS-15 from the data security audit.)
- **Undoing a folder visibility change covers photos that arrived in that folder since.** A folder opened to the family by mistake and then put back stayed open for anything added in between, and what the AI had read from those photos stayed too.
- **Moving the library to a new path no longer re-sends the whole off-site copy or brings back erased photos.** The off-site copy uploaded everything again, a restore could put back photos erased from the bin, and large uploads already approved or declined were held for approval again.
- **One damaged part of a Google Takeout or iCloud export no longer stops the import.** The rest comes in and the damaged file is listed; before, the import stopped at the same file every time it was started.
- **Checking a damaged backup says it did not verify.** The check failed with an error, and the console went on showing the last good result.
- **The storage check's history no longer grows without limit.** Every check added a row per photo for ever, making the index and every backup bigger each month.
- **A restore from the second copy that is stopped, or runs out of room, leaves nothing half-written in the library.**
- **Backups interrupted while they were being written are cleaned up.** Each one left a full-size temporary file in the backup folder for good.
- **A repair waiting on a very slow Google Drive download stops it after an hour,** instead of leaving it running in the background.
- **A drive check that cannot run on this computer is logged once, not every ten minutes.**
- **Restoring Ninaivu's state also checks the server's own lock to see whether Ninaivu is running.** A server whose run file was missing was not noticed.
- **The backup, restore and re-root commands describe themselves with the commands you actually type.** Their help still pointed at old `tools/` scripts.
- **A repeated off-site restore says the files were already there.** It began "Restored 0 of …", which read like a failure.

### Photos, videos and faces

- **Face models downloaded while Ninaivu is running are used straight away.** Faces, the scan's face pass and Straighten went on saying the models were missing until Ninaivu was restarted, even though the AI models page said they were ready.
- **A sound file with an oversized cover picture can no longer bring the server down.** A small music file whose cover claimed to be enormous could take over a gigabyte to open, enough to stop Ninaivu on a Raspberry Pi.
- **A thumbnail that fails to save no longer leaves a broken file behind.** On a nearly full disk, every failed thumbnail left a half-written file in the thumbnails folder that nothing ever removed.
- **Very large photographs are refused politely instead of running out of memory.** A huge photograph could be indexed and then crash Ninaivu when faces were looked for, when it was turned, or when it was opened in the browser.
- **Changing a photo's date on an external drive is quick again.** On drives formatted exFAT or FAT32, a date change copied the whole file while every other change waited, which took minutes for a long video.
- **When Ninaivu cannot watch a library folder for new files, the log says so.** New photographs then only appeared after a scan, and nothing in the log said why.
- **A face-parsing model copied into the models folder is found without a restart.**
- **Finishing a scan no longer loads the orientation model just to check it is there.** Every scan spent a second and a hundred megabytes on this.
- **A slow local AI model is reported as slow.** When it took more than 90 seconds, Ninaivu said to start Ollama even though Ollama was already running.
- **Clearing the photo viewing-copy cache now empties the folder.** A small leftover file stayed behind for every photograph ever opened.
- **Playground results nobody came back for are freed from memory.** A large result from a closed tab stayed in memory until somebody started another edit.
- **A video ffmpeg gives up on can no longer stall a scan.** It was handed to a second reader that has no time limit, which could hang a scan worker for good.
- **Ninaivu no longer keeps a little memory for every photo and video ever viewed.**
- **A video or photo being cleared from the cache while someone opens it no longer shows an error.** It is simply made again.

### Console and web requests

- **A settings change that is refused now changes nothing.** A mistyped host name showed an error while switches sent with it, such as open browsing, had already been turned on.
- **Clearing the home location together with a wrong option no longer removes it.** The page showed an error, but the home zone was already gone and downloads stopped leaving the home location out.
- **The storage-check, off-site copy and privacy settings check every field before saving any.** A very large number caused a server error, and some fields could change even though the save was refused.
- **"Send a test" now tests the notification channel itself.** With the "file changed on disk" alert unticked, it said "Nothing was sent: event not enabled".
- **Alerts in Slack and Discord show the detail on its own line** instead of a stray "\n" between the title and the detail.
- **The "form" webhook format now sends a form.** It sent JSON, which form-only services turned down.
- **Removing or changing a webhook stops pending retries to the old address.** A failed alert kept being retried with the old address and password for up to an hour and a half.
- **Upload failures on the server are recorded in Ninaivu's log.** Family members saw raw error text that included the server's folders, and the administrator was never told.
- **Renaming an album to a name already in use says so** instead of giving a server error.
- **Restoring with a damaged recovery file explains what is wrong.** It said just "key", or gave a server error.
- **A person can be assigned to a library folder whose drive is unplugged.** This was refused with "add it on the Library tab first", although the folder was already there.
- **Very large numbers or wrongly shaped requests on the copies and import pages are refused politely** instead of giving a server error.
- **The note about sound recordings appears only when sound recordings were actually left alone.**
- **Straightening refuses a confidence outside 0 to 1.** A value like 80 said "started" and then changed nothing.
- **Face lists and face scans keep to sensible sizes.** A negative number listed everything, or ran the whole library's face detection while the page waited.
- **An odd sign-in error from Google can no longer make the Cloud page think it is connected.**

### Tests and builds

- **Every installer ships the tray icon's components at recorded, tested versions.** Those few were picked fresh on the day of each build.
- **Tests that had stopped running, or could never fail, run and check properly again.** The Gemini extension's safety tests, the gallery's button and keyboard checks, and the tests for pausing and stopping an import, a revoked Google permission and guests searching "near this photo" now really test what they say.
- **The automatic checks are steadier and quicker.** The style check uses the same version as developers, the small-server run uses the versions the installers ship, slow tests no longer rebuild or sleep, the browser tests use a supported Node.js, and two old test scripts that stopped any running Ninaivu on the computer are gone.

## 1.0.3 — 7 October 2026

New features and fixes, the fixes from a data security audit, and the fixes for the findings of a second full project audit, made on 6 October 2026.

### New and changed

- **The administrator has a tile on the family app's sign-in screen, with their picture.** Until now "Who's watching?" left administrators out, so they had to choose *Sign in with a username instead* every time. Their tile is locked: tapping it asks for the password, never a PIN, and wrong guesses there count against the same allowance as the username form. The console still signs in with the username and password.
- **Hidden (admins-only) items are no longer read by AI.** Scanned documents, screenshots and anything else set to admins only are not tagged, have no text read from them, are not searched for faces and cannot be sent to Gemini. Tags, captions, read text, search vectors and unconfirmed faces made before an item was hidden are removed when it is hidden, and from items hidden in earlier releases on the next scan. An admin's own tags and captions, and faces they confirmed, are kept. A picture recognised as a document by how it looks loses its search vector as soon as it has been recognised.
- **"Open Extras" opens the Extras section again.** The button on the Performance page's "ffmpeg is not installed" card, and a running install on the Activity page, pointed at a page that had moved into Settings, so pressing them did nothing. They now open Settings at Extras.
- **On a Mac, Extras can install ffmpeg with Homebrew, and Ninaivu sees an ffmpeg Homebrew already installed.** An app opened from Finder or started at sign-in does not have Homebrew's folder on its search path, so the page said there was no package manager and videos went without poster frames even when ffmpeg was there.
- **On Windows, ffmpeg installed from Extras is found without signing out, including after a restart from the tray.** Ninaivu now expands folders the user's PATH stores as `%LOCALAPPDATA%\...`, and looks ffmpeg up the same way when it starts, not only straight after an install.
- **The admin console now shows "Ninaivu is Offline" when the server cannot be reached, as the family app does.** Opened while Ninaivu was stopped or out of reach, the console showed the browser's own error page. It now has a small offline page of its own; it stores nothing, so the console still never works offline.
- **Ninaivu sizes its work to the computer it runs on, and the console has a Tuning page.** At start it measures the cores, memory, graphics processor and drives, recognises a Raspberry Pi, and picks a Small box, Everyday computer or Powerful computer profile, which decides the indexing workers, analysis threads, web threads, image-model batch, backup uploads at once and the index cache. A Peak performance profile uses up to 95% of the processor and memory. System → Tuning shows what was measured and what the numbers are expected to use, and lets an administrator change the profile, set any number, or go back to automatic.

### Data security

- **The copy of the index is sent to Google Drive only when cloud encryption is on**, and no longer carries the sign-in record, the sign-in counters (which could hold a whole share link) or the saved details of what is in the bin. With encryption off, Mugil says to switch it on instead of sending the copy unencrypted.
- **Scheduled backups cannot be written inside a library folder or the second copy's folder**, and when `backup_dir` is outside the state folder they leave out the cloud encryption key and the Google sign-in. Restore the key from the recovery file or passphrase and connect Google again after restoring such a backup on a new computer.
- **The cloud key's passphrase cannot be one letter or one word repeated**, or use fewer than six different letters.
- **An AI server named by a host name must use https.** An IP address on the home network, or a `.local`/`.lan` name, can still use http. The Advanced settings page now checks the address the same way.
- **A mail password is never sent over a connection without TLS**, except to a mail relay on the same computer. Port 465 now uses TLS from the start.
- **The webhook address is no longer shown in the console.** Only its start (for example `https://hooks.slack.com/…`) is shown; leaving the field as it is keeps the saved address.
- **The desktop panel's logs are readable by your account only**, and a log over 5 MB is moved aside to `.1` when the server next starts.
- **The sign-in record is kept for a year, and the archive keeps the logs of its last 50 runs.**
- **Hugging Face usage reports are always off**, not only once the AI model has been downloaded.
- **On Windows, a state or backup folder outside your user folder is made private to your account**, as it already is inside your user folder.
- **Hidden photographs are never sent to Gemini or to an AI server from the photo editor.** The editor now says which photograph it is editing, and the server refuses one that is admin-only. Edits on this computer still work.
- **Putting the library back from the second copy or from Google Drive leaves out what was deleted**, whether it is still in the recycle bin or was erased from it.
- **Erasing a photograph from the bin also erases the original kept from before it was rotated, its face crops, and its XMP sidecar**, and deleted rows are overwritten inside the index rather than left in free space. The bin's "erase after" setting is now applied every day, not only when Ninaivu starts.
- **Copying the library to a drive leaves out the recycle bin.**
- **XMP sidecars are not written for hidden photographs**, and one written before a photograph was hidden is removed.
- **A share link to one photograph stops working when the photograph is hidden or flagged.** An administrator can still share a hidden photograph on purpose by making the link afterwards.
- **Share links last 30 days unless another time is chosen**, and only an administrator can make one that never ends; anyone else's lasts at most a year. Links made before keep their expiry.
- **Hiding, flagging or deleting a live photo takes its motion clip with it.**
- **Creating an album with the name of somebody else's album is refused** instead of adding to theirs.
- **Smart albums no longer show the names of people the viewer cannot see**, occasions are no longer shaped by hidden photographs, and guests are not told where an occasion took place.
- **Putting a PIN on a profile signs that profile out everywhere**, and every session ends 180 days after sign-in however often it is used.
- **Through a public tunnel or reverse proxy, profiles without a PIN do not open and the library cannot be browsed without signing in.** At home and over Tailscale or WireGuard nothing changes. Give a PIN to any profile that is used away from home through a tunnel.
- **A tunnel that names its visitor with `CF-Connecting-IP` or Tailscale's headers is no longer taken for this computer**, and HTTPS is pinned (HSTS) for the public tunnel name and `.ts.net` names.
- **The archive status page left on a drive lists only that drive's failed files**, and the off-site storage key is written owner-only and synced.

### Privacy and sign-in

- **Every kind of video now reaches guests and share links without where it was filmed.** Phone 3GP clips, camcorder MTS/M2TS files and several other types were sent as they were, because the server misjudged what kind of file they were. They now get the same metadata-free copy as an MP4, or are refused when no copy can be made.
- **Videos are now indexed with the place they were filmed.** Until a video's place is known, a family member is given a copy without its location whenever a home zone is set.
- **A downloaded photograph taken at home no longer carries its location in hidden extras.** The second frame of a 3D or multi-frame photo, a Motion Photo's video and the IPTC city fields are now left out of the copy, as the GPS already was.
- **Guests are no longer shown the town and country of a photograph, and cannot search by place or camera.**
- **With `trusted_proxies` set, only a proxy on this computer is believed about who is calling.** Another device on the network could claim to be the Ninaivu computer and skip the setup code or get fresh password guesses. A proxy on another machine or in another container goes in `NINAIVU_TRUSTED_PROXY_ADDRESSES`.
- **Sign-in sessions are stored scrambled, and the state folder is for Ninaivu's own account only.** Nobody is signed out by the change.
- **The settings file is never readable by other accounts, not even while it is being saved.**
- **Paused PINs and used-up sign-in allowances survive a restart.**
- **Very large pictures no longer take the server down.** Pictures sent to Ninaivu are limited to 250 megapixels, and a picture too large for the memory free is reported as unreadable instead of crashing the scan.
- **A warning that failed to send during a long outage is retried again the next time it happens.**
- **The desktop panel keeps showing its other readings when one (battery, disk, memory) cannot be read.**
- **ffmpeg only ever reads library files from the disk.** It never follows an internet address hidden inside a file.

### Photo library safety

- **A new photo at a path archived before is no longer skipped.** After a card is formatted, cameras start again at `IMG_0001.JPG`. A file at a path the archive had finished is now archived again unless its size and time still match. The same bytes are still recognised as a duplicate.
- **An unplugged drive whose folder stays behind is treated as away.** A library folder now counts as there only if it holds its own `.ninaivu-library` id. The storage check counts its files as unavailable rather than missing. Repair, the second copy, Google Drive uploads, phone backups and imports no longer write into the empty folder, and repair leaves alone a library where most files have gone missing.
- **The second copy no longer starts over on the system disk.** An empty folder where its disk used to be is refused instead of being wiped and filled again.
- **A library found elsewhere by its id is no longer adopted on its own.** A backup copy carries the same id, so Ninaivu records what it found, prints it at start, and moves the library only after an administrator confirms it (`ninaivu reroot`, or `POST /api/admin/library/relocation`; a console button is to come).
- **Importing the same export after losing the library brings the photos back.** Earlier imports count only while their files are still in the library.
- **Re-rooting a library now moves the recycle bin, second-copy and import records too.**
- **File names that Windows, exFAT or network drives cannot hold are made safe** when importing, filing uploads and phone backups, and copying to a drive.
- **Copy to a drive now syncs and checks each file**, and no longer skips a file because it has the same name and size.
- **A phone backup marked "already here" is sent again if the library's copy is deleted**, and only the sender's own folders count when deciding.
- **Two names that differ only in case on the second-copy disk now get their own files**, instead of setting each other aside on every run.
- **Deleting is safe across a power cut.** The bin entry is written before the file moves, and a delete that was cut short is finished or undone.
- **Deleting a photo from a library that is also the archive no longer brings it back** on the next archive run.
- **Temporary files are never written through a link** during repair, the second copy and sidecar writing.
- **The index backup no longer copies pending uploads into /tmp while it blocks the library.**
- **Phone and camera staging on Windows no longer accepts a file that stopped short.**

### Backups and recovery

- **The off-site copy notices when its destination changes.** A new folder, bucket or prefix, a different disk at the same path, or a bucket that was emptied used to be reported as "kept N of N" while nothing was there. The destination now carries an identity file, and anything not there is sent again. A folder whose disk is not mounted is refused, so the copy is no longer written onto the system disk.
- **A changed or damaged photograph no longer replaces its good off-site copy.** Each version is kept under its own name. A restore brings back the newest, and `ninaivu offsite-restore --all-versions` brings back the older ones beside it.
- **A new key or a fresh index no longer makes the off-site copy unrestorable.** The list of files already there is read first and added to, and the one before each run is kept. A copy made with another key is left alone with a message saying how to bring that key back. The console can now import a recovery file (`POST /api/cloud/encryption/import`; the button is to come).
- **The passphrase alone now restores the off-site copy.** The key settings are kept beside it, and a key made later gets its own settings file in Drive.
- **`tools/cloud_decrypt.py` and `python ninaivu/cli/offsite_restore.py` need only Python and the `cryptography` package.**
- **A new-computer restore from Google Drive now includes photographs sent after the last copy of the index**, checked by Drive's checksum, and says how many there were.
- **Off-site restores check every file against its SHA-256**, so a swapped or rolled-back file is caught. Each upload to the off-site copy is confirmed at the destination.
- **A restore can no longer be tricked into writing through a link at its temporary file names.**
- **New backup keys use stronger scrypt settings.** The key file is written safely. A damaged key file no longer has to be deleted by hand, and encrypted uploads that were abandoned no longer stay in the upload cache.

### Installers and releases

- **Upgrading on Linux keeps your library.** Running the Linux installer again used to point Ninaivu at `~/Pictures` and switch the library there. It now keeps the photographs folder the service already had, or the library the server already knows.
- **Upgrades no longer delete the AI models you downloaded.** On every platform they used to live inside the program, which each upgrade replaces, so faces, straightening and search by description had to be downloaded again. They now live in a folder of your own (`%LOCALAPPDATA%\Ninaivu\ai-models`, `~/Library/Application Support/Ninaivu/ai-models`, `~/.local/state/ninaivu/ai-models`). The Windows and Linux installers move existing ones there. In Docker they are kept on the state volume.
- **Uninstalling on Linux removes only Ninaivu.** `uninstall` used to delete the whole `--prefix` folder, whatever else was in it. It now removes only the files the installer put there. `uninstall --purge` now really removes the index, the settings and the AI models; it used to leave the index, accounts and keys behind in `~/.ninaivu`.
- **A Linux install made with `sudo` no longer runs Ninaivu as root.** The service runs as its own user, `ninaivu`, can still use port 80, and gets systemd's hardening. An install whose data is in root's home keeps running as before, and the technical administrator guide says how to move it.
- **A Linux install into a folder with `$` in its name now starts.**
- **Started with `start.sh` on Linux, Ninaivu keeps the same address.** When it may not use port 443 or 80, it now takes 8443 or 8080 every time, instead of a different random port on each start that broke the address saved on phones.
- **Releases are made only from tested commits, and never replace one already out.** Each installer is built from the exact package versions the tests ran with. A list of what each installer carries, with checksums, is published beside it, and `SHA256SUMS.txt` now checks with `sha256sum -c`.
- **Updated packages with known security problems:** Pillow 12.3, Werkzeug 3.1.9, urllib3 2.8 and others.
- **The Docker image is published with every release** (`ghcr.io/javajaga-usa/ninaivu:<version>`), and its health check follows the port you give it.
- **The Windows service script opens only the family app's port, and only to the home network.** It removes its firewall rules when uninstalled.
- **macOS: the app no longer accepts library injection through `DYLD_` variables.** Python from python.org is installed only when signed by the Python Software Foundation's own certificate. Setup works from a folder whose name has quotes or `$` in it.
- **`tools/setup_ai_models.py` downloads only pinned, checksummed files,** the same ones as Admin → AI models.

## 1.0.2 — 6 October 2026

Fixes for the findings of the project audit of 5 October 2026.

### Recovery

- **A damaged photograph already on disk is no longer counted as restored.**
  An encrypted Google Drive backup's checksum is of the encrypted bytes, so a
  file already at the target was taken as restored on its size alone, and a
  damaged photograph is the size it was. The backup is now downloaded,
  decrypted and compared byte for byte; a different file is left alone and the
  restored one goes beside it as `name (restored).ext`.
- **The off-site restore checks files already there, in the console and in
  `ninaivu offsite-restore`.** Both skipped an existing file (the tool did so
  whatever its size, and still said all was well). The manifest now carries
  each original's SHA-256, so an intact file is recognised without fetching
  its copy; with an older manifest the copy is fetched and compared. Files
  already there and files put beside are reported.
- **A restore no longer follows a linked folder out of the folder it was
  given.** A symbolic link inside the destination (or as its staging folder)
  carried restored files somewhere else; paths are now checked with links
  followed, before and after the folders are made.

### Privacy

- **A video whose location cannot be removed is no longer sent as it is.**
  Without ffmpeg, or for a video ffmpeg cannot copy, guests, share links and
  family members whose copies leave out the home location were sent the
  original, with the place it was filmed in it. They are now told the video
  cannot be shown, and the log says ffmpeg is needed. The same goes for a live
  photo's clip. The playable copy made of a video a browser cannot open no
  longer carries the original's metadata either (copies made before are made
  again when next played). The Docker image now includes ffmpeg.

### Trustworthy answers

- **"Everything is safe." is said only when every check could answer.** A
  check that failed to run now makes the Overview say how many things could
  not be checked.
- **A notice that reached nobody is tried again.** The six-hour quiet window
  started before sending, so a mail server or webhook that was down for a
  minute kept a failing-drive or stalled-backup warning quiet for six hours.
  It now starts after a delivery; a failed notice is tried again after 1, 5,
  15 and 60 minutes, and two reports at once send one notice.
- **The Server and Performance pages come back when the system will not give
  a reading** (swap, memory, or the list of Ninaivu's own processes, in a
  sandbox or a container); that reading is left empty.
- **Request bodies sent without a length are held to their limits.** JSON
  bodies (4 MB) and phone backup pieces (32 MB) are read no further than their
  limit, rather than up to the whole upload ceiling.

### Installers

- **Linux: folders with a space in their name work.** The desktop entry, the
  service and the commands now quote the program, state and photographs
  folders each by their own rules; a name with a line break is refused.
- **Linux: an upgrade stops the running Ninaivu, and starts the new one.** It
  replaced the program under a running server and left the old version
  running. The installer now stops the service (and closes programs still
  running from the old version) before replacing it, keeps the old one until
  the new one is in place, and restarts the service. It also says the right
  port: 80 for the system service, 8080 for a user's.
- **macOS: stopping the folder watchers is serialised and waits for each
  one.** A watcher stopped while it was still starting could crash the server
  on a Mac.
- The Python bundled in the Mac and Linux installers is checked against a
  SHA-256 pinned in the repository. The Docker image's version label is no
  longer a stale `0.1.0`.

## 1.0.1 — 6 October 2026

Fixes that came in after 1.0.0 was published. Upgrading from 1.0.0 needs
nothing; the library and the index are unchanged.

- **A proxy on the Ninaivu computer no longer skips the setup code.** With
  Caddy or Tailscale Serve on the same computer in front of Ninaivu over
  plain HTTP, the first-run page let a visitor through the proxy create the
  first administrator without the code: the web server deleted the
  proxy's `X-Forwarded-For` and `Forwarded` headers before Ninaivu saw
  them, so the visit looked like a browser on the computer itself. Ninaivu
  now sees those headers and asks for the code. A browser on the computer,
  the Control Panel and the `ninaivu.local` link still need none. The same
  change makes `trusted_proxies` work again when Ninaivu runs without TLS:
  ProxyFix never received the headers it was set up to read.
- **The guide, in English and Tamil, now installs Ninaivu only with the
  installers.** The Install chapter names the file for each computer on the
  download page and says how to upgrade; it no longer shows the source
  repository, `git clone`, Docker or running from a checkout, and the
  console guide, AI and Troubleshooting chapters lost their command-line
  tables and GitHub links. All of that moved to a new **technical
  administrator guide** (`docs/admin-guide.md`, English only), which the
  release also publishes as `Ninaivu-admin-guide.pdf`.
- **A storage check that meets a photograph a scan has just removed** no
  longer stops early with a database error and loses its alerts; it skips
  that photograph and carries on.
- **The off-site upload speed on Windows no longer reads low.** Bytes sent
  within one tick of the Windows clock (about 15 ms before Python 3.13) were
  left out of the speed the console shows; they now count in the next
  reading.

## 1.0.0 — 5 October 2026

The first release for any household, not only the one Ninaivu grew up in. It
brings in what [Ninaivu Lite](https://github.com/javajaga-usa/Ninaivu-lite)
and [Hearth](https://github.com/javajaga-usa/Hearth) learned after the fork,
fixes what a full review of the code found, makes the library harder to lose
track of, and makes scanning and the database faster with the same answers.

Upgrading from 0.1.x needs nothing: the index is brought up to date at the
first start, and the library's `YYYY/MM/DD` folder layout is unchanged, so no
photograph moves. The installers are not signed yet (see
[the roadmap](ROADMAP.md)): Windows SmartScreen and macOS Gatekeeper will ask
once before the first start. Several of the new features below are switched
on in **Settings** or through the API until their console pages arrive.

### From Ninaivu Lite

What Lite 1.5 learned that Ninaivu had not.

- **A pendrive, an external hard drive or a phone plugged in can be asked
  about.** `GET /api/admin/drives` lists what was carried in (USB sticks,
  memory cards, USB and SD hard drives, and phones: on Windows through the
  shell, as Import already reads them, on Linux as the desktop opened them),
  never the computer's own disks or the one the library lives on, and says
  which nobody has answered yet; a drive is asked about once each time it is
  plugged in. `POST /api/admin/drives/export` copies the library's photos and
  videos into a `Ninaivu` folder on the drive, adding only what is new and
  never overwriting a file there. Import from the drive is the Import page
  with the drive as its source. The console's question box is still to come.

- **Moving up from Ninaivu Lite.** `ninaivu import-lite lite-export.json`
  reads the file Lite's `--export` writes and brings across people (with
  their passwords and PINs, which Lite hashes the way Ninaivu checks them),
  folder rules, each photograph's own visibility, favourites, albums and share
  links, whose tokens are kept so a link already sent keeps working. Run it
  with Ninaivu stopped, after its first scan of the same folders. Nothing in
  Ninaivu is overwritten, and photographs it cannot find are listed.
- **Importing old drives, cards and phone backups, as in Lite.** Before the
  first import the archive's folder is suggested as "Ninaivu Archive" inside
  the first library folder, so what comes in is shown to the family once it
  is indexed (it is stepped around when the library is itself a source).
  An archive inside a library counts as in the library, so it is not offered
  or added a second time. A source or destination typed without its full
  path is refused rather than read from wherever Ninaivu started. Every
  refusal and notice on the Import page now reaches the page as a sentence
  it can translate, and Tamil has them all.
- **A way back in for a forgotten administrator password.**
  `ninaivu reset-password NAME` on the computer Ninaivu runs on sets a new
  password, turns the profile back on and signs it out everywhere.
- **Share links show a turned photograph upright.** A photograph turned by
  hand, or put right during the scan, opened on its side for a visitor: the
  share page does not turn pictures, so the turn is now baked into the
  visitor's copy.
- **A video carries no location for a guest or a share-link visitor.** A
  phone writes where a video was shot into the file, as it does for a photo.
  With ffmpeg, guests and visitors get a copy with every metadata atom left
  behind and the streams copied as they are (kept in the state folder);
  without it, the original as before. An iPhone's live clip too.
- **A turn by hand survives a rescan in the thumbnails.** The index kept the
  turn, but a full rescan wrote the thumbnails and the shape from what the
  scan decided.
- **The server, tightened.** Waitress refuses an upload over the limit before
  reading it, a connection idle for a minute is closed (it was five), a JSON
  body over 4 MB is refused unread, a 413 answers as JSON, and a
  Permissions-Policy header denies the camera, microphone, location and
  payment.
- **Lighter first visit.** The pages, scripts, styles and Tamil strings are
  sent gzipped (once per version, kept in memory), not only the API's JSON.
- **Profile pictures.** A replaced picture gets a new address (it kept the
  old one for a day in every browser), is written whole before it is used,
  is turned the way the phone held it, and an administrator can take
  someone's picture down (`DELETE /api/people/<id>/avatar`).
- **Two thumbnail writers no longer share a temporary file.**
- **Windows system folders are refused on whichever drive Windows is on,**
  not only on C:.
- **Import:** an archive is never written into Ninaivu's own data folder,
  and a source that is already in the library says that adding the archive
  as well would show those photographs twice.
- **The update check waits to be asked.** It is off on a new installation
  until it is turned on on the Server page; the tray's *Check for an update*
  asks once.
- **Windows installer.** It asks a running Ninaivu to stop before writing
  anything and, while files are still in use, asks for the Control Panel to
  be closed, with Retry, instead of failing half-way; an upgrade removes the
  previous program files first (the data and the photographs are never
  touched); the uninstaller stops Ninaivu and its start at sign-in; the
  file's properties name the product, its version and
  © 2026 Jagadeesh Rajendran. The icon is plain bitmaps, which NSIS can read
  (it showed blank). `python -m ninaivu.desktop.control --stop | --status`
  is what it uses.
- **Launchers.** `start.cmd` waits on an error instead of closing with the
  reason, and the launcher brings an existing `.venv` up to date when the
  packages it asks for change (it only checked that each one imported).

### From Hearth

What Hearth, the project Ninaivu grew from, added after the fork. None of it
changes the library's folder layout. The console pages for these are still
to come; until then they are switched on in **Settings** or through the API.

- **Backup rules and large-file approval.** Mugil can leave out videos (or
  everything but pictures), files over a size, and folders or words in a
  path. A file over 1 GB (`cloud_approval_mb`) waits for an administrator's
  yes, and the household is told, at most twice a day, when files wait.
- **A second copy on another disk or NAS**, made on a schedule and checked
  against its own record, never removing what was removed at home; and a
  restore from it.
- **An encrypted off-site copy** to an S3-compatible bucket or a folder,
  encrypted with the Mugil key, with `ninaivu offsite-restore` to bring it
  back on any computer without Ninaivu running.
- **Repairing damaged files.** The storage check runs on a schedule
  (`scrub_every_days`, 30 by default) and, with `scrub_repair`, puts a file
  whose bytes changed without an edit back from the second copy or Mugil,
  but only from a copy that hashes to what the file was. The damaged file is
  kept in the state folder.
- **"Every photograph in more than one place"**, a new safety check, and a
  copies report saying which photographs exist only on this computer.
- **Search in plain words.** In "Maya and Arjun at Ooty", names the library
  knows become people and a town it has photographs from becomes a place
  (`phrase_search`); the rest goes to the ordinary search, and the results
  say what was understood.
- **Smart albums**: saved searches that fill themselves.
- **Storage report**: what takes the space, by folder, kind and year.
- **No home location leaves the house.** For family members, downloads, zips
  and the viewer drop the location from photographs and videos taken near
  home (`strip_location`, `home_lat`, `home_lon`, `home_radius_m`);
  administrators get the original, and guests never get a location.
- **XMP sidecars, opt-in** (`xmp_sidecars`, off by default): ratings,
  favourites, people and hand-written captions written beside each
  photograph as `IMG_1234.jpg.xmp` for other programs to read.
- **Anything plays.** Any video or sound the browser cannot open is
  converted, and `/api/stream` plays the conversion as it is made instead of
  waiting for the finished copy.
- **Importing Google Photos, iCloud and WhatsApp exports.** The zips as
  downloaded are read in place; new photographs are filed into the library's
  date folders, anything already here (by hash) is not copied again, and
  dates, places, descriptions, favourites, hidden and albums come across.
  Something deleted in iCloud stays deleted. Console only.

Fixed while porting, so not carried over from Hearth: a stopped backup run
no longer ends the schedule of the second copy, off-site copy, repair or
sidecars; restoring one folder from the second copy works when its name
has `_` in it (it brought back nothing); the large-file notice is actually
sent; a generated caption is no longer written into a sidecar as if
somebody had typed it.

### A library that is harder to lose track of

The library's folder layout was reviewed and stays as it is; only its edges
change, and no existing file moves.

- **Live photos stay paired when a name is taken.** When a still or its clip
  lands where a file of that name already exists, both halves now get the
  same new name, on upload approval and in the Archive. Before, each half
  got its own suffix and the two never paired again; two iPhones in one
  house with the same photo number on the same day were enough. RAW and
  JPEG pairs benefit the same way. Live photos already split by the old
  behaviour are not re-paired.
- **A library that moved is found again.** Each library folder holds a
  `.ninaivu-library` file with a random id, and the state folder remembers
  it. At start, a library that is missing is looked for by that id on the
  computer's own drives (every drive letter on Windows, `/Volumes` on a Mac,
  `/media` and `/mnt` on Linux), and if it is found in exactly one place it
  is rerooted there. A match on a network share, or in two places, is left
  to `ninaivu reroot`. On a Mac this is the SSD that mounted as
  `/Volumes/Photos 1` because another disk had the same name.
- **Undated imports are no longer one flat folder.** They go into
  `Unknown-Date/<source folder>/`; a source folder whose name reads as a
  date, or cannot be used as a folder name, still goes into the flat folder.

### Fixed after a review of the whole program

- **The first administrator's setup code can always be found.** It is now
  repeated in the last lines of the start-up banner, next to "First run",
  and kept in `setup-code.txt` in the state folder (owner-only) until the
  administrator exists, so a server started by the Control Panel, the tray
  or the sign-in task, which has no window, still shows it somewhere, and a
  restart keeps the same code. The computer Ninaivu runs on is no longer
  asked for it when the page is opened as `ninaivu.local` or by the
  computer's own address, which is what the Control Panel and the tray open.
- **Emptying the recycle bin** no longer erases the thumbnails of a new
  photograph saved at the same path, and a photograph restored under a new
  name gets its own thumbnails.
- **`ninaivu reroot`** no longer refuses on every machine where the server
  ever started (it checks whether the lock is held, not whether the lock
  file exists), and puts the thumbnails back if the index rewrite fails.
- **`tools/db_maintenance.py --prune-thumbs`** removes thumbnails again: it
  looked for names the thumbnails do not have. It keeps the ones the bin
  and the upload queue use, and anything less than an hour old.
- **Archive:** two workers can no longer reserve `IMG_1.JPG` and
  `img_1.jpg` at once, which on NTFS, exFAT or APFS is one file.
- **Cloud restore:** files with `:` in their names (common on a Mac) are
  restored (the colon is replaced only on Windows), and a name like
  `IMG [1].jpg` no longer gets a new `(restored N)` copy on every run.
- **Storage-check alerts** about damaged or missing files are sent; they
  never were.
- **Turning backups off** while Ninaivu runs no longer spins a processor
  core at 100% until a restart; switching them back on starts them.
- **`cloud_folder_name`** (`NINAIVU_CLOUD_FOLDER`) is read, and a rename
  reaches Mugil. The Advanced page also starts or stops the weekly digest,
  caps uploads at 6 at once, and says when a restart is needed.
- **Guests and open-browsing visitors** no longer see the household's
  camera models in search suggestions and filters.
- **Dates:** occasion titles and *on this day* use the time the photograph
  was taken where it was taken, not UTC, so a photograph from 2 a.m. in
  India is no longer titled the day before or remembered on two days, and
  undated files are no longer remembered by their modification time. A
  date set by hand is no longer the evening before west of Greenwich.
- **Smaller:** long Tamil file names fit (200 bytes, not 200 characters);
  malformed requests to the faces, straightening and notification
  endpoints get a 400, not a 500; the notifications page checks a webhook
  as the Advanced page does; removing a library typed with a trailing slash
  clears its index; location writes take the write lock; `tools/netcheck.py`
  no longer names a script that is not shipped.
- **Docs:** the production guide's paths, clone address, nginx route and
  table of contents; the Tamil guides' anchors; the descriptions of the
  repository's folders.

### Faster, with the same answers

An optimisation pass over the whole program, measured on a library of 400
photographs and checked against the index it produced before: the same
duplicate fingerprints, focus scores, dates and EXIF.

- **Scanning.** A full scan of that library takes 25.7 s instead of 30 s.
  Each photograph is opened once (it was opened a second time for its EXIF,
  and a RAW had its preview extracted twice), the thumbnails are made
  without copying the picture at each size, and the blur placeholder and
  the grid colour come from the smallest thumbnail, with the placeholder's
  arithmetic in numpy. A scan no longer replays the schema and the healing
  checks under the write lock for every library folder.
- **The database.** Indexes for what deleting, the storage check, the
  person filter, albums and the console overview read, and a larger page
  cache. Deleting or restoring a batch asks once per relation instead of
  once per photograph; the album list looks its covers and first dates up
  in one query; the unnamed-face groups and the console's count of them no
  longer run a query per group; a thumbnail request reads the few columns
  it needs and no longer counts the library; the storage check writes its
  records in batches.
- **The archive (Mugil's consolidation).** An index on the destination path,
  so a dry run over a large archive is no longer slower for every file it
  has already planned; a video or sound file goes straight to its container
  for a date instead of being searched for EXIF; a PNG screenshot is no
  longer decoded in full to look for a date it does not carry; the
  same-size check that decides whether a file is read twice is scoped to
  this archive; an audit writes only the rows whose answer changed; the
  status stream counts the archive once a tick and reads the battery every
  five seconds instead of every second.
- **Importing an export.** A Takeout sidecar is reduced to the few facts
  the import reads as soon as it is seen, instead of the whole JSON being
  held until its photograph turns up in a later zip; the duplicate check is
  limited to the library's own folders, which lets it use the index.
- **Cloud, background jobs and start-up.** Mugil keeps its backup rules and
  key record instead of remaking them for every file it asks about; the
  sidecar pass commits every 200 photographs and before it pauses, so other
  writers no longer meet "database is locked"; the settings file is written
  at start only when something changed; and the all-in-one app gained the
  migration page the console app already had.

## 0.1.2 — 1 October 2026

- **No black windows flashing up on Windows.** Opened from the Control Panel,
  the tray or at sign-in, or restarted from the console, Ninaivu runs without
  a console of its own, and Windows gave every tool it ran — ffprobe,
  PowerShell, netsh, OpenSSL and the rest — a console window that opened and
  closed with it. Those tools now run hidden. Started from `start.cmd`,
  nothing changes: their output still shows in that window.
- **The Control Panel opens at a size that fits.** It is sized to what is in
  it, at the display's scaling, rather than to fixed pixels. A running
  server's addresses wrap beside the buttons instead of stretching the window
  almost to the width of the screen, and the window grows once its first
  readings are in, and when the log opens, instead of cutting off the bottom
  row.

## 0.1.1 — 1 October 2026

- **The Control Panel is what the installers open.** The window that starts
  and stops Ninaivu and shows its readings and log is the Start menu entry
  and a Desktop shortcut on Windows (the installer now carries Tk for it), the
  Ninaivu app on a Mac (in the Dock while it is open), and *Ninaivu Control
  Panel* in the applications menu and on the Desktop on Linux and a Raspberry
  Pi. The tray is beside it for those who want it: *Ninaivu tray* in the
  Start menu folder, `open -a Ninaivu --args --tray`, `ninaivu-tray`. A
  Python without Tk opens the tray instead of nothing.
- **Installers for Linux and Raspberry Pi, and no source in any installer.**
  `Ninaivu-<version>-linux-amd64.sh` for a PC and `-arm64.sh` for a Raspberry
  Pi 4 or 5 with a 64-bit OS: one file, run with `sh`, no root needed, that
  carries its own relocatable Python (the machine needs none), every package
  for that architecture, and Ninaivu as bytecode. It makes a `ninaivu`
  command, a desktop entry and a systemd service pointed at the photographs
  folder, starts it, and upgrades in place. The Windows and macOS installers
  already carried their own Python; all three now ship Ninaivu and its
  extensions with the Python compiled away (`installers/strip_sources.py`) —
  the web files a browser needs stay as they are. The release workflow builds
  all of them on a tag and attaches them to the GitHub release. Published by
  Jagadeesh Rajendran.

- **Look younger, in one tap, with nothing redrawn.** A button with a strength
  slider at the top of the Skin panel, in the Photo Studio and in Sudar's
  retouch studio, for one person or everyone: smoother and more even skin,
  calmer shine, brighter under-eyes, a little of the skin's own colour back;
  grey covered, strands brought out, thin hair filled. It sets the existing
  sliders, so every one of them can still be changed afterwards, and a tool
  already set higher by hand is left alone. It has no face light and no tone
  in it, so it cannot lighten skin or turn its colour, and the engine's test
  holds it to that on a deep complexion. There is no age model in Ninaivu: the
  ones that exist redraw the face and lean towards lighter, Western features,
  which is the opposite of the promise these tools make.
- **Hair: added, not only thickened — three ways, checked on a real photograph.**
  On a portrait with dark hair in front of a dark background the hair finder
  declined, by design, and every Hair slider then did nothing; and nothing in
  Ninaivu could put hair where there was none. Now:
  - *Add hair, on this machine.* A third brush beside Add and Remove in the
    Hair panel of the Photo Studio and of Sudar's retouch studio: paint where
    there should be hair — a receding hairline, a thin crown — and it is drawn
    from the strands beside it. Each painted pixel takes the colour of its
    mirror image across the nearest edge of real hair, so the new hair runs on
    from the old with the same strands, colour and shine; an *Added hair* slider
    says how much shows, and the grown hair is hair for every other tool. No
    model is needed. Held by the engine's tests.
  - *Add hair, generative.* A new AI server purpose, *Paint and ask (inpaint)*
    — the photograph, a painted area and a request — and a Magic tool in Sudar
    that uses it: paint where the hair should be and the AI server draws this
    person's own hair there. Shown only when a workflow is assigned.
  - *A brush in Sudar's retouch studio* at all: it had none, only a note
    sending people to the Photo Studio. Add, Remove and Add hair, a brush size,
    a colour-following option and "Show what is selected"; a stroke that strays
    onto the face is kept off the skin by the skin and body maps.
  - *Hair the colour of its background is found with the background-removal
    model's help.* When colour cannot tell black hair from a dark wall and the
    household has downloaded Background removal (RMBG-1.4), its foreground
    says where the wall is and the colour decides the rest; the model is asked
    only for a face that needs it.
  - *Fuller hair, rebuilt.* A thin place is judged by its neighbourhood as well
    as the pixel — lighter than the dark strands, hair all round, strands
    crossing it — and gaps are brought most of the way down to the strands'
    tone with their texture kept. A smooth patch of shadowed skin, a stray dab
    or a lone pixel the maps missed no longer becomes a dark spot.
- **The Creative Studio, brought up to the rest of Sudar.** Photographs come
  from the library as well as from files (*Add from library*, with paging);
  a postcard, collage, selective-colour picture, versions sheet, recipe or
  calendar can be saved into the library like an edit, an administrator's at
  once and a family member's into the approval queue; the picture creations
  come in three shapes — landscape, square, and a 9:16 story; a collage has
  three layouts — grid, one large with the rest beside it, and Polaroid prints
  with their captions, each a little askew; and the postcard is a postcard,
  the photograph filling the card with the words on a band that darkens
  towards the foot. The browser test covers all of it.
- **Sudar's Enhance tools are always on the page, and Colourise works on this
  machine.** The *Enhance tools* card (Upscale, Restore faces, Colourise) was
  hidden whenever no model had been downloaded and no AI server workflow was
  assigned, so a household that had not set anything up never learned the
  tools existed; and Colourise had no local path at all, only a ComfyUI
  workflow. The card now shows every tool, greys out the ones that are not set
  up, and says under them which model each needs and who can add it. The
  capabilities route carries this as `enhance_tools`.
  - *Colourise on this machine* (`ninaivu/media/onnx_tools.py`): a DDColor
    ONNX model is shown the photograph's lightness as a grey square and
    answers with colour, which is laid under the photograph's own lightness at
    full size, so every edge and every grain is the original's. The catalogue
    cannot pin that model's bytes yet, so it is the one model placed by hand:
    `ddcolor.onnx` in the models folder's `onnx` subfolder, or wherever
    `NINAIVU_COLORIZE_MODEL` or the `colorize_model` setting points. Nothing
    leaves the machine.
  - *Revive old photo*, one tap when Restore faces and Colourise are both set
    up: the faces first, then colour for the whole print.
- **Every result Sudar makes can be saved into the library.** A generated
  preview, a cut-out, a blurred background, a colour pop, an upscaled or
  restored or colourised picture: each had only *Download*. Each now has
  *Save to library* beside it, on the same route as the slider edit, so an
  administrator's copy is published beside its source and a family member's
  waits in the administrator's queue of uploads awaiting approval. Object
  removal and Clothing colour gain *Apply to photo*, which puts their result
  on the canvas where the sliders, Save and Download already are.
- **Hair: Fuller hair, and hairstyles.** The skin-and-hair engine gains
  *Fuller hair*, which closes the light gaps where scalp shows between strands
  towards the hair's own tone, in proportion, leaving the glints and reaching
  nothing outside the hair map — in Sudar's retouch studio and the Photo
  Studio's Hair panel alike, with the engine's tests holding it to that. A new
  hairstyle (a bob, a fringe, curls, a braid, a bun, a beard, thicker hair) is
  drawn rather than adjusted, so Sudar offers ten of them as generative ideas
  when the Creative Studio extension or Gemini is on, and says so plainly when
  neither is; a request for one no longer lands in the retouch studio, which
  can only work on the hair that is there.
- **Clothing colour is back.** The brush-and-recolour studio was in the
  code with its tests and its Tamil, and nothing opened it. It is a Magic
  tool again, "make her sari red" opens it, and it knows a sari, a kurta, a
  veshti and a dupatta as well as a shirt.
- **The sliders people reach for first.** Sudar gains *Vibrance* (richer
  colour that leaves skin alone), *Clarity* and *Dehaze*, all from the shared
  engine; a *Story · 9:16* crop for stories and reels; an *HDR* look; a
  *Colour pop* background tool (the subject in colour, the rest in black and
  white); and a *Clear the haze* suggestion for a bright, flat scene. The
  built-in planner, the local language model and the Gemini planner speak the
  new words too ("dehaze, more vibrant and crop to 9:16"). *Improve colors*
  and *Auto enhance* now use vibrance rather than saturation. The slider that
  was labelled *Color tint* is *Saturation*, which is what it always did.
- **The guides, in both languages, brought up to date and rebuilt as PDFs.**
  The family guide said *Edit photo* opened Sudar; it opens the Photo Studio,
  which the guide never described. It now has its own section (light with the
  tone curve, colour with the mixer and Natural skin tone, detail, the ten
  looks, crop and export, and where a copy goes), and the Tamil pages carry
  everything the English ones gained since 0.1.0: the straightening that
  turns photographs by itself, Skin and hair, the Python install on Windows
  and Mac, and today's Sudar changes. Both PDFs are rebuilt from the pages.
- Reopening Sudar in the moment after closing it did nothing: the closed
  dialog was still in the page until its close event fired, and counted as
  open. Only an open one does now.

- **Real editing in the Photo Studio, on one engine shared with Sudar.** The
  Photo Studio did its sums on the numbers in the file rather than on light,
  and Sudar had a second, cruder engine of its own in which "saturation" meant
  something else. Both editors now hand one recipe to one engine
  (`ninaivu/static/js/studio/develop.mjs`, with the recipe and the looks in
  `recipe.mjs`), so a slider means the same thing wherever it is moved.
  - *Light that behaves like light.* Exposure and white balance are gains on
    linear light (40 on the exposure slider is one stop), and white balance
    changes the colour of a grey without changing its brightness. Positive tint
    is now magenta, as the slider's label always said.
  - *Shadows and highlights without halos.* Each part of the photograph is
    judged by its neighbourhood, through an edge-aware guided filter worked out
    once at low resolution, so a face in front of a bright window can be opened
    up without a pale ring round it, a grey sky above it, or its texture
    flattened; the lift is applied as a ratio, so the face keeps its colour.
    Whites, blacks, an S-curve contrast that holds black and white, and a new
    **Dehaze** (dark-channel) join them.
  - *A tone curve* over a live histogram — RGB and per channel, monotone, with
    points added by clicking and removed by dragging them off the square — and
    a histogram at the top of the Light panel.
  - *Colour in OKLab.* **Vibrance** and **Saturation** are separate sliders
    again; vibrance knows where brown skin of every complexion sits on the
    colour wheel and leaves it nearly alone. An eight-band **colour mixer**
    (hue, saturation, luminance), **black and white** whose tones come from the
    mixer's luminance sliders, and **split toning**.
  - *Detail sized to the real photograph.* Clarity (now also negative, to
    soften), sharpening on lightness only with radius and masking, luminance and
    colour noise reduction, film grain, and a vignette with midpoint and feather.
    A little dither before the last rounding keeps skies from banding.
  - *Looks for family photographs*, ten of them, shown as small pictures of the
    photograph being edited and applied with an amount slider on top of the
    person's own sliders: Natural, Festival, Golden hour, Soft portrait,
    Backlit rescue, Revive old print, Film, Monsoon, Classic and Warm black and
    white. The engine's tests hold every one of them to the promise about skin:
    none raises its lightness or drains its colour.
  - *Crop* gains flip across and flip upside down; *export* gains a size (full,
    3840, 2048 or 1080 pixels on the long edge), reduced in halving steps so
    fine patterns do not shimmer.
  - *24-megapixel photographs in strips.* The engine works a hundred rows at a
    time with only the neighbourhood each step needs, and the soften brush blurs
    only the painted rectangle: the old worker allocated about 400 MB of floating
    point for every blur at that size. Softening now also keeps every other
    adjustment, where it used to blend back towards the unedited photograph.
  - *Sudar* renders through the same engine, keeping its own names for
    adjustments (they are what Gemini and its suggestions speak) mapped onto the
    engine's. **Balance this photograph** (`ninaivu/media/enhance.py`) answers
    in the new vocabulary: exposure in stops, `vibrance` rather than
    `saturation`, and magenta for a green cast.
- **Edited copies keep what the camera wrote.** Saving an edit used to write a
  file with only its date, and a database row with only its folder and date, so
  the copy lost its camera, lens, exposure settings and place. The copy's EXIF
  now carries the source's make, model, lens, exposure, ISO, focal length,
  flash, white balance and the whole GPS block; orientation is set to 1 because
  the turn is already in the pixels, Software names the Photo Studio, and the
  maker note, thumbnails, serial numbers and owner name are left behind. The
  row copies camera, lens, ISO, aperture, shutter, focal length, coordinates,
  country and city. Both the administrator's direct save and a family member's
  save that waits for approval.
- **No more 404 for the Tamil font on Mac and Linux builds.** Every page named
  `fonts/NotoSansTamil.ttf`, which only the Windows build carries, so every
  other build asked for it and logged a 404 on every page. The stylesheet now
  names only the device's own Tamil font, and the faces that use the bundled
  file live in `css/tamil-font.css`, which the pages link only when the file
  is there; the share page does the same.
- The editing engines' Node tests now run with `pytest`
  (`tests/test_develop_engine.py`), so CI holds them too.

- **Skin and Hair, rebuilt for the people in a family photograph.** The two
  tools in Sudar's Photo Studio, and the AI studio's portrait dialog that
  duplicated them badly, are now one engine and one panel. The old ones
  selected only the largest face, with an ellipse that included the eyes and
  the lips, found no hair at all, and in the AI studio took everything the
  colour of skin for skin and everything else that was not too bright for
  hair — the wall behind a head as much as the head. What replaced them:
  - *Every face, each against its own skin.* The household's face detector
    finds every face; each is judged against a model of *its own* skin, so a
    fair face and a very dark one in one frame are not pushed towards the same
    colour. A strip of faces across the top of the panel chooses **Everyone**
    or one person; a setting chosen for one person is theirs alone.
  - *Only skin.* Eyes, brows, lips and teeth are left out, by where they are
    and how far they are from that person's skin. Grey and white brows and
    moustaches are found by position, not by being dark.
  - *Marks worn on purpose are never touched.* A bindi (red or black), kumkum,
    sindoor in a parting, and sacred ash or sandal paste across the forehead
    are found and protected from every smoothing, recolouring and blurring
    operation — byte for byte — and are kept out of every average, so their red
    cannot leak into the skin beside them.
  - *No seams.* Light is brought to the face, the ears and the neck as one
    piece, and follows the real edge of the person rather than an ellipse round
    them (which left a pale halo on the wall beside the jaw); a colour is turned
    on the neck and ears as well as the face, so there is no line at the jaw;
    smoothing stops at the face. Skin in shade — the far cheek of a face seen a
    little from the side — is skin.
  - *Nothing lightens skin.* There is no fairness, whitening or "porcelain"
    setting anywhere, and the old presets of those names are gone. **Face
    light** is an exposure change for a face that is in shadow: it is offered
    only when the whites of that person's own eyes say the face is dim — never
    from how dark the skin is, so a dark face in front of a bright wall is not
    offered a lift — and it lifts skin of every colour by the same number of
    stops, so a dark face stays as dark as it is.
  - *Tools from what a family photograph needs, measured on the household's own
    faces:* face light, **skin tone** (turn a colour cast back towards skin, by
    hue only), even out the light (one side brighter), calm the shine, even out
    the tone, brighten under-eyes, soften (blemishes, not pores; folds, lids and
    moles kept), richness; for hair and beard, strands and shine, cover grey,
    and colour — black, dark brown, brown, chestnut, henna, burgundy or any
    other. Hair that cannot be told from what is behind it is *declined*, not
    guessed, and painted in by hand.
  - **Improve faces** gives each person what stood out about them and only
    that, in one step of Undo.
  - **Natural skin tone** in the Colour panel turns the cast of a whole
    photograph back by judging the skin in it, only as far as the edge of what
    skin of any complexion looks like.
  - Painting by hand where the tools missed or erred (Add, Remove), and all
    painted areas now belong to the photograph, not the window: they go with
    the picture when it is cropped, turned or straightened, which they did not
    before.
  - The retouch works a face at a time, in CIE Lab, on a window of the picture,
    so its cost follows the faces and not the photograph's size. The faces are
    found by `POST /api/portrait/analyse` (which replaces
    `/api/asset/<id>/portrait-masks`): the picture the studio is showing goes
    to the household's own computer and four small maps and some numbers come
    back. Nothing is stored and nothing leaves the house.
  - *An optional face-parsing network* is used for where skin and hair are — at
    the places colour cannot tell, like black hair against a black wall — when
    its ONNX model is installed as `faceparse/face_parsing.onnx` in the AI
    models folder. It runs through OpenCV, so nothing new is needed to run it;
    every answer is checked against the face it is for and a face it gets wrong
    is done the built-in way. Nothing downloads it yet, and nothing needs it.
  - In Tamil throughout.
- **Straightening no longer waits for approval.** What the automatic survey
  finds after a scan is now turned straight away, as one batch that **Undo
  last straighten** puts back exactly. Only what that survey has just found is
  turned, so a batch somebody undid is not turned again by the next scan, and
  a survey started with the button still waits for review. A second switch on
  Review → Straighten (`straighten_auto_apply`, on by default) keeps the old
  behaviour.
- **The code review of 29 September**, fixed:
  - *Library.* A rescan or a re-tag no longer clears an explicit-content flag,
    tags or a caption set by hand. Face regrouping no longer overwrites a
    confirmed or rejected face. An interrupted search rebuild finishes at the
    next start. A delete that fails to record puts the files back.
  - *Sign-in and sharing.* First-time setup through a tunnel or reverse proxy
    asks for the setup code. Share-link passwords, screen unlock, password
    changes and the password asked before deleting are all rate-limited
    without races. Signing out of the console leaves the gallery signed in.
    A deleted profile's albums and phone backups no longer pass to the next
    profile made. File names in Tamil are kept.
  - *Mugil.* A new computer no longer replaces the index copy in Drive, and a
    restore from Drive no longer writes outside the libraries. Resumed uploads
    are checked against Drive's checksum. Google's rate limits pause the run
    instead of failing files.
  - *Server.* Restarting no longer replays `--admin` or `--rescan`. The
    Windows service runs as the installing user, not SYSTEM. A restart under a
    service, systemd or Docker is left to the supervisor. Network access can
    no longer be switched off inside a container. Uploads are checked for
    decompression bombs before they are read.
- `start.cmd` installs Python 3.12 for the current user when none is found.
- The Control Panel window is back beside the tray: **Start - Ninaivu Control
  Panel.vbs** on Windows, and **Ninaivu Control Panel** on a Mac. On a Mac,
  **Setup Ninaivu.command** installs Python 3.12 if needed and builds both
  apps; **Ninaivu.command** starts Ninaivu.

## 0.1.0 — 29 September 2026

The first cut of Ninaivu as a product, carried forward from Hearth 2.0.0 (with
the fixes of the 28 September 2026 code review) under a new name.

- The package, the settings, the environment variables (`NINAIVU_*`), the state
  directory (`~/.ninaivu`) and the mDNS name (`ninaivu.local`) all carry the new
  name. There is no upgrade path from a Hearth state directory in this release.
- The Cloud tab is **Mugil** and the photo editor is **Sudar**.
- Hearth's Windows, macOS and shell launchers are gone. Ninaivu installs
  from the Windows installer or the macOS disk image, or runs from
  `launcher/start.py`, Docker or the service examples under `installers/`.
- The household-specific documents and audits were not carried over; the
  guide is new, in English and Tamil, on the docs site and as two PDFs.
- Python 3.12 is the floor.
- **The product audit of 29 September**, fixed:
  - *First run.* Making the first administrator from any device but the
    server itself asks for the setup code on both ports — the console used
    to count as local by itself, so anyone at home could claim a new install
    through port 3000. The code is ten characters and guesses are limited.
    The console now answers on this computer only until *Open this console
    from other devices at home too* is ticked on the Server page. A new
    install no longer greets you with "1 thing went wrong".
  - *Privacy.* Mugil encrypts by default and uploads nothing until the key is
    made, so neither photographs nor the index copy with everybody's names
    go up in the clear; switching it off says so. The launcher no longer
    installs PyTorch and fetches a model at the first start — search by
    description is offered on the first day and in Extras. Only an
    administrator can send a photograph to an extension that goes outside
    the house, unless family members are allowed on Settings.
  - *Install.* Stop and Restart work in installed copies (the stop helper is
    in the package). `ninaivu backup`, `restore`, `list-backups` and
    `reroot` replace the `tools/` scripts an installed copy did not have.
    Environment values no longer undo choices made in the console at every
    restart, and the Docker `.env` holds only folders and ports. Linux
    without root gets port 8080, not a random one. The optional
    requirements no longer put a second OpenCV or ONNX Runtime over the
    first. The launcher checks for Python 3.12. The Windows firewall hint
    prints the commands instead of a script that was never shipped.
  - *Screens.* The keyboard help is in Tamil too; English dates follow the
    browser's English; a tap-to-enter profile says who can open it; PIN
    lockouts grow each time; the Import page's engine stamp moved to a
    tooltip; Tamil day headings stay on one line on a phone; the version is
    on Settings; folder hints no longer name the Hearth household's drives.
  - *Docs.* Every claim the audit found wrong is corrected, a list of
    everything Ninaivu sends out on its own is on Remote access, and
    third-party notices are in `docs/THIRD_PARTY_NOTICES.md`.
- **The language follows the person.** Choosing English or Tamil is saved
  on the profile and applied at sign-in on every device; the browser's own
  language only decides what a device shows before anyone has signed in.
  The lock screen now has the language switch the sign-in card has, so a
  locked screen in a language you cannot read is no longer a locked door
  with no handle.
- **Two kinds of computer.** Ninaivu works out at start whether this is a
  Basic machine (2 GB, no graphics processor) or a Full one (a GPU or Apple
  silicon), and `--ai auto` means the light engine on Basic and the image
  model on Full; the expensive passes take smaller defaults on Basic. The
  Performance page says which and why; `hardware_tier` overrides it. CI
  runs the suite as both: in a 2 GB memory cgroup, and on an Apple-silicon
  runner with the model stack installed.
- **The docs site.** `docs/site/` — Install, The first day, Family and
  roles, Backup, Remote access, AI, Troubleshooting, and the guide (the
  family app, the console), rewritten from the current screens — built
  with MkDocs Material and published to GitHub Pages on every push to
  `main` (`.github/workflows/docs.yml`). The older documents are under
  *More*; the Hearth-era `user-guide.html` and `handbook.html` are gone.
- **No request once the model is here.** `HF_HUB_OFFLINE` and
  `HF_HUB_DISABLE_TELEMETRY` are set for the process as soon as the image
  model's weights are known to be on disk, so "nothing leaves the machine"
  is literal for the model libraries too.
- **Installers.** `installers/windows/build.ps1` makes a Windows installer
  with pynsist (a private Python, Ninaivu, the wheels, both extensions; the
  tray in the Start menu and at sign-in) and the winget manifests;
  `installers/macos/build.sh` makes `Ninaivu.app` in a `.dmg` for Apple
  Silicon and Intel and the Homebrew cask. `release.yml` builds all of
  them on a version tag, signs and notarises when the secrets exist, and
  attaches them to the GitHub release with checksums.
- **A tray instead of a window.** `python -m ninaivu.desktop.tray` puts
  Ninaivu in the system tray or menu bar with one menu: running or not,
  open, start, stop, restart, check for an update, the log, the HTTPS
  certificate, start at sign-in. The Tk control panel with its graphs and
  log pane is gone; the console's Server page has both. Needs `pystray`
  (`requirements/requirements-desktop.txt`).
- **Creative Studio is an extension.** The diffusion-model editor and the
  ComfyUI AI server — `generative_editing.py`, `ai_server/`, the AI server
  page — moved out of the core into `extensions/creative-studio`, found
  through the same entry point as Gemini and off until switched on. The core
  asks it for the heavy end of Sudar through one object (`studio`); without
  it, Sudar still edits light, colour, crops and looks, and removes objects
  and upscales with the small models it carries. Background image jobs
  (`media/jobs.py`) stay in the core, since the local upscaler uses them.
- **All settings, in one place.** System → All settings shows every setting
  in six groups (Library, People, Backup, Remote access, AI, Advanced) with
  its meaning and its default, the ten a household changes first; each is
  editable there, checked before anything is written. `server/config.py`
  stays one flat dataclass — the grouping lives in
  `server/settings_groups.py`, and a test keeps every field in exactly one
  group with a `#:` comment above it.
- **Straightening looks by itself.** After every scan, the survey runs over
  what the scan indexed and puts what it finds on Review → Straighten for
  approval; a switch on that page (on by default) turns it off, leaving the
  button. It remembers how far it has looked, so a second pass — or the one
  after every scan — no longer puts the whole library through the model
  again, and it decodes each photograph only as large as it looks at it
  (about 40 ms instead of 280 ms on a 24 MP JPEG, before the model runs).
- **Import is the first Library page**, ahead of Library settings: a library
  usually begins with the drives.
- **Google Photos comes across whole.** Importing a Takeout export already
  took the dates from its JSON sidecars; now the location (often the only
  place it survives, since the export strips it from many files) and the
  description typed under a photograph go into the index too, and the
  albums come back: once the archive is in the library, the Import page
  offers to make every album folder it found as an album, from the copies
  the import kept, without reading the export a second time.
- **The first day.** Right after the administrator is made, the console
  walks through the five things a new library needs — the folder, the
  household, what the scan works out by itself, a copy outside the house,
  the address for the phones — each step skippable, each using the page's
  own routes. It opens once; an established library never sees it.
- **Remote access is a choice, not an assumption.** Server → Away from home
  picks Tailscale, WireGuard (with its subnets), a Cloudflare Tunnel, the
  household's own reverse proxy, or nothing; each says what it still needs.
  Which addresses count as away from home, which are listed for the
  household, and whose certificate is served all follow the choice. The
  default works out Tailscale by itself, as before.
- **An update check.** Once a day Ninaivu asks GitHub's releases page whether
  a newer version is out — one plain request with nothing about this computer
  in it — and the Server page says so with a link. A switch there turns it off.
- **The console says only what is true on this machine.** Each AI switch
  shows the model it needs and whether it is installed, with a link to it;
  the search box promises "last summer", which a calendar reads, and not a
  place name until place names are on; every Overview card opens the page
  behind its number; Live Photos and On This Day appear in the family sidebar
  only once there is something behind them.
- **Ninaivu's own mark**: a roof over a photograph, drawn in code
  (`tools/generate_icons.py`), in every size and splash screen.
- **A tour of the screens** (`docs/screens.md`): every page pictured from a
  generated sample library, with what it is for. The Overview puts "Needs
  you" — the queues, counted — above the numbers, and the safety checks
  point at the Health page they are about.
- **A tidy root.** `start.cmd` is the one file at the root besides what Git,
  GitHub and pip need there. The launcher is `launcher/start.py` (with
  `start.sh` beside it), the pins are under `requirements/`, and the
  changelog, roadmap, contributing and security notes are under `docs/`.
- **The console, arranged by what each page is for.** Every switch sits on
  the page of the thing it governs: the rules for everyone (who may browse
  without signing in, what is screened, how far back each role sees) open the
  Visibility page; indexing is on Library settings; the AI passes (places,
  text, faces, video moments) are on AI models beside the models they use;
  System → Settings keeps this home's name, the extensions and what is
  installed. Restoring from the cloud copy has its own page under Backup &
  health, apart from the everyday Mugil page. Library comes straight after
  Home in the sidebar, with Import as its first page.
- **Extensions.** `ninaivu/extensions.py` finds extension packages through the
  `ninaivu.extensions` entry point; the console lists them under AI models →
  Extensions with what each sends off the machine, and every one is off until
  an administrator turns it on. **Gemini is the first**, moved out of the core
  into `extensions/gemini/`. Sudar's generate route no longer falls back to
  Gemini when no local model is installed: a request that names no provider
  stays on this machine.
