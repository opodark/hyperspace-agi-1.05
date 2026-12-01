// SPDX-License-Identifier: Apache-2.0
@preconcurrency import CoreBluetooth
import Darwin
import Foundation

public final class UdpOscSender: @unchecked Sendable {
    private let lock = NSLock()
    private var fd: Int32 = -1
    private var host: String
    private var port: UInt16
    public private(set) var packetsSent: Int = 0

    public init(host: String = "127.0.0.1", port: UInt16 = 5000) {
        self.host = host
        self.port = port
        self.fd = Darwin.socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)
    }

    deinit {
        if fd >= 0 {
            Darwin.close(fd)
        }
    }

    public func setTarget(host: String, port: UInt16) {
        lock.lock()
        self.host = host
        self.port = port
        lock.unlock()
    }

    @discardableResult
    public func send(_ packet: Data) -> Bool {
        lock.lock()
        defer { lock.unlock() }
        guard fd >= 0 else { return false }

        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = port.bigEndian
        let conv = host.withCString { inet_pton(AF_INET, $0, &addr.sin_addr) }
        guard conv == 1 else { return false }

        let sent = packet.withUnsafeBytes { rawBuf -> Int in
            guard let ptr = rawBuf.baseAddress else { return -1 }
            return withUnsafePointer(to: &addr) { addrPtr in
                addrPtr.withMemoryRebound(to: sockaddr.self, capacity: 1) { saPtr in
                    Darwin.sendto(fd, ptr, packet.count, 0, saPtr, socklen_t(MemoryLayout<sockaddr_in>.size))
                }
            }
        }
        if sent == packet.count {
            packetsSent += 1
            return true
        }
        return false
    }
}

public struct DiscoveredMuseDevice: Identifiable, Sendable {
    public let id: UUID
    public let name: String
    public let rssi: Int
}

@MainActor
public final class Muse2BluetoothManager: NSObject, ObservableObject {
    public static let knownMuseFallbackUUID = "99215BD4-862E-263D-045E-FBEACB500D43"
    private static let lastMuseDefaultsKey = "NeuroPulseLastMuseUUID"

    @Published public private(set) var bluetoothStateText: String = "Idle"
    @Published public private(set) var connectionStatus: String = "Disconnected"
    @Published public private(set) var isScanning: Bool = false
    @Published public private(set) var isConnected: Bool = false
    @Published public private(set) var discoveredDevices: [DiscoveredMuseDevice] = []
    @Published public private(set) var packetsReceived: Int = 0
    @Published public private(set) var oscPacketsForwarded: Int = 0
    @Published public private(set) var horseshoe: [Double] = [4.0, 4.0, 4.0, 4.0]
    @Published public private(set) var buffers: [String: [Double]] = Muse2BluetoothManager.flatBuffers()

    // Live DSP biomarkers computed directly from Muse 2 BLE packets (0.0 when no real EEG data)
    @Published public private(set) var muEntrainment: Double = 0.0
    @Published public private(set) var motorUrge: Double = 0.0
    @Published public private(set) var calmIndex: Double = 0.0
    @Published public private(set) var focusIndex: Double = 0.0
    @Published public private(set) var iafHz: Double = 0.0
    @Published public private(set) var signalQuality: Double = 0.0
    @Published public private(set) var ppgHrBpm: Double = 0.0
    @Published public private(set) var ppgRmssdMs: Double = 0.0
    @Published public private(set) var ppgPacketsReceived: Int = 0
    @Published public private(set) var layaVerdict: String = "STANDBY"
    @Published public private(set) var layaConfidence: Double = 0.0
    @Published public private(set) var batteryPercent: Double? = nil
    @Published public private(set) var batteryMv: Double? = nil
    @Published public var autoConnectMuse: Bool = true
    @Published public var denoiseEnabled: Bool = true

    private struct ChannelFilterState {
        // 1.2 Hz Butterworth HP + 42 Hz Butterworth LP @ 256 Hz (Direct Form II Transposed)
        var hpZ1: Double = 0.0
        var hpZ2: Double = 0.0
        var lpZ1: Double = 0.0
        var lpZ2: Double = 0.0
    }

    private struct BiquadCoeffs {
        let b0: Double
        let b1: Double
        let b2: Double
        let a1: Double
        let a2: Double

        static func highpass(fs: Double, freq: Double, q: Double = 0.7071) -> BiquadCoeffs {
            let w0 = 2.0 * Double.pi * (freq / fs)
            let alpha = sin(w0) / (2.0 * q)
            let cosW0 = cos(w0)
            let a0 = 1.0 + alpha
            let b1 = -(1.0 + cosW0)
            let b0 = (1.0 + cosW0) / 2.0
            return BiquadCoeffs(
                b0: b0 / a0,
                b1: b1 / a0,
                b2: b0 / a0,
                a1: (-2.0 * cosW0) / a0,
                a2: (1.0 - alpha) / a0
            )
        }

