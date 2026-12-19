// Ninaivu's App Intents: what Shortcuts and Siri ask of the family's
// photographs.
//
// installers/macos/build.sh compiles this into Ninaivu.app's main executable,
// in place of the shell launcher, when a Swift compiler is there to do it.
// The intents declared here are what a Shortcut or Siri can ask of a running
// Ninaivu:
//
//   * "Back up now"             — make one backup immediately.
//   * "Show this day last year" — how many photographs a day a year ago held.
//   * "Ask Ninaivu"             — a question about the photographs, answered.
//
// Each one proves itself the way the app's own stop button does (the token
// from the run file in the state directory, written readable only by the
// account Ninaivu runs as) and posts it to the loopback API, which answers
// from ninaivu/api/intents_api.py. Nothing leaves the computer.
//
// The same executable is what opening Ninaivu from Finder runs. Given command
// line arguments (--where, --bring, --go-back) it forwards them to the shell
// launcher untouched, so the tools that drive the launcher keep working;
// opened as an app, it starts the launcher and stays alive to answer the
// intents, and goes when the Control Panel goes.

import AppIntents
import CoreSpotlight
import Foundation
import Photos
import UniformTypeIdentifiers

// ---------------------------------------------------------------------------
// Talking to the running Ninaivu
// ---------------------------------------------------------------------------

enum NinaivuServer {

    /// The run file is not there, or cannot be read: Ninaivu is not running,
    /// or this account cannot read what it wrote.
    struct NotRunning: Error, CustomStringConvertible {
        let description = "Ninaivu is not running on this Mac."
    }

    /// The server answered, and the answer was not an acceptance.
    struct Answered: Error, CustomStringConvertible {
        let description: String
    }

    /// The run file's record of where Ninaivu answers.
    struct Record {
        let scheme: String
        let ports: [Int]
        let token: String
    }

    /// Where Ninaivu keeps its state, found the way the Python finds it
    /// (ninaivu/server/stop.py): the environment's state directory, or the
    /// portable folder beside the app, or ~/.ninaivu.
    static func stateDir() -> URL {
        let env = ProcessInfo.processInfo.environment
        if let named = env["NINAIVU_STATE_DIR"], !named.isEmpty {
            return URL(fileURLWithPath: (named as NSString).expandingTildeInPath,
                      isDirectory: true)
        }
        let folder = Bundle.main.bundleURL.deletingLastPathComponent()
        if FileManager.default.fileExists(
                atPath: folder.appendingPathComponent(".ninaivu-portable").path) {
            return folder.appendingPathComponent("data", isDirectory: true)
        }
        if let xdg = env["XDG_DATA_HOME"], !xdg.isEmpty {
            return URL(fileURLWithPath: xdg, isDirectory: true)
                .appendingPathComponent("ninaivu", isDirectory: true)
        }
        return FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent(".ninaivu", isDirectory: true)
    }

    static func record() throws -> Record {
        let url = stateDir().appendingPathComponent("ninaivu.run")
        guard let data = FileManager.default.contents(atPath: url.path),
              let all = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let token = all["token"] as? String, !token.isEmpty else {
            throw NotRunning()
        }
        var ports: [Int] = []
        for key in ["admin_port", "port"] {
            if let value = all[key] as? Int, value > 0, !ports.contains(value) {
                ports.append(value)
            }
        }
        guard !ports.isEmpty else { throw NotRunning() }
        return Record(scheme: all["scheme"] as? String ?? "http",
                      ports: ports, token: token)
    }

    /// Posts to the running server's loopback port and answers with its JSON.
    /// The token travels in the body, as the shutdown endpoint takes it; the
    /// comparison there is the whole of the check. The ports are tried in the
    /// run file's order, and the other scheme when the first does not answer,
    /// the way the Python's stop client does.
    static func post(_ path: String, body: [String: Any] = [:],
                     timeout: TimeInterval = 30) async throws -> [String: Any] {
        let record = try record()
        let other = record.scheme == "https" ? "http" : "https"
        var lastError: Error = NotRunning()
        for port in record.ports {
            for scheme in [record.scheme, other] {
                do {
                    return try await ask(scheme: scheme, port: port, path: path,
                                         body: body, token: record.token, timeout: timeout)
                } catch let error as Answered {
                    // The server answered, and not with an acceptance: its
                    // words are the answer, whoever answered.
                    throw error
                } catch {
                    lastError = error
                }
            }
        }
        throw lastError
    }

