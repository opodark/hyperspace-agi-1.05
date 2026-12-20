# SPDX-License-Identifier: Apache-2.0
"""Dual-backend client for ACE-Step 1.5 (MIT, api_server) and ACE Music V1 Flash."""
from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Optional


@dataclass(frozen=True)
class MusicRequest:
    caption: str
    lyrics: str
    language: str = "it"
    bpm: Optional[int] = None
    duration: Optional[float] = None
    keyscale: Optional[str] = None
    seed: Optional[int] = None
    streaming: bool = True
    workspace: str = "default"
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class MusicJobResult:
    backend: str
    task_id: str
    status: str
    audio_path: Optional[str] = None
    remote_audio_ref: Optional[str] = None
    error: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict)


class AceMusicClient:
    """Unified client supporting ACE-Step 1.5 (`acestep.api_server`) and ACE Music V1 Flash."""

    def __init__(
        self,
        *,
        base_url: Optional[str] = None,
        backend: Optional[str] = None,
        api_key: Optional[str] = None,
        host_header: Optional[str] = None,
        timeout: int = 30,
        http_fn: Optional[Callable[..., bytes]] = None,
    ) -> None:
        self.backend = (backend or os.getenv("ACE_MUSIC_BACKEND", "ace_step_1_5")).strip().lower()
        default_url = (
            os.getenv("ACE_STEP_URL", "http://100.104.238.125:8001")
            if self.backend == "ace_step_1_5"
            else os.getenv("ACE_FLASH_URL", "http://100.64.31.18:23766")
        )
        self.base_url = (base_url or default_url).rstrip("/")
        self.api_key = (api_key if api_key is not None else os.getenv("ACE_STEP_API_KEY", "")).strip()
        self.host_header = (
            host_header
            if host_header is not None
            else ("127.0.0.1:23765" if self.backend == "v1_flash" else "")
        )
        self.timeout = int(timeout)
        self._http_fn = http_fn

    def _headers(self, *, content_json: bool = True) -> Dict[str, str]:
        hdr: Dict[str, str] = {}
        if content_json:
            hdr["Content-Type"] = "application/json"
        if self.api_key:
            hdr["Authorization"] = f"Bearer {self.api_key}"
        if self.host_header:
            hdr["Host"] = self.host_header
        return hdr

    def _request(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> bytes:
        url = f"{self.base_url}{path}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = self._headers(content_json=payload is not None)
        if self._http_fn is not None:
            return self._http_fn(method, url, data, headers, self.timeout)
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return resp.read()

    def _request_json(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Any:
        raw = self._request(method, path, payload)
        return json.loads(raw.decode("utf-8", errors="replace"))

    def submit(self, req: MusicRequest) -> str:
        if self.backend == "v1_flash":
            payload: Dict[str, Any] = {
                "caption": req.caption,
                "lyrics": req.lyrics,
                "language": req.language,
                "music": True,
                "abc": False,
                "streaming": req.streaming,
                "workspace": req.workspace,
                "batch": 1,
            }
            if req.bpm is not None:
                payload["bpm"] = req.bpm
            if req.duration is not None:
                payload["duration"] = req.duration
            payload.update(req.extra)
            resp = self._request_json("POST", "/api/sessions", payload)
            task_id = str(resp.get("id") or "")
            if not task_id:
                raise RuntimeError(f"ACE V1 Flash did not return session id: {resp}")
            return task_id

        # Default: ACE-Step 1.5 (`acestep.api_server`: POST /release_task)
        payload = {
            "prompt": req.caption,
            "lyrics": req.lyrics,
            "vocal_language": req.language,
            "thinking": True,
        }
        if req.bpm is not None:
            payload["bpm"] = req.bpm
        if req.duration is not None:
            payload["audio_duration"] = req.duration
        if req.keyscale:
            payload["key_scale"] = req.keyscale
        if req.seed is not None:
            payload["seed"] = req.seed
        payload.update(req.extra)
        resp = self._request_json("POST", "/release_task", payload)
        data = resp.get("data") if isinstance(resp.get("data"), dict) else resp
        task_id = str(data.get("task_id") or resp.get("task_id") or "")
        if not task_id:
            raise RuntimeError(f"ACE-Step 1.5 did not return task_id: {resp}")
        return task_id

    def query(self, task_id: str) -> MusicJobResult:
        if self.backend == "v1_flash":
            resp = self._request_json("GET", f"/api/sessions/{task_id}")
            status = str(resp.get("status") or "unknown")
            return MusicJobResult(
                backend=self.backend,
                task_id=task_id,
                status=status,
                remote_audio_ref=f"/api/sessions/{task_id}/mp3" if status == "complete" else None,
                error=resp.get("error"),
                raw=resp,
            )

        # ACE-Step 1.5: POST /query_result {"task_id_list": [task_id]}
        resp = self._request_json("POST", "/query_result", {"task_id_list": [task_id]})
        items = resp.get("data") if isinstance(resp.get("data"), list) else []
        item = items[0] if items else {}
        code = item.get("status")
        # ACE-Step 1.5 status codes: 0 = running/queued, 1 = succeeded, 2 = failed
        if code == 1 or str(code).lower() in ("succeeded", "complete", "done"):
            status = "complete"
        elif code == 2 or str(code).lower() in ("failed", "error"):
            status = "failed"
        else:
            status = "running"

        remote_ref: Optional[str] = None
        result_blob = item.get("result")
        if isinstance(result_blob, str) and result_blob.strip().startswith("["):
            try:
                parsed = json.loads(result_blob)
                if parsed and isinstance(parsed[0], dict):
                    remote_ref = parsed[0].get("file") or parsed[0].get("audio_path")
            except Exception:
                pass
        elif isinstance(result_blob, list) and result_blob and isinstance(result_blob[0], dict):
            remote_ref = result_blob[0].get("file") or result_blob[0].get("audio_path")

        return MusicJobResult(
            backend=self.backend,
            task_id=task_id,
            status=status,
            remote_audio_ref=remote_ref,
            error=item.get("error") or item.get("msg"),
            raw=item if isinstance(item, dict) else {"raw": resp},
        )

    def download_audio(self, result: MusicJobResult, dest: Path) -> Path:
        if not result.remote_audio_ref:
            raise RuntimeError(f"No remote audio reference for task {result.task_id}")
        if self.backend == "v1_flash":
            path = result.remote_audio_ref
        else:
            ref = result.remote_audio_ref
            if ref.startswith("/v1/audio"):
                path = ref
            else:
                path = "/v1/audio?path=" + urllib.parse.quote(ref, safe="")
        audio = self._request("GET", path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(audio)
        return dest

    def generate_and_download(
        self,
        req: MusicRequest,
        dest: Path,
        *,
        poll_interval_s: float = 4.0,
        max_wait_s: float = 300.0,
    ) -> MusicJobResult:
        task_id = self.submit(req)
        deadline = time.time() + max_wait_s
        last = MusicJobResult(backend=self.backend, task_id=task_id, status="queued")
        while time.time() < deadline:
            last = self.query(task_id)
            if last.status == "complete":
                saved = self.download_audio(last, dest)
                return MusicJobResult(
                    backend=self.backend,
                    task_id=task_id,
                    status="complete",
                    audio_path=str(saved),
                    remote_audio_ref=last.remote_audio_ref,
                    raw=last.raw,
                )
            if last.status in ("failed", "error", "cancelled"):
                return last
            time.sleep(poll_interval_s)
        return MusicJobResult(
            backend=self.backend,
            task_id=task_id,
            status="timeout",
            error=f"Timed out after {max_wait_s}s",
            raw=last.raw,
        )
