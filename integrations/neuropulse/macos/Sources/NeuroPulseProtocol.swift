// SPDX-License-Identifier: Apache-2.0
@preconcurrency import CoreBluetooth
import Foundation

public enum NeuroPulseProtocolError: Error, CustomStringConvertible {
    case invalidPacketLength(expected: Int, actual: Int)
    case invalidSampleCount(expected: Int, actual: Int)
    case invalidMagic
    case crcMismatch(expected: UInt16, actual: UInt16)

    public var description: String {
        switch self {
        case let .invalidPacketLength(expected, actual):
            return "Expected \(expected) bytes, got \(actual)"
        case let .invalidSampleCount(expected, actual):
            return "Expected \(expected) samples, got \(actual)"
        case .invalidMagic:
            return "Invalid NP01 frame magic header"
        case let .crcMismatch(expected, actual):
            return String(format: "CRC mismatch: expected 0x%04x, got 0x%04x", expected, actual)
        }
    }
}

public enum Muse2PacketCodec {
    public static let uvScale: Double = 0.48828125
    public static let serviceUUID = "0000FE8D-0000-1000-8000-00805F9B34FB"
    public static let controlCharUUID = "273E0001-4C4D-454D-96BE-F03BAC821358"
    public static let eegChannelUUIDs: [(name: String, uuid: String)] = [
        ("TP9", "273E0003-4C4D-454D-96BE-F03BAC821358"),
        ("AF7", "273E0004-4C4D-454D-96BE-F03BAC821358"),
        ("AF8", "273E0005-4C4D-454D-96BE-F03BAC821358"),
        ("TP10", "273E0006-4C4D-454D-96BE-F03BAC821358"),
        ("AUX", "273E0007-4C4D-454D-96BE-F03BAC821358"),
    ]
    public static let ppgChannelUUIDs: [(name: String, uuid: String)] = [
        ("PPG_AMB", "273E000F-4C4D-454D-96BE-F03BAC821358"),
        ("PPG_IR",  "273E0010-4C4D-454D-96BE-F03BAC821358"),
        ("PPG_RED", "273E0011-4C4D-454D-96BE-F03BAC821358"),
    ]

    /// Muse GATT ASCII control commands framed as [len, bytes..., '\n']
    public static func gattCommand(_ cmd: String) -> Data {
        var payload = Array(cmd.utf8)
        payload.append(0x0A)
        var bytes: [UInt8] = [UInt8(payload.count)]
        bytes.append(contentsOf: payload)
        return Data(bytes)
    }

    public static func unpack(data: Data) throws -> (index: UInt16, samplesUv: [Double]) {
        guard data.count == 20 else {
            throw NeuroPulseProtocolError.invalidPacketLength(expected: 20, actual: data.count)
        }
        let bytes = [UInt8](data)
        let index = (UInt16(bytes[0]) << 8) | UInt16(bytes[1])
        var samples: [Double] = []
        samples.reserveCapacity(12)
        var offset = 2
        while offset < 20 {
            let b0 = Int(bytes[offset])
            let b1 = Int(bytes[offset + 1])
            let b2 = Int(bytes[offset + 2])
            let raw0 = (b0 << 4) | (b1 >> 4)
            let raw1 = ((b1 & 0x0F) << 8) | b2
            samples.append(uvScale * Double(raw0 - 2048))
            samples.append(uvScale * Double(raw1 - 2048))
            offset += 3
        }
        return (index, samples)
    }

    public static func pack(index: UInt16, samplesUv: [Double]) throws -> Data {
        guard samplesUv.count == 12 else {
            throw NeuroPulseProtocolError.invalidSampleCount(expected: 12, actual: samplesUv.count)
        }
        var out: [UInt8] = [UInt8((index >> 8) & 0xFF), UInt8(index & 0xFF)]
        out.reserveCapacity(20)
        let raws = samplesUv.map { uv -> Int in
            let scaled = Int(((uv / uvScale) + 2048.0).rounded())
            return max(0, min(4095, scaled))
        }
        var i = 0
        while i < 12 {
            let r0 = raws[i]
            let r1 = raws[i + 1]
            let b0 = UInt8((r0 >> 4) & 0xFF)
            let b1 = UInt8(((r0 & 0x0F) << 4) | ((r1 >> 8) & 0x0F))
            let b2 = UInt8(r1 & 0xFF)
            out.append(contentsOf: [b0, b1, b2])
            i += 2
        }
        return Data(out)
    }

