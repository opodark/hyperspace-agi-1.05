// SPDX-License-Identifier: Apache-2.0
import AppKit
import Darwin
import Foundation
import SwiftUI

public struct CockpitSnapshot: Sendable {
    public var connected: Bool = false
    public var inputSource: String = "muse_osc"
    public var controlMode: String = "closed_loop_auto"
    public var activePreset: String = "neupulse_mns_10hz"
    public var stimArmed: Bool = false
    public var policyReason: String = "Standby: waiting for real Muse 2 EEG or Smartwatch stream"
    public var muEntrainment: Double = 0.0
    public var motorUrge: Double = 0.0
    public var calmIndex: Double = 0.0
    public var focusIndex: Double = 0.0
    public var iafHz: Double = 0.0
    public var signalQuality: Double = 0.0
    public var horseshoe: [Double] = [4.0, 4.0, 4.0, 4.0]
    public var bandsRel: [String: Double] = [:]
    public var hrBpm: Double = 0.0
    public var rmssdMs: Double = 0.0
    public var hasLiveEeg: Bool = false
    public var hasLiveWatch: Bool = false
    public var stimEnabled: Bool = false
    public var estopActive: Bool = false
    public var stimFreqHz: Double = 10.0
    public var stimWidthUs: Int = 200
    public var stimCurrentMa: Double = 0.0
    public var stimTargetMa: Double = 0.0
    public var burstGateOpen: Bool = false
    public var layaVerdict: String = "STANDBY"
    public var layaConfidence: Double = 0.0
    public var layaValidSignal: Double = 0.0
    public var layaAbstention: Bool = true
    public var np01Hex: String = "--"
    public var waveform: [String: [Double]] = [:]
}

@MainActor
public final class NeuroPulseCockpitClient: ObservableObject {
    @Published public var baseUrl: String = "http://127.0.0.1:8096"
    @Published public var snapshot = CockpitSnapshot()
    @Published public var sliderFreq: Double = 10.0
    @Published public var sliderMa: Double = 6.5

    private var timer: Timer?

    public init() {}

    public func startPolling() {
        timer?.invalidate()
        let t = Timer(timeInterval: 0.16, repeats: true) { [weak self] _ in
            Task { @MainActor in
                await self?.fetchStatus()
            }
        }
        t.tolerance = 0.03
        RunLoop.main.add(t, forMode: .common)
        timer = t
        Task { await fetchStatus() }
    }

    public func stopPolling() {
        timer?.invalidate()
        timer = nil
    }

    public func fetchStatus() async {
        guard let url = URL(string: "\(baseUrl)/api/status") else { return }
        var req = URLRequest(url: url)
        req.timeoutInterval = 1.5
        do {
            let (data, resp) = try await URLSession.shared.data(for: req)
            guard let http = resp as? HTTPURLResponse, http.statusCode == 200 else { return }
            if let parsed = parseSnapshot(data) {
                snapshot = parsed
            }
        } catch {
            snapshot.connected = false
        }
    }

