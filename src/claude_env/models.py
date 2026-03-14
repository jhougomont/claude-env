"""Data models for claude-env configuration."""

from dataclasses import dataclass, field


@dataclass
class InstallSpec:
    method: str  # pipx, npx, uvx
    package: str

    @classmethod
    def from_dict(cls, d: dict) -> "InstallSpec":
        return cls(method=d["method"], package=d["package"])


@dataclass
class McpServer:
    name: str
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    install: InstallSpec | None = None

    @classmethod
    def from_dict(cls, name: str, d: dict) -> "McpServer":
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
        return cls(
            cleanup_period_days=d.get("cleanupPeriodDays"),
            effort_level=d.get("effortLevel"),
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