    private static func ask(scheme: String, port: Int, path: String,
                            body: [String: Any], token: String,
                            timeout: TimeInterval) async throws -> [String: Any] {
        var components = URLComponents()
        components.scheme = scheme
        components.host = "127.0.0.1"
        components.port = port
        components.path = path
        guard let url = components.url else { throw NotRunning() }

        var payload = body
        payload["token"] = token
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.timeoutInterval = timeout
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONSerialization.data(withJSONObject: payload)

        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else { throw NotRunning() }
        let all = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] ?? [:]
        if http.statusCode == 404 {
            // Not found: the run file is stale, or the server that answered
            // does not know these routes. Either way, nothing here is answered.
            throw NotRunning()
        }
        guard http.statusCode == 200 else {
            throw Answered(description: all["error"] as? String
                           ?? "Ninaivu answered with a problem.")
        }
        return all
    }

    /// The server may answer over https with a certificate of its own (the CA
    /// in the state folder, tls/ninaivu-ca.crt). The request goes to
    /// 127.0.0.1 only, and the token from the run file is the whole of the
    /// proof, so the loopback answer is taken as it comes — the way the
    /// Python's stop client falls back to unverified when there is no CA.
    private static let session: URLSession = {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 60
        configuration.timeoutIntervalForResource = 120
        return URLSession(configuration: configuration,
                          delegate: LoopbackTrust(), delegateQueue: nil)
    }()

    /// The words an error gets in a dialog: the server's own where it has
    /// some, and "not running" where the run file is not there to read.
    static func words(_ error: Error) -> String {
        if let answered = error as? Answered { return answered.description }
        if error is NotRunning { return (error as! NotRunning).description }
        return "Ninaivu could not be reached."
    }
}

final class LoopbackTrust: NSObject, URLSessionDelegate {
    func urlSession(_ session: URLSession,
                    didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping (URLSession.AuthChallengeDisposition,
                                                 URLCredential?) -> Void) {
        let space = challenge.protectionSpace
        guard space.host == "127.0.0.1" || space.host == "localhost",
              let trust = space.serverTrust else {
            completionHandler(.performDefaultHandling, nil)
            return
        }
        completionHandler(.useCredential, URLCredential(trust: trust))
    }
}

// ---------------------------------------------------------------------------
// What Shortcuts and Siri ask
// ---------------------------------------------------------------------------

struct BackUpNow: AppIntent {
    static let title: LocalizedStringResource = "Back up now"
    static let description = IntentDescription(
        "Make a backup of the family's photographs now, instead of waiting for the schedule.")
    static let openAppWhenRun = false

    func perform() async throws -> some IntentResult & ProvidesDialog {
        do {
            _ = try await NinaivuServer.post("/api/admin/intents/backup", timeout: 300)
            return .result(dialog: IntentDialog(stringLiteral: "A backup has been made."))
        } catch {
            return .result(dialog: IntentDialog(stringLiteral: NinaivuServer.words(error)))
        }
    }
}

struct ShowThisDayLastYear: AppIntent {
    static let title: LocalizedStringResource = "Show this day last year"
    static let description = IntentDescription(
        "How many photographs were taken on this day a year ago.")
    static let openAppWhenRun = false

    func perform() async throws -> some IntentResult & ProvidesDialog {
        do {
            let answer = try await NinaivuServer.post("/api/admin/intents/day", timeout: 30)
            let count = answer["count"] as? Int ?? 0
            let when = Self.writeOut(answer["date"] as? String ?? "")
            if count == 0 {
                return .result(dialog: IntentDialog(
                    stringLiteral: "There are no photographs from \(when)."))
            }
            if count == 1 {
                return .result(dialog: IntentDialog(
                    stringLiteral: "Ninaivu has one photograph from \(when)."))
            }
            return .result(dialog: IntentDialog(
                stringLiteral: "Ninaivu has \(count) photographs from \(when)."))
        } catch {
            return .result(dialog: IntentDialog(stringLiteral: NinaivuServer.words(error)))
        }
    }

    /// "2025-12-19" as the day a person would say it, in this Mac's locale.
    static func writeOut(_ day: String) -> String {
        let reader = DateFormatter()
        reader.dateFormat = "yyyy-MM-dd"
        reader.locale = Locale(identifier: "en_US_POSIX")
        guard let date = reader.date(from: day) else { return day }
        let writer = DateFormatter()
        writer.dateStyle = .medium
        writer.timeStyle = .none
        return writer.string(from: date)
    }
}

