"""DGX Spark-aware readiness checks without shelling out to ``nvidia-smi``."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import importlib
import json
import os
from pathlib import Path
import platform
from typing import Any, Callable, Mapping

from .config import Config
from .profiles import Profile


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso_now() -> str:
    return _utc_now().isoformat()


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def collect_hardware() -> dict[str, Any]:
    """Inspect Python/PyTorch directly; intentionally never calls nvidia-smi."""

    machine = platform.machine().lower()
    hardware_model = ""
    model_path = Path("/proc/device-tree/model")
    try:
        hardware_model = model_path.read_bytes().rstrip(b"\x00").decode("utf-8", "replace")
    except OSError:
        pass

    report: dict[str, Any] = {
        "architecture": machine,
        "hardware_model": hardware_model,
        "python_version": platform.python_version(),
        "torch_version": None,
        "cuda_build": None,
        "cuda_available": False,
        "device_count": 0,
        "device_name": None,
        "compute_capability": None,
        "probe": "torch.cuda (nvidia-smi is not used)",
    }
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemAvailable:"):
                report["available_memory_bytes"] = int(line.split()[1]) * 1024
                report["memory_probe"] = "/proc/meminfo MemAvailable"
                break
    except (OSError, ValueError, IndexError):
        report["available_memory_bytes"] = None
        report["memory_probe"] = "unavailable"
    try:
        torch = importlib.import_module("torch")
    except Exception as exc:
        report["torch_error"] = f"{type(exc).__name__}: {exc}"
        return report
    report["torch_version"] = str(getattr(torch, "__version__", "unknown"))
    report["cuda_build"] = str(getattr(getattr(torch, "version", None), "cuda", None))
    try:
        report["cuda_available"] = bool(torch.cuda.is_available())
        report["device_count"] = int(torch.cuda.device_count())
        if report["cuda_available"] and report["device_count"] > 0:
            report["device_name"] = str(torch.cuda.get_device_name(0))
            capability = torch.cuda.get_device_capability(0)
            report["compute_capability"] = [int(capability[0]), int(capability[1])]
    except Exception as exc:
        report["torch_error"] = f"{type(exc).__name__}: {exc}"
    return report


@dataclass(frozen=True, slots=True)
class PreflightReport:
    ready: bool
    checked_at: str
    checks: tuple[dict[str, Any], ...]
    hardware: dict[str, Any]
    smoke: dict[str, Any]
    certified_profiles: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "ready": self.ready,
            "checked_at": self.checked_at,
            "checks": list(self.checks),
            "hardware": self.hardware,
            "smoke": self.smoke,
            "certified_profiles": list(self.certified_profiles),
        }


class PreflightChecker:
    def __init__(
        self,
        config: Config,
        profiles: Mapping[str, Profile],
        *,
        hardware_probe: Callable[[], dict[str, Any]] = collect_hardware,
    ):
        self.config = config
        self.profiles = profiles
        self.hardware_probe = hardware_probe

    def run(self) -> PreflightReport:
        hardware = self.hardware_probe()
        checks: list[dict[str, Any]] = []

        def check(name: str, passed: bool, detail: str) -> None:
            checks.append({"name": name, "passed": bool(passed), "detail": detail})

        version = tuple(int(piece) for piece in platform.python_version_tuple()[:2])
        check("python", version >= (3, 11), f"Python {platform.python_version()} (3.11+ required)")

        architecture = str(hardware.get("architecture") or "").lower()
        supported_arch = architecture in {"aarch64", "arm64", "x86_64", "amd64"}
        check("architecture", supported_arch, architecture or "unknown architecture")

        device_name = str(hardware.get("device_name") or "")
        hardware_model = str(hardware.get("hardware_model") or "")
        is_nvidia = "nvidia" in device_name.lower()
        check(
            "nvidia_gpu",
            is_nvidia,
            f"NVIDIA CUDA device required; detected {device_name or 'unknown'}",
        )
        if architecture in {"aarch64", "arm64"}:
            is_gb10 = "gb10" in f"{device_name} {hardware_model}".lower()
            check(
                "arm64_gb10",
                is_gb10,
                f"ARM64 deployment requires GB10; detected {device_name or hardware_model or 'unknown'}",
            )

        cuda_available = bool(hardware.get("cuda_available")) and int(
            hardware.get("device_count") or 0
        ) > 0
        torch_detail = (
            f"torch={hardware.get('torch_version')} cuda_build={hardware.get('cuda_build')} "
            f"devices={hardware.get('device_count')}"
        )
        if hardware.get("torch_error"):
            torch_detail += f" error={hardware['torch_error']}"
        check("torch_cuda", cuda_available, torch_detail)

        raw_capability = hardware.get("compute_capability")
        capability: tuple[int, int] | None = None
        if (
            isinstance(raw_capability, (list, tuple))
            and len(raw_capability) == 2
            and all(isinstance(item, int) for item in raw_capability)
        ):
            capability = (raw_capability[0], raw_capability[1])
        capability_ok = capability is not None and capability >= self.config.min_compute_capability
        check(
            "compute_capability",
            capability_ok,
            f"detected={capability} minimum={self.config.min_compute_capability}",
        )

        available_memory = hardware.get("available_memory_bytes")
        memory_ok = isinstance(available_memory, int) and (
            available_memory >= self.config.min_available_memory_bytes
        )
        check(
            "available_memory",
            memory_ok,
            (
                f"available={available_memory} bytes "
                f"minimum={self.config.min_available_memory_bytes} bytes; "
                "DGX Spark uses shared system memory"
            ),
        )

        root = self.config.wangp_root
        root_ok = root is not None and (root / "shared" / "api.py").is_file()
        check("wangp_api", root_ok, f"expected {root}/shared/api.py" if root else "WANGP_ROOT is unset")

        output_ok = self.config.output_root.is_dir() and os.access(
            self.config.output_root, os.W_OK | os.X_OK
        )
        check("output_root", output_ok, str(self.config.output_root))
        check("profiles", bool(self.profiles), f"loaded={len(self.profiles)}")

        smoke, certified_profiles = self._read_smoke(hardware, capability)
        smoke_ok = (not self.config.require_smoke_cert) or bool(certified_profiles)
        check("smoke_certification", smoke_ok, str(smoke.get("detail", smoke.get("status"))))

        return PreflightReport(
            ready=all(item["passed"] for item in checks),
            checked_at=_iso_now(),
            checks=tuple(checks),
            hardware=hardware,
            smoke=smoke,
            certified_profiles=tuple(sorted(certified_profiles)),
        )

    def _read_smoke(
        self, hardware: Mapping[str, Any], capability: tuple[int, int] | None
    ) -> tuple[dict[str, Any], set[str]]:
        if not self.config.require_smoke_cert:
            return (
                {"status": "disabled", "detail": "WANGP_REQUIRE_SMOKE_CERT=false"},
                set(self.profiles),
            )
        path = self.config.smoke_cert_path
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            return ({"status": "missing", "path": str(path), "detail": "record not found"}, set())
        except OSError as exc:
            return ({"status": "invalid", "path": str(path), "detail": str(exc)}, set())
        if len(raw) > 65_536:
            return ({"status": "invalid", "path": str(path), "detail": "record is too large"}, set())
        try:
            document = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return ({"status": "invalid", "path": str(path), "detail": "invalid JSON"}, set())
        if not isinstance(document, dict) or document.get("schema_version") != 1:
            return (
                {"status": "invalid", "path": str(path), "detail": "schema_version must be 1"},
                set(),
            )
        if document.get("status") != "passed":
            return ({"status": "invalid", "path": str(path), "detail": "status must be passed"}, set())
        certified_at = _parse_timestamp(document.get("certified_at"))
        if certified_at is None:
            return (
                {"status": "invalid", "path": str(path), "detail": "certified_at must include timezone"},
                set(),
            )
        expires_at = document.get("expires_at")
        if expires_at is not None:
            parsed_expiry = _parse_timestamp(expires_at)
            if parsed_expiry is None or parsed_expiry <= _utc_now():
                return ({"status": "expired", "path": str(path), "detail": "record expired"}, set())
        if document.get("device_name") != hardware.get("device_name"):
            return (
                {"status": "invalid", "path": str(path), "detail": "device_name does not match"},
                set(),
            )
        cert_capability = document.get("compute_capability")
        if capability is None or cert_capability != list(capability):
            return (
                {
                    "status": "invalid",
                    "path": str(path),
                    "detail": "compute_capability does not match",
                },
                set(),
            )
        digests = document.get("profile_digests")
        if not isinstance(digests, dict):
            return (
                {"status": "invalid", "path": str(path), "detail": "profile_digests must be an object"},
                set(),
            )
        certified = {
            name
            for name, profile in self.profiles.items()
            if digests.get(name) == profile.digest
        }
        detail = f"{len(certified)} current profile(s) certified"
        return (
            {
                "status": "passed" if certified else "stale",
                "path": str(path),
                "certified_at": document["certified_at"],
                "expires_at": expires_at,
                "detail": detail,
            },
            certified,
        )
