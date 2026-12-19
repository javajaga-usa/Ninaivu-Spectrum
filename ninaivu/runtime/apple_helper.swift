// Ninaivu's bridge to Apple's own on-device AI (ninaivu/runtime/apple.py).
//
// Built once on this Mac with swiftc and run as a small helper process. It
// reads one JSON request per line on stdin and answers with one JSON line on
// stdout, in order. Nothing here leaves the Mac: Vision and the Foundation
// Models framework both run on the device.
//
//   {"op": "hello"}                       what this Mac can do
//   {"op": "text", "path": "..."}         the words in a picture (Vision)
//   {"op": "looks", "path": "..."}        how well made a picture is (Vision)
//   {"op": "describe", "path": "..."}     one sentence about a picture
//                                         (the on-device language model)
//   {"op": "see", "path": "..."}          what a picture shows, as Vision's
//                                         own labels with their confidence
//   {"op": "embed", "texts": [...]}       a sentence vector for each text
//                                         (Natural Language, English)
//   {"op": "picture", "path": "...",      a smaller copy of a photograph
//    "edge": 640, "out": "..."}           made by Image I/O (HEIC, RAW,
//                                         ProRAW), written as a JPEG that
//                                         keeps the original's metadata
//   {"op": "frame", "path": "...",        one frame of a video, decoded by
//    "at": 1.0, "edge": 640, "out": "..."} the media engine (AVFoundation)
//   {"op": "plan", "system": "...",       a search question read into
//    "user": "..."}                       fields by the on-device model
//   {"op": "faces", "path": "..."}        every face in a photograph: its
//    "b64": "..."}                        box, its five points, its identity
//                                         fingerprint and its aligned crop,
//                                         all by Vision
//   {"op": "print", "path": "..."}        a photograph's own fingerprint,
//                                         for finding similar pictures
//
// Every answer has "ok": true or false; a failed answer says why in "error".

import AVFoundation
import CoreGraphics
import CoreImage
import Foundation
import ImageIO
import NaturalLanguage
import Speech
import UniformTypeIdentifiers
import Vision

#if canImport(FoundationModels)
import FoundationModels
#endif

@main
struct Helper {
    static func main() async {
        setvbuf(stdout, nil, _IOLBF, 0)
        while let line = readLine(strippingNewline: true) {
            if line.isEmpty { continue }
            let answer = await handle(line)
            let data = (try? JSONSerialization.data(withJSONObject: answer, options: []))
                ?? Data("{\"ok\":false,\"error\":\"unencodable answer\"}".utf8)
            FileHandle.standardOutput.write(data)
            FileHandle.standardOutput.write(Data("\n".utf8))
        }
    }

    static func handle(_ line: String) async -> [String: Any] {
        guard let data = line.data(using: .utf8),
              let request = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let op = request["op"] as? String
        else { return ["ok": false, "error": "not a request"] }
        do {
            switch op {
            case "hello":
                return hello()
            case "text":
                return try await text(url(request))
            case "looks":
                return try await looks(url(request))
            case "describe":
                return try await describe(url(request), request["instructions"] as? String)
            case "see":
                return try await see(request, request["limit"] as? Int ?? 12,
                                     request["floor"] as? Double ?? 0.1)
            case "embed":
                return try embed(request["texts"] as? [String] ?? [])
            case "picture":
                return try picture(url(request), edge: request["edge"] as? Int ?? 640,
                                   out: output(request))
            case "frame":
                return try await frame(url(request), at: request["at"] as? Double ?? 1.0,
                                       edge: request["edge"] as? Int ?? 0, out: output(request))
            case "frames":
                return try await frames(request)
            case "plan":
                return try await plan(request["system"] as? String ?? "",
                                      request["user"] as? String ?? "")
            case "faces":
                return try await faces(request)
            case "print":
                return try featurePrint(request)
            case "qr":
                return try qr(request["text"] as? String ?? "", out: output(request))
            case "listen":
                return try await listen(url(request))
            case "lift":
                return try lift(request, out: output(request))
            case "rectangles":
                return try rectangles(request)
            default:
                return ["ok": false, "error": "no such request: \(op)"]
            }
        } catch {
            return ["ok": false, "error": String(describing: error)]
        }
    }