struct AskNinaivu: AppIntent {
    static let title: LocalizedStringResource = "Ask Ninaivu"
    static let description = IntentDescription(
        "Ask a question about the family's photographs; Ninaivu answers on this Mac.")

    @Parameter(title: "Question")
    var question: String

    func perform() async throws -> some IntentResult & ProvidesDialog {
        let asked = question.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !asked.isEmpty else {
            return .result(dialog: IntentDialog(
                stringLiteral: "Ask Ninaivu a question about the photographs first."))
        }
        do {
            let answer = try await NinaivuServer.post("/api/admin/intents/ask",
                                                      body: ["question": asked], timeout: 300)
            let text = answer["text"] as? String ?? ""
            return .result(dialog: IntentDialog(
                stringLiteral: text.isEmpty ? "Ninaivu had nothing to say." : text))
        } catch {
            return .result(dialog: IntentDialog(stringLiteral: NinaivuServer.words(error)))
        }
    }
}

// ---------------------------------------------------------------------------
// Opening Ninaivu
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// What Siri hears: the phrases need no setting up, and every one says the
// app's own name, Ninaivu.
// ---------------------------------------------------------------------------

struct NinaivuShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: BackUpNow(),
                    phrases: ["Back up \(.applicationName)",
                              "Make a \(.applicationName) backup",
                              "\(.applicationName) backup"],
                    shortTitle: "Back up now",
                    systemImageName: "externaldrive.badge.timemachine")
        AppShortcut(intent: ShowThisDayLastYear(),
                    phrases: ["\(.applicationName) memories",
                              "Show this day last year in \(.applicationName)",
                              "What happened this day last year in \(.applicationName)"],
                    shortTitle: "This day last year",
                    systemImageName: "calendar")
        AppShortcut(intent: AskNinaivu(),
                    phrases: ["Ask \(.applicationName)",
                              "Ask \(.applicationName) a question"],
                    shortTitle: "Ask Ninaivu",
                    systemImageName: "questionmark.bubble")
    }
}

@main
enum NinaivuMain {
    static func main() {
        let arguments = Array(CommandLine.arguments.dropFirst())
        if arguments.count == 2, arguments[0] == "--spotlight" {
            // The photographs Ninaivu gives Spotlight (runtime/spotlight.py):
            // done here because Spotlight files an item under the app that
            // gave it, and this executable is the app.
            exit(Spotlight.run(URL(fileURLWithPath: arguments[1])))
        }
        if arguments.count == 3, arguments[0] == "--photos-import" {
            // Apple Photos copied into the library (runtime/apple_photos.py):
            // here because the Photos permission belongs to the app.
            exit(PhotosImport.run(into: URL(fileURLWithPath: arguments[1], isDirectory: true),
                                  record: URL(fileURLWithPath: arguments[2])))
        }
        if !arguments.isEmpty {
            // From Terminal, or from one of the tools that drive the launcher
            // (--where, --bring, --go-back): forwarded untouched, standard
            // streams and all, and the launcher's exit status is this one's.
            exit(runLauncher(arguments))
        }
        // Opened like an app: the Control Panel opens as it always has, and
        // this process stays alive to answer Shortcuts and Siri. When the
        // Control Panel is stopped, so is this: what the user closed is
        // Ninaivu, and nothing lingers after it.
        spawnLauncher()
        dispatchMain()
    }

    /// The shell launcher beside this executable, renamed at build time:
    /// Contents/MacOS/ninaivu-launcher.
    static func launcher() -> URL {
        let renamed = Bundle.main.bundleURL
            .appendingPathComponent("Contents/MacOS/ninaivu-launcher")
        guard FileManager.default.isExecutableFile(atPath: renamed.path) else {
            FileHandle.standardError.write(Data(
                "Ninaivu: the launcher is missing from the app bundle.\n".utf8))
            exit(1)
        }
        return renamed
    }

    /// Runs the launcher with these arguments and waits: what --where says
    /// must reach the pipe that asked for it, and the exit status is the
    /// launcher's.
    static func runLauncher(_ arguments: [String]) -> Int32 {
        let task = Process()
        task.executableURL = launcher()
        task.arguments = arguments
        task.standardInput = FileHandle.standardInput
        task.standardOutput = FileHandle.standardOutput
        task.standardError = FileHandle.standardError
        do {
            try task.run()
        } catch {
            FileHandle.standardError.write(Data(
                "Ninaivu: cannot open the launcher: \(error.localizedDescription)\n".utf8))
            return 1
        }
        task.waitUntilExit()
        return task.terminationStatus
    }

