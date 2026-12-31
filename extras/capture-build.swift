// Run from Creator with swift Tools/capture-build.swift
// Only the dedicated results window is eligible. No desktop or audio fallback.
import AppKit
import ScreenCaptureKit
import Foundation

final class Recorder: NSObject, SCRecordingOutputDelegate {
    var finished = false
    var error: Error?
    func recordingOutputDidFinishRecording(_ output: SCRecordingOutput) {
        DispatchQueue.main.async { self.finished = true }
    }
    func recordingOutput(_ output: SCRecordingOutput, didFailWithError e: Error) {
        DispatchQueue.main.async { self.error = e }
    }
}
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let size = NSRect(x:0,y:0,width:960,height:600)
let win = NSWindow(contentRect:size,styleMask:[.borderless],backing:.buffered,defer:false)
win.backgroundColor = NSColor(srgbRed:0.045,green:0.075,blue:0.11,alpha:1)
win.isReleasedWhenClosed = false
win.center()
func label(_ text:String,_ x:Int,_ y:Int,_ pt:CGFloat,_ color:NSColor) -> NSTextField {
    let l = NSTextField(labelWithString:text)
    l.font = .monospacedSystemFont(ofSize:pt,weight:.medium)
    l.textColor=color
    l.frame=NSRect(x:x,y:y,width:900-x,height:Int(pt)+10)
    win.contentView!.addSubview(l)
    return l
}
let mint = NSColor(srgbRed:0.33,green:0.94,blue:0.75,alpha:1)
let _ = label("CREATOR    /    DEMO                                      LIVE TESTS",36,548,17,mint)
let _ = label("Creator lookup",36,492,34,.white)
let status = label("Waiting for capture",36,28,20,mint)
var rows = (0..<16).map { label("",36,450-25*$0,16,.white) }
win.orderFrontRegardless()
let rec = Recorder()
func pause(_ ms:UInt64) async throws { try await Task.sleep(nanoseconds:ms*1000000) }
func fail(_ msg:String) -> NSError { NSError(domain:"Build",code:1,userInfo:[NSLocalizedDescriptionKey:msg]) }
Task { @MainActor in
 do {
    let dir=URL(fileURLWithPath:FileManager.default.currentDirectoryPath).appendingPathComponent("Inbox/Footage/Builds/demo-"+ISO8601DateFormatter().string(from:Date()).replacingOccurrences(of:":",with:"-"))
    try await pause(350)
    let content=try await SCShareableContent.excludingDesktopWindows(true,onScreenWindowsOnly:true)
    guard let target=content.windows.first(where:{$0.windowID==CGWindowID(win.windowNumber) && $0.owningApplication?.processID==ProcessInfo.processInfo.processIdentifier}) else { throw fail("Results window unavailable") }
    let filter=SCContentFilter(desktopIndependentWindow:target)
    let cfg=SCStreamConfiguration()
    cfg.width=1920;cfg.height=1200;cfg.showsCursor=false;cfg.capturesAudio=false;cfg.captureMicrophone=false
    cfg.ignoreShadowsSingleWindow=true
    cfg.minimumFrameInterval=CMTime(value:1,timescale:30)
    try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:false,attributes:[.posixPermissions:0o700])
    let stream=SCStream(filter:filter,configuration:cfg,delegate:nil)
    let rc=SCRecordingOutputConfiguration()
    rc.outputURL=dir.appendingPathComponent("lookup.mov")
    let output=SCRecordingOutput(configuration:rc,delegate:rec)
    try stream.addRecordingOutput(output)
    try await stream.startCapture()
    status.stringValue="Running   Tools/test_lookup.py"
    try await pause(600)
    let p=Process(), pipe=Pipe()
    p.executableURL=URL(fileURLWithPath:"/usr/bin/env")
    p.arguments=["python3","-u","-c","import sys,unittest; sys.path.insert(0,'Tools'); import test_lookup; unittest.main(module=test_lookup,testRunner=unittest.TextTestRunner(verbosity=2,descriptions=False))"]
    p.standardError=pipe;p.standardOutput=pipe
    var n=0
    try p.run()
    for try await line in pipe.fileHandleForReading.bytes.lines {
        guard let name=line.split(separator:" ").first, name.range(of:"^test_[a-z0-9_]+$",options:.regularExpression) != nil else {continue}
        let ok=line.hasSuffix(" ... ok")
        let row=rows[n % rows.count]
        row.stringValue=String(format:"%02d",n+1)+(ok ? "   PASS    " : "   CHECK   ")+name.dropFirst(5).replacingOccurrences(of:"_",with:" ")
        row.textColor=ok ? .white : .systemOrange
        n+=1
        status.stringValue="Running    /    \(n) results"
        win.displayIfNeeded()
    }
    p.waitUntilExit()
    let passed=p.terminationStatus==0 && n>0
    status.stringValue=passed ? "PASS    /    \(n) tests completed" : "CHECK    /    See test output locally"
    if !passed {status.textColor = .systemOrange}
    try await pause(500)
    try await pause(1600)
    try await stream.stopCapture()
    for _ in 0..<100 where !rec.finished && rec.error==nil {try await pause(100)}
    if let error=rec.error {throw error}
    guard rec.finished else {throw fail("Recording did not finalize")}
    let still=Process()
    still.executableURL=URL(fileURLWithPath:"/usr/bin/env")
    still.arguments=["ffmpeg","-n","-loglevel","error","-i",rc.outputURL.path,"-vf","reverse","-frames:v","1",dir.appendingPathComponent("result.png").path]
    try still.run()
    still.waitUntilExit()
    guard still.terminationStatus==0 && FileManager.default.fileExists(atPath:dir.appendingPathComponent("result.png").path) else {throw fail("Still extraction failed")}
    print(dir.path,status.stringValue)
    exit(passed ? 0 : 1)
 } catch {print(error.localizedDescription);exit(1)}
}
app.run()