    struct Failure: Error, CustomStringConvertible {
        let description: String
    }

    static func url(_ request: [String: Any]) throws -> URL {
        guard let path = request["path"] as? String, !path.isEmpty else {
            throw Failure(description: "no path")
        }
        let url = URL(fileURLWithPath: path)
        guard FileManager.default.fileExists(atPath: path) else {
            throw Failure(description: "no such file")
        }
        return url
    }

    static func output(_ request: [String: Any]) throws -> URL {
        guard let path = request["out"] as? String, !path.isEmpty else {
            throw Failure(description: "no out")
        }
        return URL(fileURLWithPath: path)
    }

    static func image(_ url: URL) throws -> CGImage {
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let image = CGImageSourceCreateImageAtIndex(source, 0, nil)
        else { throw Failure(description: "not a picture this Mac can open") }
        return image
    }

    /// A picture from the request: from its "path", or from its "b64" (a PNG
    /// the caller made in memory, for photographs that exist only as pixels).
    static func requestImage(_ request: [String: Any]) throws -> CGImage {
        if let path = request["path"] as? String, !path.isEmpty {
            let url = URL(fileURLWithPath: path)
            guard FileManager.default.fileExists(atPath: path) else {
                throw Failure(description: "no such file")
            }
            return try image(url)
        }
        if let text = request["b64"] as? String, !text.isEmpty,
           let data = Data(base64Encoded: text),
           let source = CGImageSourceCreateWithData(data as CFData, nil),
           let picture = CGImageSourceCreateImageAtIndex(source, 0, nil) {
            return picture
        }
        throw Failure(description: "no picture in the request")
    }

    // -- what this Mac can do ------------------------------------------------

    static func hello() -> [String: Any] {
        var out: [String: Any] = ["ok": true, "vision": true, "picture": true, "frame": true,
                                  "faces": true, "prints": true, "lift": true, "rectangles": true, "listen": true, "qr": true]
        out["embed"] = NLEmbedding.sentenceEmbedding(for: .english) != nil
        let languages = RecognizeTextRequest().supportedRecognitionLanguages
        out["text_languages"] = languages.map { $0.maximalIdentifier }
        out["describe"] = false
        #if canImport(FoundationModels)
        let model = SystemLanguageModel.default
        switch model.availability {
        case .available:
            out["describe"] = true
            out["plan"] = true
            out["describe_languages"] = model.supportedLanguages.map { $0.maximalIdentifier }
        case .unavailable(let reason):
            out["describe_why_not"] = String(describing: reason)
        }
        #else
        out["describe_why_not"] = "this Mac's SDK has no Foundation Models framework"
        #endif
        return out
    }

    // -- Vision ----------------------------------------------------------------

    static func text(_ url: URL) async throws -> [String: Any] {
        var request = RecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = true
        request.automaticallyDetectsLanguage = true
        let observations = try await request.perform(on: try image(url))
        var lines: [[String: Any]] = []
        for observation in observations {
            guard let best = observation.topCandidates(1).first else { continue }
            lines.append(["text": best.string, "score": Double(best.confidence)])
        }
        return ["ok": true, "lines": lines]
    }

    static func looks(_ url: URL) async throws -> [String: Any] {
        let request = CalculateImageAestheticsScoresRequest()
        let observation = try await request.perform(on: try image(url))
        return ["ok": true, "score": Double(observation.overallScore),
                "utility": observation.isUtility]
    }

    static func see(_ request: [String: Any], _ limit: Int, _ floor: Double) async throws -> [String: Any] {
        let observations = try await ClassifyImageRequest().perform(on: try requestImage(request))
        let kept = observations
            .filter { Double($0.confidence) >= floor }
            .sorted { $0.confidence > $1.confidence }
            .prefix(max(1, limit))
        return ["ok": true, "labels": kept.map {
            ["label": $0.identifier, "score": Double($0.confidence)] as [String: Any]
        }]
    }

    // -- Vision faces ---------------------------------------------------------------

