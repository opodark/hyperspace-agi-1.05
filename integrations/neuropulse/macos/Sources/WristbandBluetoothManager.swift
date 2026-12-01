// SPDX-License-Identifier: Apache-2.0
@preconcurrency import CoreBluetooth
import Foundation

public struct DiscoveredWristbandDevice: Identifiable, Sendable {
    public let id: UUID
    public let name: String
    public let rssi: Int
}

@MainActor
public final class WristbandBluetoothManager: NSObject, ObservableObject {
    nonisolated public static let serviceUUIDString = "0000FF10-0000-1000-8000-00805F9B34FB"
    nonisolated public static let rxCharUUIDString  = "0000FF11-0000-1000-8000-00805F9B34FB"
    nonisolated public static let hrServiceUUIDString = "0000180D-0000-1000-8000-00805F9B34FB"
    nonisolated public static let hrCharUUIDString    = "00002A37-0000-1000-8000-00805F9B34FB"

    @Published public private(set) var isScanning: Bool = false
    @Published public private(set) var isConnected: Bool = false
    @Published public private(set) var connectionStatus: String = "Disconnected"
    @Published public private(set) var discoveredWristbands: [DiscoveredWristbandDevice] = []
    @Published public private(set) var packetsSent: Int = 0
    @Published public private(set) var bleHrBpm: Double = 0.0
    @Published public private(set) var bleRmssdMs: Double = 0.0

    public var onBleHeartRateSample: ((Double, Double, String) -> Void)?

    private var central: CBCentralManager?
    private var peripheralsById: [UUID: CBPeripheral] = [:]
    private var peripheral: CBPeripheral?
    private var rxChar: CBCharacteristic?
    private var hrChar: CBCharacteristic?
    private var bleRrIntervalsMs: [Double] = []
    private var pendingScan: Bool = false

    private let serviceUuid   = CBUUID(string: WristbandBluetoothManager.serviceUUIDString)
    private let rxCharUuid    = CBUUID(string: WristbandBluetoothManager.rxCharUUIDString)
    private let hrServiceUuid = CBUUID(string: "180D")
    private let hrCharUuid    = CBUUID(string: "2A37")

    public override init() {
        super.init()
    }

    public func ensureCentralInitialized() {
        if central == nil {
            central = CBCentralManager(delegate: self, queue: .main)
        }
    }

    public func startScan() {
        ensureCentralInitialized()
        guard let central else { return }
        guard central.state == .poweredOn else {
            pendingScan = true
            connectionStatus = "Waiting for Bluetooth power-on..."
            return
        }
        pendingScan = false
        discoveredWristbands.removeAll()
        peripheralsById.removeAll()
        isScanning = true
        connectionStatus = "Scanning Wristband / BLE HR (0x180D)..."

        let connected = central.retrieveConnectedPeripherals(withServices: [serviceUuid, hrServiceUuid])
        for p in connected {
            let name = p.name ?? "BLE HR Device"
            peripheralsById[p.identifier] = p
            discoveredWristbands.append(DiscoveredWristbandDevice(id: p.identifier, name: name, rssi: -45))
        }

        central.scanForPeripherals(
            withServices: nil,
            options: [CBCentralManagerScanOptionAllowDuplicatesKey: false]
        )
    }

    public func stopScan() {
        pendingScan = false
        central?.stopScan()
        isScanning = false
        if !isConnected {
            connectionStatus = discoveredWristbands.isEmpty ? "Scan stopped" : "Select device to connect"
        }
    }

    public func connect(id: UUID) {
        guard let central else { return }
        let target = peripheralsById[id] ?? central.retrievePeripherals(withIdentifiers: [id]).first
        guard let target else { return }
        stopScan()
        self.peripheral = target
        target.delegate = self
        connectionStatus = "Connecting to \(target.name ?? "Wristband")..."
        central.connect(target, options: nil)
    }

