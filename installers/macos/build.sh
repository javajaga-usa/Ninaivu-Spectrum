#!/usr/bin/env bash
# Build Ninaivu for the Mac, portable: one folder, in a .zip, for Apple silicon.
#
#   bash installers/macos/build.sh            on an Apple-silicon Mac
#
# Makes installers/macos/build/Ninaivu-<version>-macos-arm64-portable.zip,
# which unpacks to one folder holding Ninaivu.app, a README and a hidden
# `.ninaivu-portable` file. The app is a plain bundle: a private, relocatable
# Python (a python-build-standalone "install_only" build — a venv would not
# do: it keeps the standard library in the Python it was made from, and links
# that Python's framework by an absolute path, so it runs only on the build
# machine) with Ninaivu and its wheels installed into it, a launcher
# (launcher.sh) that opens the Control Panel, and — when a Swift compiler is
# there to compile it — the App Intents (ninaivu_intents.swift) that Shortcuts
# and Siri ask of the running app, compiled into the app's main executable.
# Beside `.ninaivu-portable` the launcher keeps everything in the folder
# (data/, logs/); dragged on its own into Applications, the app keeps its
# files in Application Support, as an installed app does. Nothing is
# downloaded when it runs.
#
# Signing and notarising happen when these are set (the release workflow
# sets them from secrets); otherwise the build is unsigned and says so, and
# Gatekeeper will refuse it on another Mac until it is allowed in System
# Settings. A release is signed only when the repository has the secrets; its
# notes say which.
#
#   NINAIVU_MAC_SIGN_IDENTITY    "Developer ID Application: Name (TEAMID)"
#   NINAIVU_NOTARY_PROFILE       a `xcrun notarytool store-credentials` profile
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
version=$(python3 -c "import re,pathlib;print(re.search(r'__version__\s*=\s*\"([^\"]+)\"', pathlib.Path('$root/ninaivu/__init__.py').read_text()).group(1))")
arch=$(uname -m)
echo "Ninaivu $version ($arch)"

build="$here/build"
app="$build/Ninaivu.app"
rm -rf "$build"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"

# 1. A private, relocatable Python with everything installed.
#    The one installers/python-version.txt names, the same build the Windows
#    and Linux downloads carry (PBS_PYTHON and PBS_RELEASE override it for a
#    trial; https://github.com/astral-sh/python-build-standalone/releases).
pin() { sed -nE "s/^$1=([^[:space:]]+).*/\1/p" "$root/installers/python-version.txt"; }
pbs_python=${PBS_PYTHON:-$(pin PBS_PYTHON)}
pbs_release=${PBS_RELEASE:-$(pin PBS_RELEASE)}
case "$arch" in
    arm64) triple=aarch64-apple-darwin ;;
    *) echo "build this on an Apple-silicon Mac (this one is $arch)" >&2; exit 1 ;;
esac
tarball="cpython-${pbs_python}+${pbs_release}-${triple}-install_only.tar.gz"
# GitHub's release downloads now and then answer 500 for a moment; try again
# rather than fail the build. The digest check below still decides.
curl -fsSL --retry 5 --retry-delay 5 --retry-all-errors -o "$build/$tarball" \
    "https://github.com/astral-sh/python-build-standalone/releases/download/${pbs_release}/${tarball}"
# Checked against the digest pinned in the repository, not only HTTPS: the
# release could be replaced, and every installer would carry what it held.
sums="$root/installers/python-build-standalone.sha256"
want=$(awk -v name="$tarball" '$2 == name { print $1 }' "$sums")
if [ -z "$want" ]; then
    echo "no pinned SHA-256 for $tarball in $sums; add it from the release's SHA256SUMS" >&2
    exit 1
fi
got=$(shasum -a 256 "$build/$tarball" | cut -d' ' -f1)
if [ "$got" != "$want" ]; then
    echo "$tarball does not match its pinned SHA-256 (got $got)" >&2
    rm -f "$build/$tarball"
    exit 1
