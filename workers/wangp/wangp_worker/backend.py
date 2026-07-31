"""Injectable adapter for WanGP's official in-process ``shared.api``."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
from pathlib import Path
import sys
import threading
from typing import Any, Iterable


class BackendError(RuntimeError):
    """Backend initialization or generation failed."""


@dataclass(frozen=True, slots=True)
class BackendResult:
    success: bool
    generated_files: tuple[Path, ...] = ()
    errors: tuple[str, ...] = ()
    cancelled: bool = False


class WanGPBackend:
    """Thin lazy wrapper around ``shared.api.init`` and ``submit_task``.

    Import and runtime initialization are delayed until the FIFO consumer takes
    its first job. Tests inject a fake object with the same submit/wait/cancel
    methods and never import WanGP or PyTorch.
    """

    def __init__(self, root: Path, output_root: Path, cli_args: Iterable[str] = ()):
        self.root = root.resolve()
        self.output_root = output_root.resolve()
        self.cli_args = tuple(cli_args)
        self._session: Any = None
        self._lock = threading.Lock()

    def describe(self) -> dict[str, Any]:
        return {
            "adapter": "shared.api",
            "wangp_root": str(self.root),
            "initialized": self._session is not None,
        }

    def _get_session(self) -> Any:
        with self._lock:
            if self._session is not None:
                return self._session
            expected_api = (self.root / "shared" / "api.py").resolve()
            if not expected_api.is_file():
                raise BackendError(f"WanGP shared/api.py not found under {self.root}")
            root_string = str(self.root)
            if root_string not in sys.path:
                sys.path.insert(0, root_string)
            try:
                module = importlib.import_module("shared.api")
            except Exception as exc:
                raise BackendError(f"cannot import WanGP shared.api: {exc}") from exc
            module_file = Path(getattr(module, "__file__", "")).resolve()
            if module_file != expected_api:
                raise BackendError(
                    f"shared.api resolved outside WANGP_ROOT ({module_file}); use a dedicated process"
                )
            try:
                self._session = module.init(
                    root=self.root,
                    output_dir=self.output_root,
                    cli_args=list(self.cli_args),
                    console_output=False,
                )
            except Exception as exc:
                raise BackendError(f"WanGP shared.api.init failed: {exc}") from exc
            return self._session

    def submit(self, settings: dict[str, Any]) -> Any:
        try:
            return self._get_session().submit_task(settings)
        except BackendError:
            raise
        except Exception as exc:
            raise BackendError(f"WanGP submit_task failed: {exc}") from exc

    def wait(self, handle: Any) -> BackendResult:
        try:
            result = handle.result()
        except Exception as exc:
            raise BackendError(f"WanGP job wait failed: {exc}") from exc
        errors: list[str] = []
        for error in getattr(result, "errors", ()) or ():
            errors.append(str(getattr(error, "message", error)))
        files = tuple(Path(value) for value in (getattr(result, "generated_files", ()) or ()))
        return BackendResult(
            success=bool(getattr(result, "success", False)),
            generated_files=files,
            errors=tuple(errors),
            cancelled=bool(getattr(result, "cancelled", False)),
        )

    def cancel(self, handle: Any) -> None:
        try:
            handle.cancel()
        except Exception as exc:
            raise BackendError(f"WanGP cancellation failed: {exc}") from exc
