// SPDX-License-Identifier: Apache-2.0
// HyperSpace Node v1.06 — Native macOS Menu Bar App (NSStatusBar, zero Python/pystray deps)

import Cocoa

final class HyperSpaceMenuDelegate: NSObject, NSApplicationDelegate {
    private var statusItem: NSStatusItem!
    private var onboardingPort: String = ProcessInfo.processInfo.environment["HYPERSPACE_ONBOARDING_PORT"] ?? "8088"
    private var cpPort: String = ProcessInfo.processInfo.environment["HYPERSPACE_CP_PORT"] ?? "8085"
    private var onboardingUp = false
    private var cpUp = false
    private var timer: Timer?

    private var statusLineOnboarding = NSMenuItem(title: "Onboarding: controllo…", action: nil, keyEquivalent: "")
    private var statusLineCP = NSMenuItem(title: "Control Plane: controllo…", action: nil, keyEquivalent: "")

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)

        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.isVisible = true
        if let button = statusItem.button {
            button.image = Self.makeZeroZeroIcon()
            button.imagePosition = .imageOnly
            button.title = ""
            button.toolTip = "HyperSpace Node v1.06 (00)"
        }

        buildMenu()
        startBackendServicesIfNeeded()
        refreshStatus()
        timer = Timer.scheduledTimer(withTimeInterval: 8.0, repeats: true) { [weak self] _ in
            self?.refreshStatus()
        }
    }

    private static func makeZeroZeroIcon() -> NSImage {
        let size = NSSize(width: 28, height: 18)
        let image = NSImage(size: size, flipped: false) { rect in
            let pill = rect.insetBy(dx: 1, dy: 1.5)
            let path = NSBezierPath(roundedRect: pill, xRadius: 5, yRadius: 5)
            path.lineWidth = 1.6
            NSColor.black.setStroke()
            path.stroke()

            let attrs: [NSAttributedString.Key: Any] = [
                .font: NSFont.monospacedDigitSystemFont(ofSize: 11.5, weight: .bold),
                .foregroundColor: NSColor.black,
            ]
            let text = NSString(string: "00")
            let tSize = text.size(withAttributes: attrs)
            let origin = NSPoint(
                x: rect.midX - tSize.width / 2.0,
                y: rect.midY - tSize.height / 2.0 - 0.3
            )
            text.draw(at: origin, withAttributes: attrs)
            return true
        }
        image.isTemplate = true
        return image
    }

    private func buildMenu() {
        let menu = NSMenu()

        let missionItem = NSMenuItem(title: "Apri Mission Control (:\(cpPort))", action: #selector(openMissions), keyEquivalent: "m")
        missionItem.target = self
        menu.addItem(missionItem)

        let onbItem = NSMenuItem(title: "Apri Onboarding (:\(onboardingPort))", action: #selector(openOnboarding), keyEquivalent: "o")
        onbItem.target = self
        menu.addItem(onbItem)

        let dashItem = NSMenuItem(title: "Apri Dashboard (:\(cpPort))", action: #selector(openDashboard), keyEquivalent: "d")
        dashItem.target = self
        menu.addItem(dashItem)

        menu.addItem(NSMenuItem.separator())

        statusLineOnboarding.isEnabled = false
        statusLineCP.isEnabled = false
        menu.addItem(statusLineOnboarding)
        menu.addItem(statusLineCP)

        menu.addItem(NSMenuItem.separator())

        let refreshItem = NSMenuItem(title: "Aggiorna stato", action: #selector(refreshClicked), keyEquivalent: "r")
        refreshItem.target = self
        menu.addItem(refreshItem)

        let quitItem = NSMenuItem(title: "Esci HyperSpace Node", action: #selector(quitApp), keyEquivalent: "q")
        quitItem.target = self
        menu.addItem(quitItem)

        statusItem.menu = menu
    }

    @objc private func openMissions() {
        openURL("http://127.0.0.1:\(cpPort)/missions.html")
    }

    @objc private func openOnboarding() {
        openURL("http://127.0.0.1:\(onboardingPort)")
    }

    @objc private func openDashboard() {
        openURL("http://127.0.0.1:\(cpPort)/dashboard")
    }

    @objc private func refreshClicked() {
        refreshStatus()
    }

    @objc private func quitApp() {
        NSApp.terminate(nil)
    }

    private func startBackendServicesIfNeeded() {
        let bundleURL = Bundle.main.bundleURL
        let scriptURL = bundleURL.appendingPathComponent("Contents/MacOS/start-services.sh")
        guard FileManager.default.isExecutableFile(atPath: scriptURL.path) else { return }
        DispatchQueue.global(qos: .utility).async {
            let proc = Process()
            proc.executableURL = URL(fileURLWithPath: "/bin/bash")
            proc.arguments = [scriptURL.path]
            proc.standardOutput = FileHandle.nullDevice
            proc.standardError = FileHandle.nullDevice
            try? proc.run()
        }
    }

    private func openURL(_ raw: String) {
        if let url = URL(string: raw) {
            NSWorkspace.shared.open(url)
        }
    }

    private func probe(_ urlString: String, completion: @escaping (Bool) -> Void) {
        guard let url = URL(string: urlString) else {
            completion(false)
            return
        }
        var req = URLRequest(url: url)
        req.timeoutInterval = 1.5
        URLSession.shared.dataTask(with: req) { _, resp, err in
            let ok = (err == nil) && ((resp as? HTTPURLResponse)?.statusCode ?? 0) < 500
            completion(ok)
        }.resume()
    }

    private func refreshStatus() {
        let onbURL = "http://127.0.0.1:\(onboardingPort)/api/health"
        let cpURL = "http://127.0.0.1:\(cpPort)/health"
        probe(onbURL) { [weak self] ok in
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.onboardingUp = ok
                self.statusLineOnboarding.title = ok
                    ? "● Onboarding :\(self.onboardingPort) online"
                    : "○ Onboarding :\(self.onboardingPort) offline"
            }
        }
        probe(cpURL) { [weak self] ok in
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.cpUp = ok
                self.statusLineCP.title = ok
                    ? "● Control Plane :\(self.cpPort) online"
                    : "○ Control Plane :\(self.cpPort) offline"
            }
        }
    }
}

let app = NSApplication.shared
let delegate = HyperSpaceMenuDelegate()
app.delegate = delegate
app.run()
