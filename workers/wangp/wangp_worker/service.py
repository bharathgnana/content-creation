"""Durable FIFO orchestration, cancellation, and safe artifact registration."""

from __future__ import annotations

import mimetypes
from pathlib import Path
import stat
import threading
from typing import Any, Callable, Mapping
import uuid

from .backend import BackendError, BackendResult, WanGPBackend
from .config import Config
from .database import IdempotencyConflict, JobDatabase
from .preflight import PreflightChecker, PreflightReport
from .profiles import ProfileError, ProfileStore, request_digest


VIDEO_EXTENSIONS = frozenset({".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v"})


class WorkerNotReady(RuntimeError):
    def __init__(self, report: PreflightReport):
        super().__init__("WanGP worker is not ready")
        self.report = report


class ProfileNotCertified(RuntimeError):
    pass


class ArtifactError(RuntimeError):
    pass


def validate_idempotency_key(value: str | None) -> str:
    if value is None:
        raise ValueError("Idempotency-Key header is required")
    if not 1 <= len(value) <= 128:
        raise ValueError("Idempotency-Key must contain 1 to 128 characters")
    if any(not (character.isalnum() or character in "._:-") for character in value):
        raise ValueError("Idempotency-Key contains unsupported characters")
    return value


class WorkerService:
    def __init__(
        self,
        config: Config,
        *,
        backend: Any | None = None,
        readiness_provider: Callable[[], PreflightReport] | None = None,
    ):
        self.config = config
        self.config.prepare_directories()
        self.profiles = ProfileStore(config.profile_dir).load_all()
        self.database = JobDatabase(config.database_path)
        self.backend = backend or WanGPBackend(
            config.wangp_root or Path("/__wangp_root_unset__"),
            config.output_root,
            config.cli_args,
        )
        self._readiness_provider = readiness_provider or PreflightChecker(
            config, self.profiles
        ).run
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._active_lock = threading.Lock()
        self._active_job_id: str | None = None
        self._active_handle: Any = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self.database.recover_interrupted()
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._consume, name="wangp-fifo-consumer", daemon=True
        )
        self._thread.start()

    def close(self, timeout: float = 5.0) -> None:
        self._stop.set()
        self._wake.set()
        with self._active_lock:
            handle = self._active_handle
        if handle is not None:
            try:
                self.backend.cancel(handle)
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(timeout=timeout)
        if self._thread is None or not self._thread.is_alive():
            self.database.close()

    def health(self) -> dict[str, Any]:
        database_ok = self.database.ping()
        consumer_alive = self._thread is not None and self._thread.is_alive()
        return {
            "ok": database_ok and consumer_alive,
            "database": database_ok,
            "consumer": "running" if consumer_alive else "stopped",
        }

    def readiness(self) -> PreflightReport:
        return self._readiness_provider()

    def capabilities(self) -> dict[str, Any]:
        report = self.readiness()
        backend_description = (
            self.backend.describe() if hasattr(self.backend, "describe") else {"adapter": "injected"}
        )
        return {
            "provider": "wangp",
            "worker_api_version": "v1",
            "queue": "durable_fifo",
            "concurrency": 1,
            "artifact_delivery": "worker_download_url",
            "backend": backend_description,
            "profiles": [
                {
                    **profile.public_dict(),
                    "certified": profile.name in report.certified_profiles,
                }
                for profile in self.profiles.values()
            ],
            "readiness": report.as_dict(),
        }

    def submit(
        self, profile_name: str, overrides: Mapping[str, Any], idempotency_key: str
    ) -> tuple[dict[str, Any], bool]:
        key = validate_idempotency_key(idempotency_key)
        profile = self.profiles.get(profile_name)
        if profile is None:
            raise ProfileError(f"unknown profile {profile_name!r}")
        report = self.readiness()
        if not report.ready:
            raise WorkerNotReady(report)
        if self.config.require_smoke_cert and profile_name not in report.certified_profiles:
            raise ProfileNotCertified(f"profile {profile_name!r} lacks a current smoke certification")
        settings = profile.apply(overrides)
        job, created = self.database.create_job(
            idempotency_key=key,
            request_digest=request_digest(profile, overrides),
            profile=profile.name,
            profile_digest=profile.digest,
            overrides=overrides,
            settings=settings,
        )
        if created:
            self._wake.set()
        return job, created

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        return self.database.get_job(job_id)

    def cancel(self, job_id: str) -> tuple[dict[str, Any] | None, bool]:
        job, changed = self.database.request_cancel(job_id)
        if job is None:
            return None, False
        if job["status"] == "cancel_requested":
            with self._active_lock:
                handle = self._active_handle if self._active_job_id == job_id else None
            if handle is not None:
                try:
                    self.backend.cancel(handle)
                except Exception:
                    # The consumer still observes cancel_requested and will not expose a result.
                    pass
        self._wake.set()
        return job, changed

    def result(self, job_id: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        job = self.database.get_job(job_id)
        if job is None:
            return None, []
        return job, self.database.list_artifacts(job_id)

    def artifact(self, job_id: str, artifact_id: str) -> tuple[dict[str, Any], Path] | None:
        job = self.database.get_job(job_id)
        if job is None or job["status"] != "succeeded":
            return None
        artifact = self.database.get_artifact(job_id, artifact_id)
        if artifact is None:
            return None
        relative = Path(artifact["relative_path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ArtifactError("stored artifact path is unsafe")
        root = self.config.output_root.resolve()
        try:
            resolved = (root / relative).resolve(strict=True)
        except OSError as exc:
            raise ArtifactError("artifact file is unavailable") from exc
        if not resolved.is_relative_to(root):
            raise ArtifactError("artifact escaped the worker output root")
        file_stat = resolved.stat()
        if not stat.S_ISREG(file_stat.st_mode) or file_stat.st_size != artifact["size_bytes"]:
            raise ArtifactError("artifact changed after registration")
        return artifact, resolved

    def _consume(self) -> None:
        while not self._stop.is_set():
            try:
                report = self.readiness()
            except Exception:
                self._wait_for_work(self.config.readiness_poll_seconds)
                continue
            if not report.ready:
                self._wait_for_work(self.config.readiness_poll_seconds)
                continue
            claim = self.database.claim_next()
            if claim is None:
                self._wait_for_work(1.0)
                continue
            self._process(claim.id, claim.settings)

    def _wait_for_work(self, timeout: float) -> None:
        self._wake.wait(timeout)
        self._wake.clear()

    def _process(self, job_id: str, settings: dict[str, Any]) -> None:
        handle: Any = None
        try:
            handle = self.backend.submit(settings)
            with self._active_lock:
                self._active_job_id = job_id
                self._active_handle = handle
            if self.database.cancellation_requested(job_id):
                self.backend.cancel(handle)
            result: BackendResult = self.backend.wait(handle)
            if self.database.cancellation_requested(job_id) or result.cancelled:
                self.database.mark_cancelled(job_id)
                return
            if not result.success:
                message = "; ".join(result.errors) or "WanGP generation failed"
                self.database.mark_failed(job_id, "backend_failed", message[:2_000])
                return
            artifacts = self._registerable_artifacts(result.generated_files)
            if not artifacts:
                raise ArtifactError("WanGP reported success without a safe video artifact")
            self.database.mark_succeeded(job_id, artifacts)
        except (BackendError, ArtifactError) as exc:
            if self.database.cancellation_requested(job_id):
                self.database.mark_cancelled(job_id)
            else:
                self.database.mark_failed(job_id, "worker_error", str(exc)[:2_000])
        except Exception as exc:
            if self.database.cancellation_requested(job_id):
                self.database.mark_cancelled(job_id)
            else:
                self.database.mark_failed(
                    job_id, "unexpected_backend_error", f"{type(exc).__name__}: {exc}"[:2_000]
                )
        finally:
            with self._active_lock:
                if self._active_job_id == job_id:
                    self._active_job_id = None
                    self._active_handle = None

    def _registerable_artifacts(self, values: tuple[Path, ...]) -> list[dict[str, Any]]:
        root = self.config.output_root.resolve()
        artifacts: list[dict[str, Any]] = []
        seen: set[Path] = set()
        for value in values:
            candidate = value if value.is_absolute() else root / value
            try:
                resolved = candidate.resolve(strict=True)
            except OSError as exc:
                raise ArtifactError(f"generated artifact is missing: {candidate}") from exc
            if not resolved.is_relative_to(root):
                raise ArtifactError("backend returned an artifact outside WANGP_OUTPUT_ROOT")
            if resolved in seen:
                continue
            seen.add(resolved)
            file_stat = resolved.stat()
            if not stat.S_ISREG(file_stat.st_mode):
                raise ArtifactError("backend artifact is not a regular file")
            if resolved.suffix.lower() not in VIDEO_EXTENSIONS:
                continue
            media_type = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
            artifacts.append(
                {
                    "id": f"wa_{uuid.uuid4().hex}",
                    "relative_path": resolved.relative_to(root).as_posix(),
                    "filename": resolved.name,
                    "media_type": media_type,
                    "size_bytes": file_stat.st_size,
                }
            )
        return artifacts
