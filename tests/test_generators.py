"""Tests for generators."""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from claude_env.generators.settings import deep_merge
from claude_env.generators.commands import _unique_backup_path


class TestDeepMerge:
    def test_empty_base(self):
        assert deep_merge({}, {"a": 1}) == {"a": 1}

    def test_empty_overlay(self):
        assert deep_merge({"a": 1}, {}) == {"a": 1}

    def test_overlay_wins(self):
        assert deep_merge({"a": 1}, {"a": 2}) == {"a": 2}

    def test_nested_merge(self):
        base = {"a": {"b": 1, "c": 2}}
        overlay = {"a": {"c": 3, "d": 4}}
        result = deep_merge(base, overlay)
        assert result == {"a": {"b": 1, "c": 3, "d": 4}}

    def test_preserves_base_keys(self):
        base = {"keep": True, "override": "old"}
        overlay = {"override": "new"}
        result = deep_merge(base, overlay)
        assert result["keep"] is True
        assert result["override"] == "new"

    def test_deeply_nested(self):
        base = {"a": {"b": {"c": 1}}}
        overlay = {"a": {"b": {"d": 2}}}
        result = deep_merge(base, overlay)
        assert result == {"a": {"b": {"c": 1, "d": 2}}}


class TestUniqueBackupPath:
    def test_first_backup(self, tmp_path):
        target = tmp_path / "test.md"
        target.touch()
        backup = _unique_backup_path(target)
        assert backup.name == "test.md.bak"

    def test_second_backup(self, tmp_path):
        target = tmp_path / "test.md"
        target.touch()
        (tmp_path / "test.md.bak").touch()
        backup = _unique_backup_path(target)
        assert backup.name == "test.md.bak.1"

    def test_third_backup(self, tmp_path):
        target = tmp_path / "test.md"
        target.touch()
        (tmp_path / "test.md.bak").touch()
        (tmp_path / "test.md.bak.1").touch()
        backup = _unique_backup_path(target)
        assert backup.name == "test.md.bak.2"
