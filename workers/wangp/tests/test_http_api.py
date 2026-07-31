from __future__ import annotations

import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from wangp_worker.http_api import create_http_server
from wangp_worker.service import WorkerService

from tests.helpers import FakeBackend, make_config, ready_report


class HTTPTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.config = make_config(Path(self.temporary.name))
        self.backend = FakeBackend(self.config.output_root)
        self.service = WorkerService(
            self.config,
            backend=self.backend,
            readiness_provider=lambda: ready_report(),
        )
        self.service.start()
        self.server = create_http_server(self.service, "127.0.0.1", 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.service.close()
        self.temporary.cleanup()

    def request(
        self,
        method: str,
        path: str,
        payload: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request_headers = dict(headers or {})
        if payload is not None:
            request_headers["Content-Type"] = "application/json"
        request = Request(
            self.base_url + path,
            data=data,
            headers=request_headers,
            method=method,
        )
        try:
            response = urlopen(request, timeout=2)
        except HTTPError as exc:
            return exc.code, json.loads(exc.read())
        with response:
            return response.status, json.loads(response.read())

    def test_full_job_and_safe_download_contract(self) -> None:
        health_status, health = self.request("GET", "/healthz")
        self.assertEqual(health_status, 200)
        self.assertTrue(health["ok"])
        ready_status, ready = self.request("GET", "/readyz")
        self.assertEqual(ready_status, 200)
        self.assertTrue(ready["ready"])

        body = {"profile": "simple-720p", "overrides": {"prompt": "http test"}}
        missing_key, _ = self.request("POST", "/v1/jobs", body)
        self.assertEqual(missing_key, 400)
        status, submitted = self.request(
            "POST", "/v1/jobs", body, {"Idempotency-Key": "http-scene-v1"}
        )
        self.assertEqual(status, 202)
        job_id = submitted["job"]["id"]

        replay_status, replay = self.request(
            "POST", "/v1/jobs", body, {"Idempotency-Key": "http-scene-v1"}
        )
        self.assertEqual(replay_status, 200)
        self.assertFalse(replay["created"])
        self.assertEqual(replay["job"]["id"], job_id)

        conflict, _ = self.request(
            "POST",
            "/v1/jobs",
            {"profile": "simple-720p", "overrides": {"prompt": "different"}},
            {"Idempotency-Key": "http-scene-v1"},
        )
        self.assertEqual(conflict, 409)

        deadline = time.monotonic() + 3
        while True:
            result_status, result = self.request("GET", f"/v1/jobs/{job_id}/result")
            if result_status == 200:
                break
            self.assertEqual(result_status, 202)
            if time.monotonic() >= deadline:
                self.fail("HTTP job did not finish")
            time.sleep(0.02)
        artifact = result["artifacts"][0]
        with urlopen(self.base_url + artifact["download_url"], timeout=2) as response:
            self.assertEqual(response.headers["Content-Type"], "video/mp4")
            self.assertEqual(response.read(), b"video:http test")

        traversal, _ = self.request(
            "GET", f"/v1/jobs/{job_id}/artifacts/../../etc/passwd"
        )
        self.assertEqual(traversal, 404)


if __name__ == "__main__":
    unittest.main()