    public func postJson(_ path: String, body: [String: Any]) async {
        guard let url = URL(string: "\(baseUrl)\(path)") else { return }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)
        do {
            let (data, resp) = try await URLSession.shared.data(for: req)
            guard let http = resp as? HTTPURLResponse, http.statusCode == 200 else { return }
            if let parsed = parseSnapshot(data) {
                snapshot = parsed
            }
        } catch {
            snapshot.connected = false
        }
    }

    private func parseSnapshot(_ data: Data) -> CockpitSnapshot? {
        guard let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return nil
        }
        var s = CockpitSnapshot()
        s.connected = true
        s.inputSource = root["input_source"] as? String ?? "muse_osc"
        s.controlMode = root["control_mode"] as? String ?? "closed_loop_auto"
        s.activePreset = root["active_preset"] as? String ?? "neupulse_mns_10hz"
        s.stimArmed = root["stim_armed"] as? Bool ?? false
        s.policyReason = root["policy_reason"] as? String ?? ""
        s.np01Hex = root["np01_frame_hex"] as? String ?? "--"

        if let feat = root["eeg_features"] as? [String: Any] {
            s.muEntrainment = feat["mu_alpha_entrainment"] as? Double ?? 0.0
            s.motorUrge = feat["motor_urge_index"] as? Double ?? 0.0
            s.calmIndex = feat["calm_index"] as? Double ?? 0.0
            s.focusIndex = feat["focus_index"] as? Double ?? 0.0
            s.iafHz = feat["individual_alpha_freq_hz"] as? Double ?? 0.0
            s.signalQuality = feat["signal_quality"] as? Double ?? 0.0
            if let hs = feat["horseshoe"] as? [Double] { s.horseshoe = hs }
            if let br = feat["bands_rel"] as? [String: Double] { s.bandsRel = br }
            if let laya = feat["laya_decision"] as? [String: Any] {
                s.layaVerdict = (laya["verdict"] as? String ?? "standby").uppercased()
                s.layaConfidence = laya["confidence"] as? Double ?? 0.0
                s.layaValidSignal = laya["p_valid_signal"] as? Double ?? 0.0
                s.layaAbstention = laya["abstention"] as? Bool ?? true
            }
        }
        if let hrv = root["hrv"] as? [String: Any] {
            s.hrBpm = hrv["hr_bpm"] as? Double ?? 0.0
            s.rmssdMs = hrv["rmssd_ms"] as? Double ?? 0.0
        }
        if let bio = root["biometrics"] as? [String: Any] {
            let bioHr = bio["hr_bpm"] as? Double ?? 0.0
            if s.hrBpm <= 0.0 && bioHr > 0.0 {
                s.hrBpm = bioHr
            }
        }
        if let wf = root["waveform_preview"] as? [String: [Double]] {
            s.waveform = wf
        }
        s.hasLiveEeg = s.signalQuality > 0.0
        s.hasLiveWatch = s.hrBpm > 0.0
        if let stim = root["stimulator"] as? [String: Any] {
            s.stimEnabled = stim["enabled"] as? Bool ?? false
            s.estopActive = stim["estop_active"] as? Bool ?? false
            s.stimFreqHz = stim["frequency_hz"] as? Double ?? 10.0
            s.stimWidthUs = stim["pulse_width_us"] as? Int ?? 200
            s.stimCurrentMa = stim["current_ma"] as? Double ?? 0.0
            s.stimTargetMa = stim["target_current_ma"] as? Double ?? 0.0
            s.burstGateOpen = stim["burst_gate_open"] as? Bool ?? false
        }
        return s
    }
}

@MainActor
public final class EmbeddedServerManager: ObservableObject {
    @Published public private(set) var lanIp: String = "127.0.0.1"
    @Published public private(set) var serverStatus: String = "Checking :8096..."
    @Published public private(set) var managedByApp: Bool = false

    private var serverProcess: Process?

    public init() {
        self.lanIp = Self.resolveLanIPv4()
    }

    public static func resolveLanIPv4() -> String {
        var ifaddr: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&ifaddr) == 0, let first = ifaddr else { return "127.0.0.1" }
        defer { freeifaddrs(ifaddr) }