        static func lowpass(fs: Double, freq: Double, q: Double = 0.7071) -> BiquadCoeffs {
            let w0 = 2.0 * Double.pi * (freq / fs)
            let alpha = sin(w0) / (2.0 * q)
            let cosW0 = cos(w0)
            let a0 = 1.0 + alpha
            let b1 = 1.0 - cosW0
            let b0 = b1 / 2.0
            return BiquadCoeffs(
                b0: b0 / a0,
                b1: b1 / a0,
                b2: b0 / a0,
                a1: (-2.0 * cosW0) / a0,
                a2: (1.0 - alpha) / a0
            )
        }
    }

    private static let eegHighpass = BiquadCoeffs.highpass(fs: 256.0, freq: 1.2)
    private static let eegLowpass = BiquadCoeffs.lowpass(fs: 256.0, freq: 42.0)

    private var central: CBCentralManager?
    private var peripheralsById: [UUID: CBPeripheral] = [:]
    private var activePeripheral: CBPeripheral?
    private var controlCharacteristic: CBCharacteristic?
    private var uuidToChannel: [String: String] = [:]
    private var latestSample: [String: Double] = ["TP9": 0, "AF7": 0, "AF8": 0, "TP10": 0]
    private var latestSampleBatches: [String: [Double]] = [:]
    private var channelFilters: [String: ChannelFilterState] = [
        "TP9": ChannelFilterState(),
        "AF7": ChannelFilterState(),
        "AF8": ChannelFilterState(),
        "TP10": ChannelFilterState(),
    ]
    private var ppgIrBuffer: [Double] = []
    private var ppgBatchCounter: Int = 0
    private var keepaliveTimer: Timer?
    private var uiRefreshTimer: Timer?
    private var uiDirty: Bool = false
    private var pendingScan: Bool = false
    private var reconnectOnDisconnect: Bool = true
    private var streamConfiguredForPeripheral: UUID?
    private var lastPacketTime: Date?
    private var tp10BatchCounter: Int = 0

    // High-frequency BLE accumulators flushed at 15 Hz so SwiftUI AttributeGraph never starves
    private var internalBuffers: [String: [Double]] = Muse2BluetoothManager.flatBuffers()
    private var internalHorseshoe: [Double] = [4.0, 4.0, 4.0, 4.0]
    private var internalPacketsReceived: Int = 0
    private var internalPpgPacketsReceived: Int = 0
    private var internalOscForwarded: Int = 0
    private var internalMuEntrainment: Double = 0.0
    private var internalMotorUrge: Double = 0.0
    private var internalCalmIndex: Double = 0.0
    private var internalFocusIndex: Double = 0.0
    private var internalIafHz: Double = 0.0
    private var internalSignalQuality: Double = 0.0
    private var internalPpgHrBpm: Double = 0.0
    private var internalPpgRmssdMs: Double = 0.0
    private var internalLayaVerdict: String = "STANDBY"
    private var internalLayaConfidence: Double = 0.0
    private var internalBatteryPercent: Double? = nil
    private var internalBatteryMv: Double? = nil

    public let oscEngineSender = UdpOscSender(host: "127.0.0.1", port: 5000)
    public let oscTdSender = UdpOscSender(host: "127.0.0.1", port: 9000)
    public var forwardToEngineOsc: Bool = true
    public var forwardToTouchDesignerOsc: Bool = false

    private static func flatBuffers() -> [String: [Double]] {
        [
            "TP9": Array(repeating: 0.0, count: 160),
            "AF7": Array(repeating: 0.0, count: 160),
            "AF8": Array(repeating: 0.0, count: 160),
            "TP10": Array(repeating: 0.0, count: 160),
        ]
    }

    public override init() {
        super.init()
        for (name, uuid) in Muse2PacketCodec.eegChannelUUIDs {
            uuidToChannel[uuid.uppercased()] = name
        }
        startUiRefreshTimer()
    }

    public func ensureCentralInitialized() {
        if central == nil {
            central = CBCentralManager(delegate: self, queue: .main)
        }
    }

    public func startScan() {
        reconnectOnDisconnect = true
        pendingScan = true
        ensureCentralInitialized()
        guard let central else { return }
        guard central.state == .poweredOn else {
            connectionStatus = "Waiting for macOS Bluetooth power-on..."
            return
        }
        pendingScan = false
        isScanning = true
        connectionStatus = "Scanning for Muse 2 / Muse S (BLE GATT)..."

        // Check system-connected peripherals advertising Muse 0xFE8D service
        let connected = central.retrieveConnectedPeripherals(withServices: [
            CBUUID(string: "FE8D"),
            CBUUID(string: Muse2PacketCodec.serviceUUID),
        ])
        for peripheral in connected {
            registerAndMaybeAutoConnect(peripheral: peripheral, name: peripheral.name ?? "Muse 2", rssi: -45, keepScanning: true)
        }

        // Check saved/known cached peripheral identifiers
        var knownIds: [UUID] = []
        if let saved = UserDefaults.standard.string(forKey: Self.lastMuseDefaultsKey),
           let uuid = UUID(uuidString: saved) {
            knownIds.append(uuid)
        }
        if let fallback = UUID(uuidString: Self.knownMuseFallbackUUID), !knownIds.contains(fallback) {
            knownIds.append(fallback)
        }
        if !knownIds.isEmpty {
            let cached = central.retrievePeripherals(withIdentifiers: knownIds)
            for peripheral in cached {
                let name = peripheral.name ?? "Muse 2 (\(peripheral.identifier.uuidString.prefix(4)))"
                registerAndMaybeAutoConnect(peripheral: peripheral, name: name, rssi: -50, keepScanning: true)
            }
        }

        central.scanForPeripherals(withServices: nil, options: [CBCentralManagerScanOptionAllowDuplicatesKey: true])
    }

