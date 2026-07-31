"""Small stdlib HTTP/JSON surface for the WanGP worker."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import re
from typing import Any
from urllib.parse import quote, urlsplit

from .database import IdempotencyConflict, TERMINAL_STATUSES
from .profiles import ProfileError
from .service import (
    ArtifactError,
    ProfileNotCertified,
    WorkerNotReady,
    WorkerService,
)


LOGGER = logging.getLogger(__name__)
JOB_ID = r"wg_[0-9a-f]{32}"
ARTIFACT_ID = r"wa_[0-9a-f]{32}"
JOB_PATH_RE = re.compile(rf"^/v1/jobs/(?P<job>{JOB_ID})$")
CANCEL_PATH_RE = re.compile(rf"^/v1/jobs/(?P<job>{JOB_ID})/cancel$")
RESULT_PATH_RE = re.compile(rf"^/v1/jobs/(?P<job>{JOB_ID})/result$")
ARTIFACT_PATH_RE = re.compile(
    rf"^/v1/jobs/(?P<job>{JOB_ID})/artifacts/(?P<artifact>{ARTIFACT_ID})$"
)


class WorkerHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def create_http_server(service: WorkerService, host: str, port: int) -> WorkerHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        server_version = "WanGPWorker/0.1"
        sys_version = ""

        def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            try:
                self._do_get()
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception:
                LOGGER.exception("unhandled GET request error")
                self._error(500, "internal_error", "internal worker error")

        def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            try:
                self._do_post()
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception:
                LOGGER.exception("unhandled POST request error")
                self._error(500, "internal_error", "internal worker error")

        def _do_get(self) -> None:
            parsed = urlsplit(self.path)
            if parsed.query:
                self._error(400, "query_not_allowed", "query parameters are not supported")
                return
            path = parsed.path
            if path == "/healthz":
                health = service.health()
                self._json(200 if health["ok"] else 503, health)
                return
            if path == "/readyz":
                report = service.readiness()
                self._json(200 if report.ready else 503, report.as_dict())
                return
            if path == "/v1/capabilities":
                self._json(200, service.capabilities())
                return
            match = JOB_PATH_RE.fullmatch(path)
            if match:
                job = service.get_job(match.group("job"))
                if job is None:
                    self._error(404, "job_not_found", "job not found")
                    return
                self._json(200, self._job_view(job))
                return
            match = RESULT_PATH_RE.fullmatch(path)
            if match:
                job, artifacts = service.result(match.group("job"))
                if job is None:
                    self._error(404, "job_not_found", "job not found")
                    return
                payload = {
                    "job": self._job_view(job),
                    "artifacts": [self._artifact_view(item) for item in artifacts],
                }
                if job["status"] not in TERMINAL_STATUSES:
                    self._json(202, payload, {"Retry-After": "2"})
                elif job["status"] == "succeeded":
                    self._json(200, payload)
                else:
                    self._json(409, payload)
                return
            match = ARTIFACT_PATH_RE.fullmatch(path)
            if match:
                try:
                    resolved = service.artifact(match.group("job"), match.group("artifact"))
                except ArtifactError as exc:
                    self._error(410, "artifact_unavailable", str(exc))
                    return
                if resolved is None:
                    self._error(404, "artifact_not_found", "artifact not found")
                    return
                artifact, file_path = resolved
                self.send_response(200)
                self.send_header("Content-Type", artifact["media_type"])
                self.send_header("Content-Length", str(artifact["size_bytes"]))
                self.send_header(
                    "Content-Disposition",
                    f"attachment; filename*=UTF-8''{quote(artifact['filename'], safe='')}",
                )
                self._security_headers()
                self.send_header("Cache-Control", "private, no-store")
                self.end_headers()
                with file_path.open("rb") as reader:
                    while chunk := reader.read(1024 * 1024):
                        self.wfile.write(chunk)
                return
            self._error(404, "not_found", "route not found")

        def _do_post(self) -> None:
            parsed = urlsplit(self.path)
            if parsed.query:
                self._error(400, "query_not_allowed", "query parameters are not supported")
                return
            path = parsed.path
            if path == "/v1/jobs":
                try:
                    body = self._read_json()
                    if set(body) - {"profile", "overrides"}:
                        raise ValueError("request contains unknown fields")
                    profile = body.get("profile")
                    overrides = body.get("overrides", {})
                    if not isinstance(profile, str) or not profile:
                        raise ValueError("profile must be a non-empty string")
                    if not isinstance(overrides, dict):
                        raise ValueError("overrides must be a JSON object")
                    job, created = service.submit(
                        profile, overrides, self.headers.get("Idempotency-Key")
                    )
                except IdempotencyConflict as exc:
                    self._error(409, "idempotency_conflict", str(exc))
                    return
                except (ValueError, ProfileError) as exc:
                    self._error(400, "invalid_request", str(exc))
                    return
                except WorkerNotReady as exc:
                    self._json(
                        503,
                        {
                            "error": {
                                "code": "worker_not_ready",
                                "message": str(exc),
                                "readiness": exc.report.as_dict(),
                            }
                        },
                        {"Retry-After": "5"},
                    )
                    return
                except ProfileNotCertified as exc:
                    self._error(503, "profile_not_certified", str(exc))
                    return
                payload = {"job": self._job_view(job), "created": created}
                self._json(202 if created else 200, payload)
                return
            match = CANCEL_PATH_RE.fullmatch(path)
            if match:
                job, changed = service.cancel(match.group("job"))
                if job is None:
                    self._error(404, "job_not_found", "job not found")
                    return
                self._json(200, {"job": self._job_view(job), "changed": changed})
                return
            self._error(404, "not_found", "route not found")

        def _read_json(self) -> dict[str, Any]:
            media_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if media_type != "application/json":
                raise ValueError("Content-Type must be application/json")
            raw_length = self.headers.get("Content-Length")
            if raw_length is None:
                raise ValueError("Content-Length is required")
            try:
                length = int(raw_length)
            except ValueError as exc:
                raise ValueError("Content-Length is invalid") from exc
            if length < 0 or length > service.config.max_body_bytes:
                raise ValueError("request body is too large")
            try:
                payload = json.loads(self.rfile.read(length))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("request body is not valid JSON") from exc
            if not isinstance(payload, dict):
                raise ValueError("request body must be a JSON object")
            return payload

        def _job_view(self, job: dict[str, Any]) -> dict[str, Any]:
            job_id = job["id"]
            return {
                **job,
                "status_url": f"/v1/jobs/{job_id}",
                "result_url": f"/v1/jobs/{job_id}/result",
                "cancel_url": f"/v1/jobs/{job_id}/cancel",
            }

        def _artifact_view(self, artifact: dict[str, Any]) -> dict[str, Any]:
            return {
                "id": artifact["id"],
                "filename": artifact["filename"],
                "media_type": artifact["media_type"],
                "size_bytes": artifact["size_bytes"],
                "download_url": (
                    f"/v1/jobs/{artifact['job_id']}/artifacts/{artifact['id']}"
                ),
            }

        def _error(self, status: int, code: str, message: str) -> None:
            self._json(status, {"error": {"code": code, "message": message}})

        def _json(
            self,
            status: int,
            payload: dict[str, Any],
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            encoded = json.dumps(
                payload, separators=(",", ":"), ensure_ascii=False
            ).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self._security_headers()
            self.send_header("Cache-Control", "no-store")
            for name, value in (extra_headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(encoded)

        def _security_headers(self) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")

        def log_message(self, format: str, *args: Any) -> None:
            LOGGER.info("%s - %s", self.client_address[0], format % args)

    return WorkerHTTPServer((host, port), Handler)
