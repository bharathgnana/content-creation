"""Trusted WanGP Export Settings profiles plus a narrow user overlay."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Mapping


class ProfileError(ValueError):
    """Raised for invalid profile files or request overrides."""


PROFILE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")

# These are scalar generation controls, never input/output paths or API metadata.
# A profile can narrow these limits but cannot add another caller-controlled field.
SAFE_OVERLAY_FIELDS: dict[str, dict[str, Any]] = {
    "prompt": {"type": "string", "min_length": 1, "max_length": 4_000},
    "negative_prompt": {"type": "string", "min_length": 0, "max_length": 4_000},
    "seed": {"type": "integer", "min": -1, "max": 9_223_372_036_854_775_807},
    "duration_seconds": {"type": "number", "min": 1, "max": 12},
    "video_length": {"type": "integer", "min": 1, "max": 361},
    "force_fps": {"type": "integer", "min": 1, "max": 60},
    "num_inference_steps": {"type": "integer", "min": 1, "max": 80},
    "resolution": {
        "type": "string",
        "enum": [
            "640x360",
            "720x480",
            "832x480",
            "854x480",
            "960x544",
            "1024x576",
            "1280x704",
            "1280x720",
        ],
    },
    "guidance_scale": {"type": "number", "min": 0, "max": 30},
    "guidance2_scale": {"type": "number", "min": 0, "max": 30},
}

RULE_KEYS = {"type", "required", "min", "max", "min_length", "max_length", "enum"}


def _canonical_json(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_value(field: str, value: Any, rule: Mapping[str, Any]) -> None:
    expected = rule["type"]
    if expected == "string":
        valid_type = isinstance(value, str)
    elif expected == "integer":
        valid_type = isinstance(value, int) and not isinstance(value, bool)
    elif expected == "number":
        valid_type = _is_number(value)
    elif expected == "boolean":
        valid_type = isinstance(value, bool)
    else:  # Profile parsing prevents this branch.
        valid_type = False
    if not valid_type:
        raise ProfileError(f"override {field!r} must be a {expected}")

    if isinstance(value, str):
        if "min_length" in rule and len(value) < rule["min_length"]:
            raise ProfileError(f"override {field!r} is shorter than allowed")
        if "max_length" in rule and len(value) > rule["max_length"]:
            raise ProfileError(f"override {field!r} is longer than allowed")
    if _is_number(value):
        if "min" in rule and value < rule["min"]:
            raise ProfileError(f"override {field!r} is below the allowed minimum")
        if "max" in rule and value > rule["max"]:
            raise ProfileError(f"override {field!r} is above the allowed maximum")
    if "enum" in rule and value not in rule["enum"]:
        raise ProfileError(f"override {field!r} is not an allowed value")


def _merge_rule(field: str, declared: Mapping[str, Any]) -> dict[str, Any]:
    if field not in SAFE_OVERLAY_FIELDS:
        raise ProfileError(f"profile attempts to expose unsafe override field {field!r}")
    if not isinstance(declared, Mapping):
        raise ProfileError(f"override rule for {field!r} must be an object")
    unknown = set(declared) - RULE_KEYS
    if unknown:
        raise ProfileError(f"override rule for {field!r} has unknown keys: {sorted(unknown)}")

    global_rule = SAFE_OVERLAY_FIELDS[field]
    declared_type = declared.get("type", global_rule["type"])
    if declared_type != global_rule["type"]:
        raise ProfileError(f"override rule for {field!r} has an unsafe type")
    merged = dict(global_rule)
    merged.update(declared)
    merged["type"] = declared_type

    if "min" in global_rule and merged.get("min", global_rule["min"]) < global_rule["min"]:
        raise ProfileError(f"override rule for {field!r} widens the global minimum")
    if "max" in global_rule and merged.get("max", global_rule["max"]) > global_rule["max"]:
        raise ProfileError(f"override rule for {field!r} widens the global maximum")
    if (
        "max_length" in global_rule
        and merged.get("max_length", global_rule["max_length"]) > global_rule["max_length"]
    ):
        raise ProfileError(f"override rule for {field!r} widens the global length limit")
    if "enum" in global_rule:
        declared_enum = merged.get("enum", global_rule["enum"])
        if not isinstance(declared_enum, list) or not set(declared_enum).issubset(
            set(global_rule["enum"])
        ):
            raise ProfileError(f"override rule for {field!r} widens the global enum")
    if not isinstance(merged.get("required", False), bool):
        raise ProfileError(f"override rule for {field!r} has non-boolean required")
    return merged


@dataclass(frozen=True, slots=True)
class Profile:
    name: str
    description: str
    settings: dict[str, Any]
    overrides: dict[str, dict[str, Any]]
    digest: str

    def public_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "model_type": self.settings.get("model_type"),
            "resolution": self.settings.get("resolution"),
            "allowed_overrides": sorted(self.overrides),
            "digest": self.digest,
        }

    def apply(self, values: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(values, Mapping):
            raise ProfileError("overrides must be a JSON object")
        unknown = set(values) - set(self.overrides)
        if unknown:
            raise ProfileError(f"unknown or disallowed overrides: {sorted(unknown)}")
        for field, rule in self.overrides.items():
            if rule.get("required", False) and field not in values:
                raise ProfileError(f"override {field!r} is required")
        merged = deepcopy(self.settings)
        for field, value in values.items():
            _validate_value(field, value, self.overrides[field])
            merged[field] = value
        return merged


class ProfileStore:
    """Loads deployment-trusted profile wrappers from a fixed directory."""

    def __init__(self, directory: Path):
        self.directory = directory.resolve()

    def load_all(self) -> dict[str, Profile]:
        if not self.directory.is_dir():
            raise ProfileError(f"profile directory does not exist: {self.directory}")
        profiles: dict[str, Profile] = {}
        for path in sorted(self.directory.glob("*.json")):
            profile = self._load(path)
            if profile.name in profiles:
                raise ProfileError(f"duplicate profile name {profile.name!r}")
            profiles[profile.name] = profile
        if not profiles:
            raise ProfileError(f"no .json profiles found in {self.directory}")
        return profiles

    def _load(self, path: Path) -> Profile:
        try:
            raw_bytes = path.read_bytes()
        except OSError as exc:
            raise ProfileError(f"cannot read profile {path.name}: {exc}") from exc
        if len(raw_bytes) > 1_048_576:
            raise ProfileError(f"profile {path.name} is too large")
        try:
            document = json.loads(raw_bytes)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProfileError(f"profile {path.name} is not valid JSON") from exc
        if not isinstance(document, dict):
            raise ProfileError(f"profile {path.name} must be an object")
        allowed_top = {"schema_version", "name", "description", "settings", "overrides"}
        unknown_top = set(document) - allowed_top
        if unknown_top:
            raise ProfileError(f"profile {path.name} has unknown keys: {sorted(unknown_top)}")
        if document.get("schema_version") != 1:
            raise ProfileError(f"profile {path.name} must use schema_version 1")
        name = document.get("name")
        if not isinstance(name, str) or not PROFILE_NAME_RE.fullmatch(name):
            raise ProfileError(f"profile {path.name} has an invalid name")
        if name != path.stem:
            raise ProfileError(f"profile name {name!r} must match filename {path.stem!r}")
        description = document.get("description", "")
        if not isinstance(description, str) or len(description) > 500:
            raise ProfileError(f"profile {path.name} has an invalid description")
        settings = document.get("settings")
        if not isinstance(settings, dict) or not settings:
            raise ProfileError(f"profile {path.name} settings must be a non-empty object")
        if not isinstance(settings.get("model_type"), str) or not settings["model_type"]:
            raise ProfileError(f"profile {path.name} settings require model_type")
        if any(not isinstance(key, str) for key in settings):
            raise ProfileError(f"profile {path.name} settings keys must be strings")
        # API-return-media can hold large tensors; the worker consumes saved files instead.
        if "_api" in settings:
            raise ProfileError(f"profile {path.name} may not set reserved _api metadata")
        raw_overrides = document.get("overrides", {})
        if not isinstance(raw_overrides, dict):
            raise ProfileError(f"profile {path.name} overrides must be an object")
        overrides = {
            field: _merge_rule(field, rule) for field, rule in raw_overrides.items()
        }
        digest_source = {
            "schema_version": 1,
            "name": name,
            "settings": settings,
            "overrides": overrides,
        }
        digest = hashlib.sha256(_canonical_json(digest_source)).hexdigest()
        return Profile(name, description, settings, overrides, digest)


def request_digest(profile: Profile, overrides: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        _canonical_json(
            {"profile": profile.name, "profile_digest": profile.digest, "overrides": overrides}
        )
    ).hexdigest()