    private func registerAndMaybeAutoConnect(
        peripheral: CBPeripheral,
        name: String,
        rssi: Int,
        keepScanning: Bool
    ) {
        let id = peripheral.identifier
        peripheralsById[id] = peripheral
        if let idx = discoveredDevices.firstIndex(where: { $0.id == id }) {
            discoveredDevices[idx] = DiscoveredMuseDevice(id: id, name: name, rssi: rssi)
        } else {
            discoveredDevices.append(DiscoveredMuseDevice(id: id, name: name, rssi: rssi))
        }
        if autoConnectMuse && !isConnected && activePeripheral == nil {
            connect(deviceId: id, keepScanning: keepScanning)
        }
    }

    public func stopScan() {
        pendingScan = false
        central?.stopScan()
        isScanning = false
        if !isConnected {
            connectionStatus = discoveredDevices.isEmpty ? "No Muse found yet" : "Select a Muse to connect"
        }
    }

    public func connect(deviceId: UUID, keepScanning: Bool = false) {
        guard let peripheral = peripheralsById[deviceId], let central else { return }
        if !keepScanning {
            stopScan()
        }
        activePeripheral = peripheral
        streamConfiguredForPeripheral = nil
        peripheral.delegate = self
        connectionStatus = "Connecting to \(peripheral.name ?? "Muse 2")..."
        central.connect(peripheral, options: nil)
    }

    public func disconnect() {
        reconnectOnDisconnect = false
        pendingScan = false
        central?.stopScan()
        isScanning = false
        keepaliveTimer?.invalidate()
        keepaliveTimer = nil
        if let activePeripheral {
            central?.cancelPeripheralConnection(activePeripheral)
        }
        activePeripheral = nil
        controlCharacteristic = nil
        streamConfiguredForPeripheral = nil
        isConnected = false
        connectionStatus = "Disconnected"
        resetTelemetryToFlatline()
    }

    private func startUiRefreshTimer() {
        uiRefreshTimer?.invalidate()
        let timer = Timer(timeInterval: 1.0 / 15.0, repeats: true) { [weak self] _ in
            Task { @MainActor in
                self?.flushUiTelemetry()
            }
        }
        timer.tolerance = 0.012
        RunLoop.main.add(timer, forMode: .common)
        uiRefreshTimer = timer
    }

    private func flushUiTelemetry() {
        guard uiDirty else { return }
        uiDirty = false
        buffers = internalBuffers
        horseshoe = internalHorseshoe
        packetsReceived = internalPacketsReceived
        ppgPacketsReceived = internalPpgPacketsReceived
        oscPacketsForwarded = internalOscForwarded
        muEntrainment = internalMuEntrainment
        motorUrge = internalMotorUrge
        calmIndex = internalCalmIndex
        focusIndex = internalFocusIndex
        iafHz = internalIafHz
        signalQuality = internalSignalQuality
        ppgHrBpm = internalPpgHrBpm
        ppgRmssdMs = internalPpgRmssdMs
        layaVerdict = internalLayaVerdict
        layaConfidence = internalLayaConfidence
        batteryPercent = internalBatteryPercent
        batteryMv = internalBatteryMv
    }

    private func resetTelemetryToFlatline() {
        internalBuffers = Self.flatBuffers()
        internalHorseshoe = [4.0, 4.0, 4.0, 4.0]
        latestSample = ["TP9": 0, "AF7": 0, "AF8": 0, "TP10": 0]
        latestSampleBatches.removeAll()
        channelFilters = [
            "TP9": ChannelFilterState(),
            "AF7": ChannelFilterState(),
            "AF8": ChannelFilterState(),
            "TP10": ChannelFilterState(),
        ]
        ppgIrBuffer.removeAll()
        ppgBatchCounter = 0
        internalPacketsReceived = 0
        internalPpgPacketsReceived = 0
        internalOscForwarded = 0
        tp10BatchCounter = 0
        lastPacketTime = nil
        internalMuEntrainment = 0.0
        internalMotorUrge = 0.0
        internalCalmIndex = 0.0
        internalFocusIndex = 0.0
        internalIafHz = 0.0
        internalSignalQuality = 0.0
        internalPpgHrBpm = 0.0
        internalPpgRmssdMs = 0.0
        internalLayaVerdict = "STANDBY"
        internalLayaConfidence = 0.0
        internalBatteryPercent = nil
        internalBatteryMv = nil

        buffers = internalBuffers
        horseshoe = internalHorseshoe
        packetsReceived = 0
        ppgPacketsReceived = 0
        oscPacketsForwarded = 0
        muEntrainment = 0.0
        motorUrge = 0.0
        calmIndex = 0.0
        focusIndex = 0.0
        iafHz = 0.0
        signalQuality = 0.0
        ppgHrBpm = 0.0
        ppgRmssdMs = 0.0
        layaVerdict = "STANDBY"
        layaConfidence = 0.0
        batteryPercent = nil
        batteryMv = nil
        uiDirty = false
    }