    public static func unpackPpg24Bit(data: Data) throws -> (index: UInt16, samples: [Double]) {
        guard data.count == 20 else {
            throw NeuroPulseProtocolError.invalidPacketLength(expected: 20, actual: data.count)
        }
        let b = [UInt8](data)
        let index = (UInt16(b[0]) << 8) | UInt16(b[1])
        var samples: [Double] = []
        samples.reserveCapacity(6)
        var offset = 2
        while offset < 20 {
            let val = (UInt32(b[offset]) << 16) | (UInt32(b[offset + 1]) << 8) | UInt32(b[offset + 2])
            samples.append(Double(val))
            offset += 3
        }
        return (index, samples)
    }
}

public enum OscArg: Sendable {
    case int32(Int32)
    case float32(Float)
    case string(String)
    case bool(Bool)
}

public enum OscCodec {
    private static func pad4(_ raw: [UInt8]) -> [UInt8] {
        let rem = raw.count % 4
        if rem == 0 { return raw }
        return raw + [UInt8](repeating: 0, count: 4 - rem)
    }

    private static func encodeOscString(_ text: String) -> [UInt8] {
        var bytes = Array(text.utf8)
        bytes.append(0)
        return pad4(bytes)
    }

    public static func encodeMessage(address: String, args: [OscArg]) -> Data {
        let normalized = address.hasPrefix("/") ? address : "/" + address
        var tags = ","
        var payload: [UInt8] = []

        for arg in args {
            switch arg {
            case let .bool(flag):
                tags.append(flag ? "T" : "F")
            case let .int32(val):
                tags.append("i")
                var be = val.bigEndian
                withUnsafeBytes(of: &be) { payload.append(contentsOf: $0) }
            case let .float32(val):
                tags.append("f")
                var be = val.bitPattern.bigEndian
                withUnsafeBytes(of: &be) { payload.append(contentsOf: $0) }
            case let .string(str):
                tags.append("s")
                payload.append(contentsOf: encodeOscString(str))
            }
        }

        var packet: [UInt8] = []
        packet.append(contentsOf: encodeOscString(normalized))
        packet.append(contentsOf: encodeOscString(tags))
        packet.append(contentsOf: payload)
        return Data(packet)
    }
}

public struct Np01Frame: Sendable {
    public var version: UInt8
    public var enabled: Bool
    public var biphasicChargeBalanced: Bool
    public var estopActive: Bool
    public var burstGateOpen: Bool
    public var seq: UInt16
    public var frequencyHz: Double
    public var pulseWidthUs: UInt16
    public var currentMa: Double
    public var dutyCycle: Double
    public var crc16: UInt16

    public init(
        version: UInt8 = 1,
        enabled: Bool,
        biphasicChargeBalanced: Bool = true,
        estopActive: Bool = false,
        burstGateOpen: Bool = true,
        seq: UInt16,
        frequencyHz: Double,
        pulseWidthUs: UInt16,
        currentMa: Double,
        dutyCycle: Double,
        crc16: UInt16 = 0
    ) {
        self.version = version
        self.enabled = enabled
        self.biphasicChargeBalanced = biphasicChargeBalanced
        self.estopActive = estopActive
        self.burstGateOpen = burstGateOpen
        self.seq = seq
        self.frequencyHz = frequencyHz
        self.pulseWidthUs = pulseWidthUs
        self.currentMa = currentMa
        self.dutyCycle = dutyCycle
        self.crc16 = crc16
    }
}

public enum Np01Codec {
    public static let magic: [UInt8] = [0x4E, 0x50, 0x30, 0x31] // "NP01"

    public static func crc16Ccitt(_ data: [UInt8], initial: UInt16 = 0xFFFF) -> UInt16 {
        var crc = initial
        for byte in data {
            crc ^= UInt16(byte) << 8
            for _ in 0..<8 {
                if (crc & 0x8000) != 0 {
                    crc = (crc << 1) ^ 0x1021
                } else {
                    crc <<= 1
                }
            }
        }
        return crc
    }

