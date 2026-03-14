"""Generate ~/.mcp.json and install packages."""

import json

from ..installer import install
from ..models import McpServer
from ..paths import MCP_CONFIG
from ..resolver import resolve_command, resolve_env


def read_current() -> dict:
    """Read current .mcp.json, or empty structure if missing."""
    if MCP_CONFIG.exists():
        with open(MCP_CONFIG) as f:
            return json.load(f)
    return {"mcpServers": {}}


def server_to_json(server: McpServer) -> dict:
    """Convert an McpServer to its .mcp.json representation."""
    entry: dict = {"command": resolve_command(server.command)}
    if server.args:
        entry["args"] = list(server.args)
    if server.env:
        entry["env"] = resolve_env(server.env)
    return entry


def generate(
    servers: dict[str, McpServer], *, dry_run: bool = False
) -> dict:
    """Generate .mcp.json and install packages. Returns status dict."""
    results: dict = {"installs": [], "changed": False}

    # Install packages
    for name, server in servers.items():
        if server.install:
            msg = install(
                server.install.method,
                server.install.package,
                dry_run=dry_run,
            )
            if msg:
                results["installs"].append(msg)

    # Build desired config
    desired_servers = {}
    for name, server in servers.items():
        desired_servers[name] = server_to_json(server)

    desired = {"mcpServers": desired_servers}

    current = read_current()

    if desired == current:
        results["changed"] = False
        return results

    results["changed"] = True

    if dry_run:
        results["current"] = current
        results["desired"] = desired
        return results

    with open(MCP_CONFIG, "w") as f:
        json.dump(desired, f, indent=2)
        f.write("\n")

    results["wrote"] = str(MCP_CONFIG)
    return results
