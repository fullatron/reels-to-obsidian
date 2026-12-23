// Reads on-screen text from images with Apple's Vision framework.
// Usage: ocr a.png b.png ...   prints one JSON array of lines per image.
import Foundation
import Vision

for path in CommandLine.arguments.dropFirst() {
    autoreleasepool {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = true
        request.automaticallyDetectsLanguage = true
        request.minimumTextHeight = 0.015
        let handler = VNImageRequestHandler(url: URL(fileURLWithPath: path), options: [:])
        var lines: [String] = []
        do {
            try handler.perform([request])
            for observation in request.results ?? [] {
                if let best = observation.topCandidates(1).first, best.confidence >= 0.4 {
                    lines.append(best.string)
                }
            }
        } catch {
            FileHandle.standardError.write("ocr failed for \(path): \(error)\n".data(using: .utf8)!)
        }
        let data = try! JSONSerialization.data(withJSONObject: lines)
        print(String(data: data, encoding: .utf8)!)
    }
}
