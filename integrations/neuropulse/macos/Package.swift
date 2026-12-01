// swift-tools-version: 5.9
// SPDX-License-Identifier: Apache-2.0
import PackageDescription

let package = Package(
    name: "NeuroPulseMuse",
    platforms: [.macOS(.v14)],
    products: [
        .executable(name: "NeuroPulseMuse", targets: ["NeuroPulseMuse"])
    ],
    targets: [
        .executableTarget(
            name: "NeuroPulseMuse",
            path: "Sources",
            linkerSettings: [
                .linkedFramework("SwiftUI"),
                .linkedFramework("AppKit"),
                .linkedFramework("CoreBluetooth"),
                .linkedFramework("Network"),
            ]
        )
    ]
)
