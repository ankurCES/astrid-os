// Finds hands and arms in pictures with the detectors built into macOS. In: 4 bytes length, 4 floats (part of the picture to look at: x, y, w, h from 0 to 1), a JPEG. Out: one line of JSON for each: [hands with 21 points, bodies with left elbow, left wrist, right elbow, right wrist], in places of the whole picture.
// `hands cameras` lists this Mac's cameras. `hands webcam NAME` looks through one itself: a line [height / width, hands] for each picture, or a line of text when it cannot. No picture is kept or passed on, and it ends with whoever started it.
import AVFoundation
import CoreGraphics
import Foundation
import ImageIO
import Vision

let joints: [VNHumanHandPoseObservation.JointName] = [.wrist, .thumbCMC, .thumbMP, .thumbIP, .thumbTip, .indexMCP, .indexPIP, .indexDIP, .indexTip, .middleMCP, .middlePIP, .middleDIP, .middleTip, .ringMCP, .ringPIP, .ringDIP, .ringTip, .littleMCP, .littlePIP, .littleDIP, .littleTip]
let request = VNDetectHumanHandPoseRequest(); request.maximumHandCount = 2
let body = VNDetectHumanBodyPoseRequest(); let arms: [VNHumanBodyPoseObservation.JointName] = [.leftElbow, .leftWrist, .rightElbow, .rightWrist] // someone in front of a projector is a dark shape: hands are often lost in it, arms are not
let turned = CommandLine.arguments.contains("turned") // the camera hangs upside down
func read(_ n: Int) -> Data? { var d = Data(); while d.count < n { let p = FileHandle.standardInput.readData(ofLength: n - d.count); if p.isEmpty { return nil }; d.append(p) }; return d }

func say(_ v: Any) { FileHandle.standardOutput.write(try! JSONSerialization.data(withJSONObject: v, options: .fragmentsAllowed) + Data([10])) }

final class Webcam: NSObject, AVCaptureVideoDataOutputSampleBufferDelegate {
    let session = AVCaptureSession()
    static var all: [AVCaptureDevice] { AVCaptureDevice.DiscoverySession(deviceTypes: [.builtInWideAngleCamera, .external, .continuityCamera], mediaType: .video, position: .unspecified).devices }
    func start(_ name: String) {
        guard let d = Webcam.all.first(where: { $0.localizedName == name }), let i = try? AVCaptureDeviceInput(device: d) else { say("This camera is not there."); exit(1) }
        let o = AVCaptureVideoDataOutput(); o.alwaysDiscardsLateVideoFrames = true; o.setSampleBufferDelegate(self, queue: DispatchQueue(label: "hands"))
        guard session.canAddInput(i), session.canAddOutput(o) else { say("This camera cannot be used."); exit(1) }
        session.addInput(i); session.addOutput(o); if session.canSetSessionPreset(.hd1280x720) { session.sessionPreset = .hd1280x720 }; session.startRunning()
    }
    func captureOutput(_ output: AVCaptureOutput, didOutput b: CMSampleBuffer, from connection: AVCaptureConnection) {
        guard let p = CMSampleBufferGetImageBuffer(b) else { return }
        autoreleasepool {
            try? VNImageRequestHandler(cvPixelBuffer: p, orientation: .up).perform([request])
            say([Double(CVPixelBufferGetHeight(p)) / Double(CVPixelBufferGetWidth(p)), (request.results ?? []).compactMap { h in (try? h.recognizedPoints(.all)).map { q in joints.map { j in q[j].map { [$0.location.x, 1 - $0.location.y, Double($0.confidence)] } ?? [0, 0, 0] } } }] as [Any])
        }
    }
}
if CommandLine.arguments.contains("cameras") { say(Webcam.all.map { $0.localizedName }); exit(0) }
if let i = CommandLine.arguments.firstIndex(of: "webcam"), CommandLine.arguments.count > i + 1 {
    let w = Webcam(), name = CommandLine.arguments[i + 1]
    DispatchQueue.global().async { _ = FileHandle.standardInput.readDataToEndOfFile(); exit(0) } // the camera never stays on without the app
    AVCaptureDevice.requestAccess(for: .video) { ok in if ok { w.start(name) } else { say("Allow the camera for the app you started the deck from: System Settings, Privacy & Security, Camera."); exit(1) } }
    withExtendedLifetime(w) { RunLoop.main.run() }
}

while let head = read(20) {
    let n = Int(head[0]) << 24 | Int(head[1]) << 16 | Int(head[2]) << 8 | Int(head[3]); let part = (0..<4).map { i in Double(head.subdata(in: 4 + i * 4..<8 + i * 4).withUnsafeBytes { $0.loadUnaligned(as: Float32.self) }) }
    guard let jpeg = read(n) else { break }; var all: [[[Double]]] = [], bodies: [[[Double]]] = []
    func place(_ q: VNRecognizedPoint?) -> [Double] { guard let q else { return [0, 0, 0] }; let x = turned ? 1 - q.location.x : q.location.x, y = turned ? q.location.y : 1 - q.location.y; return [part[0] + x * part[2], part[1] + y * part[3], Double(q.confidence)] }
    autoreleasepool {
        guard let s = CGImageSourceCreateWithData(jpeg as CFData, nil), let whole = CGImageSourceCreateImageAtIndex(s, 0, nil) else { return }
        let W = Double(whole.width), H = Double(whole.height); guard let im = whole.cropping(to: CGRect(x: part[0] * W, y: part[1] * H, width: part[2] * W, height: part[3] * H)) else { return }
        try? VNImageRequestHandler(cgImage: im, orientation: turned ? .down : .up).perform([request, body])
        for h in request.results ?? [] {
            guard let p = try? h.recognizedPoints(.all) else { continue }
            all.append(joints.map { place(p[$0]) })
        }
        for b in body.results ?? [] { bodies.append(arms.map { place(try? b.recognizedPoint($0)) }) }
    }
    let out = try! JSONSerialization.data(withJSONObject: [all, bodies]); FileHandle.standardOutput.write(out + Data([10]))
}
