from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from wangp_worker.database import IdempotencyConflict
from wangp_worker.service import WorkerService

from tests.helpers import FakeBackend, make_config, ready_report, wait_for_status


class ServiceTests(unittest.TestCase):
    def test_idempotency_fifo_and_concurrency_one(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            config = make_config(Path(temporary))
            backend = FakeBackend(config.output_root)
            service = WorkerService(
                config, backend=backend, readiness_provider=lambda: ready_report()
            )
            try:
                first, created = service.submit(
                    "simple-720p", {"prompt": "first"}, "scene-first-v1"
                )
                replay, replay_created = service.submit(
                    "simple-720p", {"prompt": "first"}, "scene-first-v1"
                )
                second, _ = service.submit(
                    "simple-720p", {"prompt": "second"}, "scene-second-v1"
                )
                self.assertTrue(created)
                self.assertFalse(replay_created)
                self.assertEqual(first["id"], replay["id"])
                with self.assertRaises(IdempotencyConflict):
                    service.submit(
                        "simple-720p", {"prompt": "changed"}, "scene-first-v1"
                    )

                service.start()
                wait_for_status(service, first["id"], {"succeeded"})
                wait_for_status(service, second["id"], {"succeeded"})
                self.assertEqual(
                    [item["prompt"] for item in backend.submissions], ["first", "second"]
                )
                self.assertEqual(backend.max_active, 1)
                self.assertEqual(len(service.result(first["id"])[1]), 1)
            finally:
                service.close()

    def test_outside_artifact_is_never_registered(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            config = make_config(base)
            backend = FakeBackend(config.output_root, outside_artifact=base / "outside.mp4")
            service = WorkerService(
                config, backend=backend, readiness_provider=lambda: ready_report()
            )
            try:
                service.start()
                job, _ = service.submit(
                    "simple-720p", {"prompt": "escape"}, "escape-v1"
                )
                failed = wait_for_status(service, job["id"], {"failed"})
                self.assertEqual(failed["error"]["code"], "worker_error")
                self.assertEqual(service.result(job["id"])[1], [])
            finally:
                service.close()

    def test_active_job_can_be_cancelled(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            config = make_config(Path(temporary))
            backend = FakeBackend(config.output_root, block=True)
            service = WorkerService(
                config, backend=backend, readiness_provider=lambda: ready_report()
            )
            try:
                service.start()
                job, _ = service.submit(
                    "simple-720p", {"prompt": "cancel me"}, "cancel-v1"
                )
                wait_for_status(service, job["id"], {"running"})
                cancelled, changed = service.cancel(job["id"])
                self.assertTrue(changed)
                self.assertEqual(cancelled["status"], "cancel_requested")
                wait_for_status(service, job["id"], {"cancelled"})
            finally:
                service.close()

    def test_cancel_race_at_success_finalization_ends_cancelled(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            config = make_config(Path(temporary))
            backend = FakeBackend(config.output_root)
            service = WorkerService(
                config, backend=backend, readiness_provider=lambda: ready_report()
            )
            original_mark_succeeded = service.database.mark_succeeded

            def cancel_then_finalize(job_id, artifacts):
                service.database.request_cancel(job_id)
                return original_mark_succeeded(job_id, artifacts)

            service.database.mark_succeeded = cancel_then_finalize
            try:
                service.start()
                job, _ = service.submit(
                    "simple-720p", {"prompt": "race"}, "cancel-race-v1"
                )
                terminal = wait_for_status(service, job["id"], {"cancelled", "succeeded"})
                self.assertEqual(terminal["status"], "cancelled")
                self.assertEqual(service.result(job["id"])[1], [])
            finally:
                service.close()

    def test_queued_jobs_persist_and_interrupted_jobs_are_recovered_as_failed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            config = make_config(Path(temporary))
            first_service = WorkerService(
                config,
                backend=FakeBackend(config.output_root),
                readiness_provider=lambda: ready_report(),
            )
            queued, _ = first_service.submit(
                "simple-720p", {"prompt": "persisted"}, "persisted-v1"
            )
            first_service.close()

            second_backend = FakeBackend(config.output_root)
            second_service = WorkerService(
                config,
                backend=second_backend,
                readiness_provider=lambda: ready_report(),
            )
            try:
                second_service.start()
                wait_for_status(second_service, queued["id"], {"succeeded"})
            finally:
                second_service.close()

            third_service = WorkerService(
                config,
                backend=FakeBackend(config.output_root),
                readiness_provider=lambda: ready_report(),
            )
            interrupted, _ = third_service.submit(
                "simple-720p", {"prompt": "interrupted"}, "interrupted-v1"
            )
            claim = third_service.database.claim_next()
            self.assertEqual(claim.id, interrupted["id"])
            third_service.close()

            recovered_service = WorkerService(
                config,
                backend=FakeBackend(config.output_root),
                readiness_provider=lambda: ready_report(),
            )
            try:
                recovered_service.start()
                recovered = wait_for_status(recovered_service, interrupted["id"], {"failed"})
                self.assertEqual(recovered["error"]["code"], "worker_restarted")
            finally:
                recovered_service.close()


if __name__ == "__main__":
    unittest.main()