        var fallbackIp: String?
        var ptr: UnsafeMutablePointer<ifaddrs>? = first
        while let cur = ptr {
            defer { ptr = cur.pointee.ifa_next }
            guard let sa = cur.pointee.ifa_addr, sa.pointee.sa_family == UInt8(AF_INET) else { continue }
            let name = String(cString: cur.pointee.ifa_name)
            var host = [CChar](repeating: 0, count: Int(NI_MAXHOST))
            if getnameinfo(sa, socklen_t(sa.pointee.sa_len), &host, socklen_t(host.count), nil, 0, NI_NUMERICHOST) == 0 {
                let ip = String(cString: host)
                if ip == "127.0.0.1" || ip.hasPrefix("169.254.") { continue }
                if name == "en0" { return ip }
                if fallbackIp == nil && !name.hasPrefix("utun") { fallbackIp = ip }
            }
        }
        return fallbackIp ?? "127.0.0.1"
    }

    private func isHealthReachable() async -> Bool {
        guard let url = URL(string: "http://127.0.0.1:8096/health") else { return false }
        var req = URLRequest(url: url)
        req.timeoutInterval = 1.0
        do {
            let (_, resp) = try await URLSession.shared.data(for: req)
            return (resp as? HTTPURLResponse)?.statusCode == 200
        } catch {
            return false
        }
    }

    private func findPythonExecutable() -> String? {
        let candidates = [
            "/Users/opo/hyperspace-agi-1.04/.venv/bin/python",
            "/Library/Frameworks/Python.framework/Versions/3.14/bin/python3",
            "/opt/homebrew/bin/python3",
            "/usr/local/bin/python3",
            "/usr/bin/python3",
        ]
        for path in candidates where FileManager.default.isExecutableFile(atPath: path) {
            return path
        }
        return nil
    }

    private func findServerScript() -> URL? {
        if let resUrl = Bundle.main.resourceURL {
            let bundled = resUrl.appendingPathComponent("server/scripts/neuropulse_service.py")
            if FileManager.default.fileExists(atPath: bundled.path) {
                return bundled
            }
        }
        let workspaceFallbacks = [
            "/Users/opo/hyperspace-agi-1.04/scripts/neuropulse_service.py",
            "/Users/opo/00neuropulse/python/scripts/neuropulse_service.py",
        ]
        for path in workspaceFallbacks where FileManager.default.fileExists(atPath: path) {
            return URL(fileURLWithPath: path)
        }
        return nil
    }

    public func ensureServerRunning() async {
        lanIp = Self.resolveLanIPv4()
        if await isHealthReachable() {
            managedByApp = (serverProcess?.isRunning == true)
            serverStatus = managedByApp ? "Online (Embedded :8096)" : "Online (External :8096)"
            return
        }
        startEmbeddedServer()
    }

    public func startEmbeddedServer() {
        lanIp = Self.resolveLanIPv4()
        if let proc = serverProcess, proc.isRunning {
            serverStatus = "Online (Embedded :8096)"
            return
        }
        guard let pythonPath = findPythonExecutable(), let scriptUrl = findServerScript() else {
            serverStatus = "Bundled Python/Server not found"
            return
        }

        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: pythonPath)
        proc.arguments = [scriptUrl.path, "--host", "0.0.0.0", "--port", "8096"]
        let serverRoot = scriptUrl.deletingLastPathComponent().deletingLastPathComponent()
        proc.currentDirectoryURL = serverRoot
        proc.standardOutput = FileHandle.nullDevice
        proc.standardError = FileHandle.nullDevice
        proc.terminationHandler = { [weak self] _ in
            Task { @MainActor in
                self?.managedByApp = false
                if self?.serverStatus.contains("Embedded") == true {
                    self?.serverStatus = "Stopped (:8096)"
                }
            }
        }

        do {
            try proc.run()
            serverProcess = proc
            managedByApp = true
            serverStatus = "Starting Embedded :8096..."
        } catch {
            managedByApp = false
            serverStatus = "Launch error: \(error.localizedDescription)"
        }
    }

    public func stopManagedServer() {
        if let proc = serverProcess, proc.isRunning {
            proc.terminate()
        }
        serverProcess = nil
        managedByApp = false
    }

    public func restartServer() async {
        stopManagedServer()
        // Stop any detached daemon holding :8096 when operator explicitly requests Restart Server
        let killer = Process()
        killer.executableURL = URL(fileURLWithPath: "/usr/bin/pkill")
        killer.arguments = ["-f", "neuropulse_service.py"]
        try? killer.run()
        killer.waitUntilExit()
        try? await Task.sleep(nanoseconds: 400_000_000)
        startEmbeddedServer()
    }

    public func openWebDashboard() {
        if let url = URL(string: "http://127.0.0.1:8096") {
            NSWorkspace.shared.open(url)
        }
    }
}

struct EegOscilloscopeView: View {
    let buffers: [String: [Double]]
    private let channels: [(name: String, color: Color)] = [
        ("TP9", Color(red: 0.06, green: 0.73, blue: 0.51)),
        ("AF7", Color(red: 0.02, green: 0.71, blue: 0.83)),
        ("AF8", Color(red: 0.66, green: 0.33, blue: 0.97)),
        ("TP10", Color(red: 0.96, green: 0.62, blue: 0.04)),
    ]

    var body: some View {
        Canvas { ctx, size in
            let laneH = size.height / 4.0
            for idx in 1..<4 {
                let y = laneH * Double(idx)
                var line = Path()
                line.move(to: CGPoint(x: 0, y: y))
                line.addLine(to: CGPoint(x: size.width, y: y))
                ctx.stroke(line, with: .color(.white.opacity(0.08)), lineWidth: 1)
            }

            for (idx, item) in channels.enumerated() {
                let samples = buffers[item.name] ?? []
                let midY = laneH * Double(idx) + laneH * 0.5
                ctx.draw(
                    Text(item.name).font(.system(size: 11, weight: .bold, design: .monospaced)).foregroundColor(item.color),
                    at: CGPoint(x: 24, y: laneH * Double(idx) + 12)
                )
                guard samples.count > 1 else { continue }
                var path = Path()
                for (i, val) in samples.enumerated() {
                    let x = (Double(i) / Double(samples.count - 1)) * size.width
                    let clamped = max(-90.0, min(90.0, val))
                    let y = midY - (clamped / 95.0) * (laneH * 0.42)
                    if i == 0 {
                        path.move(to: CGPoint(x: x, y: y))
                    } else {
                        path.addLine(to: CGPoint(x: x, y: y))
                    }
                }
                ctx.stroke(path, with: .color(item.color), lineWidth: 1.6)
            }
        }
        .background(Color(red: 0.03, green: 0.035, blue: 0.045))
        .cornerRadius(8)
        .overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.white.opacity(0.1), lineWidth: 1))
    }
}