    public func disconnect() {
        if let periph = peripheral {
            central?.cancelPeripheralConnection(periph)
        }
        peripheral = nil
        rxChar = nil
        hrChar = nil
        isConnected = false
        bleHrBpm = 0.0
        bleRmssdMs = 0.0
        bleRrIntervalsMs.removeAll()
        connectionStatus = "Disconnected"
    }

    public func sendNp01Frame(_ data: Data) {
        guard isConnected, let periph = peripheral, let rx = rxChar else { return }
        let writeType: CBCharacteristicWriteType = rx.properties.contains(.writeWithoutResponse)
            ? .withoutResponse
            : .withResponse
        periph.writeValue(data, for: rx, type: writeType)
        packetsSent += 1
    }

    public func sendNp01Hex(_ hex: String) {
        let cleaned = hex.filter { !$0.isWhitespace }
        guard cleaned.count == 36 else { return }
        var bytes: [UInt8] = []
        bytes.reserveCapacity(18)
        var idx = cleaned.startIndex
        while idx < cleaned.endIndex {
            let nextIdx = cleaned.index(idx, offsetBy: 2)
            guard let byte = UInt8(cleaned[idx..<nextIdx], radix: 16) else { return }
            bytes.append(byte)
            idx = nextIdx
        }
        sendNp01Frame(Data(bytes))
    }

    private func handleBleHeartRateMeasurement(_ data: Data) {
        let b = [UInt8](data)
        guard b.count >= 2 else { return }
        let flags = b[0]
        let isUint16 = (flags & 0x01) != 0
        let energyPresent = (flags & 0x08) != 0
        let rrPresent = (flags & 0x10) != 0

        var offset = 1
        var bpm: Double = 0
        if isUint16 {
            guard b.count >= offset + 2 else { return }
            bpm = Double(UInt16(b[offset]) | (UInt16(b[offset + 1]) << 8))
            offset += 2
        } else {
            bpm = Double(b[offset])
            offset += 1
        }
        if energyPresent {
            offset += 2
        }
        if rrPresent {
            while offset + 1 < b.count {
                let rawRr = UInt16(b[offset]) | (UInt16(b[offset + 1]) << 8)
                offset += 2
                let rrMs = Double(rawRr) * (1000.0 / 1024.0)
                if rrMs >= 300.0 && rrMs <= 2000.0 {
                    bleRrIntervalsMs.append(rrMs)
                    if bleRrIntervalsMs.count > 32 {
                        bleRrIntervalsMs.removeFirst(bleRrIntervalsMs.count - 32)
                    }
                }
            }
        }

        var rmssd = 0.0
        if bleRrIntervalsMs.count >= 2 {
            var sumSq = 0.0
            for i in 1..<bleRrIntervalsMs.count {
                let d = bleRrIntervalsMs[i] - bleRrIntervalsMs[i - 1]
                sumSq += d * d
            }
            rmssd = sqrt(sumSq / Double(bleRrIntervalsMs.count - 1))
        }

        bleHrBpm = bpm
        bleRmssdMs = (rmssd * 10.0).rounded() / 10.0
        let hex = b.map { String(format: "%02x", $0) }.joined()
        onBleHeartRateSample?(bleHrBpm, bleRmssdMs, hex)
    }
}