    private func writeControlCommand(_ cmd: String) {
        guard let peripheral = activePeripheral, let ctrl = controlCharacteristic else { return }
        let data = Muse2PacketCodec.gattCommand(cmd)
        let writeType: CBCharacteristicWriteType = ctrl.properties.contains(.writeWithoutResponse)
            ? .withoutResponse
            : .withResponse
        peripheral.writeValue(data, for: ctrl, type: writeType)
    }

    private func sendMuseStartupSequence(for peripheralId: UUID) {
        guard streamConfiguredForPeripheral != peripheralId else { return }
        streamConfiguredForPeripheral = peripheralId
        for (idx, cmd) in ["h", "p50", "s", "d"].enumerated() {
            DispatchQueue.main.asyncAfter(deadline: .now() + Double(idx) * 0.12) { [weak self] in
                guard let self, self.isConnected, self.activePeripheral?.identifier == peripheralId else { return }
                self.writeControlCommand(cmd)
            }
        }
    }

    private func startKeepalive() {
        keepaliveTimer?.invalidate()
        let timer = Timer(timeInterval: 3.0, repeats: true) { [weak self] _ in
            Task { @MainActor in
                guard let self, self.isConnected else { return }
                self.writeControlCommand("k")
                if let last = self.lastPacketTime, Date().timeIntervalSince(last) > 3.5 {
                    self.writeControlCommand("s")
                    self.writeControlCommand("d")
                }
            }
        }
        timer.tolerance = 0.25
        RunLoop.main.add(timer, forMode: .common)
        keepaliveTimer = timer
    }

    private func applyRealtimeDenoiser(channel: String, samples: [Double]) -> [Double] {
        guard denoiseEnabled else { return samples }
        var state = channelFilters[channel] ?? ChannelFilterState()
        let hp = Self.eegHighpass
        let lp = Self.eegLowpass
        var out: [Double] = []
        out.reserveCapacity(samples.count)

        for x in samples {
            // Stage 1: 1.2 Hz high-pass to remove slow baseline / DC electrode drift
            let hpOut = hp.b0 * x + state.hpZ1
            state.hpZ1 = hp.b1 * x - hp.a1 * hpOut + state.hpZ2
            state.hpZ2 = hp.b2 * x - hp.a2 * hpOut

            // Stage 2: Smooth tanh anti-spike compression above 150 uV (caps spikes near 220 uV)
            let clamped = abs(hpOut) > 150.0 ? (220.0 * tanh(hpOut / 220.0)) : hpOut

            // Stage 3: 42 Hz Butterworth low-pass to attenuate 50/60 Hz mains & high-freq EMG
            let lpOut = lp.b0 * clamped + state.lpZ1
            state.lpZ1 = lp.b1 * clamped - lp.a1 * lpOut + state.lpZ2
            state.lpZ2 = lp.b2 * clamped - lp.a2 * lpOut

            out.append(lpOut)
        }
        channelFilters[channel] = state
        return out
    }

    private func updateSignalQuality(channel: String) {
        guard let arr = internalBuffers[channel], !arr.isEmpty else { return }
        let mean = arr.reduce(0, +) / Double(arr.count)
        let variance = arr.reduce(0) { $0 + ($1 - mean) * ($1 - mean) } / Double(arr.count)
        let rms = sqrt(variance)
        let quality: Double = (rms >= 1.5 && rms <= 150.0) ? 1.0 : ((rms > 0.2 && rms <= 320.0) ? 2.0 : 4.0)
        switch channel {
        case "TP9": internalHorseshoe[0] = quality
        case "AF7": internalHorseshoe[1] = quality
        case "AF8": internalHorseshoe[2] = quality
        case "TP10": internalHorseshoe[3] = quality
        default: break
        }
    }

    private func dftPower(signal: [Double], freqHz: Double, fs: Double = 256.0) -> Double {
        let n = signal.count
        guard n >= 32 else { return 0.0 }
        let mean = signal.reduce(0, +) / Double(n)
        var re = 0.0
        var im = 0.0
        var winSumSq = 0.0
        for i in 0..<n {
            let w = 0.5 * (1.0 - cos((2.0 * Double.pi * Double(i)) / Double(n - 1)))
            winSumSq += w * w
            let x = (signal[i] - mean) * w
            let angle = 2.0 * Double.pi * freqHz * Double(i) / fs
            re += x * cos(angle)
            im -= x * sin(angle)
        }
        let norm = max(1.0, winSumSq * fs)
        return 2.0 * (re * re + im * im) / norm
    }