    /// Every face in a photograph, as the face pipeline wants it: the box in
    /// whole pixels from the top left, the five points it aligns by (left eye,
    /// right eye, nose tip, mouth corners), the face's identity fingerprint as
    /// raw bytes, and the aligned crop as a PNG. Vision finds the faces and
    /// fingerprints them on the Neural Engine; the Python half never needs a
    /// face model of its own.
    static func faces(_ request: [String: Any]) async throws -> [String: Any] {
        let picture = try requestImage(request)
        let width = picture.width, height = picture.height
        if width < 1 || height < 1 { throw Failure(description: "no picture") }

        let rectangles = VNDetectFaceRectanglesRequest()
        let handler = VNImageRequestHandler(cgImage: picture, options: [:])
        try handler.perform([rectangles])
        let found = rectangles.results ?? []
        if found.isEmpty { return ["ok": true, "faces": []] }

        let landmarks = VNDetectFaceLandmarksRequest()
        landmarks.inputFaceObservations = found
        try handler.perform([landmarks])
        let withLandmarks = landmarks.results ?? []

        var rows: [[String: Any]] = []
        for (index, face) in withLandmarks.enumerated() {
            guard index < 64 else { break }
            let box = face.boundingBox
            // Vision's boxes are fractions of the picture, from the bottom
            // left; the pipeline wants whole pixels from the top left.
            let x = box.origin.x * Double(width)
            let y = (1 - box.origin.y - box.height) * Double(height)
            let w = box.width * Double(width)
            let h = box.height * Double(height)
            if min(w, h) < 16 { continue }

            var points: [[Double]] = []
            if let landmarks2D = face.landmarks {
                points = Self.fivePoints(landmarks2D, width: width, height: height)
            }

            // The identity fingerprint: of the face's own square crop, so it
            // does not care where in the frame the face sat.
            let crop = Self.faceCrop(picture, x: x, y: y, w: w, h: h)
            var printData = Data()
            var printCount = 0
            if let crop, let bytes = try? Self.featurePrint(of: crop) {
                printData = bytes
                printCount = bytes.count / MemoryLayout<Float>.size
            }

            var row: [String: Any] = [
                "bbox": [x, y, w, h],
                "landmarks": points,
                "confidence": Double(face.confidence),
            ]
            if let quality = face.faceCaptureQuality {
                row["capture_quality"] = Double(quality)
            }
            if printCount > 0 {
                row["print"] = printData.base64EncodedString()
                row["print_count"] = printCount
            }
            if let crop {
                row["crop_png"] = Self.pngBase64(crop)
            }
            rows.append(row)
        }
        return ["ok": true, "faces": rows]
    }

    /// The five points a face is aligned by, in whole pixels from the top
    /// left: left eye, right eye, nose tip, mouth corners. Vision gives each
    /// landmark region as its own list of points; the eye is the middle of
    /// its region, the nose tip the lowest point of the nose, the mouth
    /// corners the ends of the inner lips.
    static func fivePoints(_ landmarks: VNFaceLandmarks2D,
                           width: Int, height: Int) -> [[Double]] {
        func centre(_ region: VNFaceLandmarkRegion2D?) -> [Double] {
            guard let region, region.pointCount > 0 else { return [0, 0] }
            let points = region.normalizedPoints
            var sumX = 0.0, sumY = 0.0
            for point in points { sumX += point.x; sumY += point.y }
            let count = Double(region.pointCount)
            // Vision's points are fractions from the bottom left; the pipeline
            // wants pixels from the top left.
            return [(sumX / count) * Double(width),
                    (1 - sumY / count) * Double(height)]
        }
        func lowest(_ region: VNFaceLandmarkRegion2D?) -> [Double] {
            guard let region, region.pointCount > 0 else { return [0, 0] }
            let points = region.normalizedPoints
            var best = points[0]
            for point in points where point.y < best.y { best = point }
            return [best.x * Double(width), (1 - best.y) * Double(height)]
        }
        func ends(_ region: VNFaceLandmarkRegion2D?) -> ([Double], [Double]) {
            guard let region, region.pointCount > 0 else { return ([0, 0], [0, 0]) }
            let points = region.normalizedPoints
            func place(_ point: CGPoint) -> [Double] {
                [point.x * Double(width), (1 - point.y) * Double(height)]
            }
            return (place(points[0]), place(points[region.pointCount - 1]))
        }
        let (mouthLeft, mouthRight) = ends(landmarks.innerLips)
        return [centre(landmarks.leftEye), centre(landmarks.rightEye),
                lowest(landmarks.nose), mouthLeft, mouthRight]
    }

