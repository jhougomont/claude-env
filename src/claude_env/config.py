"""YAML config loading, validation, and host-override merging."""

import socket
from pathlib import Path

import yaml

from .models import (
    EnvConfig,
    HostOverride,
    McpServer,
    MemorySource,
    SecretDecl,
    Settings,
)
from .paths import ENV_CONFIG


def load_config(path: Path | None = None) -> EnvConfig:
    """Load and validate the claude-env config file."""
    path = path or ENV_CONFIG
    if not path.exists():
        raise FileNotFoundError(f"Config not found: {path}")

    with open(path) as f:
        raw = yaml.safe_load(f)

    if not isinstance(raw, dict):
        raise ValueError("Config must be a YAML mapping")

    version = raw.get("version", 1)
    if version != 1:
        raise ValueError(f"Unsupported config version: {version}")

    settings = Settings.from_dict(raw["settings"]) if "settings" in raw else Settings()

    mcp_servers = {}
    for name, spec in raw.get("mcp_servers", {}).items():
        mcp_servers[name] = McpServer.from_dict(name, spec)

    commands_source = None
    if "commands" in raw:
        commands_source = raw["commands"].get("source")

    memory_sources = [
        MemorySource.from_dict(m) for m in raw.get("memory", [])
    ]

    secrets = [SecretDecl.from_dict(s) for s in raw.get("secrets", [])]

    hosts = {
        name: HostOverride.from_dict(spec)
        for name, spec in raw.get("hosts", {}).items()
    }

    return EnvConfig(
        version=version,
        settings=settings,
        mcp_servers=mcp_servers,
        commands_source=commands_source,
        memory_sources=memory_sources,
        secrets=secrets,
        hosts=hosts,
    )


def get_hostname() -> str:
    """Get the short hostname (without .lan/.local suffix)."""
    hostname = socket.gethostname()
    # Strip common suffixes
    for suffix in (".lan", ".local"):
        if hostname.endswith(suffix):
            hostname = hostname[: -len(suffix)]
    return hostname


def apply_host_overrides(config: EnvConfig) -> EnvConfig:
    """Apply host-specific overrides to the config."""
    hostname = get_hostname()
    override = config.hosts.get(hostname)
    if override is None:
        # If hosts are defined but this host isn't listed, use all defaults
        return config

    # Apply MCP server exclusions
    if override.mcp_servers_exclude:
        filtered = {
            name: server
            for name, server in config.mcp_servers.items()
            if name not in override.mcp_servers_exclude
        }
        config.mcp_servers = filtered

    return config
