
import AppKit
import WebKit


let defaultOverlayURLString = "http://127.0.0.1:17873/"

let panelContentSize = NSSize(width: 330, height: 184)

let controlZoneWidth: CGFloat = 120

let reloadRetryInterval: TimeInterval = 3

let exitTitle = "退出悬浮窗"

let closeButtonEdgeInset: CGFloat = 4

let closeButtonSide: CGFloat = 20


final class PanelDragView: NSView {

    override var mouseDownCanMoveWindow: Bool { true }

    override func mouseDown(with event: NSEvent) {
        window?.performDrag(with: event)
    }
}

final class OverlayContentView: NSView {

    var onHoverChange: ((Bool) -> Void)?

    private var hoverArea: NSTrackingArea?

    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        if let hoverArea {
            removeTrackingArea(hoverArea)
        }
        let area = NSTrackingArea(rect: .zero,
                                  options: [.mouseEnteredAndExited, .activeAlways, .inVisibleRect],
                                  owner: self,
                                  userInfo: nil)
        addTrackingArea(area)
        hoverArea = area
    }

    override func mouseEntered(with event: NSEvent) {
        guard event.trackingArea === hoverArea else { return }
        onHoverChange?(true)
    }

    override func mouseExited(with event: NSEvent) {
        guard event.trackingArea === hoverArea else { return }
        onHoverChange?(false)
    }
}

final class OverlayCloseButton: NSButton {

    override func acceptsFirstMouse(for sender: NSEvent?) -> Bool {
        true
    }

    override var isHighlighted: Bool {
        didSet {
            needsDisplay = true
        }
    }

    override func draw(_ dirtyRect: NSRect) {
        let dark = effectiveAppearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua
        let alpha: CGFloat = isHighlighted ? (dark ? 0.32 : 0.18) : (dark ? 0.2 : 0.1)
        NSColor(white: dark ? 1 : 0, alpha: alpha).setFill()
        NSBezierPath(ovalIn: bounds.insetBy(dx: 1, dy: 1)).fill()
        super.draw(dirtyRect)
    }
}

final class OverlayPanel: NSPanel, WKNavigationDelegate {

    private let overlayURL: URL

    private let contentSize: NSSize

    private let webView: WKWebView

    private let closeButton: OverlayCloseButton

    private let exitMenu = NSMenu()

