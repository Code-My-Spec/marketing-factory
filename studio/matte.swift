// Cuts the person out of a video with Apple's own models; no green screen needed.
//   matte <in.mp4> <out-matte.mp4> [person|subject]     writes a gray matte, same size and frame rate
import AVFoundation
import Vision
import CoreImage
let a = CommandLine.arguments
let asset = AVURLAsset(url: URL(fileURLWithPath: a[1])), subject = a.count > 3 && a[3] == "subject"
let track = asset.tracks(withMediaType: .video)[0], size = track.naturalSize
let reader = try AVAssetReader(asset: asset)
let out = AVAssetReaderTrackOutput(track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
reader.add(out); reader.startReading()
let dst = URL(fileURLWithPath: a[2]); try? FileManager.default.removeItem(at: dst)
let writer = try AVAssetWriter(outputURL: dst, fileType: .mp4)
let input = AVAssetWriterInput(mediaType: .video, outputSettings: [AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: size.width, AVVideoHeightKey: size.height, AVVideoCompressionPropertiesKey: [AVVideoAverageBitRateKey: 8_000_000]])
let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA, kCVPixelBufferWidthKey as String: size.width, kCVPixelBufferHeightKey as String: size.height])
writer.add(input); writer.startWriting(); writer.startSession(atSourceTime: .zero)
let ctx = CIContext(), person = VNGeneratePersonSegmentationRequest()
person.qualityLevel = .accurate; person.outputPixelFormat = kCVPixelFormatType_OneComponent8
var n = 0
while let s = out.copyNextSampleBuffer(), let px = CMSampleBufferGetImageBuffer(s) {
  try autoreleasepool {
    let h = VNImageRequestHandler(cvPixelBuffer: px)
    var m: CIImage? = nil
    if subject { let r = VNGenerateForegroundInstanceMaskRequest(); try h.perform([r]); if let o = r.results?.first { m = CIImage(cvPixelBuffer: try o.generateScaledMaskForImage(forInstances: o.allInstances, from: h)) } }
    else { try h.perform([person]); if let o = person.results?.first { m = CIImage(cvPixelBuffer: o.pixelBuffer) } }
    var b: CVPixelBuffer?; CVPixelBufferPoolCreatePixelBuffer(nil, adaptor.pixelBufferPool!, &b)
    let black = CIImage(color: .black).cropped(to: CGRect(origin: .zero, size: size))
    if let k = m { let w = k.transformed(by: CGAffineTransform(scaleX: size.width / k.extent.width, y: size.height / k.extent.height))
      // one channel in, gray out
      ctx.render(w.applyingFilter("CIColorMatrix", parameters: ["inputGVector": CIVector(x: 1, y: 0, z: 0, w: 0), "inputBVector": CIVector(x: 1, y: 0, z: 0, w: 0)]).composited(over: black), to: b!) } else { ctx.render(black, to: b!) }
    while !input.isReadyForMoreMediaData { usleep(1000) }
    adaptor.append(b!, withPresentationTime: CMSampleBufferGetPresentationTimeStamp(s)); n += 1
  }
}
input.markAsFinished(); let g = DispatchSemaphore(value: 0); writer.finishWriting { g.signal() }; g.wait()
print(n, "frames", writer.status == .completed ? "ok" : String(describing: writer.error))
