// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.mobile

import android.content.Context
import android.net.wifi.WifiManager
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetSocketAddress

class LanDiscoveryManager(
    private val context: Context,
    private val scope: CoroutineScope,
    private val onServerDiscovered: (url: String) -> Unit
) {
    private var socket: DatagramSocket? = null
    private var multicastLock: WifiManager.MulticastLock? = null
    private var isListening = false

    fun startListening(port: Int = 8097) {
        if (isListening) return
        isListening = true

        runCatching {
            val wifi = context.applicationContext.getSystemService(Context.WIFI_SERVICE) as? WifiManager
            multicastLock = wifi?.createMulticastLock("neuropulse_discovery_mobile")?.apply {
                setReferenceCounted(true)
                acquire()
            }
        }

        scope.launch(Dispatchers.IO) {
            runCatching {
                val sock = DatagramSocket(null).apply {
                    reuseAddress = true
                    bind(InetSocketAddress("0.0.0.0", port))
                    soTimeout = 3000
                }
                socket = sock
                val buffer = ByteArray(2048)

                while (isActive && isListening) {
                    try {
                        val packet = DatagramPacket(buffer, buffer.size)
                        sock.receive(packet)
                        val text = String(packet.data, 0, packet.length, Charsets.UTF_8)
                        val json = JSONObject(text)
                        if (json.optString("service") == "neuropulse") {
                            val url = json.optString("url", "")
                            if (url.isNotBlank()) {
                                onServerDiscovered(url)
                            }
                        }
                    } catch (_: java.net.SocketTimeoutException) {
                        // socket timeout is expected, continue while active
                    } catch (e: Exception) {
                        if (!isActive || !isListening) break
                    }
                }
            }
        }
    }

    fun stopListening() {
        isListening = false
        runCatching { socket?.close() }
        socket = null
        runCatching {
            if (multicastLock?.isHeld == true) multicastLock?.release()
        }
    }
}
