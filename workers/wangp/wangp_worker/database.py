"""SQLite-backed durable job metadata and FIFO queue."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any, Mapping
import uuid


TERMINAL_STATUSES = frozenset({"succeeded", "failed", "cancelled"})


class IdempotencyConflict(ValueError):
    """The same idempotency key was used for a different request."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True, slots=True)
class JobClaim:
    id: str
    profile: str
    profile_digest: str
    settings: dict[str, Any]


class JobDatabase:
    def __init__(self, path: Path):
        self.path = path.resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(
            self.path, timeout=30, check_same_thread=False, isolation_level=None
        )
        self._connection.row_factory = sqlite3.Row
        with self._lock:
            self._connection.execute("PRAGMA journal_mode=WAL")
            self._connection.execute("PRAGMA foreign_keys=ON")
            self._connection.execute("PRAGMA busy_timeout=30000")
            self._create_schema()

    def _create_schema(self) -> None:
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                queue_seq INTEGER PRIMARY KEY AUTOINCREMENT,
                id TEXT NOT NULL UNIQUE,
                idempotency_key TEXT NOT NULL UNIQUE,
                request_digest TEXT NOT NULL,
                profile TEXT NOT NULL,
                profile_digest TEXT NOT NULL,
                overrides_json TEXT NOT NULL,
                settings_json TEXT NOT NULL,
                status TEXT NOT NULL CHECK (
                    status IN (
                        'queued', 'running', 'cancel_requested',
                        'succeeded', 'failed', 'cancelled'
                    )
                ),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                started_at TEXT,
                completed_at TEXT,
                error_json TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_jobs_fifo ON jobs(status, queue_seq);
            CREATE TABLE IF NOT EXISTS artifacts (
                id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                relative_path TEXT NOT NULL,
                filename TEXT NOT NULL,
                media_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_artifacts_job ON artifacts(job_id);
            """
        )

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def ping(self) -> bool:
        with self._lock:
            return self._connection.execute("SELECT 1").fetchone()[0] == 1

    def recover_interrupted(self) -> int:
        """Fail ambiguous in-flight work; queued rows remain durable and runnable."""

        now = utc_now()
        error = json.dumps(
            {
                "code": "worker_restarted",
                "message": "worker restarted while this job was in flight; retry with a new idempotency key",
            },
            separators=(",", ":"),
        )
        with self._lock, self._connection:
            cursor = self._connection.execute(
                """
                UPDATE jobs
                SET status='failed', updated_at=?, completed_at=?, error_json=?
                WHERE status IN ('running', 'cancel_requested')
                """,
                (now, now, error),
            )
            return cursor.rowcount

    def create_job(
        self,
        *,
        idempotency_key: str,
        request_digest: str,
        profile: str,
        profile_digest: str,
        overrides: Mapping[str, Any],
        settings: Mapping[str, Any],
    ) -> tuple[dict[str, Any], bool]:
        now = utc_now()
        job_id = f"wg_{uuid.uuid4().hex}"
        overrides_json = json.dumps(
            overrides, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        settings_json = json.dumps(
            settings, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                existing = self._connection.execute(
                    "SELECT * FROM jobs WHERE idempotency_key=?", (idempotency_key,)
                ).fetchone()
                if existing is not None:
                    if existing["request_digest"] != request_digest:
                        raise IdempotencyConflict(
                            "Idempotency-Key already belongs to a different request"
                        )
                    self._connection.execute("COMMIT")
                    return self._public_job(existing), False
                self._connection.execute(
                    """
                    INSERT INTO jobs (
                        id, idempotency_key, request_digest, profile, profile_digest,
                        overrides_json, settings_json, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?)
                    """,
                    (
                        job_id,
                        idempotency_key,
                        request_digest,
                        profile,
                        profile_digest,
                        overrides_json,
                        settings_json,
                        now,
                        now,
                    ),
                )
                row = self._connection.execute(
                    "SELECT * FROM jobs WHERE id=?", (job_id,)
                ).fetchone()
                self._connection.execute("COMMIT")
                return self._public_job(row), True
            except Exception:
                if self._connection.in_transaction:
                    self._connection.execute("ROLLBACK")
                raise

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM jobs WHERE id=?", (job_id,)
            ).fetchone()
            return self._public_job(row) if row is not None else None

    def claim_next(self) -> JobClaim | None:
        now = utc_now()
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                row = self._connection.execute(
                    "SELECT * FROM jobs WHERE status='queued' ORDER BY queue_seq LIMIT 1"
                ).fetchone()
                if row is None:
                    self._connection.execute("COMMIT")
                    return None
                updated = self._connection.execute(
                    """
                    UPDATE jobs SET status='running', started_at=?, updated_at=?
                    WHERE id=? AND status='queued'
                    """,
                    (now, now, row["id"]),
                )
                if updated.rowcount != 1:
                    self._connection.execute("ROLLBACK")
                    return None
                self._connection.execute("COMMIT")
                return JobClaim(
                    id=row["id"],
                    profile=row["profile"],
                    profile_digest=row["profile_digest"],
                    settings=json.loads(row["settings_json"]),
                )
            except Exception:
                if self._connection.in_transaction:
                    self._connection.execute("ROLLBACK")
                raise

    def request_cancel(self, job_id: str) -> tuple[dict[str, Any] | None, bool]:
        now = utc_now()
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                row = self._connection.execute(
                    "SELECT * FROM jobs WHERE id=?", (job_id,)
                ).fetchone()
                if row is None:
                    self._connection.execute("COMMIT")
                    return None, False
                status = row["status"]
                changed = False
                if status == "queued":
                    self._connection.execute(
                        """
                        UPDATE jobs SET status='cancelled', updated_at=?, completed_at=?
                        WHERE id=?
                        """,
                        (now, now, job_id),
                    )
                    changed = True
                elif status == "running":
                    self._connection.execute(
                        "UPDATE jobs SET status='cancel_requested', updated_at=? WHERE id=?",
                        (now, job_id),
                    )
                    changed = True
                updated_row = self._connection.execute(
                    "SELECT * FROM jobs WHERE id=?", (job_id,)
                ).fetchone()
                self._connection.execute("COMMIT")
                return self._public_job(updated_row), changed
            except Exception:
                if self._connection.in_transaction:
                    self._connection.execute("ROLLBACK")
                raise

    def cancellation_requested(self, job_id: str) -> bool:
        with self._lock:
            row = self._connection.execute(
                "SELECT status FROM jobs WHERE id=?", (job_id,)
            ).fetchone()
            return row is not None and row["status"] in {"cancel_requested", "cancelled"}

    def mark_cancelled(self, job_id: str) -> None:
        now = utc_now()
        with self._lock, self._connection:
            self._connection.execute(
                """
                UPDATE jobs SET status='cancelled', updated_at=?, completed_at=?
                WHERE id=? AND status IN ('running', 'cancel_requested')
                """,
                (now, now, job_id),
            )

    def mark_failed(self, job_id: str, code: str, message: str) -> None:
        now = utc_now()
        error = json.dumps(
            {"code": code, "message": message}, separators=(",", ":"), ensure_ascii=False
        )
        with self._lock, self._connection:
            self._connection.execute(
                """
                UPDATE jobs
                SET status='failed', updated_at=?, completed_at=?, error_json=?
                WHERE id=? AND status IN ('running', 'cancel_requested')
                """,
                (now, now, error, job_id),
            )

    def mark_succeeded(
        self, job_id: str, artifacts: list[Mapping[str, Any]]
    ) -> str | None:
        """Atomically resolve success versus a concurrent cancellation request."""

        now = utc_now()
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                row = self._connection.execute(
                    "SELECT status FROM jobs WHERE id=?", (job_id,)
                ).fetchone()
                if row is None:
                    self._connection.execute("ROLLBACK")
                    return None
                if row["status"] == "cancel_requested":
                    self._connection.execute(
                        """
                        UPDATE jobs
                        SET status='cancelled', updated_at=?, completed_at=?
                        WHERE id=? AND status='cancel_requested'
                        """,
                        (now, now, job_id),
                    )
                    self._connection.execute("COMMIT")
                    return "cancelled"
                if row["status"] != "running":
                    self._connection.execute("ROLLBACK")
                    return str(row["status"])
                for artifact in artifacts:
                    self._connection.execute(
                        """
                        INSERT INTO artifacts (
                            id, job_id, relative_path, filename, media_type,
                            size_bytes, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            artifact["id"],
                            job_id,
                            artifact["relative_path"],
                            artifact["filename"],
                            artifact["media_type"],
                            artifact["size_bytes"],
                            now,
                        ),
                    )
                self._connection.execute(
                    """
                    UPDATE jobs
                    SET status='succeeded', updated_at=?, completed_at=?, error_json=NULL
                    WHERE id=?
                    """,
                    (now, now, job_id),
                )
                self._connection.execute("COMMIT")
                return "succeeded"
            except Exception:
                if self._connection.in_transaction:
                    self._connection.execute("ROLLBACK")
                raise

    def list_artifacts(self, job_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT * FROM artifacts WHERE job_id=? ORDER BY created_at, id", (job_id,)
            ).fetchall()
            return [self._public_artifact(row) for row in rows]

    def get_artifact(self, job_id: str, artifact_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM artifacts WHERE job_id=? AND id=?",
                (job_id, artifact_id),
            ).fetchone()
            return self._public_artifact(row) if row is not None else None

    @staticmethod
    def _public_job(row: sqlite3.Row) -> dict[str, Any]:
        error = json.loads(row["error_json"]) if row["error_json"] else None
        return {
            "id": row["id"],
            "profile": row["profile"],
            "profile_digest": row["profile_digest"],
            "overrides": json.loads(row["overrides_json"]),
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "started_at": row["started_at"],
            "completed_at": row["completed_at"],
            "error": error,
        }

    @staticmethod
    def _public_artifact(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "job_id": row["job_id"],
            "relative_path": row["relative_path"],
            "filename": row["filename"],
            "media_type": row["media_type"],
            "size_bytes": row["size_bytes"],
            "created_at": row["created_at"],
        }