    /// Opens the Control Panel as a child of this process, detached, and
    /// leaves this process to the intents.
    static func spawnLauncher() {
        let task = Process()
        task.executableURL = launcher()
        task.terminationHandler = { _ in exit(0) }
        do {
            try task.run()
        } catch {
            FileHandle.standardError.write(Data(
                "Ninaivu: cannot open the launcher: \(error.localizedDescription)\n".utf8))
            exit(1)
        }
    }
}

// ---------------------------------------------------------------------------
// Spotlight
// ---------------------------------------------------------------------------

/// Reads {"command": "add" | "remove" | "clear", "items": [...]} from a file
/// the server wrote and hands it to Core Spotlight, in Ninaivu's own index.
enum Spotlight {
    static let domain = "org.ninaivu.photos"

    static func run(_ file: URL) -> Int32 {
        guard let data = try? Data(contentsOf: file),
              let request = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let command = request["command"] as? String else {
            FileHandle.standardError.write(Data("Spotlight: unreadable request\n".utf8))
            return 2
        }
        let rows = request["items"] as? [[String: Any]] ?? []
        let index = CSSearchableIndex(name: "Ninaivu")
        let done = DispatchSemaphore(value: 0)
        var failure: Error?
        let finish: (Error?) -> Void = { error in failure = error; done.signal() }
        switch command {
        case "clear":
            index.deleteSearchableItems(withDomainIdentifiers: [domain], completionHandler: finish)
        case "remove":
            index.deleteSearchableItems(withIdentifiers: rows.compactMap { $0["id"] as? String },
                                        completionHandler: finish)
        case "add":
            index.indexSearchableItems(rows.compactMap(item), completionHandler: finish)
        default:
            FileHandle.standardError.write(Data("Spotlight: no such command \(command)\n".utf8))
            return 2
        }
        if done.wait(timeout: .now() + 300) == .timedOut {
            FileHandle.standardError.write(Data("Spotlight did not answer\n".utf8))
            return 1
        }
        if let failure {
            FileHandle.standardError.write(Data("Spotlight: \(failure.localizedDescription)\n".utf8))
            return 1
        }
        return 0
    }

    static let day: DateFormatter = {
        let format = DateFormatter()
        format.locale = Locale(identifier: "en_US_POSIX")
        format.dateFormat = "yyyy-MM-dd"
        return format
    }()

    static func item(_ row: [String: Any]) -> CSSearchableItem? {
        guard let id = row["id"] as? String else { return nil }
        let video = row["video"] as? Bool ?? false
        let attributes = CSSearchableItemAttributeSet(contentType: video ? .movie : .image)
        attributes.title = row["title"] as? String
        attributes.contentDescription = row["description"] as? String
        if let text = row["text"] as? String, !text.isEmpty {
            attributes.textContent = text
        }
        attributes.keywords = row["keywords"] as? [String]
        if let path = row["path"] as? String, !path.isEmpty {
            let url = URL(fileURLWithPath: path)
            attributes.contentURL = url
            attributes.thumbnailURL = url
        }
        if let date = (row["date"] as? String).flatMap(day.date(from:)) {
            attributes.contentCreationDate = date
        }
        return CSSearchableItem(uniqueIdentifier: id, domainIdentifier: domain,
                                attributeSet: attributes)
    }
}


// ---------------------------------------------------------------------------
// Apple Photos
// ---------------------------------------------------------------------------

/// Copies every photograph and video in the Apple Photos library into
/// *into*, as year/month/name, originals untouched (and the edited version
/// beside an edited one), and writes *record*: a JSON line per item with its
/// file, albums, favourite and Live Photo pairing, which the server reads
/// to file them. Items already copied (named in the record's previous lines)
/// are skipped, so running it again copies only what is new.
enum PhotosImport {
    static func say(_ text: String) {
        FileHandle.standardError.write(Data((text + "\n").utf8))
    }

