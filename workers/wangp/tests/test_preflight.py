from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from wangp_worker.preflight import PreflightChecker
from wangp_worker.profiles import ProfileStore

from tests.helpers import make_config


def gb10_hardware() -> dict:
    return {
        "architecture": "aarch64",
        "hardware_model": "NVIDIA DGX Spark",
        "python_version": "3.11.14",
        "torch_version": "2.10.0",
        "cuda_build": "13.0",
        "cuda_available": True,
        "device_count": 1,
        "device_name": "NVIDIA GB10",
        "compute_capability": [12, 1],
        "available_memory_bytes": 64 * 1024**3,
    }


class PreflightTests(unittest.TestCase):
    def test_smoke_record_is_hardware_and_profile_bound(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            config = make_config(Path(temporary), require_smoke=True)
            config.prepare_directories()
            profiles = ProfileStore(config.profile_dir).load_all()
            checker = PreflightChecker(config, profiles, hardware_probe=gb10_hardware)

            missing = checker.run()
            self.assertFalse(missing.ready)
            self.assertEqual(missing.smoke["status"], "missing")

            certification = {
                "schema_version": 1,
                "status": "passed",
                "certified_at": datetime.now(timezone.utc).isoformat(),
                "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
                "device_name": "NVIDIA GB10",
                "compute_capability": [12, 1],
                "profile_digests": {"simple-720p": profiles["simple-720p"].digest},
            }
            config.smoke_cert_path.write_text(json.dumps(certification), encoding="utf-8")
            passed = checker.run()
            self.assertTrue(passed.ready)
            self.assertEqual(passed.certified_profiles, ("simple-720p",))

            certification["device_name"] = "Different GPU"
            config.smoke_cert_path.write_text(json.dumps(certification), encoding="utf-8")
            self.assertFalse(checker.run().ready)

    def test_arm64_non_gb10_is_not_ready(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            config = make_config(Path(temporary), require_smoke=False)
            config.prepare_directories()
            profiles = ProfileStore(config.profile_dir).load_all()
            hardware = gb10_hardware()
            hardware["device_name"] = "NVIDIA Jetson"
            report = PreflightChecker(
                config, profiles, hardware_probe=lambda: hardware
            ).run()
            self.assertFalse(report.ready)
            arm_check = next(item for item in report.checks if item["name"] == "arm64_gb10")
            self.assertFalse(arm_check["passed"])

    def test_cuda_compatible_non_nvidia_device_is_not_ready(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            config = make_config(Path(temporary), require_smoke=False)
            config.prepare_directories()
            profiles = ProfileStore(config.profile_dir).load_all()
            hardware = gb10_hardware()
            hardware.update(
                {
                    "architecture": "x86_64",
                    "hardware_model": "",
                    "device_name": "AMD Radeon PRO",
                }
            )
            report = PreflightChecker(
                config, profiles, hardware_probe=lambda: hardware
            ).run()
            self.assertFalse(report.ready)
            gpu_check = next(item for item in report.checks if item["name"] == "nvidia_gpu")
            self.assertFalse(gpu_check["passed"])


if __name__ == "__main__":
    unittest.main()
