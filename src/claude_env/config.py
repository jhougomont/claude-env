"""YAML config loading, validation, and host-override merging."""

import json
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


class ConfigError(Exception):
    """Raised when the config file is invalid."""


def load_config(path: Path | None = None) -> EnvConfig:
    """Load and validate the claude-env config file."""
    path = path or ENV_CONFIG
    if not path.exists():
        raise FileNotFoundError(f"Config not found: {path}")

    with open(path) as f:
        try:
            raw = yaml.safe_load(f)
        except yaml.YAMLError as e:
            raise ConfigError(f"Invalid YAML in {path}: {e}") from e

    if not isinstance(raw, dict):
        raise ConfigError("Config must be a YAML mapping")

    version = raw.get("version", 1)
    if version != 1:
        raise ConfigError(f"Unsupported config version: {version}")

    try:
        settings = Settings.from_dict(raw["settings"]) if "settings" in raw else Settings()
    except (KeyError, ValueError, TypeError) as e:
        raise ConfigError(f"Invalid settings: {e}") from e

    mcp_servers = {}
    for name, spec in raw.get("mcp_servers", {}).items():
        try:
            mcp_servers[name] = McpServer.from_dict(name, spec)
        except (KeyError, ValueError, TypeError) as e:
            raise ConfigError(f"Invalid MCP server '{name}': {e}") from e

    commands_source = None
    if "commands" in raw:
        commands_source = raw["commands"].get("source")

    memory_sources = []
    for i, m in enumerate(raw.get("memory", [])):
        try:
            memory_sources.append(MemorySource.from_dict(m))
        except (KeyError, ValueError, TypeError) as e:
            raise ConfigError(f"Invalid memory source at index {i}: {e}") from e

    secrets = [SecretDecl.from_dict(s) for s in raw.get("secrets", [])]

    hosts = {}
    for name, spec in raw.get("hosts", {}).items():
        hosts[name] = HostOverride.from_dict(spec)

    config = EnvConfig(
        version=version,
        settings=settings,
        mcp_servers=mcp_servers,
        commands_source=commands_source,
        memory_sources=memory_sources,
        secrets=secrets,
        hosts=hosts,
    )

    # Run validation, report warnings
    config._warnings = config.validate()

    return config


def get_hostname() -> str:
    """Get the short hostname (without common network suffixes)."""
    hostname = socket.gethostname()
    for suffix in (".lan", ".local", ".home", ".internal", ".corp"):
        if hostname.lower().endswith(suffix):
            hostname = hostname[: -len(suffix)]
            break
    return hostname


def apply_host_overrides(config: EnvConfig) -> EnvConfig:
    """Apply host-specific overrides to the config.

    Host matching is case-insensitive.
    """
    hostname = get_hostname().lower()
    override = None
    for host_name, host_override in config.hosts.items():
        if host_name.lower() == hostname:
            override = host_override
            break

    if override is None:
        return config

    if override.mcp_servers_exclude:
        config.mcp_servers = {
            name: server
            for name, server in config.mcp_servers.items()
            if name not in override.mcp_servers_exclude
        }

    return config


def load_json_safe(path: Path) -> dict:
    """Load a JSON file with a clear error on parse failure."""
    try:
        with open(path) as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise ConfigError(f"Invalid JSON in {path}: {e}") from e
    except FileNotFoundError:
        return {}
