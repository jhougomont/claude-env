"""Generate ~/.claude/settings.json with deep-merge."""

import json

from ..models import Settings
from ..paths import CLAUDE_DIR, CLAUDE_SETTINGS


def read_current() -> dict:
    """Read current settings.json, or empty dict if missing."""
    if CLAUDE_SETTINGS.exists():
        with open(CLAUDE_SETTINGS) as f:
            return json.load(f)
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
    with open(CLAUDE_SETTINGS, "w") as f:
        json.dump(merged, f, indent=2)
        f.write("\n")

    return {"changed": True, "wrote": str(CLAUDE_SETTINGS)}
