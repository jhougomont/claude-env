"""Compute and display what `apply` would change."""

import json

from .config import apply_host_overrides, load_config
from .generators import commands, mcp, memory, settings


def compute_diff(config_path=None) -> dict:
    """Run all generators in dry-run mode and collect results."""
    config = load_config(config_path)
    config = apply_host_overrides(config)

    return {
        "settings": settings.generate(config.settings, dry_run=True),
        "mcp": mcp.generate(config.mcp_servers, dry_run=True),
        "commands": commands.generate(config.commands_source, dry_run=True),
        "memory": memory.generate(config.memory_sources, dry_run=True),
    }


def format_diff(results: dict) -> str:
    """Format diff results for human display."""
    lines: list[str] = []
    total_changes = 0

    # Settings
    s = results["settings"]
    if s["changed"]:
        lines.append("Settings (~/.claude/settings.json):")
        current = s.get("current", {})
        desired = s.get("desired", {})
        # Show key-level changes
        all_keys = sorted(set(list(current.keys()) + list(desired.keys())))
        for key in all_keys:
            if key not in current:
                lines.append(f"  + {key}: {json.dumps(desired[key])}")
                total_changes += 1
            elif key not in desired:
                lines.append(f"  - {key}: {json.dumps(current[key])}")
                total_changes += 1
            elif current[key] != desired[key]:
                lines.append(f"  ~ {key}: {json.dumps(current[key])} -> {json.dumps(desired[key])}")
                total_changes += 1
    else:
        lines.append("Settings: up to date")

    lines.append("")

    # MCP
    m = results["mcp"]
    if m.get("installs"):
        for msg in m["installs"]:
            lines.append(f"  {msg}")
            total_changes += 1
    if m["changed"]:
        lines.append("MCP Servers (~/.mcp.json):")
        current_names = set(m.get("current", {}).get("mcpServers", {}).keys())
        desired_names = set(m.get("desired", {}).get("mcpServers", {}).keys())
        for name in sorted(desired_names - current_names):
            lines.append(f"  + {name}")
            total_changes += 1
        for name in sorted(current_names - desired_names):
            lines.append(f"  - {name}")
            total_changes += 1
        for name in sorted(current_names & desired_names):
            cur = m["current"]["mcpServers"][name]
            des = m["desired"]["mcpServers"][name]
            if cur != des:
                lines.append(f"  ~ {name} (modified)")
                total_changes += 1
    else:
        lines.append("MCP Servers: up to date")

    lines.append("")

    # Commands
    c = results["commands"]
    if c["changed"]:
        lines.append("Commands (~/.claude/commands/):")
        for change in c.get("changes", []):
            lines.append(f"  {change}")
            total_changes += 1
    elif "skipped" in c:
        lines.append(f"Commands: skipped ({c['skipped']})")
    elif "error" in c:
        lines.append(f"Commands: error ({c['error']})")
    else:
        lines.append("Commands: up to date")

    lines.append("")

    # Memory
    mem = results["memory"]
    if mem["changed"]:
        lines.append("Memory:")
        for change in mem.get("changes", []):
            lines.append(f"  {change}")
            total_changes += 1
    elif "skipped" in mem:
        lines.append(f"Memory: skipped ({mem['skipped']})")
    else:
        lines.append("Memory: up to date")

    for w in mem.get("warnings", []):
        lines.append(f"  warning: {w}")

    # Summary
    lines.append("")
    if total_changes == 0:
        lines.append("No changes needed.")
    else:
        lines.append(f"{total_changes} change(s) would be applied.")

    return "\n".join(lines)