    private func updateLiveDspFromBuffers() {
        let channels = ["TP9", "AF7", "AF8", "TP10"]
        var activeChannels: [[Double]] = []
        var rmsValues: [Double] = []
        for ch in channels {
            if let arr = internalBuffers[ch], arr.count >= 64 {
                let m = arr.reduce(0, +) / Double(arr.count)
                let variance = arr.reduce(0) { $0 + ($1 - m) * ($1 - m) } / Double(arr.count)
                if variance > 1e-6 {
                    activeChannels.append(arr)
                    rmsValues.append(sqrt(variance))
                }
            }
        }
        guard !activeChannels.isEmpty else {
            internalMuEntrainment = 0.0
            internalMotorUrge = 0.0
            internalCalmIndex = 0.0
            internalFocusIndex = 0.0
            internalIafHz = 0.0
            internalSignalQuality = 0.0
            internalLayaVerdict = "STANDBY"
            internalLayaConfidence = 0.0
            uiDirty = true
            return
        }

        let deltaFreqs = [2.0, 3.5]
        let thetaFreqs = [5.0, 6.5]
        let alphaFreqs = [8.0, 9.0, 10.0, 11.0, 12.0]
        let smrFreqs   = [12.5, 13.5, 14.5]
        let betaFreqs  = [16.0, 18.0, 19.5]
        let highBetaFreqs = [22.0, 25.0, 28.0]
        let gammaFreqs = [34.0, 40.0]

        func meanBandPower(_ freqs: [Double]) -> Double {
            var total = 0.0
            for chArr in activeChannels {
                for f in freqs {
                    total += dftPower(signal: chArr, freqHz: f)
                }
            }
            return total / Double(activeChannels.count)
        }

        let pDelta = meanBandPower(deltaFreqs)
        let pTheta = meanBandPower(thetaFreqs)
        let pAlpha = meanBandPower(alphaFreqs)
        let pSmr   = meanBandPower(smrFreqs)
        let pBeta  = meanBandPower(betaFreqs) + meanBandPower(highBetaFreqs)
        let pHighB = meanBandPower(highBetaFreqs)
        let pGamma = meanBandPower(gammaFreqs)

        let total = max(1e-9, pDelta + pTheta + pAlpha + pBeta + pGamma)
        let thetaRel = min(1.0, pTheta / total)
        let alphaRel = min(1.0, pAlpha / total)
        let smrRel   = min(1.0, pSmr / total)
        let betaRel  = min(1.0, pBeta / total)
        let highBRel = min(1.0, pHighB / total)
        let gammaRel = min(1.0, pGamma / total)

        var bestAlphaFreq = 10.0
        var bestAlphaVal = -1.0
        for f in [8.0, 8.5, 9.0, 9.5, 10.0, 10.5, 11.0, 11.5, 12.0] {
            var val = 0.0
            for chArr in activeChannels {
                val += dftPower(signal: chArr, freqHz: f)
            }
            if val > bestAlphaVal {
                bestAlphaVal = val
                bestAlphaFreq = f
            }
        }

        let chQuals = internalHorseshoe.map { h -> Double in
            if h <= 1.2 { return 1.0 }
            if h <= 2.2 { return 0.6 }
            return 0.15
        }
        let sigQ = chQuals.reduce(0, +) / Double(max(1, chQuals.count))
        internalSignalQuality = sigQ
        internalIafHz = bestAlphaFreq

        let mu = min(1.0, max(0.0, (alphaRel * 1.45) + (smrRel * 0.55)))
        let urgeRatio = (highBRel + 0.35 * betaRel) / (alphaRel + smrRel + 0.12)
        let urge = min(1.0, max(0.0, urgeRatio / (1.0 + urgeRatio)))
        let focusRatio = (betaRel + 0.5 * smrRel) / (thetaRel + alphaRel + 0.15)
        let focus = min(1.0, max(0.0, focusRatio / (1.0 + focusRatio)))
        let calmRatio = (alphaRel + 0.8 * smrRel) / (highBRel + 0.14)
        let calm = min(1.0, max(0.0, calmRatio / (1.2 + calmRatio)))

        internalMuEntrainment = mu
        internalMotorUrge = urge
        internalFocusIndex = focus
        internalCalmIndex = calm

        // Local System 1 Laya verdict estimate (synced with backend LayaNeuroArbiter)
        let meanRms = rmsValues.reduce(0, +) / Double(max(1, rmsValues.count))
        let noiseRatio = min(1.0, gammaRel * 1.6 + (meanRms > 160.0 ? 0.4 : 0.0) + (1.0 - sigQ) * 0.55)
        if sigQ < 0.35 || noiseRatio > 0.62 {
            internalLayaVerdict = "ARTIFACT_NOISE"
            internalLayaConfidence = min(0.96, max(0.55, noiseRatio))
        } else {
            let scores: [(String, Double)] = [
                ("MOTOR_URGE_TIC", urge * 1.35 + highBRel * 0.8),
                ("ENTRAINED_CALM", calm * 1.15 + mu * 0.7),
                ("DROWSY_FOCUS_DROP", thetaRel * 1.4 + (1.0 - focus) * 0.5),
                ("SPEECH_BLOCK_SMR", focus * 1.05 + smrRel * 0.85),
            ]
            let best = scores.max(by: { $0.1 < $1.1 }) ?? ("BASELINE_MONITOR", 0.5)
            let exps = scores.map { exp($0.1 * 2.2) }
            let sumExp = max(1e-9, exps.reduce(0, +))
            let bestProb = exp(best.1 * 2.2) / sumExp
            internalLayaVerdict = bestProb >= 0.30 ? best.0 : "BASELINE_MONITOR"
            internalLayaConfidence = bestProb
        }
        uiDirty = true
    }

