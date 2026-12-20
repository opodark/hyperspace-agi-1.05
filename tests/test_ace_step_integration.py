# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
import unittest
from pathlib import Path

from integrations.ace_step import AceMusicClient, MusicRequest


class TestAceStepIntegration(unittest.TestCase):
    def test_ace_step_1_5_submit_query_download(self):
        calls = []

        def fake_http(method, url, data, headers, timeout):
            calls.append((method, url))
            if url.endswith("/release_task"):
                body = json.loads(data.decode("utf-8"))
                self.assertEqual(body["vocal_language"], "it")
                self.assertEqual(body["bpm"], 90)
                return json.dumps({"data": {"task_id": "t-123"}}).encode("utf-8")
            if url.endswith("/query_result"):
                return json.dumps({
                    "data": [{
                        "task_id": "t-123",
                        "status": 1,
                        "result": json.dumps([{"file": "/tmp/out.mp3"}]),
                    }]
                }).encode("utf-8")
            if "/v1/audio?path=" in url:
                return b"ID3FAKEAUDIO"
            raise AssertionError(f"Unexpected URL: {url}")

        client = AceMusicClient(base_url="http://100.104.238.125:8001", backend="ace_step_1_5", http_fn=fake_http)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "song.mp3"
            res = client.generate_and_download(
                MusicRequest(caption="boom bap", lyrics="[Verse 1]\nCiao", language="it", bpm=90),
                dest,
                poll_interval_s=0.01,
                max_wait_s=2.0,
            )
            self.assertEqual(res.status, "complete")
            self.assertTrue(dest.exists())
            self.assertEqual(dest.read_bytes(), b"ID3FAKEAUDIO")

    def test_v1_flash_backend_uses_streaming_and_host_header(self):
        seen_headers = {}

        def fake_http(method, url, data, headers, timeout):
            seen_headers.update(headers)
            if url.endswith("/api/sessions"):
                body = json.loads(data.decode("utf-8"))
                self.assertTrue(body["streaming"])
                self.assertEqual(body["workspace"], "default")
                return json.dumps({"id": "s-456", "status": "running"}).encode("utf-8")
            if url.endswith("/api/sessions/s-456"):
                return json.dumps({"id": "s-456", "status": "complete"}).encode("utf-8")
            if url.endswith("/api/sessions/s-456/mp3"):
                return b"MP3DATA"
            raise AssertionError(f"Unexpected URL: {url}")

        client = AceMusicClient(base_url="http://100.64.31.18:23766", backend="v1_flash", http_fn=fake_http)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "flash.mp3"
            res = client.generate_and_download(
                MusicRequest(caption="tekno", lyrics="[Intro]\nTest", language="it", bpm=132),
                dest,
                poll_interval_s=0.01,
                max_wait_s=2.0,
            )
            self.assertEqual(res.status, "complete")
            self.assertEqual(seen_headers.get("Host"), "127.0.0.1:23765")
            self.assertEqual(dest.read_bytes(), b"MP3DATA")


if __name__ == "__main__":
    unittest.main()
