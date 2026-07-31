"""Environment-backed worker configuration (standard library only)."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Mapping


class ConfigError(ValueError):
    """Raised when worker configuration is unsafe or invalid."""


def _env_bool(value: str, name: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(f"{name} must be true or false")


def _bounded_int(value: str, name: str, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer") from exc
    if not minimum <= parsed <= maximum:
        raise ConfigError(f"{name} must be between {minimum} and {maximum}")
    return parsed


def _safe_root(value: str | Path, name: str) -> Path:
    path = Path(value).expanduser().resolve()
    if path == Path(path.anchor):
        raise ConfigError(f"{name} may not be a filesystem root")
    return path


def _compute_capability(value: str) -> tuple[int, int]:
    pieces = value.strip().split(".", 1)
    if len(pieces) != 2:
        raise ConfigError("WANGP_MIN_COMPUTE_CAPABILITY must look like 7.5")
    try:
        capability = (int(pieces[0]), int(pieces[1]))
    except ValueError as exc:
        raise ConfigError("WANGP_MIN_COMPUTE_CAPABILITY must look like 7.5") from exc
    if capability[0] < 1 or capability[1] < 0:
        raise ConfigError("WANGP_MIN_COMPUTE_CAPABILITY is invalid")
    return capability


def _bounded_float(value: str, name: str, minimum: float, maximum: float) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number") from exc
    if not minimum <= parsed <= maximum:
        raise ConfigError(f"{name} must be between {minimum} and {maximum}")
    return parsed


@dataclass(frozen=True, slots=True)
class Config:
    host: str
    port: int
    wangp_root: Path | None
    output_root: Path
    state_dir: Path
    profile_dir: Path
    database_path: Path
    smoke_cert_path: Path
    require_smoke_cert: bool
    min_compute_capability: tuple[int, int]
    min_available_memory_bytes: int
    cli_args: tuple[str, ...]
    max_body_bytes: int
    readiness_poll_seconds: float

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
        *,
        base_dir: Path | None = None,
    ) -> "Config":
        env = os.environ if environ is None else environ
        base = (base_dir or Path(__file__).resolve().parents[1]).resolve()

        state_dir = _safe_root(
            env.get("WANGP_STATE_DIR", str(base / "var")), "WANGP_STATE_DIR"
        )
        output_root = _safe_root(
            env.get("WANGP_OUTPUT_ROOT", str(state_dir / "outputs")),
            "WANGP_OUTPUT_ROOT",
        )
        profile_dir = _safe_root(
            env.get("WANGP_PROFILE_DIR", str(base / "profiles")),
            "WANGP_PROFILE_DIR",
        )
        root_value = env.get("WANGP_ROOT", "").strip()
        wangp_root = _safe_root(root_value, "WANGP_ROOT") if root_value else None

        raw_cli_args = env.get(
            "WANGP_CLI_ARGS_JSON", '["--attention", "sdpa", "--profile", "4"]'
        )
        try:
            cli_args_value = json.loads(raw_cli_args)
        except json.JSONDecodeError as exc:
            raise ConfigError("WANGP_CLI_ARGS_JSON must be a JSON string array") from exc
        if (
            not isinstance(cli_args_value, list)
            or not all(isinstance(item, str) for item in cli_args_value)
            or len(cli_args_value) > 32
            or any(len(item) > 200 for item in cli_args_value)
        ):
            raise ConfigError("WANGP_CLI_ARGS_JSON must be a JSON string array")

        database_path = state_dir / "jobs.sqlite3"
        smoke_cert_path = Path(
            env.get("WANGP_SMOKE_CERT_PATH", str(state_dir / "smoke-certification.json"))
        ).expanduser().resolve()
        if smoke_cert_path == Path(smoke_cert_path.anchor):
            raise ConfigError("WANGP_SMOKE_CERT_PATH may not be a filesystem root")

        return cls(
            host=env.get("WANGP_HOST", "127.0.0.1"),
            port=_bounded_int(env.get("WANGP_PORT", "8765"), "WANGP_PORT", 1, 65535),
            wangp_root=wangp_root,
            output_root=output_root,
            state_dir=state_dir,
            profile_dir=profile_dir,
            database_path=database_path,
            smoke_cert_path=smoke_cert_path,
            require_smoke_cert=_env_bool(
                env.get("WANGP_REQUIRE_SMOKE_CERT", "true"),
                "WANGP_REQUIRE_SMOKE_CERT",
            ),
            min_compute_capability=_compute_capability(
                env.get("WANGP_MIN_COMPUTE_CAPABILITY", "7.5")
            ),
            min_available_memory_bytes=int(
                _bounded_float(
                    env.get("WANGP_MIN_AVAILABLE_MEMORY_GIB", "16"),
                    "WANGP_MIN_AVAILABLE_MEMORY_GIB",
                    0,
                    1024,
                )
                * 1024**3
            ),
            cli_args=tuple(cli_args_value),
            max_body_bytes=_bounded_int(
                env.get("WANGP_MAX_BODY_BYTES", "65536"),
                "WANGP_MAX_BODY_BYTES",
                1024,
                1_048_576,
            ),
            readiness_poll_seconds=float(
                _bounded_int(
                    env.get("WANGP_READINESS_POLL_SECONDS", "5"),
                    "WANGP_READINESS_POLL_SECONDS",
                    1,
                    60,
                )
            ),
        )

    def prepare_directories(self) -> None:
        """Create only the worker-owned runtime directories."""

        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.output_root.mkdir(parents=True, exist_ok=True)