    private func updatePpgHeartRate() {
        let fs = 64.0
        let n = ppgIrBuffer.count
        guard n >= 192 else { return }

        // Smooth noise with 5-sample (~78 ms) moving average, then detrend with 45-sample (~0.7s) baseline
        var smoothed = [Double](repeating: 0.0, count: n)
        for i in 0..<n {
            let lo = max(0, i - 2)
            let hi = min(n - 1, i + 2)
            var sum = 0.0
            for j in lo...hi { sum += ppgIrBuffer[j] }
            smoothed[i] = sum / Double(hi - lo + 1)
        }

        var detrended = [Double](repeating: 0.0, count: n)
        for i in 0..<n {
            let lo = max(0, i - 22)
            let hi = min(n - 1, i + 22)
            var sum = 0.0
            for j in lo...hi { sum += smoothed[j] }
            detrended[i] = smoothed[i] - (sum / Double(hi - lo + 1))
        }

        let start = 24
        let end = n - 24
        guard end - start >= 128 else { return }

        let slice = Array(detrended[start..<end])
        let mean = slice.reduce(0, +) / Double(slice.count)
        let variance = slice.reduce(0) { $0 + ($1 - mean) * ($1 - mean) } / Double(slice.count)
        let std = sqrt(variance)
        guard std > 1e-3 else {
            internalPpgHrBpm = 0.0
            internalPpgRmssdMs = 0.0
            uiDirty = true
            return
        }

        let threshold = mean + 0.55 * std
        var peakIndices: [Int] = []
        let refractorySamples = 22 // 22 / 64 Hz ~= 344 ms (~174 BPM max)
        var i = 3
        while i < slice.count - 3 {
            let v = slice[i]
            if v > threshold &&
                v >= slice[i - 1] && v >= slice[i - 2] &&
                v >= slice[i + 1] && v >= slice[i + 2] {
                if let last = peakIndices.last {
                    if i - last >= refractorySamples {
                        peakIndices.append(i)
                        i += refractorySamples
                        continue
                    }
                } else {
                    peakIndices.append(i)
                    i += refractorySamples
                    continue
                }
            }
            i += 1
        }

        guard peakIndices.count >= 3 else { return }
        var rawRRs: [Double] = []
        for idx in 1..<peakIndices.count {
            let rrMs = Double(peakIndices[idx] - peakIndices[idx - 1]) * (1000.0 / fs)
            if rrMs >= 330.0 && rrMs <= 1500.0 {
                rawRRs.append(rrMs)
            }
        }
        guard rawRRs.count >= 2 else { return }

        let sorted = rawRRs.sorted()
        let median = sorted[sorted.count / 2]
        let cleanRRs = rawRRs.filter { abs($0 - median) <= 0.35 * median }
        guard cleanRRs.count >= 2 else { return }

        let meanRr = cleanRRs.reduce(0, +) / Double(cleanRRs.count)
        let bpm = 60000.0 / meanRr
        guard bpm >= 40.0 && bpm <= 195.0 else { return }

        var rmssd = 0.0
        if cleanRRs.count >= 2 {
            var diffSq = 0.0
            for idx in 1..<cleanRRs.count {
                let d = cleanRRs[idx] - cleanRRs[idx - 1]
                diffSq += d * d
            }
            rmssd = sqrt(diffSq / Double(cleanRRs.count - 1))
        }

        internalPpgHrBpm = (bpm * 10.0).rounded() / 10.0
        internalPpgRmssdMs = (rmssd * 10.0).rounded() / 10.0
        uiDirty = true

        let ppgPacket = OscCodec.encodeMessage(address: "/muse/ppg", args: [.float32(Float(internalPpgHrBpm))])
        if forwardToEngineOsc { _ = oscEngineSender.send(ppgPacket) }
        if forwardToTouchDesignerOsc { _ = oscTdSender.send(ppgPacket) }
    }

