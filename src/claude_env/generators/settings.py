"""Generate ~/.claude/settings.json with deep-merge."""

import json
import os
import tempfile

from ..config import load_json_safe
from ..models import Settings
from ..paths import CLAUDE_DIR, CLAUDE_SETTINGS


def read_current() -> dict:
    """Read current settings.json, or empty dict if missing."""
    if CLAUDE_SETTINGS.exists():
        return load_json_safe(CLAUDE_SETTINGS)
    return {}


def deep_merge(base: dict, overlay: dict) -> dict:
    """Deep-merge overlay into base. Overlay wins on conflicts."""
    result = dict(base)
    for key, value in overlay.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def generate(settings: Settings, *, dry_run: bool = False) -> dict:
    """Generate settings.json. Returns dict of changes made."""
    desired = settings.to_json_dict()
    current = read_current()
    merged = deep_merge(current, desired)

    if merged == current:
        return {"changed": False}

    if dry_run:
        return {"changed": True, "current": current, "desired": merged}

    CLAUDE_DIR.mkdir(parents=True, exist_ok=True)

    # Atomic write: write to temp file then rename
    fd, tmp = tempfile.mkstemp(dir=CLAUDE_DIR, suffix=".json")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(merged, f, indent=2)
            f.write("\n")
        os.replace(tmp, CLAUDE_SETTINGS)
    except Exception:
        os.unlink(tmp)
        raise

    return {"changed": True, "wrote": str(CLAUDE_SETTINGS)}
