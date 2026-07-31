from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import threading
import time
from typing import Any

from wangp_worker.backend import BackendResult
from wangp_worker.config import Config
from wangp_worker.preflight import PreflightReport


PROFILE_DOCUMENT = {
    "schema_version": 1,
    "name": "simple-720p",
    "description": "test profile",
    "settings": {
        "model_type": "t2v_1.3B",
        "prompt": "default",
        "resolution": "1280x720",
        "duration_seconds": 4,
        "video_length": 97,
    },
    "overrides": {
        "prompt": {
            "type": "string",
            "required": True,
            "max_length": 2000,
        },
        "seed": {"type": "integer", "min": -1, "max": 1000},
        "resolution": {"type": "string", "enum": ["1280x720"]},
    },
}


def make_config(base: Path, *, require_smoke: bool = False) -> Config:
    root = base / "WanGP"
    (root / "shared").mkdir(parents=True, exist_ok=True)
    (root / "shared" / "api.py").write_text("# fake API location\n", encoding="utf-8")
    profile_dir = base / "profiles"
    profile_dir.mkdir(parents=True, exist_ok=True)
    (profile_dir / "simple-720p.json").write_text(
        json.dumps(PROFILE_DOCUMENT), encoding="utf-8"
    )
    state = base / "state"
    output = state / "outputs"
    return Config(
        host="127.0.0.1",
        port=8765,
        wangp_root=root,
        output_root=output,
        state_dir=state,
        profile_dir=profile_dir,
        database_path=state / "jobs.sqlite3",
        smoke_cert_path=state / "smoke-certification.json",
        require_smoke_cert=require_smoke,
        min_compute_capability=(7, 5),
        min_available_memory_bytes=1024,
        cli_args=("--attention", "sdpa"),
        max_body_bytes=65_536,
        readiness_poll_seconds=1.0,
    )


def ready_report(*profile_names: str) -> PreflightReport:
    return PreflightReport(
        ready=True,
        checked_at=datetime.now(timezone.utc).isoformat(),
        checks=({"name": "fake", "passed": True, "detail": "test"},),
        hardware={
            "architecture": "aarch64",
            "device_name": "NVIDIA GB10",
            "compute_capability": [12, 1],
            "available_memory_bytes": 64 * 1024**3,
        },
        smoke={"status": "passed", "detail": "test"},
        certified_profiles=tuple(profile_names or ("simple-720p",)),
    )


def wait_for_status(service: Any, job_id: str, statuses: set[str], timeout: float = 4.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = service.get_job(job_id)
        if job is not None and job["status"] in statuses:
            return job
        time.sleep(0.01)
    raise AssertionError(f"job {job_id} did not reach {statuses}: {service.get_job(job_id)}")


class FakeHandle:
    def __init__(self, number: int, settings: dict[str, Any]):
        self.number = number
        self.settings = settings
        self.cancelled = threading.Event()


class FakeBackend:
    def __init__(
        self,
        output_root: Path,
        *,
        block: bool = False,
        outside_artifact: Path | None = None,
        fail: bool = False,
    ):
        self.output_root = output_root
        self.block = block
        self.outside_artifact = outside_artifact
        self.fail = fail
        self.release = threading.Event()
        self.submissions: list[dict[str, Any]] = []
        self.active = 0
        self.max_active = 0
        self._lock = threading.Lock()

    def describe(self) -> dict[str, Any]:
        return {"adapter": "fake"}

    def submit(self, settings: dict[str, Any]) -> FakeHandle:
        with self._lock:
            self.submissions.append(dict(settings))
            handle = FakeHandle(len(self.submissions), settings)
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            return handle

    def wait(self, handle: FakeHandle) -> BackendResult:
        try:
            if self.block:
                self.release.wait(3.0)
            else:
                time.sleep(0.02)
            if handle.cancelled.is_set():
                return BackendResult(success=False, cancelled=True)
            if self.fail:
                return BackendResult(success=False, errors=("fake failure",))
            path = self.outside_artifact or self.output_root / f"fake-{handle.number}.mp4"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(f"video:{handle.settings['prompt']}".encode("utf-8"))
            return BackendResult(success=True, generated_files=(path,))
        finally:
            with self._lock:
                self.active -= 1

    def cancel(self, handle: FakeHandle) -> None:
        handle.cancelled.set()
        self.release.set()
