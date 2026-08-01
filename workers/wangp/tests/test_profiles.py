from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from wangp_worker.profiles import ProfileError, ProfileStore

from tests.helpers import PROFILE_DOCUMENT


class ProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def write_profile(self, document: dict) -> None:
        (self.directory / "simple-720p.json").write_text(
            json.dumps(document), encoding="utf-8"
        )

    def test_safe_overlay_is_applied_without_mutating_profile(self) -> None:
        self.write_profile(PROFILE_DOCUMENT)
        profile = ProfileStore(self.directory).load_all()["simple-720p"]
        settings = profile.apply({"prompt": "a calm scene", "seed": 7})
        self.assertEqual(settings["prompt"], "a calm scene")
        self.assertEqual(settings["seed"], 7)
        self.assertEqual(profile.settings["prompt"], "default")

    def test_path_and_shorthand_resolution_overrides_are_rejected(self) -> None:
        self.write_profile(PROFILE_DOCUMENT)
        profile = ProfileStore(self.directory).load_all()["simple-720p"]
        with self.assertRaises(ProfileError):
            profile.apply({"prompt": "test", "video_guide": "../../secret.mp4"})
        with self.assertRaises(ProfileError):
            profile.apply({"prompt": "test", "resolution": "720p"})

    def test_profile_cannot_expose_media_path(self) -> None:
        document = json.loads(json.dumps(PROFILE_DOCUMENT))
        document["overrides"]["image_start"] = {"type": "string"}
        self.write_profile(document)
        with self.assertRaisesRegex(ProfileError, "unsafe override"):
            ProfileStore(self.directory).load_all()

    def test_nexus_profile_matches_reviewed_dgx_spark_snapshot(self) -> None:
        profile_directory = Path(__file__).resolve().parents[1] / "profiles"
        profile = ProfileStore(profile_directory).load_all()["nexus-480p"]
        self.assertEqual(profile.settings["model_type"], "t2v_nexus_1.3B")
        self.assertEqual(profile.settings["resolution"], "832x480")
        self.assertEqual(profile.settings["video_length"], 97)
        self.assertEqual(profile.settings["force_fps"], 24)
        self.assertEqual(
            profile.digest,
            "821254fc820cb55bdd79db8e67049f055b9dd7ea67a78b34320d964b9abdccc4",
        )


if __name__ == "__main__":
    unittest.main()
