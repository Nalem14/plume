// The microphone and the camera for Meet (plume-media, in Plume.app/Contents/MacOS: macOS names Plume in its dialog).
//   plume-media status audio|video    prints authorized, denied, restricted or notDetermined
//   plume-media request audio|video   asks when not decided yet (the system's dialog), then prints the answer
// Why: the page of a call (QtWebEngine) opens the microphone without asking macOS first; refused or not yet asked,
// macOS gives it digital silence, without an error (15/12: nobody heard Johnny after an update of Plume, whose new
// signature had to be allowed again). Asked here first, the dialog shows, and the answer is known.
import AVFoundation
import Foundation

let args = CommandLine.arguments
guard args.count > 2, ["status", "request"].contains(args[1]), ["audio", "video"].contains(args[2]) else {
    FileHandle.standardError.write("usage: plume-media status|request audio|video\n".data(using: .utf8)!)
    exit(64)
}
let media: AVMediaType = args[2] == "audio" ? .audio : .video

func name(_ status: AVAuthorizationStatus) -> String {
    switch status {
    case .authorized: return "authorized"
    case .denied: return "denied"
    case .restricted: return "restricted"
    case .notDetermined: return "notDetermined"
    @unknown default: return "notDetermined"
    }
}

let status = AVCaptureDevice.authorizationStatus(for: media)
if args[1] == "status" || status != .notDetermined {
    print(name(status))
    exit(0)
}
let done = DispatchSemaphore(value: 0)
var granted = false
AVCaptureDevice.requestAccess(for: media) { ok in
    granted = ok
    done.signal()
}
// the dialog waits for the person: up to 10 minutes, then the answer as it stands
_ = done.wait(timeout: .now() + 600)
print(granted ? "authorized" : name(AVCaptureDevice.authorizationStatus(for: media)))