    private func emitOscSampleBatch() {
        let batchCount = max(
            latestSampleBatches["TP9"]?.count ?? 0,
            latestSampleBatches["AF7"]?.count ?? 0,
            latestSampleBatches["AF8"]?.count ?? 0,
            latestSampleBatches["TP10"]?.count ?? 0
        )
        let steps = max(1, min(12, batchCount))
        var sentAny = false

        for i in 0..<steps {
            func sampleAt(_ ch: String, _ idx: Int) -> Double {
                if let batch = latestSampleBatches[ch], idx < batch.count {
                    return batch[idx]
                }
                return latestSample[ch] ?? 0.0
            }
            let eegPacket = OscCodec.encodeMessage(
                address: "/muse/eeg",
                args: [
                    .float32(Float(sampleAt("TP9", i))),
                    .float32(Float(sampleAt("AF7", i))),
                    .float32(Float(sampleAt("AF8", i))),
                    .float32(Float(sampleAt("TP10", i))),
                ]
            )
            if forwardToEngineOsc && oscEngineSender.send(eegPacket) {
                sentAny = true
            }
            if forwardToTouchDesignerOsc && oscTdSender.send(eegPacket) {
                sentAny = true
            }
        }

        let hsPacket = OscCodec.encodeMessage(
            address: "/muse/elements/horseshoe",
            args: internalHorseshoe.map { .float32(Float($0)) }
        )
        if forwardToEngineOsc { _ = oscEngineSender.send(hsPacket) }
        if forwardToTouchDesignerOsc { _ = oscTdSender.send(hsPacket) }

        if sentAny {
            internalOscForwarded += steps
            uiDirty = true
        }
    }
}

extension Muse2BluetoothManager: CBCentralManagerDelegate {
    nonisolated public func centralManagerDidUpdateState(_ central: CBCentralManager) {
        let state = central.state
        Task { @MainActor in
            switch state {
            case .poweredOn:
                bluetoothStateText = "Bluetooth Ready"
                if pendingScan || connectionStatus.contains("Waiting") {
                    startScan()
                }
            case .poweredOff:
                bluetoothStateText = "Bluetooth Off"
                connectionStatus = "Bluetooth Off"
                isScanning = false
                isConnected = false
                activePeripheral = nil
                resetTelemetryToFlatline()
            case .unauthorized:
                bluetoothStateText = "Bluetooth Unauthorized"
                connectionStatus = "Bluetooth Unauthorized (Check Privacy Settings)"
            case .unsupported:
                bluetoothStateText = "Bluetooth Unsupported"
                connectionStatus = "Bluetooth Unsupported"
            default:
                bluetoothStateText = "Bluetooth State \(state.rawValue)"
            }
        }
    }

    nonisolated public func centralManager(
        _ central: CBCentralManager,
        didDiscover peripheral: CBPeripheral,
        advertisementData: [String: Any],
        rssi RSSI: NSNumber
    ) {
        let name = peripheral.name ?? (advertisementData[CBAdvertisementDataLocalNameKey] as? String) ?? ""
        let advUUIDs = (advertisementData[CBAdvertisementDataServiceUUIDsKey] as? [CBUUID]) ?? []
        let hasMuseUUID = advUUIDs.contains { $0.uuidString.uppercased().contains("FE8D") }
        guard hasMuseUUID || name.localizedCaseInsensitiveContains("muse") else { return }

        let id = peripheral.identifier
        let rssiVal = RSSI.intValue
        let displayName = name.isEmpty ? "Muse 2 (\(id.uuidString.prefix(6)))" : name

        Task { @MainActor in
            UserDefaults.standard.set(id.uuidString, forKey: Self.lastMuseDefaultsKey)
            registerAndMaybeAutoConnect(peripheral: peripheral, name: displayName, rssi: rssiVal, keepScanning: true)
        }
    }

    nonisolated public func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        Task { @MainActor in
            central.stopScan()
            isScanning = false
            isConnected = true
            lastPacketTime = Date()
            streamConfiguredForPeripheral = nil
            UserDefaults.standard.set(peripheral.identifier.uuidString, forKey: Muse2BluetoothManager.lastMuseDefaultsKey)
            connectionStatus = "Connected to \(peripheral.name ?? "Muse 2") — discovering GATT..."
            peripheral.discoverServices(nil)
        }
    }

    nonisolated public func centralManager(
        _ central: CBCentralManager,
        didFailToConnect peripheral: CBPeripheral,
        error: Error?
    ) {
        Task { @MainActor in
            if activePeripheral?.identifier == peripheral.identifier {
                activePeripheral = nil
            }
            isConnected = false
            controlCharacteristic = nil
            streamConfiguredForPeripheral = nil
            connectionStatus = "Failed to connect — scanning..."
            if reconnectOnDisconnect && !isScanning {
                startScan()
            }
        }
    }

    nonisolated public func centralManager(
        _ central: CBCentralManager,
        didDisconnectPeripheral peripheral: CBPeripheral,
        error: Error?
    ) {
        Task { @MainActor in
            keepaliveTimer?.invalidate()
            keepaliveTimer = nil
            if activePeripheral?.identifier == peripheral.identifier {
                activePeripheral = nil
            }
            controlCharacteristic = nil
            streamConfiguredForPeripheral = nil
            isConnected = false
            resetTelemetryToFlatline()
            connectionStatus = error == nil ? "Disconnected" : "Disconnected: \(error!.localizedDescription)"
            if reconnectOnDisconnect {
                startScan()
            }
        }
    }
}