fi
tar -xzf "$build/$tarball" -C "$app/Contents/Resources"      # unpacks to ./python
rm "$build/$tarball"
py="$app/Contents/Resources/python/bin/python3"
"$py" -m pip install --quiet --upgrade -c "$root/requirements/build-tools.txt" pip wheel
# Ninaivu and the extensions as wheels, with the source compiled away
# (installers/strip_sources.py), then installed from those wheels.
wheels="$build/wheels"
mkdir -p "$wheels"
"$py" -m pip wheel --quiet --wheel-dir "$wheels" --no-deps "$root" "$root/extensions/gemini" "$root/extensions/creative-studio"
"$py" "$root/installers/strip_sources.py" "$wheels"/ninaivu*.whl
# The versions the tests ran with (constraints-tested.txt), not whatever the
# index serves on the day. Fetched as wheels first and installed from those
# files only, so the list below names, by SHA-256, exactly what went in.
deps="$build/deps"
rm -rf "$deps"
mkdir -p "$deps"
"$py" -m pip wheel --quiet --wheel-dir "$deps" \
    -r "$root/requirements/requirements.txt" -r "$root/requirements/requirements-desktop.txt" \
    -c "$root/requirements/constraints-tested.txt"
# The oldest macOS the zip says it runs on (README-PORTABLE.txt). pip takes
# the newest wheel the build machine can load, so a newer runner could put
# in one that will not load on an older Mac, and nothing would say so: 3.4.0
# already said "macOS 12" with a numpy that needs 14. A wheel for a newer
# macOS than this stops the build.
oldest_macos=14
too_new=""
for wheel in "$deps"/*.whl; do
    name=$(basename "$wheel")
    # A pure-Python wheel names no macOS: grep finds nothing, and under
    # pipefail that would end the build.
    needs=$(printf '%s\n' "$name" | { grep -oE 'macosx_[0-9]+' || true; } | cut -d_ -f2 | sort -n | head -n 1)
    if [ -n "$needs" ] && [ "$needs" -gt "$oldest_macos" ]; then
        too_new="$too_new $name"
    fi
done
if [ -n "$too_new" ]; then
    echo "these wheels need a macOS newer than $oldest_macos, which the zip says it runs on:$too_new" >&2
    exit 1
fi
"$py" -m pip install --quiet --no-index --find-links "$deps" \
    -r "$root/requirements/requirements.txt" -r "$root/requirements/requirements-desktop.txt" \
    -c "$root/requirements/constraints-tested.txt"
"$py" -m pip install --quiet --no-deps --no-index --find-links "$wheels" ninaivu ninaivu-gemini ninaivu-creative-studio
# What went in, each wheel with its SHA-256, as the Windows and Linux builds
# list theirs: attached to the release beside the disk image. A `pip freeze`
# here named versions only, while the release notes said "with hashes".
(cd "$deps" && shasum -a 256 -- *.whl; cd "$wheels" && shasum -a 256 -- *.whl) \
    | sort -k2 > "$build/Ninaivu-$version-macos-$arch-portable-packages.txt"
rm -rf "$wheels" "$deps"
find "$app/Contents/Resources/python" -name "__pycache__" -type d -prune -exec rm -rf {} +

# FriBiDi, which Pillow's raqm needs to lay out Tamil and its wheel does not
# carry (ninaivu/utils/fribidi.py). Homebrew's build: it links only the
# system's own library. Made for the macOS the build runs on, so an older
# macOS leaves Tamil out of books as before.
brew list fribidi >/dev/null 2>&1 || brew install --quiet fribidi
fribidi="$app/Contents/Resources/python/lib/libfribidi.dylib"
cp "$(brew --prefix fribidi)/lib/libfribidi.0.dylib" "$fribidi"
chmod 0644 "$fribidi"
install_name_tool -id "@rpath/libfribidi.dylib" "$fribidi"
if otool -L "$fribidi" | tail -n +2 | grep -v -e "@rpath/libfribidi" -e "^[[:space:]]*/usr/lib/" -e "^[[:space:]]*/System/"; then
    echo "libfribidi links a library the app does not carry" >&2
    exit 1
