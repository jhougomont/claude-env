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

    # Settings
    s = results["settings"]
    if s["changed"]:
        lines.append("Settings (~/.claude/settings.json):")
        lines.append(f"  Current: {json.dumps(s.get('current', {}), indent=2)}")
        lines.append(f"  Desired: {json.dumps(s.get('desired', {}), indent=2)}")
    else:
        lines.append("Settings: ✓ up to date")

    lines.append("")

    # MCP
    m = results["mcp"]
    if m.get("installs"):
        for msg in m["installs"]:
            lines.append(f"  {msg}")
    if m["changed"]:
        lines.append("MCP Servers (~/.mcp.json):")
        current_names = set(m.get("current", {}).get("mcpServers", {}).keys())
        desired_names = set(m.get("desired", {}).get("mcpServers", {}).keys())
        for name in sorted(desired_names - current_names):
            lines.append(f"  + {name}")
        for name in sorted(current_names - desired_names):
            lines.append(f"  - {name}")
        for name in sorted(current_names & desired_names):
            cur = m["current"]["mcpServers"][name]
            des = m["desired"]["mcpServers"][name]
            if cur != des:
                lines.append(f"  ~ {name} (modified)")
    else:
        lines.append("MCP Servers: ✓ up to date")

    lines.append("")

    # Commands
    c = results["commands"]
    if c["changed"]:
        lines.append("Commands (~/.claude/commands/):")
        for change in c.get("changes", []):
            lines.append(f"  {change}")
    elif "skipped" in c:
        lines.append(f"Commands: skipped ({c['skipped']})")
    else:
        lines.append("Commands: ✓ up to date")

    lines.append("")

    # Memory
    mem = results["memory"]
    if mem["changed"]:
        lines.append("Memory:")
        for change in mem.get("changes", []):
            lines.append(f"  {change}")
    elif "skipped" in mem:
        lines.append(f"Memory: skipped ({mem['skipped']})")
    else:
        lines.append("Memory: ✓ up to date")

    return "\n".join(lines)
