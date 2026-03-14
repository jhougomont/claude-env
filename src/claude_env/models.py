"""Data models for claude-env configuration."""

import re
from dataclasses import dataclass, field

VALID_INSTALL_METHODS = {"pipx", "uvx", "npx"}
VALID_EFFORT_LEVELS = {"low", "medium", "high"}
SECRET_REF_PATTERN = re.compile(r"\$\{\{\s*secrets\.(\w+)\s*\}\}")


@dataclass
class InstallSpec:
    method: str  # pipx, npx, uvx
    package: str

    @classmethod
    def from_dict(cls, d: dict) -> "InstallSpec":
        method = d["method"]
        if method not in VALID_INSTALL_METHODS:
            raise ValueError(
                f"Invalid install method '{method}'. "
                f"Must be one of: {', '.join(sorted(VALID_INSTALL_METHODS))}"
            )
        return cls(method=method, package=d["package"])


@dataclass
class McpServer:
    name: str
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    install: InstallSpec | None = None

    @classmethod
    def from_dict(cls, name: str, d: dict) -> "McpServer":
        if "command" not in d or not d["command"]:
            raise ValueError(
                f"MCP server '{name}' is missing required 'command' field"
            )
        install = InstallSpec.from_dict(d["install"]) if "install" in d else None
        return cls(
            name=name,
            command=d["command"],
            args=d.get("args", []),
            env=d.get("env", {}),
            install=install,
        )


@dataclass
class Settings:
    cleanup_period_days: int | None = None
    effort_level: str | None = None
    env: dict[str, str] = field(default_factory=dict)
    plugins: dict[str, bool] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict) -> "Settings":
        effort_level = d.get("effortLevel")
        if effort_level is not None and effort_level not in VALID_EFFORT_LEVELS:
            raise ValueError(
                f"Invalid effortLevel '{effort_level}'. "
                f"Must be one of: {', '.join(sorted(VALID_EFFORT_LEVELS))}"
            )
        return cls(
            cleanup_period_days=d.get("cleanupPeriodDays"),
            effort_level=effort_level,
            env=d.get("env", {}),
            plugins=d.get("plugins", {}),
        )

    def to_json_dict(self) -> dict:
        result = {}
        if self.cleanup_period_days is not None:
            result["cleanupPeriodDays"] = self.cleanup_period_days
        if self.effort_level is not None:
            result["effortLevel"] = self.effort_level
        if self.env:
            result["env"] = dict(self.env)
        if self.plugins:
            result["enabledPlugins"] = dict(self.plugins)
        return result


@dataclass
class MemorySource:
    project_path: str
    source: str

    @classmethod
    def from_dict(cls, d: dict) -> "MemorySource":
        missing = []
        if "project_path" not in d or not d["project_path"]:
            missing.append("project_path")
        if "source" not in d or not d["source"]:
            missing.append("source")
        if missing:
            raise ValueError(
                f"MemorySource is missing required field(s): {', '.join(missing)}"
            )
        return cls(project_path=d["project_path"], source=d["source"])


@dataclass
class SecretDecl:
    name: str

    @classmethod
    def from_dict(cls, d: dict) -> "SecretDecl":
        return cls(name=d["name"])


@dataclass
class HostOverride:
    mcp_servers_exclude: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict | None) -> "HostOverride":
        if d is None:
            d = {}
        return cls(mcp_servers_exclude=d.get("mcp_servers_exclude", []))


@dataclass
class EnvConfig:
    version: int = 1
    settings: Settings = field(default_factory=Settings)
    mcp_servers: dict[str, McpServer] = field(default_factory=dict)
    commands_source: str | None = None
    memory_sources: list[MemorySource] = field(default_factory=list)
    secrets: list[SecretDecl] = field(default_factory=list)
    hosts: dict[str, HostOverride] = field(default_factory=dict)

    def validate(self) -> list[str]:
        """Validate the config and return a list of warning strings.

        Checks:
        - All secret references in MCP server env values have corresponding
          entries in the secrets list.
        - No duplicate secret names in the secrets list.

        Returns a list of warning strings (empty if everything looks good).
        """
        warnings: list[str] = []
        declared_names = [s.name for s in self.secrets]

        # Check for duplicate secret names
        seen: set[str] = set()
        for name in declared_names:
            if name in seen:
                warnings.append(f"Duplicate secret declaration: '{name}'")
            seen.add(name)

        declared_set = set(declared_names)

        # Check that all secret references in MCP env values are declared
        for server_name, server in self.mcp_servers.items():
            for env_key, env_val in server.env.items():
                for match in SECRET_REF_PATTERN.finditer(env_val):
                    ref_name = match.group(1)
                    if ref_name not in declared_set:
                        warnings.append(
                            f"MCP server '{server_name}' env var '{env_key}' "
                            f"references secret '{ref_name}' which is not "
                            f"declared in the secrets list"
                        )

        return warnings
