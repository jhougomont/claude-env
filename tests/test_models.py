"""Tests for data model validation."""

import pytest

from claude_env.models import (
    EnvConfig,
    InstallSpec,
    McpServer,
    MemorySource,
    SecretDecl,
    Settings,
)


class TestInstallSpec:
    def test_valid_methods(self):
        for method in ("pipx", "uvx", "npx"):
            spec = InstallSpec.from_dict({"method": method, "package": "test"})
            assert spec.method == method

    def test_invalid_method(self):
        with pytest.raises(ValueError, match="Invalid install method"):
            InstallSpec.from_dict({"method": "pip", "package": "test"})

    def test_missing_package(self):
        with pytest.raises(KeyError):
            InstallSpec.from_dict({"method": "pipx"})


class TestMcpServer:
    def test_valid(self):
        server = McpServer.from_dict("test", {"command": "/bin/test", "args": ["--flag"]})
        assert server.name == "test"
        assert server.command == "/bin/test"
        assert server.args == ["--flag"]

    def test_missing_command(self):
        with pytest.raises(ValueError, match="missing required 'command'"):
            McpServer.from_dict("test", {})

    def test_empty_command(self):
        with pytest.raises(ValueError, match="missing required 'command'"):
            McpServer.from_dict("test", {"command": ""})

    def test_with_install(self):
        server = McpServer.from_dict("test", {
            "command": "/bin/test",
            "install": {"method": "pipx", "package": "test-pkg"},
        })
        assert server.install is not None
        assert server.install.package == "test-pkg"


class TestSettings:
    def test_valid_effort_levels(self):
        for level in ("low", "medium", "high"):
            s = Settings.from_dict({"effortLevel": level})
            assert s.effort_level == level

    def test_invalid_effort_level(self):
        with pytest.raises(ValueError, match="Invalid effortLevel"):
            Settings.from_dict({"effortLevel": "extreme"})

    def test_no_effort_level(self):
        s = Settings.from_dict({})
        assert s.effort_level is None

    def test_to_json_dict(self):
        s = Settings(cleanup_period_days=30, effort_level="high",
                     env={"A": "B"}, plugins={"p": True})
        d = s.to_json_dict()
        assert d["cleanupPeriodDays"] == 30
        assert d["effortLevel"] == "high"
        assert d["env"] == {"A": "B"}
        assert d["enabledPlugins"] == {"p": True}

    def test_to_json_dict_empty(self):
        s = Settings()
        assert s.to_json_dict() == {}


class TestMemorySource:
    def test_valid(self):
        m = MemorySource.from_dict({"project_path": "~", "source": "~/mem/"})
        assert m.project_path == "~"

    def test_missing_fields(self):
        with pytest.raises(ValueError, match="missing required"):
            MemorySource.from_dict({})

    def test_empty_fields(self):
        with pytest.raises(ValueError, match="missing required"):
            MemorySource.from_dict({"project_path": "", "source": ""})


class TestEnvConfigValidation:
    def test_undeclared_secret_warning(self):
        config = EnvConfig(
            mcp_servers={
                "test": McpServer(name="test", command="/bin/test",
                                  env={"KEY": "${{ secrets.MISSING }}"}),
            },
            secrets=[],
        )
        warnings = config.validate()
        assert any("MISSING" in w and "not declared" in w for w in warnings)

    def test_declared_secret_no_warning(self):
        config = EnvConfig(
            mcp_servers={
                "test": McpServer(name="test", command="/bin/test",
                                  env={"KEY": "${{ secrets.MY_KEY }}"}),
            },
            secrets=[SecretDecl(name="MY_KEY")],
        )
        warnings = config.validate()
        assert len(warnings) == 0

    def test_duplicate_secret_warning(self):
        config = EnvConfig(
            secrets=[SecretDecl(name="A"), SecretDecl(name="A")],
        )
        warnings = config.validate()
        assert any("Duplicate" in w for w in warnings)