    /// The face's own square crop, a little wider than the box so the chin
    /// and hairline are in it, kept inside the picture.
    static func faceCrop(_ picture: CGImage, x: Double, y: Double,
                         w: Double, h: Double) -> CGImage? {
        let side = max(w, h) * 1.3
        let centreX = x + w / 2, centreY = y + h / 2
        var rect = CGRect(x: centreX - side / 2, y: centreY - side / 2,
                          width: side, height: side)
        rect = rect.intersection(CGRect(x: 0, y: 0,
                                        width: CGFloat(picture.width),
                                        height: CGFloat(picture.height)))
        guard rect.width >= 16, rect.height >= 16 else { return nil }
        return picture.cropping(to: rect)
    }

    // -- Vision fingerprints -----------------------------------------------------------

    /// A picture's fingerprint as raw bytes: Vision's own image feature
    /// print, the same kind of vector the face crops are fingerprinted
    /// with. Two pictures of the same thing sit close together on it, and
    /// two different things far apart, whatever the camera or the light.
    static func featurePrint(of picture: CGImage) throws -> Data {
        let request = VNGenerateImageFeaturePrintRequest()
        let handler = VNImageRequestHandler(cgImage: picture, options: [:])
        try handler.perform([request])
        guard let observation = request.results?.first,
              let data = observation.data as Data? else {
            throw Failure(description: "Vision gave no fingerprint")
        }
        return data
    }

    static func featurePrint(_ request: [String: Any]) throws -> [String: Any] {
        let picture = try requestImage(request)
        let data = try featurePrint(of: picture)
        return ["ok": true, "print": data.base64EncodedString(),
                "count": data.count / MemoryLayout<Float>.size]
    }

    /// The people and things in front, lifted out of the picture onto
    /// transparency (Vision's foreground instance mask), cropped to them and
    /// written as a PNG at *out*.
    static func lift(_ request: [String: Any], out: URL) throws -> [String: Any] {
        let picture = try requestImage(request)
        let mask = VNGenerateForegroundInstanceMaskRequest()
        let handler = VNImageRequestHandler(cgImage: picture, options: [:])
        try handler.perform([mask])
        guard let result = mask.results?.first, !result.allInstances.isEmpty else {
            return ["ok": true, "found": false]
        }
        let buffer = try result.generateMaskedImage(ofInstances: result.allInstances,
                                                   from: handler, croppedToInstancesExtent: true)
        let image = CIImage(cvPixelBuffer: buffer)
        let context = CIContext()
        guard let cg = context.createCGImage(image, from: image.extent) else {
            throw Failure(description: "the cut-out could not be drawn")
        }
        try writePNG(cg, to: out)
        return ["ok": true, "found": true, "width": cg.width, "height": cg.height,
                "count": result.allInstances.count]
    }

    /// The printed photographs in a picture: Vision's rectangles, up to
    /// eight, each as four corners in whole pixels from the top left,
    /// clockwise from the top-left one.
    static func rectangles(_ request: [String: Any]) throws -> [String: Any] {
        let picture = try requestImage(request)
        let width = Double(picture.width), height = Double(picture.height)
        let handler = VNImageRequestHandler(cgImage: picture, options: [:])
        let find = VNDetectRectanglesRequest()
        find.maximumObservations = 8
        find.minimumSize = 0.12
        find.minimumConfidence = 0.6
        find.minimumAspectRatio = 0.3
        find.quadratureTolerance = 25
        try handler.perform([find])
        func pixel(_ p: CGPoint) -> [Double] { [p.x * width, (1 - p.y) * height] }
        let rows: [[String: Any]] = (find.results ?? []).map { found in
            ["corners": [pixel(found.topLeft), pixel(found.topRight),
                         pixel(found.bottomRight), pixel(found.bottomLeft)],
             "confidence": Double(found.confidence)]
        }
        return ["ok": true, "rectangles": rows]
    }