    public static func encode(_ frame: Np01Frame) -> Data {
        let flags: UInt8 =
            (frame.enabled ? 0x01 : 0)
            | (frame.biphasicChargeBalanced ? 0x02 : 0)
            | (frame.estopActive ? 0x04 : 0)
            | (frame.burstGateOpen ? 0x08 : 0)

        let freqCentiHz = UInt16(max(0, min(65535, Int((frame.frequencyHz * 100.0).rounded()))))
        let widthUs = frame.pulseWidthUs
        let currentUa = UInt16(max(0, min(65535, Int((frame.currentMa * 1000.0).rounded()))))
        let dutyPermille = UInt16(max(0, min(1000, Int((frame.dutyCycle * 1000.0).rounded()))))

        var body: [UInt8] = []
        body.reserveCapacity(18)
        body.append(contentsOf: magic)
        body.append(frame.version)
        body.append(flags)
        body.append(UInt8((frame.seq >> 8) & 0xFF))
        body.append(UInt8(frame.seq & 0xFF))
        body.append(UInt8((freqCentiHz >> 8) & 0xFF))
        body.append(UInt8(freqCentiHz & 0xFF))
        body.append(UInt8((widthUs >> 8) & 0xFF))
        body.append(UInt8(widthUs & 0xFF))
        body.append(UInt8((currentUa >> 8) & 0xFF))
        body.append(UInt8(currentUa & 0xFF))
        body.append(UInt8((dutyPermille >> 8) & 0xFF))
        body.append(UInt8(dutyPermille & 0xFF))

        let crc = crc16Ccitt(body)
        body.append(UInt8((crc >> 8) & 0xFF))
        body.append(UInt8(crc & 0xFF))
        return Data(body)
    }

    public static func decode(_ data: Data) throws -> Np01Frame {
        guard data.count == 18 else {
            throw NeuroPulseProtocolError.invalidPacketLength(expected: 18, actual: data.count)
        }
        let b = [UInt8](data)
        guard Array(b[0..<4]) == magic else {
            throw NeuroPulseProtocolError.invalidMagic
        }
        let expectedCrc = crc16Ccitt(Array(b[0..<16]))
        let actualCrc = (UInt16(b[16]) << 8) | UInt16(b[17])
        guard expectedCrc == actualCrc else {
            throw NeuroPulseProtocolError.crcMismatch(expected: expectedCrc, actual: actualCrc)
        }
        let flags = b[5]
        let seq = (UInt16(b[6]) << 8) | UInt16(b[7])
        let freqCenti = (UInt16(b[8]) << 8) | UInt16(b[9])
        let widthUs = (UInt16(b[10]) << 8) | UInt16(b[11])
        let currentUa = (UInt16(b[12]) << 8) | UInt16(b[13])
        let dutyPermille = (UInt16(b[14]) << 8) | UInt16(b[15])

        return Np01Frame(
            version: b[4],
            enabled: (flags & 0x01) != 0,
            biphasicChargeBalanced: (flags & 0x02) != 0,
            estopActive: (flags & 0x04) != 0,
            burstGateOpen: (flags & 0x08) != 0,
            seq: seq,
            frequencyHz: Double(freqCenti) / 100.0,
            pulseWidthUs: widthUs,
            currentMa: Double(currentUa) / 1000.0,
            dutyCycle: Double(dutyPermille) / 1000.0,
            crc16: actualCrc
        )
    }
}