fi
codesign --force --sign - "$fribidi"            # Apple silicon loads nothing unsigned
(cd / && "$py" -B -c "import ninaivu; from PIL import features; raise SystemExit(0 if features.check('raqm') else 1)") \
    || { echo "Pillow does not find the bundled FriBiDi, so Tamil would be left out of books" >&2; exit 1; }

# ffmpeg and ffprobe, the pinned builds the console's Extras page would fetch,
# so videos have posters and play from the first start (components.bundled_tools_dir).
"$py" -B "$root/tools/bundle_ffmpeg.py" "$app/Contents/Resources/tools/ffmpeg" --machine darwin-arm64

# 2. The launcher: the Control Panel, with its files in the portable folder,
#    or under Application Support when the app is on its own (launcher.sh).
#    The tray is beside it, for `--tray` or the panel's own menu.
install -m 0755 "$here/launcher.sh" "$app/Contents/MacOS/ninaivu"
# Where a translocated copy came from (launcher.sh asks it, with this Python).
install -m 0644 "$here/original_path.py" "$app/Contents/Resources/original_path.py"
"$py" -c "import tkinter" || { echo "the bundled Python has no Tk; the Control Panel needs it" >&2; exit 1; }

# 2b. The App Intents (ninaivu_intents.swift): "Back up now", "Show this day
#     last year" and "Ask Ninaivu" for Shortcuts and Siri, compiled into the
#     app's main executable in place of the shell launcher, when a Swift
#     compiler is here. The executable forwards its command line (--where,
#     --bring, --go-back) to the launcher, kept beside it as
#     ninaivu-launcher, so the tools that drive the launcher keep working.
#     Without a compiler the shell script stays the executable, as it always
#     was, and the app simply has no intents: nothing breaks either way.
sn="$(command -v swiftc 2>/dev/null || true)"
[ -n "$sn" ] || sn="$(xcrun --find swiftc 2>/dev/null || true)"
[ -n "$sn" ] || sn="/Library/Developer/CommandLineTools/usr/bin/swiftc"
if [ -x "$sn" ]; then
    sdk=""
    case "$sn" in
        *CommandLineTools*)
            tools_sdk="${sn%/usr/bin/swiftc}/SDKs/MacOSX.sdk"
            [ -d "$tools_sdk" ] && sdk="-sdk $tools_sdk" ;;
    esac
    # The constant values the compiler gathers are what Apple's metadata tool
    # reads to tell Siri and Shortcuts about the intents and their phrases;
    # without the tool (it comes with Xcode, not the Command Line Tools) the
    # intents still run but Siri does not know of them.
    printf '%s' '["AppIntent","EntityQuery","AppEntity","TransientEntity","AppEnum","AppShortcutProviding","AppShortcutsProvider","AnyResolverProviding","AppIntentsPackage","DynamicOptionsProvider"]' \
        > "$build/intent-protocols.json"
    # shellcheck disable=SC2086
    if "$sn" -O -wmo -parse-as-library -target arm64-apple-macos14.0 $sdk \
            -module-name Ninaivu \
            -emit-const-values-path "$build/ninaivu.swiftconstvalues" \
            -Xfrontend -const-gather-protocols-file -Xfrontend "$build/intent-protocols.json" \
            "$here/ninaivu_intents.swift" -o "$app/Contents/MacOS/ninaivu" \
            2>"$build/intents-compile.log"; then
        install -m 0755 "$here/launcher.sh" "$app/Contents/MacOS/ninaivu-launcher"
        echo "the App Intents are compiled into the app's executable"
        meta="$(xcrun --find appintentsmetadataprocessor 2>/dev/null || true)"
        if [ -n "$meta" ]; then
            echo "$here/ninaivu_intents.swift" > "$build/intent-sources.txt"
            echo "$build/ninaivu.swiftconstvalues" > "$build/intent-consts.txt"
            toolchain="$(cd "$(dirname "$meta")/../.." && pwd)"
            if "$meta" --output "$app/Contents/Resources" --toolchain-dir "$toolchain" \
                    --module-name Ninaivu --sdk-root "$(xcrun --show-sdk-path)" \
                    --xcode-version "$(xcodebuild -version 2>/dev/null | awk '/Build version/ {print $3}')" \
                    --platform-family macOS --deployment-target 14.0 \
                    --target-triple arm64-apple-macos14.0 \
                    --source-file-list "$build/intent-sources.txt" \
                    --swift-const-vals-list "$build/intent-consts.txt" \
                    --binary-file "$app/Contents/MacOS/ninaivu" \
                    >"$build/intents-metadata.log" 2>&1 \
                    && [ -f "$app/Contents/Resources/Metadata.appintents/extract.actionsdata" ]; then
                echo "Siri and Shortcuts are told of the App Intents (Metadata.appintents)"
            else
                echo "warning: the App Intents metadata was not made; Siri will not list them: $(tail -1 "$build/intents-metadata.log")" >&2
            fi
        else
            echo "warning: no App Intents metadata tool (it comes with Xcode); Siri will not list the intents" >&2
        fi
    else
        echo "warning: the App Intents did not compile; the app ships without them: $(head -1 "$build/intents-compile.log")" >&2
    fi