    /// The words said in a recording (16 kHz mono WAV made by the server),
    /// by Apple's on-device speech transcriber, in English, with when each
    /// stretch was said. The model is downloaded by macOS the first time.
    static func listen(_ url: URL) async throws -> [String: Any] {
        let transcriber = SpeechTranscriber(locale: Locale(identifier: "en-US"),
                                            transcriptionOptions: [],
                                            reportingOptions: [],
                                            attributeOptions: [.audioTimeRange])
        if let install = try await AssetInventory.assetInstallationRequest(supporting: [transcriber]) {
            try await install.downloadAndInstall()
        }
        let analyzer = SpeechAnalyzer(modules: [transcriber])
        let file = try AVAudioFile(forReading: url)
        async let heard: [[String: Any]] = transcriber.results.reduce(into: []) { rows, result in
            let range = result.range
            rows.append(["start": range.start.seconds, "end": range.end.seconds,
                         "text": String(result.text.characters)])
        }
        if let last = try await analyzer.analyzeSequence(from: file) {
            try await analyzer.finalizeAndFinish(through: last)
        } else {
            await analyzer.cancelAndFinishNow()
        }
        let segments = try await heard
        let text = segments.compactMap { $0["text"] as? String }
            .map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
            .joined(separator: " ")
        return ["ok": true, "text": text, "segments": segments]
    }