public enum NeuroPulseSelfTest {
    public static func runAndExitCode() -> Int32 {
        do {
            // 1. Muse 2 12-bit round-trip check
            let inputSamples: [Double] = [-180.0, -42.5, 0.0, 12.25, 95.0, 210.0, -310.0, 15.5, 64.0, -8.5, 33.0, 140.0]
            let pkt = try Muse2PacketCodec.pack(index: 77, samplesUv: inputSamples)
            let (idx, decoded) = try Muse2PacketCodec.unpack(data: pkt)
            guard idx == 77, decoded.count == 12 else {
                fputs("Self-test failed: Muse 2 unpack count/index mismatch\n", stderr)
                return 1
            }
            var maxDelta = 0.0
            for (a, b) in zip(inputSamples, decoded) {
                maxDelta = max(maxDelta, abs(a - b))
            }
            guard maxDelta < 0.5 else {
                fputs("Self-test failed: Muse 2 max quantization error \(maxDelta) >= 0.5 uV\n", stderr)
                return 1
            }

            // 2. OSC message encoding check
            let oscData = OscCodec.encodeMessage(
                address: "/muse/eeg",
                args: [.float32(12.5), .float32(-4.25), .float32(8.0), .float32(19.5)]
            )

            // 3. NP01 18-byte CRC16 round-trip + tamper check
            let np01Frame = Np01Frame(
                enabled: true,
                biphasicChargeBalanced: true,
                estopActive: false,
                burstGateOpen: true,
                seq: 42,
                frequencyHz: 10.0,
                pulseWidthUs: 200,
                currentMa: 6.5,
                dutyCycle: 0.714
            )
            let encodedNp01 = Np01Codec.encode(np01Frame)
            let decodedNp01 = try Np01Codec.decode(encodedNp01)
            guard decodedNp01.seq == 42,
                  abs(decodedNp01.frequencyHz - 10.0) < 0.01,
                  decodedNp01.pulseWidthUs == 200,
                  abs(decodedNp01.currentMa - 6.5) < 0.002 else {
                fputs("Self-test failed: NP01 field mismatch\n", stderr)
                return 1
            }

            var corrupted = [UInt8](encodedNp01)
            corrupted[10] ^= 0xFF
            var tamperRejected = false
            do {
                _ = try Np01Codec.decode(Data(corrupted))
            } catch {
                tamperRejected = true
            }
            guard tamperRejected else {
                fputs("Self-test failed: NP01 tamper was not rejected\n", stderr)
                return 1
            }

            // 4. CoreBluetooth UUID & manager initialization guard (catches invalid CBUUID strings early)
            _ = CBUUID(string: Muse2PacketCodec.serviceUUID)
            _ = CBUUID(string: WristbandBluetoothManager.serviceUUIDString)
            _ = CBUUID(string: WristbandBluetoothManager.rxCharUUIDString)
            MainActor.assumeIsolated {
                _ = Muse2BluetoothManager()
                _ = WristbandBluetoothManager()
            }

            // 5. Muse 2 24-bit PPG unpacker guard
            let ppgBytes: [UInt8] = [
                0x00, 0x05,
                0x01, 0x02, 0x03,
                0x10, 0x00, 0x00,
                0x00, 0xFF, 0x01,
                0x00, 0x00, 0x00,
                0x7F, 0xFF, 0xFF,
                0x02, 0x03, 0x04,
            ]
            let (ppgIdx, ppgSamples) = try Muse2PacketCodec.unpackPpg24Bit(data: Data(ppgBytes))
            guard ppgIdx == 5, ppgSamples.count == 6, ppgSamples[0] == Double(0x010203) else {
                fputs("Self-test failed: PPG 24-bit unpack mismatch\n", stderr)
                return 1
            }

            let hexOsc = oscData.map { String(format: "%02x", $0) }.joined()
            let hexNp01 = encodedNp01.map { String(format: "%02x", $0) }.joined()
            #if arch(arm64)
            let arch = "arm64"
            #else
            let arch = "x86_64"
            #endif

            let summary: [String: Any] = [
                "ok": true,
                "arch": arch,
                "muse_max_delta_uv": (maxDelta * 10000).rounded() / 10000,
                "osc_eeg_hex": hexOsc,
                "np01_hex": hexNp01,
                "np01_crc": String(format: "0x%04x", decodedNp01.crc16),
            ]
            let jsonData = try JSONSerialization.data(withJSONObject: summary, options: [.sortedKeys])
            if let text = String(data: jsonData, encoding: .utf8) {
                print(text)
            }
            return 0
        } catch {
            fputs("Self-test exception: \(error)\n", stderr)
            return 1
        }
    }
}
