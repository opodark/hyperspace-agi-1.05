# SPDX-License-Identifier: Apache-2.0
"""Zero-dependency Open Sound Control (OSC 1.0) encoder, decoder, and UDP transport.

Compatible with Muse Direct, Mind Monitor, Petal Metrics, TouchDesigner, and Max/MSP.
"""
from __future__ import annotations

import logging
import socket
import struct
import threading
from typing import Any, Callable, Iterable

logger = logging.getLogger(__name__)


def _pad4(raw: bytes) -> bytes:
    """Pad an OSC string or blob to a 4-byte boundary."""
    rem = len(raw) % 4
    return raw if rem == 0 else raw + (b"\x00" * (4 - rem))


def _encode_osc_string(value: str) -> bytes:
    raw = value.encode("utf-8") + b"\x00"
    return _pad4(raw)


def _read_osc_string(data: bytes, offset: int) -> tuple[str, int]:
    end = data.find(b"\x00", offset)
    if end == -1:
        raise ValueError("Malformed OSC string: missing null terminator")
    text = data[offset:end].decode("utf-8", errors="replace")
    next_offset = ((end + 1 + 3) // 4) * 4
    return text, next_offset


def encode_osc_message(address: str, args: Iterable[Any] = ()) -> bytes:
    """Encode an OSC 1.0 message into bytes."""
    if not address.startswith("/"):
        address = "/" + address
    arg_list = list(args)
    tags = [","]
    payload = bytearray()

    for item in arg_list:
        if isinstance(item, bool):
            tags.append("T" if item else "F")
        elif isinstance(item, int):
            if -2147483648 <= item <= 2147483647:
                tags.append("i")
                payload.extend(struct.pack(">i", item))
            else:
                tags.append("h")
                payload.extend(struct.pack(">q", item))
        elif isinstance(item, float):
            tags.append("f")
            payload.extend(struct.pack(">f", item))
        elif isinstance(item, (bytes, bytearray)):
            raw = bytes(item)
            tags.append("b")
            payload.extend(struct.pack(">i", len(raw)))
            payload.extend(_pad4(raw))
        elif item is None:
            tags.append("N")
        else:
            tags.append("s")
            payload.extend(_encode_osc_string(str(item)))

    return _encode_osc_string(address) + _encode_osc_string("".join(tags)) + bytes(payload)


def decode_osc_message(data: bytes) -> tuple[str, list[Any]]:
    """Decode a single OSC 1.0 message packet."""
    address, offset = _read_osc_string(data, 0)
    if offset >= len(data):
        return address, []
    typetag, offset = _read_osc_string(data, offset)
    if not typetag.startswith(","):
        return address, []

    args: list[Any] = []
    for tag in typetag[1:]:
        if tag == "i":
            (val,) = struct.unpack_from(">i", data, offset)
            args.append(val)
            offset += 4
        elif tag == "f":
            (val,) = struct.unpack_from(">f", data, offset)
            args.append(val)
            offset += 4
        elif tag == "h":
            (val,) = struct.unpack_from(">q", data, offset)
            args.append(val)
            offset += 8
        elif tag == "d":
            (val,) = struct.unpack_from(">d", data, offset)
            args.append(val)
            offset += 8
        elif tag == "s":
            val, offset = _read_osc_string(data, offset)
            args.append(val)
        elif tag == "b":
            (size,) = struct.unpack_from(">i", data, offset)
            offset += 4
            blob = data[offset : offset + size]
            args.append(blob)
            offset += ((size + 3) // 4) * 4
        elif tag == "T":
            args.append(True)
        elif tag == "F":
            args.append(False)
        elif tag in ("N", "I"):
            args.append(None)
        elif tag == "t":
            (val,) = struct.unpack_from(">Q", data, offset)
            args.append(val)
            offset += 8
    return address, args


def decode_osc_packet(data: bytes) -> list[tuple[str, list[Any]]]:
    """Decode either a single OSC message or an OSC #bundle into [(address, args)]."""
    if not data:
        return []
    if data.startswith(b"#bundle\x00"):
        offset = 16  # 8 bytes '#bundle\0' + 8 bytes NTP timetag
        messages: list[tuple[str, list[Any]]] = []
        while offset + 4 <= len(data):
            (elem_size,) = struct.unpack_from(">i", data, offset)
            offset += 4
            if elem_size <= 0 or offset + elem_size > len(data):
                break
            elem = data[offset : offset + elem_size]
            offset += elem_size
            messages.extend(decode_osc_packet(elem))
        return messages
    return [decode_osc_message(data)]


class OscUdpClient:
    """Thread-safe UDP OSC emitter (for TouchDesigner, Max/MSP, or hardware bridges)."""

    def __init__(self, host: str = "127.0.0.1", port: int = 9000, enabled: bool = True) -> None:
        self._lock = threading.Lock()
        self.host = host
        self.port = int(port)
        self.enabled = bool(enabled)
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.packets_sent = 0
        self.last_error: str | None = None

    def set_target(self, host: str | None = None, port: int | None = None, enabled: bool | None = None) -> None:
        with self._lock:
            if host is not None and str(host).strip():
                self.host = str(host).strip()
            if port is not None:
                self.port = max(1, min(65535, int(port)))
            if enabled is not None:
                self.enabled = bool(enabled)

    def send(self, address: str, *args: Any) -> bool:
        with self._lock:
            if not self.enabled:
                return False
            try:
                pkt = encode_osc_message(address, args)
                self._sock.sendto(pkt, (self.host, self.port))
                self.packets_sent += 1
                self.last_error = None
                return True
            except OSError as exc:
                self.last_error = str(exc)
                return False

    def close(self) -> None:
        with self._lock:
            try:
                self._sock.close()
            except OSError:
                pass


class OscUdpServer:
    """Background UDP OSC receiver (for Mind Monitor / Muse Direct / TouchDesigner input)."""

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 5000,
        on_message: Callable[[str, list[Any]], None] | None = None,
    ) -> None:
        self.host = host
        self.port = int(port)
        self.on_message = on_message
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self.running = False
        self.packets_received = 0
        self.last_error: str | None = None

    def start(self) -> bool:
        if self.running:
            return True
        self._stop_event.clear()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((self.host, self.port))
            sock.settimeout(0.25)
            self._sock = sock
        except OSError as exc:
            self.last_error = f"OSC bind failed on {self.host}:{self.port}: {exc}"
            logger.warning(self.last_error)
            self.running = False
            return False

        self.running = True
        self.last_error = None
        self._thread = threading.Thread(target=self._loop, name=f"neuropulse-osc-{self.port}", daemon=True)
        self._thread.start()
        return True

    def _loop(self) -> None:
        assert self._sock is not None
        while not self._stop_event.is_set():
            try:
                data, _ = self._sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                messages = decode_osc_packet(data)
                self.packets_received += len(messages)
                if self.on_message is not None:
                    for address, args in messages:
                        self.on_message(address, args)
            except Exception as exc:  # pragma: no cover - defensive decode guard
                self.last_error = str(exc)

    def stop(self) -> None:
        self._stop_event.set()
        self.running = False
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
