
import AppKit
import WebKit


let defaultOverlayURLString = "http://127.0.0.1:17873/"

let panelContentSize = NSSize(width: 330, height: 184)

let controlZoneWidth: CGFloat = 120

let reloadRetryInterval: TimeInterval = 3


final class PanelDragView: NSView {

    override var mouseDownCanMoveWindow: Bool { true }

    override func mouseDown(with event: NSEvent) {
        window?.performDrag(with: event)
    }
}

final class OverlayPanel: NSPanel, WKNavigationDelegate {

    private let overlayURL: URL

    private let contentSize: NSSize

    private let webView: WKWebView

    init(url: URL, contentSize: NSSize) {
        self.overlayURL = url
        self.contentSize = contentSize

        let configuration = WKWebViewConfiguration()
        let webView = WKWebView(frame: NSRect(origin: .zero, size: contentSize),
                                configuration: configuration)
        webView.underPageBackgroundColor = .clear
        self.webView = webView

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

        let container = NSView(frame: NSRect(origin: .zero, size: contentSize))
        webView.autoresizingMask = [.width, .height]
        container.addSubview(webView)
        let dragView = PanelDragView(frame: NSRect(origin: .zero,
                                                  size: NSSize(width: max(0, contentSize.width - controlZoneWidth),
                                                               height: contentSize.height)))
        dragView.autoresizingMask = [.width, .height]
        container.addSubview(dragView)
        contentView = container

        webView.navigationDelegate = self
        load()
    }

    func load() {
        webView.load(URLRequest(url: overlayURL))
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

        app.run()
    }
}