else
    echo "warning: no Swift compiler (xcode-select --install puts one here); the app ships without its App Intents" >&2
fi

# 3. The icon and the plist.
if ! iconutil -c icns "$here/ninaivu.iconset" -o "$app/Contents/Resources/ninaivu.icns"; then
    python3 "$root/installers/macos/pack_icon.py" "$root/installers/macos/ninaivu.iconset" "$app/Contents/Resources/ninaivu.icns"
fi
cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Ninaivu</string>
  <key>CFBundleDisplayName</key><string>Ninaivu</string>
  <key>CFBundleIdentifier</key><string>org.ninaivu.app</string>
  <key>CFBundleVersion</key><string>$version</string>
  <key>CFBundleShortVersionString</key><string>$version</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>ninaivu</string>
  <key>CFBundleIconFile</key><string>ninaivu</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSUIElement</key><false/>
  <key>NSHumanReadableCopyright</key><string>Jagadeesh Rajendran · MIT licence</string>
  <key>NSLocalNetworkUsageDescription</key><string>Ninaivu answers to phones and tablets on the home network.</string>
  <key>NSDocumentsFolderUsageDescription</key><string>Ninaivu shows the family the photographs and videos in the library folders you choose, and keeps its own files in its folder.</string>
  <key>NSDesktopFolderUsageDescription</key><string>Ninaivu shows the family the photographs and videos in the library folders you choose.</string>
  <key>NSDownloadsFolderUsageDescription</key><string>Ninaivu shows the family the photographs and videos in the library folders you choose.</string>
  <key>NSRemovableVolumesUsageDescription</key><string>Ninaivu shows the family the photographs and videos on the drive that holds your library.</string>
  <key>NSPhotoLibraryUsageDescription</key><string>Ninaivu copies the photographs and videos in your Apple Photos library into the family library, with their albums and favourites, when you ask it to.</string>
  <key>NSNetworkVolumesUsageDescription</key><string>Ninaivu shows the family the photographs and videos in a library kept on a network drive.</string>
</dict></plist>
PLIST

# 3b. Every module compiled now, so the app never writes into itself: Python
#    would otherwise put a __pycache__ beside each module it imports, inside
#    Ninaivu.app, on the first start, and a signed app that has changed is
#    no longer the app Apple notarised. The launcher sets
#    PYTHONDONTWRITEBYTECODE as well. unchecked-hash: the caches stay good
#    whatever the unzip does to the files' times.
"$py" -m compileall -q -j 0 --invalidation-mode unchecked-hash "$app/Contents/Resources/python/lib" >/dev/null \
    || echo "warning: some modules did not compile; they are read from source each start" >&2