    init(url: URL, contentSize: NSSize) {
        self.overlayURL = url
        self.contentSize = contentSize

        let configuration = WKWebViewConfiguration()
        let webView = WKWebView(frame: NSRect(origin: .zero, size: contentSize),
                                configuration: configuration)
        webView.underPageBackgroundColor = .clear
        self.webView = webView

        let closeButton = OverlayCloseButton(frame: NSRect(x: closeButtonEdgeInset,
                                                           y: contentSize.height - closeButtonEdgeInset - closeButtonSide,
                                                           width: closeButtonSide,
                                                           height: closeButtonSide))
        closeButton.isBordered = false
        closeButton.imagePosition = .imageOnly
        closeButton.image = NSImage(systemSymbolName: "xmark", accessibilityDescription: exitTitle)?
            .withSymbolConfiguration(NSImage.SymbolConfiguration(pointSize: 9, weight: .bold))
        closeButton.contentTintColor = .labelColor
        closeButton.toolTip = exitTitle
        closeButton.setAccessibilityLabel(exitTitle)
        closeButton.isHidden = true
        closeButton.autoresizingMask = [.maxXMargin, .minYMargin]
        self.closeButton = closeButton

        super.init(contentRect: NSRect(origin: .zero, size: contentSize),
                   styleMask: [.borderless, .nonactivatingPanel],
                   backing: .buffered,
                   defer: false)

        level = .floating
        collectionBehavior = [.canJoinAllSpaces, .stationary]

        isOpaque = false
        backgroundColor = .clear
        hasShadow = false

        isMovableByWindowBackground = true

        hidesOnDeactivate = false

        let container = OverlayContentView(frame: NSRect(origin: .zero, size: contentSize))
        container.onHoverChange = { [weak self] hovering in
            self?.setCloseButtonShown(hovering)
        }
        webView.autoresizingMask = [.width, .height]
        container.addSubview(webView)
        let dragView = PanelDragView(frame: NSRect(origin: .zero,
                                                  size: NSSize(width: max(0, contentSize.width - controlZoneWidth),
                                                               height: contentSize.height)))
        dragView.autoresizingMask = [.width, .height]
        container.addSubview(dragView)
        container.addSubview(closeButton)
        contentView = container

        closeButton.target = self
        closeButton.action = #selector(exitOverlay(_:))
        let exitItem = exitMenu.addItem(withTitle: exitTitle, action: #selector(exitOverlay(_:)), keyEquivalent: "")
        exitItem.target = self

        webView.navigationDelegate = self
        load()
    }

    func load() {
        webView.load(URLRequest(url: overlayURL))
    }

    private func setCloseButtonShown(_ shown: Bool) {
        closeButton.isHidden = !shown
    }

    @objc private func exitOverlay(_ sender: Any?) {
        NSApplication.shared.terminate(nil)
    }

    override func sendEvent(_ event: NSEvent) {
        let contextClick = event.type == .rightMouseDown ||
            (event.type == .leftMouseDown && event.modifierFlags.contains(.control))
        if contextClick {
            exitMenu.popUp(positioning: nil, at: event.locationInWindow, in: contentView)
            return
        }
        super.sendEvent(event)
    }

    private func scheduleReload() {
        Task { @MainActor [weak self] in
            try? await Task.sleep(nanoseconds: UInt64(reloadRetryInterval * 1_000_000_000))
            self?.load()
        }
    }


    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        NSLog("[OverlayPanel] 页面加载失败(%@),%.0f 秒后重试", error.localizedDescription, reloadRetryInterval)
        scheduleReload()
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        NSLog("[OverlayPanel] 无法连接服务(%@),%.0f 秒后重试", error.localizedDescription, reloadRetryInterval)
        scheduleReload()
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        NSLog("[OverlayPanel] WebContent 进程退出,自动重新加载")
        load()
    }
}


@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {

    private var panel: OverlayPanel?

    func applicationDidFinishLaunching(_ notification: Notification) {
        let arguments = Array(CommandLine.arguments.dropFirst())
        var urlString: String?
        var size = panelContentSize
        var origin: NSPoint?
        var idx = 0
        while idx < arguments.count {
            let arg = arguments[idx]
            if arg == "--size", idx + 1 < arguments.count {
                let parts = arguments[idx + 1].split(separator: "x").compactMap { Double($0) }
                if parts.count == 2 { size = NSSize(width: parts[0], height: parts[1]) }
                idx += 2
            } else if arg == "--pos", idx + 1 < arguments.count {
                let parts = arguments[idx + 1].split(separator: ",").compactMap { Double($0) }
                if parts.count == 2 { origin = NSPoint(x: parts[0], y: parts[1]) }
                idx += 2
            } else {
                if urlString == nil { urlString = arg }
                idx += 1
            }
        }

        guard let url = URL(string: urlString ?? defaultOverlayURLString), url.scheme != nil, url.host != nil else {
            FileHandle.standardError.write(Data("[OverlayPanel] 无效 URL:\(urlString ?? "(nil)")\n".utf8))
            NSApplication.shared.terminate(self)
            return
        }

        let panel = OverlayPanel(url: url, contentSize: size)

        if let origin {
            panel.setFrameOrigin(origin)
        } else if let visibleFrame = NSScreen.main?.visibleFrame {
            let x = visibleFrame.maxX - size.width - 16
            let y = visibleFrame.maxY - size.height - 16
            panel.setFrameOrigin(NSPoint(x: x, y: y))
        }

        panel.orderFrontRegardless()
        self.panel = panel
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }
}


@main
enum OverlayPanelApp {

    @MainActor
    static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)

        let delegate = AppDelegate()
        app.delegate = delegate

        withExtendedLifetime(delegate) {
            app.run()
        }
    }
}
