"""Generate per-scene voiceover MP3s with edge-tts and report durations.

Edit the SCENES dict below, then run:
    python scripts/generate_voiceover.py

Voice and rate are read from project.json if present.
"""
import asyncio
import json
import subprocess
from pathlib import Path

import edge_tts

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "project.json"
OUT_DIR = PROJECT_ROOT / "public" / "audio"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# --- EDIT THESE: one entry per scene, key = output filename stem ---
SCENES: dict[str, str] = {
    "scene1_opening": "Your opening narration here.",
    "scene2_main": "Your second scene narration here.",
    "scene3_close": "Your closing narration here.",
}

DEFAULT_VOICE = "en-IN-PrabhatNeural"
DEFAULT_RATE = "-4%"


def load_config() -> tuple[str, str]:
    if CONFIG_PATH.exists():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        return cfg.get("voice", DEFAULT_VOICE), cfg.get("voiceRate", DEFAULT_RATE)
    return DEFAULT_VOICE, DEFAULT_RATE


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


async def main() -> None:
    voice, rate = load_config()
    durations: dict[str, float] = {}

    for name, text in SCENES.items():
        dest = OUT_DIR / f"{name}.mp3"
        communicate = edge_tts.Communicate(text, voice, rate=rate)
        await communicate.save(str(dest))
        durations[name] = round(probe_duration(dest), 3)
        print(f"{name}: {durations[name]}s")

    total = round(sum(durations.values()), 3)
    print(f"TOTAL: {total}s")
    (OUT_DIR / "durations.json").write_text(json.dumps(durations, indent=2), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