# 4. Sign — every Mach-O inside, then the bundle — and notarise.
if [ -n "${NINAIVU_MAC_SIGN_IDENTITY:-}" ]; then
    # Every Mach-O inside first — a failure here is a failed release, not
    # something to hide: notarisation would refuse the app anyway.
    find "$app/Contents/Resources/python" "$app/Contents/Resources/tools" -type f \( -name "*.so" -o -name "*.dylib" -o -perm +111 \) \
        -print0 | while IFS= read -r -d '' file; do
            if file -b "$file" | grep -q Mach-O; then
                codesign --force --options runtime --timestamp --sign "$NINAIVU_MAC_SIGN_IDENTITY" \
                    --entitlements "$here/entitlements.plist" "$file"
            fi
        done
    codesign --force --deep --options runtime --timestamp --sign "$NINAIVU_MAC_SIGN_IDENTITY" \
        --entitlements "$here/entitlements.plist" "$app"
    codesign --verify --deep --strict "$app"
else
    echo "warning: unsigned app; set NINAIVU_MAC_SIGN_IDENTITY for a release" >&2
fi

# 5. The portable folder, zipped. ditto keeps what a Mac app needs and a
#    plain zip loses: the bundle's symbolic links, its permissions and the
#    signature's extended attributes.
name="Ninaivu-$version-macos-$arch-portable"
stage="$build/$name"
rm -rf "$stage"
mkdir -p "$stage"
ditto "$app" "$stage/Ninaivu.app"
cp "$here/portable/README-PORTABLE.txt" "$stage/README-PORTABLE.txt"
printf 'This folder is a portable Ninaivu: Ninaivu.app keeps its data here.\n' > "$stage/.ninaivu-portable"
top=$(cd "$stage" && ls -A | sort | tr '\n' ',')
if [ "$top" != ".ninaivu-portable,Ninaivu.app,README-PORTABLE.txt," ]; then
    echo "the portable folder holds '$top' at its top" >&2
    exit 1
fi
"$stage/Ninaivu.app/Contents/MacOS/ninaivu" --where | grep -q "NINAIVU_STATE_DIR=$stage/data" \
    || { echo "the launcher does not see the portable folder" >&2; exit 1; }
rm -rf "$stage/data" "$stage/logs"                  # made by --where; made again on first open
zip="$build/$name.zip"
rm -f "$zip"
(cd "$build" && ditto -c -k --sequesterRsrc --keepParent "$name" "$zip")

if [ -n "${NINAIVU_MAC_SIGN_IDENTITY:-}" ] && [ -n "${NINAIVU_NOTARY_PROFILE:-}" ]; then
    # Notarised as the zip (a zip cannot be signed or stapled itself); the
    # ticket is stapled to the app and the zip made again around it, so it
    # opens without asking Apple when it is offline.
    xcrun notarytool submit "$zip" --keychain-profile "$NINAIVU_NOTARY_PROFILE" \
        ${NINAIVU_NOTARY_KEYCHAIN:+--keychain "$NINAIVU_NOTARY_KEYCHAIN"} --wait
    xcrun stapler staple "$stage/Ninaivu.app"
    # What a Mac that downloads it will decide: Gatekeeper must take it as a
    # notarised Developer ID app, with the ticket stapled to it.
    xcrun stapler validate "$stage/Ninaivu.app"
    spctl --assess --type execute --verbose=2 "$stage/Ninaivu.app" 2>&1 | tee "$build/gatekeeper.txt"
    grep -q "source=Notarized Developer ID" "$build/gatekeeper.txt" \
        || { echo "Gatekeeper does not take Ninaivu.app as notarised" >&2; exit 1; }
    rm -f "$build/gatekeeper.txt"
    rm -f "$zip"
    (cd "$build" && ditto -c -k --sequesterRsrc --keepParent "$name" "$zip")
fi
rm -rf "$stage"

hash=$(shasum -a 256 "$zip" | cut -d' ' -f1)
echo "$zip"
echo "SHA256 $hash"