extension WristbandBluetoothManager: CBCentralManagerDelegate {
    nonisolated public func centralManagerDidUpdateState(_ central: CBCentralManager) {
        let state = central.state
        Task { @MainActor in
            if state == .poweredOn {
                if pendingScan {
                    startScan()
                }
            } else {
                isConnected = false
                isScanning = false
                rxChar = nil
                hrChar = nil
                bleHrBpm = 0.0
                bleRmssdMs = 0.0
                bleRrIntervalsMs.removeAll()
                switch state {
                case .poweredOff:
                    connectionStatus = "Bluetooth OFF"
                case .unauthorized:
                    connectionStatus = "Bluetooth Unauthorized"
                case .unsupported:
                    connectionStatus = "Bluetooth Unsupported"
                default:
                    connectionStatus = "Bluetooth Initializing..."
                }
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
        let hasNp01 = advUUIDs.contains { $0.uuidString.uppercased().contains("FF10") }
        let hasHr = advUUIDs.contains { $0.uuidString.uppercased().contains("180D") }
        let nameMatches = ["neuropulse", "watch", "galaxy", "heart", "polar", "garmin"].contains {
            name.localizedCaseInsensitiveContains($0)
        }
        guard hasNp01 || hasHr || nameMatches else { return }

        let id = peripheral.identifier
        let rssiVal = RSSI.intValue
        let displayName = name.isEmpty ? "BLE HR/Wrist (\(id.uuidString.prefix(4)))" : name
        Task { @MainActor in
            peripheralsById[id] = peripheral
            if let idx = discoveredWristbands.firstIndex(where: { $0.id == id }) {
                discoveredWristbands[idx] = DiscoveredWristbandDevice(id: id, name: displayName, rssi: rssiVal)
            } else {
                discoveredWristbands.append(DiscoveredWristbandDevice(id: id, name: displayName, rssi: rssiVal))
                if displayName.contains("NeuroPulse") {
                    connect(id: id)
                }
            }
        }
    }

    nonisolated public func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        Task { @MainActor in
            isConnected = true
            isScanning = false
            connectionStatus = "Connected to \(peripheral.name ?? "Wristband")"
            peripheral.discoverServices([serviceUuid, hrServiceUuid])
        }
    }

    nonisolated public func centralManager(
        _ central: CBCentralManager,
        didFailToConnect peripheral: CBPeripheral,
        error: Error?
    ) {
        Task { @MainActor in
            isConnected = false
            rxChar = nil
            hrChar = nil
            connectionStatus = error == nil ? "Connection Failed" : "Failed: \(error!.localizedDescription)"
        }
    }

    nonisolated public func centralManager(
        _ central: CBCentralManager,
        didDisconnectPeripheral peripheral: CBPeripheral,
        error: Error?
    ) {
        Task { @MainActor in
            isConnected = false
            rxChar = nil
            hrChar = nil
            bleHrBpm = 0.0
            bleRmssdMs = 0.0
            bleRrIntervalsMs.removeAll()
            connectionStatus = error == nil ? "Disconnected" : "Disconnected: \(error!.localizedDescription)"
        }
    }
}

extension WristbandBluetoothManager: CBPeripheralDelegate {
    nonisolated public func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        guard error == nil, let services = peripheral.services else { return }
        Task { @MainActor in
            for svc in services {
                if svc.uuid == serviceUuid {
                    peripheral.discoverCharacteristics([rxCharUuid], for: svc)
                } else if svc.uuid == hrServiceUuid {
                    peripheral.discoverCharacteristics([hrCharUuid], for: svc)
                }
            }
        }
    }

    nonisolated public func peripheral(
        _ peripheral: CBPeripheral,
        didDiscoverCharacteristicsFor service: CBService,
        error: Error?
    ) {
        guard error == nil, let chars = service.characteristics else { return }
        Task { @MainActor in
            for ch in chars {
                if ch.uuid == rxCharUuid {
                    self.rxChar = ch
                    self.connectionStatus = "Wristband Ready (NP01 BLE)"
                } else if ch.uuid == hrCharUuid {
                    self.hrChar = ch
                    peripheral.setNotifyValue(true, for: ch)
                    self.connectionStatus = "BLE HR Connected (0x180D)"
                }
            }
        }
    }

    nonisolated public func peripheral(
        _ peripheral: CBPeripheral,
        didUpdateValueFor characteristic: CBCharacteristic,
        error: Error?
    ) {
        guard error == nil, let data = characteristic.value else { return }
        let charUuidStr = characteristic.uuid.uuidString.uppercased()
        Task { @MainActor in
            if charUuidStr == "2A37" || charUuidStr == Self.hrCharUUIDString {
                handleBleHeartRateMeasurement(data)
            }
        }
    }
}