    static func run(into folder: URL, record: URL) -> Int32 {
        let done = DispatchSemaphore(value: 0)
        var allowed = PHPhotoLibrary.authorizationStatus(for: .readWrite)
        if allowed == .notDetermined {
            PHPhotoLibrary.requestAuthorization(for: .readWrite) { allowed = $0; done.signal() }
            done.wait()
        }
        guard allowed == .authorized || allowed == .limited else {
            say("Ninaivu is not allowed to read Apple Photos: System Settings › Privacy & Security › Photos")
            return 3
        }
        var seen = Set<String>()
        if let earlier = try? String(contentsOf: record, encoding: .utf8) {
            for line in earlier.split(separator: "\n") {
                if let data = line.data(using: .utf8),
                   let row = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                   let id = row["id"] as? String { seen.insert(id) }
            }
        }
        // Which albums each item is in.
        var albums: [String: [String]] = [:]
        let lists = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .any, options: nil)
        lists.enumerateObjects { album, _, _ in
            let title = album.localizedTitle ?? ""
            if title.isEmpty { return }
            PHAsset.fetchAssets(in: album, options: nil).enumerateObjects { asset, _, _ in
                albums[asset.localIdentifier, default: []].append(title)
            }
        }
        if !FileManager.default.fileExists(atPath: record.path) {
            FileManager.default.createFile(atPath: record.path, contents: nil)
        }
        guard let out = try? FileHandle(forWritingTo: record) else {
            say("cannot write \(record.path)")
            return 1
        }
        out.seekToEndOfFile()
        let options = PHFetchOptions()
        options.sortDescriptors = [NSSortDescriptor(key: "creationDate", ascending: true)]
        let assets = PHAsset.fetchAssets(with: options)
        var copied = 0, failed = 0
        let month = DateFormatter()
        month.locale = Locale(identifier: "en_US_POSIX")
        month.dateFormat = "yyyy/MM"
        assets.enumerateObjects { asset, _, _ in
            if seen.contains(asset.localIdentifier) { return }
            let resources = PHAssetResource.assetResources(for: asset)
            let wanted = resources.filter {
                [.photo, .video, .pairedVideo, .fullSizePhoto, .fullSizeVideo].contains($0.type)
            }
            if wanted.isEmpty { return }
            let where_ = folder.appendingPathComponent(
                asset.creationDate.map { month.string(from: $0) } ?? "Undated", isDirectory: true)
            try? FileManager.default.createDirectory(at: where_, withIntermediateDirectories: true)
            var files: [[String: Any]] = []
            for resource in wanted {
                var name = resource.originalFilename
                if resource.type == .fullSizePhoto || resource.type == .fullSizeVideo {
                    let base = (name as NSString).deletingPathExtension
                    name = "\(base) (edited).\((name as NSString).pathExtension)"
                }
                var target = where_.appendingPathComponent(name)
                var n = 1
                while FileManager.default.fileExists(atPath: target.path) {
                    let base = (name as NSString).deletingPathExtension
                    target = where_.appendingPathComponent("\(base) \(n).\((name as NSString).pathExtension)")
                    n += 1
                }
                let request = PHAssetResourceRequestOptions()
                request.isNetworkAccessAllowed = true
                let wait = DispatchSemaphore(value: 0)
                var problem: Error?
                PHAssetResourceManager.default().writeData(for: resource, toFile: target, options: request) {
                    problem = $0; wait.signal()
                }
                wait.wait()
                if let problem {
                    say("\(resource.originalFilename): \(problem.localizedDescription)")
                    failed += 1
                    continue
                }
                if let date = asset.creationDate {
                    try? FileManager.default.setAttributes([.modificationDate: date],
                                                           ofItemAtPath: target.path)
                }
                files.append(["path": target.path,
                              "kind": resource.type == .pairedVideo ? "live" :
                                      (resource.type == .fullSizePhoto || resource.type == .fullSizeVideo)
                                        ? "edited" : "original"])
            }
            if files.isEmpty { return }
            let row: [String: Any] = [
                "id": asset.localIdentifier, "files": files,
                "favourite": asset.isFavorite, "hidden": asset.isHidden,
                "albums": albums[asset.localIdentifier] ?? [],
                "date": asset.creationDate?.timeIntervalSince1970 ?? 0,
            ]
            if let data = try? JSONSerialization.data(withJSONObject: row) {
                out.write(data)
                out.write(Data("\n".utf8))
            }
            copied += 1
            if copied % 100 == 0 { say("copied \(copied)") }
        }
        try? out.close()
        print("{\"copied\": \(copied), \"failed\": \(failed)}")
        return 0
    }
}