struct KpiTile: View {
    let title: String
    let value: String
    let subtitle: String
    let accent: Color

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(title.uppercased())
                .font(.system(size: 10, weight: .semibold, design: .monospaced))
                .foregroundColor(.secondary)
            Text(value)
                .font(.system(size: 20, weight: .bold, design: .monospaced))
                .foregroundColor(accent)
            Text(subtitle)
                .font(.system(size: 10, design: .monospaced))
                .foregroundColor(.secondary)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(10)
        .background(Color(red: 0.06, green: 0.07, blue: 0.09))
        .cornerRadius(8)
        .overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.white.opacity(0.08), lineWidth: 1))
    }
}

struct NeuroPulseContentView: View {
    @StateObject private var ble = Muse2BluetoothManager()
    @StateObject private var wristband = WristbandBluetoothManager()
    @StateObject private var cockpit = NeuroPulseCockpitClient()
    @StateObject private var server = EmbeddedServerManager()

    var body: some View {
        let s = cockpit.snapshot
        let flatWave: [String: [Double]] = [
            "TP9": Array(repeating: 0.0, count: 160),
            "AF7": Array(repeating: 0.0, count: 160),
            "AF8": Array(repeating: 0.0, count: 160),
            "TP10": Array(repeating: 0.0, count: 160),
        ]
        let hasMuseDirect = ble.isConnected && ble.packetsReceived > 0
        let activeWave = hasMuseDirect ? ble.buffers : (s.hasLiveEeg ? s.waveform : flatWave)
        let activeHorseshoe = hasMuseDirect ? ble.horseshoe : (s.hasLiveEeg ? s.horseshoe : [4.0, 4.0, 4.0, 4.0])
        let muVal = hasMuseDirect ? ble.muEntrainment : (s.hasLiveEeg ? s.muEntrainment : 0.0)
        let urgeVal = hasMuseDirect ? ble.motorUrge : (s.hasLiveEeg ? s.motorUrge : 0.0)
        let calmVal = hasMuseDirect ? ble.calmIndex : (s.hasLiveEeg ? s.calmIndex : 0.0)
        let focusVal = hasMuseDirect ? ble.focusIndex : (s.hasLiveEeg ? s.focusIndex : 0.0)
        let iafVal = hasMuseDirect ? ble.iafHz : (s.hasLiveEeg ? s.iafHz : 0.0)
        let qualVal = hasMuseDirect ? ble.signalQuality : (s.hasLiveEeg ? s.signalQuality : 0.0)

        let activeHrBpm: Double = {
            if wristband.bleHrBpm > 0 { return wristband.bleHrBpm }
            if s.hasLiveWatch && !(ble.ppgHrBpm > 0 && abs(s.hrBpm - ble.ppgHrBpm) < 0.2 && s.rmssdMs == 0) {
                return s.hrBpm
            }
            if ble.ppgHrBpm > 0 { return ble.ppgHrBpm }
            if s.hasLiveWatch { return s.hrBpm }
            return 0.0
        }()
        let activeRmssdMs: Double = {
            if wristband.bleHrBpm > 0 { return wristband.bleRmssdMs }
            if s.hasLiveWatch && !(ble.ppgHrBpm > 0 && abs(s.hrBpm - ble.ppgHrBpm) < 0.2 && s.rmssdMs == 0) {
                return s.rmssdMs
            }
            if ble.ppgHrBpm > 0 { return ble.ppgRmssdMs }
            return s.rmssdMs
        }()
        let hrSourceSubtitle: String = {
            if wristband.bleHrBpm > 0 {
                return String(format: "Watch BLE 0x180D · RMSSD %.1f ms", activeRmssdMs)
            }
            if s.hasLiveWatch && !(ble.ppgHrBpm > 0 && abs(s.hrBpm - ble.ppgHrBpm) < 0.2 && s.rmssdMs == 0) {
                return String(format: "Watch Wi-Fi · RMSSD %.1f ms", activeRmssdMs)
            }
            if ble.ppgHrBpm > 0 {
                return String(format: "Muse 2 PPG (%d pkts) · %.1f ms", ble.ppgPacketsReceived, activeRmssdMs)
            }
            if ble.isConnected && ble.ppgPacketsReceived > 0 {
                return "Muse PPG warming up (\(ble.ppgPacketsReceived) pkts)..."
            }
            return "No Watch / PPG"
        }()

        VStack(spacing: 12) {
            // Header
            HStack(spacing: 8) {
                Circle()
                    .fill(s.estopActive ? Color.red : (ble.isConnected || s.connected ? Color.green : Color.orange))
                    .frame(width: 10, height: 10)
                VStack(alignment: .leading, spacing: 2) {
                    Text("NeuroPulse · Apple Silicon Cockpit")
                        .font(.system(size: 15, weight: .bold))
                    HStack(spacing: 4) {
                        Text("Muse 2: \(ble.connectionStatus)")
                        if let batt = ble.batteryPercent {
                            Image(systemName: batt <= 20.0 ? "battery.25" : (batt <= 50.0 ? "battery.50" : "battery.100"))
                                .foregroundColor(batt <= 20.0 ? .red : (batt <= 35.0 ? .orange : .green))
                            Text(String(format: "%.0f%%", batt))
                                .fontWeight(.bold)
                                .foregroundColor(batt <= 20.0 ? .red : .primary)
                            if batt <= 20.0 {
                                Text("LOW BATT / BROWNOUT")
                                    .font(.system(size: 8, weight: .bold))
                                    .foregroundColor(.red)
                            }
                        }
                        Text("· Watch/BLE: \(wristband.connectionStatus)")
                    }
                    .font(.system(size: 10, design: .monospaced))
                    .foregroundColor(.secondary)
                    Text("Server: http://\(server.lanIp):8096 (\(s.connected ? (server.managedByApp ? "EMBEDDED ONLINE" : "ONLINE") : server.serverStatus))")
                        .font(.system(size: 10, design: .monospaced))
                        .foregroundColor(s.connected ? .green : .orange)
                }
                Spacer()

                Button("Web UI") { server.openWebDashboard() }
                    .controlSize(.small)
                Button("Restart Server") { Task { await server.restartServer() } }
                    .controlSize(.small)

                // Muse 2 BLE Controls
                if ble.isConnected {
                    Button("Disconnect Muse") { ble.disconnect() }
                        .controlSize(.small)
                } else if ble.isScanning {
                    Button("Stop Muse Scan") { ble.stopScan() }
                        .controlSize(.small)
                } else {
                    Button("Scan Muse 2") { ble.startScan() }
                        .controlSize(.small)
                }

                // Wristband / BLE HR Controls
                if wristband.isConnected {
                    Button("Disconnect Watch/Wrist") { wristband.disconnect() }
                        .controlSize(.small)
                } else if wristband.isScanning {
                    Button("Stop Wrist Scan") { wristband.stopScan() }
                        .controlSize(.small)
                } else {
                    Button("Scan Wrist/HR") { wristband.startScan() }
                        .controlSize(.small)
                }

                // Global E-STOP
                if s.estopActive {
                    Button("RESET E-STOP") {
                        Task { await cockpit.postJson("/api/stim/estop", body: ["active": false]) }
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(.green)
                    .controlSize(.small)
                } else {
                    Button("E-STOP") {
                        Task { await cockpit.postJson("/api/stim/estop", body: ["active": true, "reason": "macos_estop"]) }
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(.red)
                    .controlSize(.small)
                }
            }
            .padding(12)
            .background(Color(red: 0.06, green: 0.07, blue: 0.09))
            .cornerRadius(10)

            // Discovered Muse BLE devices list (if any)
            if !ble.discoveredDevices.isEmpty && !ble.isConnected {
                HStack(spacing: 8) {
                    Text("Found Muse Headsets:")
                        .font(.system(size: 11, weight: .semibold, design: .monospaced))
                        .foregroundColor(.secondary)
                    ForEach(ble.discoveredDevices) { dev in
                        Button("\(dev.name) (\(dev.rssi) dBm)") {
                            ble.connect(deviceId: dev.id)
                            Task { await cockpit.postJson("/api/mode", body: ["input_source": "muse_osc"]) }
                        }
                    }
                    Spacer()
                }
                .padding(.horizontal, 4)
            }

            // Discovered Wristbands / BLE HR watches list (if any)
            if !wristband.discoveredWristbands.isEmpty && !wristband.isConnected {
                HStack(spacing: 8) {
                    Text("Found Wristbands / BLE HR:")
                        .font(.system(size: 11, weight: .semibold, design: .monospaced))
                        .foregroundColor(.secondary)
                    ForEach(wristband.discoveredWristbands) { dev in
                        Button("\(dev.name) (\(dev.rssi) dBm)") {
                            wristband.connect(id: dev.id)
                        }
                    }
                    Spacer()
                }
                .padding(.horizontal, 4)
            }

            // KPI Strip
            HStack(spacing: 10) {
                KpiTile(
                    title: "Mu / Alpha Entrain",
                    value: "\(Int((muVal * 100).rounded()))%",
                    subtitle: iafVal > 0 ? String(format: "IAF: %.2f Hz", iafVal) : "IAF: -- Hz",
                    accent: Color(red: 0.06, green: 0.73, blue: 0.51)
                )
                KpiTile(
                    title: "Motor Urge Index",
                    value: "\(Int((urgeVal * 100).rounded()))%",
                    subtitle: String(format: "Quality: %d%%", Int((qualVal * 100).rounded())),
                    accent: Color(red: 0.96, green: 0.62, blue: 0.04)
                )
                KpiTile(
                    title: "Calm / Focus",
                    value: "\(Int((calmVal * 100).rounded()))%",
                    subtitle: "Focus: \(Int((focusVal * 100).rounded()))%",
                    accent: Color(red: 0.02, green: 0.71, blue: 0.83)
                )
                KpiTile(
                    title: "Modular Stim (NP01)",
                    value: String(format: "%.2f mA", s.stimCurrentMa),
                    subtitle: String(format: "%.1f Hz · %d us · %@", s.stimFreqHz, s.stimWidthUs, s.burstGateOpen ? "ON" : "REST"),
                    accent: Color(red: 0.66, green: 0.33, blue: 0.97)
                )
                KpiTile(
                    title: "Heart Rate / PPG",
                    value: activeHrBpm > 0 ? "\(Int(activeHrBpm.rounded())) BPM" : "-- BPM",
                    subtitle: hrSourceSubtitle,
                    accent: activeHrBpm > 0 ? .green : .white
                )
            }

            // EEG Oscilloscope + Horseshoe
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Text(
                        hasMuseDirect
                        ? "LIVE MUSE 2 BLE 256 Hz EEG + 64 Hz PPG"
                        : (s.hasLiveWatch && s.inputSource != "simulator"
                           ? "LIVE GALAXY WATCH 5 PRO BIOACTIVE PPG + HRV AUTONOMIC STREAM"
                           : (s.hasLiveEeg ? "LIVE SERVER BIO-SIGNAL STREAM (\(s.inputSource.uppercased()))" : "FLATLINE · WAITING FOR GALAXY WATCH OR MUSE 2"))
                    )
                        .font(.system(size: 11, weight: .bold, design: .monospaced))
                        .foregroundColor(.secondary)
                    Spacer()
                    let names = ["TP9", "AF7", "AF8", "TP10"]
                    ForEach(0..<4, id: \.self) { idx in
                        let val = idx < activeHorseshoe.count ? activeHorseshoe[idx] : 4.0
                        HStack(spacing: 4) {
                            Circle()
                                .fill(val <= 1.2 ? Color.green : (val <= 2.2 ? Color.orange : Color.red))
                                .frame(width: 7, height: 7)
                            Text(names[idx]).font(.system(size: 10, design: .monospaced))
                        }
                    }
                    Text("OSC TX: \(ble.oscPacketsForwarded)")
                        .font(.system(size: 10, design: .monospaced))
                        .foregroundColor(.secondary)
                }
                EegOscilloscopeView(buffers: activeWave)
                    .frame(height: 220)
            }
            .padding(12)
            .background(Color(red: 0.06, green: 0.07, blue: 0.09))
            .cornerRadius(10)

            // Stimulator Controls + Simulator States
            HStack(alignment: .top, spacing: 12) {
                VStack(alignment: .leading, spacing: 8) {
                    let activeVerdict = (s.connected && s.hasLiveEeg) ? s.layaVerdict : ble.layaVerdict
                    let activeLayaConf = (s.connected && s.hasLiveEeg) ? s.layaConfidence : ble.layaConfidence
                    let layaColor: Color = {
                        switch activeVerdict {
                        case "ARTIFACT_NOISE": return .red
                        case "MOTOR_URGE_TIC", "AUTONOMIC_ANXIETY": return .orange
                        case "ENTRAINED_CALM": return .green
                        case "STANDBY": return .gray
                        default: return .cyan
                        }
                    }()

                    Text("MODULAR STIMULATION & POLICY")
                        .font(.system(size: 11, weight: .bold, design: .monospaced))
                        .foregroundColor(.secondary)

                    HStack(spacing: 8) {
                        Text("LAYA S1: \(activeVerdict)")
                            .font(.system(size: 10, weight: .bold, design: .monospaced))
                            .padding(.horizontal, 6)
                            .padding(.vertical, 2)
                            .background(layaColor.opacity(0.22))
                            .foregroundColor(layaColor)
                            .cornerRadius(4)
                        Text(String(format: "Conf: %.0f%% · Valid: %.0f%%", activeLayaConf * 100.0, s.layaValidSignal * 100.0))
                            .font(.system(size: 10, design: .monospaced))
                            .foregroundColor(.secondary)
                        if s.hasLiveEeg && s.layaAbstention {
                            Text("ABSTAIN / HOLD")
                                .font(.system(size: 9, weight: .bold, design: .monospaced))
                                .foregroundColor(.orange)
                        }
                    }

                    Text(s.policyReason)
                        .font(.system(size: 11, design: .monospaced))
                        .foregroundColor(s.estopActive ? .red : .cyan)
                        .lineLimit(2)

                    HStack(spacing: 6) {
                        Button(s.stimArmed ? "ARMED" : "DISARMED") {
                            Task { await cockpit.postJson("/api/stim/config", body: ["enabled": !s.stimArmed]) }
                        }
                        .tint(s.stimArmed ? .green : .gray)

                        ForEach([
                            ("neupulse_mns_10hz", "Tourette 10Hz"),
                            ("smr_stabilizer_12hz", "Balbuzie 12.5Hz"),
                            ("vagal_calm_alpha_8hz", "Ansia 8.5Hz"),
                            ("gamma_focus_40hz", "ADHD 40Hz"),
                            ("adaptive_iaf_lock", "IAF Lock"),
                        ], id: \.0) { pid, label in
                            Button(label) {
                                Task { await cockpit.postJson("/api/mode", body: ["preset": pid]) }
                            }
                            .buttonStyle(.bordered)
                            .tint(s.activePreset == pid ? .green : .secondary)
                        }
                    }

                    HStack(spacing: 14) {
                        VStack(alignment: .leading) {
                            Text(String(format: "Freq: %.1f Hz", cockpit.sliderFreq)).font(.system(size: 10, design: .monospaced))
                            Slider(value: $cockpit.sliderFreq, in: 1...50, step: 0.5) { editing in
                                if !editing {
                                    Task {
                                        await cockpit.postJson("/api/stim/config", body: ["frequency_hz": cockpit.sliderFreq])
                                    }
                                }
                            }
                        }
                        VStack(alignment: .leading) {
                            Text(String(format: "Target: %.1f mA", cockpit.sliderMa)).font(.system(size: 10, design: .monospaced))
                            Slider(value: $cockpit.sliderMa, in: 0...12, step: 0.5) { editing in
                                if !editing {
                                    Task {
                                        await cockpit.postJson("/api/stim/config", body: ["target_current_ma": cockpit.sliderMa])
                                    }
                                }
                            }
                        }
                    }

                    Text("NP01 (18B CRC16): \(s.np01Hex)")
                        .font(.system(size: 11, design: .monospaced))
                        .foregroundColor(.green)
                }
                .padding(12)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Color(red: 0.06, green: 0.07, blue: 0.09))
                .cornerRadius(10)

                VStack(alignment: .leading, spacing: 8) {
                    Text("MODE & LIVE SENSOR TELEMETRY")
                        .font(.system(size: 11, weight: .bold, design: .monospaced))
                        .foregroundColor(.secondary)

                    HStack(spacing: 6) {
                        ForEach([
                            ("closed_loop_auto", "Closed-Loop"),
                            ("open_loop_preset", "Open-Loop"),
                            ("manual", "Manual"),
                        ], id: \.0) { mid, label in
                            Button(label) {
                                Task { await cockpit.postJson("/api/mode", body: ["control_mode": mid]) }
                            }
                            .buttonStyle(.bordered)
                            .tint(s.controlMode == mid ? .cyan : .secondary)
                        }
                    }

                    VStack(alignment: .leading, spacing: 3) {
                        HStack(spacing: 4) {
                            Text("Muse 2 BLE: \(ble.connectionStatus)")
                                .foregroundColor(ble.isConnected ? .green : .orange)
                            if let batt = ble.batteryPercent {
                                Text("· 🔋 \(String(format: "%.0f%%", batt))\(ble.batteryMv != nil ? String(format: " (%.0f mV)", ble.batteryMv!) : "")")
                                    .foregroundColor(batt <= 20.0 ? .red : (batt <= 35.0 ? .orange : .green))
                                    .fontWeight(.bold)
                            }
                        }
                        Text("EEG RX: \(ble.packetsReceived) · PPG RX: \(ble.ppgPacketsReceived) · OSC TX: \(ble.oscPacketsForwarded)")
                            .foregroundColor(.secondary)
                        Text("Wristband / HR BLE: \(wristband.connectionStatus) (TX: \(wristband.packetsSent))")
                            .foregroundColor(wristband.isConnected ? .green : .secondary)
                        Text("Companion App URL: http://\(server.lanIp):8096")
                            .foregroundColor(.cyan)
                    }
                    .font(.system(size: 10, design: .monospaced))

                    Toggle("Auto-Connect Muse 2", isOn: $ble.autoConnectMuse)
                        .font(.system(size: 11, design: .monospaced))

                    Toggle("Filtro Rumore & Laya Gate (1–42 Hz + Anti-Spike)", isOn: $ble.denoiseEnabled)
                        .font(.system(size: 11, design: .monospaced))

                    Toggle("Mirror Muse BLE -> TouchDesigner OSC (:9000)", isOn: Binding(
                        get: { ble.forwardToTouchDesignerOsc },
                        set: { ble.forwardToTouchDesignerOsc = $0 }
                    ))
                    .font(.system(size: 11, design: .monospaced))

                    Text("Nota: Muse 2 (0xFE8D EEG + p50 PPG) e Watch BLE (0x180D) non appaiono in Impostazioni macOS; si collegano direttamente qui oppure via Companion Android su http://\(server.lanIp):8096.")
                        .font(.system(size: 10))
                        .foregroundColor(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .padding(12)
                .frame(width: 380, alignment: .leading)
                .background(Color(red: 0.06, green: 0.07, blue: 0.09))
                .cornerRadius(10)
            }
        }
        .padding(14)
        .frame(minWidth: 1080, minHeight: 680)
        .background(Color(red: 0.035, green: 0.039, blue: 0.047))
        .preferredColorScheme(.dark)
        .onChange(of: s.np01Hex) { _, newHex in
            if wristband.isConnected {
                wristband.sendNp01Hex(newHex)
            }
        }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.willTerminateNotification)) { _ in
            server.stopManagedServer()
        }
        .onAppear {
            wristband.onBleHeartRateSample = { bpm, _, hex in
                Task {
                    await cockpit.postJson("/api/webhook/biometrics", body: [
                        "ble_hr_packet_hex": hex,
                        "hr_bpm": bpm,
                    ])
                }
            }
            cockpit.startPolling()
            ble.startScan()
            Task {
                await server.ensureServerRunning()
                try? await Task.sleep(nanoseconds: 500_000_000)
                await cockpit.fetchStatus()
                if !cockpit.snapshot.hasLiveWatch && cockpit.snapshot.inputSource == "simulator" {
                    await cockpit.postJson("/api/mode", body: ["input_source": "muse_osc"])
                }
                await cockpit.postJson("/api/stim/config", body: ["enabled": true])
            }
        }
        .onDisappear {
            cockpit.stopPolling()
        }
    }
}

final class NeuroPulseAppDelegate: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        return false
    }
}

struct NeuroPulseSwiftUIApp: App {
    @NSApplicationDelegateAdaptor(NeuroPulseAppDelegate.self) var appDelegate

    var body: some Scene {
        WindowGroup("NeuroPulse Muse 2") {
            NeuroPulseContentView()
        }
        .windowStyle(.titleBar)
    }
}

@main
enum NeuroPulseLauncher {
    static func main() {
        if CommandLine.arguments.contains("--self-test") {
            Foundation.exit(NeuroPulseSelfTest.runAndExitCode())
        }
        NeuroPulseSwiftUIApp.main()
    }
}