    /// *text* as a QR code (Core Image's generator), drawn large and sharp,
    /// written as a PNG at *out*.
    static func qr(_ text: String, out: URL) throws -> [String: Any] {
        guard !text.isEmpty, let filter = CIFilter(name: "CIQRCodeGenerator") else {
            throw Failure(description: "nothing to draw")
        }
        filter.setValue(Data(text.utf8), forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard let code = filter.outputImage else { throw Failure(description: "no code") }
        let scaled = code.transformed(by: CGAffineTransform(scaleX: 10, y: 10))
        guard let cg = CIContext().createCGImage(scaled, from: scaled.extent) else {
            throw Failure(description: "the code could not be drawn")
        }
        try writePNG(cg, to: out)
        return ["ok": true]
    }

    static func writePNG(_ picture: CGImage, to out: URL) throws {
        guard let destination = CGImageDestinationCreateWithURL(out as CFURL,
                UTType.png.identifier as CFString, 1, nil) else {
            throw Failure(description: "cannot write \(out.path)")
        }
        CGImageDestinationAddImage(destination, picture, nil)
        guard CGImageDestinationFinalize(destination) else {
            throw Failure(description: "cannot write \(out.path)")
        }
    }

    static func pngBase64(_ picture: CGImage) -> String {
        let data = NSMutableData()
        guard let destination = CGImageDestinationCreateWithData(data as CFMutableData,
                UTType.png.identifier as CFString, 1, nil) else { return "" }
        CGImageDestinationAddImage(destination, picture, nil)
        guard CGImageDestinationFinalize(destination) else { return "" }
        return (data as Data).base64EncodedString()
    }

    // -- Natural Language --------------------------------------------------------

    static let sentences = NLEmbedding.sentenceEmbedding(for: .english)

    static func embed(_ texts: [String]) throws -> [String: Any] {
        guard let model = sentences else {
            throw Failure(description: "this Mac has no English sentence embedding")
        }
        let vectors: [[Double]] = texts.map { text in
            model.vector(for: text) ?? Array(repeating: 0, count: model.dimension)
        }
        return ["ok": true, "dim": model.dimension, "vectors": vectors]
    }

    // -- Image I/O ---------------------------------------------------------------

    /// A copy no smaller than *edge* on its short side, upright as stored
    /// (the orientation tag is carried over, not applied), as a JPEG with the
    /// original's metadata: the caller reads the date, camera and orientation
    /// from it as it would from the original.
    static func picture(_ url: URL, edge: Int, out: URL) throws -> [String: Any] {
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil) else {
            throw Failure(description: "not a picture this Mac can open")
        }
        let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any] ?? [:]
        let width = properties[kCGImagePropertyPixelWidth] as? Int ?? 0
        let height = properties[kCGImagePropertyPixelHeight] as? Int ?? 0
        var longest = edge
        if width > 0, height > 0, edge > 0 {
            let ratio = Double(max(width, height)) / Double(min(width, height))
            longest = Int((Double(edge) * ratio).rounded(.up))
        }
        var options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: false,
            kCGImageSourceShouldCacheImmediately: true,
        ]
        if longest > 0, width == 0 || longest < max(width, height) {
            options[kCGImageSourceThumbnailMaxPixelSize] = longest
        }
        guard let small = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) else {
            throw Failure(description: "this Mac could not read the picture")
        }
        var kept = properties
        for key in [kCGImagePropertyPixelWidth, kCGImagePropertyPixelHeight,
                    kCGImagePropertyDepth, kCGImagePropertyColorModel] {
            kept.removeValue(forKey: key)
        }
        kept[kCGImageDestinationLossyCompressionQuality] = 0.92
        try write(small, kept, to: out)
        return ["ok": true, "width": width, "height": height,
                "made_width": small.width, "made_height": small.height]
    }

    static func write(_ picture: CGImage, _ properties: [CFString: Any], to out: URL) throws {
        guard let target = CGImageDestinationCreateWithURL(
            out as CFURL, UTType.jpeg.identifier as CFString, 1, nil)
        else { throw Failure(description: "could not write \(out.path)") }
        CGImageDestinationAddImage(target, picture, properties as CFDictionary)
        guard CGImageDestinationFinalize(target) else {
            throw Failure(description: "could not write \(out.path)")
        }
    }

    // -- AVFoundation --------------------------------------------------------------

    /// One frame, decoded by the media engine rather than the processor, stood
    /// upright as the video plays, at most *edge* pixels on its long side
    /// (0: as large as the video).
    static func frame(_ url: URL, at seconds: Double, edge: Int, out: URL) async throws -> [String: Any] {
        let asset = AVURLAsset(url: url)
        let generator = AVAssetImageGenerator(asset: asset)
        generator.appliesPreferredTrackTransform = true
        let tolerance = CMTime(seconds: 0.5, preferredTimescale: 600)
        generator.requestedTimeToleranceBefore = tolerance
        generator.requestedTimeToleranceAfter = tolerance
        if edge > 0 {
            generator.maximumSize = CGSize(width: edge, height: edge)
        }
        let length = try await asset.load(.duration).seconds
        var wanted = max(0, seconds)
        if length.isFinite, length > 0, wanted >= length {
            wanted = length / 2
        }
        let (picture, actual) = try await generator.image(
            at: CMTime(seconds: wanted, preferredTimescale: 600))
        try write(picture, [kCGImageDestinationLossyCompressionQuality: 0.92], to: out)
        return ["ok": true, "width": picture.width, "height": picture.height,
                "at": actual.seconds]
    }

    /// Several frames of one video in a single pass: the moments a clip is
    /// read by, at once, so the media engine decodes the clip once rather
    /// than once per frame. Each frame is written as *out*/``<index>.jpg``;
    /// the answer says which times were reached and how large they came back.
    static func frames(_ request: [String: Any]) async throws -> [String: Any] {
        let asset = AVURLAsset(url: try url(request))
        let times = (request["ats"] as? [Double]) ?? []
        guard !times.isEmpty else { return ["ok": true, "frames": []] }
        let generator = AVAssetImageGenerator(asset: asset)
        generator.appliesPreferredTrackTransform = true
        let tolerance = CMTime(seconds: 0.5, preferredTimescale: 600)
        generator.requestedTimeToleranceBefore = tolerance
        generator.requestedTimeToleranceAfter = tolerance
        if let edge = request["edge"] as? Int, edge > 0 {
            generator.maximumSize = CGSize(width: edge, height: edge)
        }
        let out = try output(request)
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
        let wanted = times.map { NSValue(time: CMTime(seconds: max(0, $0), preferredTimescale: 600)) }
        // generateCGImagesAsynchronously calls back once per time asked for,
        // on its own queues: the batch is over when the last has answered,
        // whichever order they come in. A clip whose index will not answer
        // never calls back at all; the caller's own wait catches that and
        // starts the helper again for the next request.
        let pictures: [(CGImage, CMTime)] = await withCheckedContinuation { continuation in
            final class Collector: @unchecked Sendable {
                var gathered: [(CGImage, CMTime)] = []
                var remaining: Int
                var handed = false
                init(_ remaining: Int) { self.remaining = remaining }
            }
            let collector = Collector(wanted.count)
            let lock = NSLock()
            generator.generateCGImagesAsynchronously(forTimes: wanted) { _, image, actual, _, _ in
                lock.lock()
                if let image {
                    collector.gathered.append((image, actual))
                }
                collector.remaining -= 1
                let last = collector.remaining == 0 && !collector.handed
                if last { collector.handed = true }
                lock.unlock()
                if last {
                    continuation.resume(returning: collector.gathered)
                }
            }
        }
        var rows: [[String: Any]] = []
        for (index, picture) in pictures.enumerated() {
            let file = out.appendingPathComponent("\(index).jpg")
            try write(picture.0, [kCGImageDestinationLossyCompressionQuality: 0.92], to: file)
            rows.append(["width": picture.0.width, "height": picture.0.height,
                        "at": picture.1.seconds, "file": "\(index).jpg"] as [String: Any])
        }
        return ["ok": true, "frames": rows]
    }

    // -- the on-device language model -----------------------------------------

    static let defaultInstructions = """
        You write one plain sentence describing a family photograph, for \
        searching a private photo library. Say who or what is in it, what is \
        happening and where, using ordinary words. Do not guess names, ages \
        or anything not visible. No preamble, no quotation marks.
        """

    static func describe(_ url: URL, _ instructions: String?) async throws -> [String: Any] {
        #if canImport(FoundationModels)
        guard case .available = SystemLanguageModel.default.availability else {
            throw Failure(description: "Apple Intelligence is not available on this Mac")
        }
        let picture = try image(url)
        let session = LanguageModelSession(instructions: instructions ?? defaultInstructions)
        let response = try await session.respond(
            options: GenerationOptions(samplingMode: .greedy)
        ) {
            "Describe this photograph in one sentence."
            Attachment(picture)
        }
        let sentence = response.content.trimmingCharacters(in: .whitespacesAndNewlines)
        return ["ok": true, "text": sentence]
        #else
        throw Failure(description: "this Mac's SDK has no Foundation Models framework")
        #endif
    }

    /// A question read into the fields a search needs, held to their shape by
    /// guided generation rather than by asking nicely.
    static func plan(_ system: String, _ user: String) async throws -> [String: Any] {
        #if canImport(FoundationModels)
        guard case .available = SystemLanguageModel.default.availability else {
            throw Failure(description: "Apple Intelligence is not available on this Mac")
        }
        let text = DynamicGenerationSchema(type: String.self)
        let shape = DynamicGenerationSchema(name: "Plan", properties: [
            .init(name: "intent", schema: DynamicGenerationSchema(
                name: "Intent",
                anyOf: ["count", "when", "first", "last", "where", "who", "new", "show"])),
            .init(name: "search", schema: text),
            .init(name: "people", schema: DynamicGenerationSchema(arrayOf: text)),
            .init(name: "place", schema: text),
            .init(name: "from", schema: text),
            .init(name: "to", schema: text),
        ])
        let schema = try GenerationSchema(root: shape, dependencies: [])
        let session = LanguageModelSession(instructions: system)
        let response = try await session.respond(
            to: user, schema: schema, options: GenerationOptions(samplingMode: .greedy))
        let json = response.content.jsonString
        guard let data = json.data(using: .utf8),
              let fields = try JSONSerialization.jsonObject(with: data) as? [String: Any]
        else { throw Failure(description: "the model gave no plan") }
        return ["ok": true, "plan": fields]
        #else
        throw Failure(description: "this Mac's SDK has no Foundation Models framework")
        #endif
    }
}
