"""Tests for config loading and host overrides."""

import tempfile
from pathlib import Path

import pytest
import yaml

from claude_env.config import ConfigError, get_hostname, load_config


def _write_yaml(tmp_dir: Path, data: dict) -> Path:
    path = tmp_dir / "test.yaml"
    with open(path, "w") as f:
        yaml.dump(data, f)
    return path


class TestLoadConfig:
    def test_minimal(self, tmp_path):
        path = _write_yaml(tmp_path, {"version": 1})
        config = load_config(path)
        assert config.version == 1
        assert config.mcp_servers == {}

    def test_file_not_found(self):
        with pytest.raises(FileNotFoundError):
            load_config(Path("/nonexistent/path.yaml"))

    def test_invalid_yaml(self, tmp_path):
        path = tmp_path / "bad.yaml"
        path.write_text(": : : not valid yaml [[[")
        with pytest.raises(ConfigError, match="Invalid YAML"):
            load_config(path)

    def test_not_a_mapping(self, tmp_path):
        path = tmp_path / "list.yaml"
        path.write_text("- item1\n- item2\n")
        with pytest.raises(ConfigError, match="must be a YAML mapping"):
            load_config(path)

    def test_bad_version(self, tmp_path):
        path = _write_yaml(tmp_path, {"version": 99})
        with pytest.raises(ConfigError, match="Unsupported config version"):
            load_config(path)

    def test_invalid_server(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "version": 1,
            "mcp_servers": {"bad": {"args": ["x"]}},
        })
        with pytest.raises(ConfigError, match="Invalid MCP server 'bad'"):
            load_config(path)

    def test_full_config(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "version": 1,
            "settings": {"effortLevel": "high", "env": {"A": "B"}},
            "mcp_servers": {
                "test": {"command": "/bin/test", "args": ["--flag"]},
            },
            "commands": {"source": "~/cmds/"},
            "memory": [{"project_path": "~", "source": "~/mem/"}],
            "secrets": [{"name": "MY_KEY"}],
            "hosts": {"TestHost": None},
        })
        config = load_config(path)
        assert config.settings.effort_level == "high"
        assert "test" in config.mcp_servers
        assert config.commands_source == "~/cmds/"
        assert len(config.memory_sources) == 1
        assert len(config.secrets) == 1
        assert "TestHost" in config.hosts


class TestGetHostname:
    def test_returns_string(self):
        hostname = get_hostname()
        assert isinstance(hostname, str)
        assert len(hostname) > 0
        # Should not contain common suffixes
        for suffix in (".lan", ".local", ".home"):
            assert not hostname.lower().endswith(suffix)
