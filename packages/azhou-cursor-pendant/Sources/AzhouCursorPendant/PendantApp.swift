import AppKit
import CursorPendantMotion
import OSLog

@main
@MainActor
struct PendantApp {
    static func main() {
        let app = NSApplication.shared
        let delegate = PendantController()
        app.delegate = delegate
        app.setActivationPolicy(.accessory)
        withExtendedLifetime(delegate) {
            app.run()
        }
    }
}

@MainActor
final class PendantController: NSObject, NSApplicationDelegate {
    private let logger = Logger(subsystem: "lab.azhou.cursor-pendant", category: "App")
    private var panel: PendantPanel?
    private var statusItem: NSStatusItem?
    private var followingItem: NSMenuItem?
    private var motion: PendantMotion?
    private var reaction: PendantReaction?
    private var visibility = PendantVisibility()
    private var screenFrame: CGRect?
    private var timer: Timer?
    private var wantsFollowing = true

    func applicationDidFinishLaunching(_ notification: Notification) {
        func load(_ name: String) -> NSImage? {
            Bundle.main.url(forResource: name, withExtension: "png").flatMap(NSImage.init(contentsOf:))
        }
        guard let image = load("PendantIdle"), let blink = load("PendantBlink"),
              let hug = load("PendantHug") else {
            logger.error("Pendant images are missing from the application bundle")
            NSApp.terminate(nil)
            return
        }

        panel = PendantPanel(images: [.idle: image, .blink: blink, .hug: hug])
        addMenu(image: image)
        NSWorkspace.shared.notificationCenter.addObserver(
            self,
            selector: #selector(accessibilityOptionsChanged),
            name: NSWorkspace.accessibilityDisplayOptionsDidChangeNotification,
            object: nil
        )
        updateFollowing()
    }

    func applicationDidChangeScreenParameters(_ notification: Notification) {
        resetMotion()
        if timer != nil, wantsFollowing { tick() }
    }

    func applicationWillTerminate(_ notification: Notification) {
        timer?.invalidate()
        timer = nil
        panel?.orderOut(nil)
        NSWorkspace.shared.notificationCenter.removeObserver(self)
        if let statusItem {
            NSStatusBar.system.removeStatusItem(statusItem)
        }
    }

    private func addMenu(image: NSImage) {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        let mark = NSImage(size: NSSize(width: 18, height: 18), flipped: false) { bounds in
            image.draw(in: bounds)
            return true
        }
        mark.isTemplate = true
        item.button?.image = mark
        item.button?.setAccessibilityLabel(NSLocalizedString("Azhou Cursor Pendant", comment: ""))
        item.button?.toolTip = NSLocalizedString("Azhou Cursor Pendant", comment: "")
        let menu = NSMenu()
        let following = menu.addItem(withTitle: NSLocalizedString("Pause Following", comment: ""), action: #selector(toggleFollowing), keyEquivalent: "")
        following.target = self
        menu.addItem(.separator())
        let quit = menu.addItem(withTitle: NSLocalizedString("Quit Azhou Cursor Pendant", comment: ""), action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        quit.target = NSApp
        item.menu = menu
        followingItem = following
        statusItem = item
    }

    @objc private func toggleFollowing() {
        wantsFollowing.toggle()
        updateFollowing()
    }

    @objc private func accessibilityOptionsChanged(_ notification: Notification) {
        updateFollowing()
    }

    private func updateFollowing() {
        let reduced = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
        followingItem?.title = reduced ? NSLocalizedString("Reduce Motion is enabled", comment: "") : (wantsFollowing ? NSLocalizedString("Pause Following", comment: "") : NSLocalizedString("Resume Following", comment: ""))
        followingItem?.action = reduced ? nil : #selector(toggleFollowing)
        if reduced {
            visibility = PendantVisibility()
            stopFollowing()
            return
        }

        visibility.setVisible(wantsFollowing, at: ProcessInfo.processInfo.systemUptime)
        guard wantsFollowing, timer == nil else { return }
        tick()
        let nextTimer = Timer(timeInterval: 1.0 / 60, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated {
                self?.tick()
            }
        }
        RunLoop.main.add(nextTimer, forMode: .common)
        timer = nextTimer
    }

    private func stopFollowing() {
        timer?.invalidate()
        timer = nil
        resetMotion()
    }

    private func resetMotion() {
        motion = nil
        reaction = nil
        screenFrame = nil
        panel?.orderOut(nil)
    }

    private func tick() {
        let time = ProcessInfo.processInfo.systemUptime
        let opacity = CGFloat(visibility.opacity(at: time))
        if panel?.alphaValue != opacity { panel?.alphaValue = opacity }
        if !wantsFollowing {
            if opacity == 0 { stopFollowing() }
            return
        }

        let pointer = NSEvent.mouseLocation
        if screenFrame.map({ PendantMotion.screenContains(pointer, on: $0) }) != true {
            guard let frame = NSScreen.screens.first(where: {
                PendantMotion.screenContains(pointer, on: $0.frame)
            })?.frame else {
                if screenFrame != nil { resetMotion() }
                return
            }
            screenFrame = frame
            motion = PendantMotion(pointer: pointer, screen: frame, time: time)
        }

        if reaction == nil { reaction = PendantReaction(pointer: pointer, time: time) }
        let expression = reaction?.update(pointer: pointer, pressed: NSEvent.pressedMouseButtons & 1 != 0, time: time) ?? .idle
        if let pose = motion?.update(pointer: pointer, time: time) {
            panel?.show(pose, expression: expression)
        }
    }
}