extension Muse2BluetoothManager: CBPeripheralDelegate {
    nonisolated public func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        guard error == nil, let services = peripheral.services else { return }
        for svc in services {
            peripheral.discoverCharacteristics(nil, for: svc)
        }
    }

    nonisolated public func peripheral(
        _ peripheral: CBPeripheral,
        didDiscoverCharacteristicsFor service: CBService,
        error: Error?
    ) {
        guard error == nil, let chars = service.characteristics else { return }
        let svcUuidUpper = service.uuid.uuidString.uppercased()
        let pId = peripheral.identifier
        Task { @MainActor in
            for ch in chars {
                let uuid = ch.uuid.uuidString.uppercased()
                if uuid == Muse2PacketCodec.controlCharUUID.uppercased() {
                    controlCharacteristic = ch
                    peripheral.setNotifyValue(true, for: ch)
                } else if uuidToChannel[uuid] != nil || (uuid.hasPrefix("273E00") && uuid.hasSuffix("4C4D-454D-96BE-F03BAC821358")) {
                    peripheral.setNotifyValue(true, for: ch)
                }
            }
            if svcUuidUpper.contains("FE8D"), controlCharacteristic != nil {
                sendMuseStartupSequence(for: pId)
                startKeepalive()
                connectionStatus = "Streaming 256 Hz EEG + PPG from \(peripheral.name ?? "Muse 2")"
            }
        }
    }

    private func handleBlePacket(uuid: String, data: Data) {
        if (uuid == "273E000B-4C4D-454D-96BE-F03BAC821358" || uuid == "273E0002-4C4D-454D-96BE-F03BAC821358") && data.count >= 4 {
            let b2 = UInt16(data[2])
            let b3 = UInt16(data[3])
            let rawBattery = (b2 << 8) | b3
            let pct = Double(rawBattery) / 512.0
            if pct >= 0.0 && pct <= 100.0 {
                internalBatteryPercent = (pct * 10.0).rounded() / 10.0
            }
            if data.count >= 6 {
                let b4 = UInt16(data[4])
                let b5 = UInt16(data[5])
                let rawMv = (b4 << 8) | b5
                if rawMv >= 3000 && rawMv <= 4500 {
                    internalBatteryMv = Double(rawMv)
                }
            }
            uiDirty = true
            return
        }

        if (uuid == "2A19" || uuid.hasPrefix("00002A19")) && !data.isEmpty {
            internalBatteryPercent = Double(data[0])
            uiDirty = true
            return
        }

        if uuid == "273E0010-4C4D-454D-96BE-F03BAC821358" {
            guard let (_, ppgSamples) = try? Muse2PacketCodec.unpackPpg24Bit(data: data) else { return }
            internalPpgPacketsReceived += 1
            ppgIrBuffer.append(contentsOf: ppgSamples)
            if ppgIrBuffer.count > 512 {
                ppgIrBuffer.removeFirst(ppgIrBuffer.count - 512)
            }
            ppgBatchCounter += 1
            if ppgBatchCounter % 8 == 0 {
                updatePpgHeartRate()
            }
            uiDirty = true
            return
        }

        guard let chName = uuidToChannel[uuid], chName != "AUX" else { return }
        guard let (_, rawSamples) = try? Muse2PacketCodec.unpack(data: data) else { return }

        let samples = applyRealtimeDenoiser(channel: chName, samples: rawSamples)
        lastPacketTime = Date()
        internalPacketsReceived += 1
        latestSampleBatches[chName] = samples
        var buf = internalBuffers[chName] ?? []
        buf.append(contentsOf: samples)
        if buf.count > 160 {
            buf.removeFirst(buf.count - 160)
        }
        internalBuffers[chName] = buf
        if let last = samples.last {
            latestSample[chName] = last
        }
        updateSignalQuality(channel: chName)
        if chName == "TP10" {
            tp10BatchCounter += 1
            if tp10BatchCounter % 8 == 0 {
                updateLiveDspFromBuffers()
            }
            emitOscSampleBatch()
        }
        uiDirty = true
    }

    nonisolated public func peripheral(
        _ peripheral: CBPeripheral,
        didUpdateValueFor characteristic: CBCharacteristic,
        error: Error?
    ) {
        guard error == nil, let data = characteristic.value else { return }
        let uuid = characteristic.uuid.uuidString.uppercased()
        if Thread.isMainThread {
            MainActor.assumeIsolated {
                handleBlePacket(uuid: uuid, data: data)
            }
        } else {
            Task { @MainActor in
                handleBlePacket(uuid: uuid, data: data)
            }
        }
    }
}
