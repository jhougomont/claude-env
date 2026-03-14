"""Tests for secret interpolation and path expansion."""

import pytest
from unittest.mock import patch

from claude_env.resolver import (
    SecretResolutionError,
    extract_secret_names,
    has_secret_refs,
    resolve_command,
    resolve_secrets,
)


class TestSecretPattern:
    def test_has_refs_true(self):
        assert has_secret_refs("${{ secrets.MY_KEY }}")

    def test_has_refs_false(self):
        assert not has_secret_refs("just a plain value")

    def test_has_refs_no_spaces(self):
        assert has_secret_refs("${{secrets.MY_KEY}}")

    def test_has_refs_extra_spaces(self):
        assert has_secret_refs("${{  secrets.MY_KEY  }}")

    def test_extract_names(self):
        text = "${{ secrets.A }} and ${{ secrets.B }}"
        assert extract_secret_names(text) == ["A", "B"]

    def test_extract_names_empty(self):
        assert extract_secret_names("nothing here") == []


class TestResolveSecrets:
    @patch("claude_env.resolver.keychain")
    def test_resolves(self, mock_kc):
        mock_kc.get_secret.return_value = "resolved_value"
        result = resolve_secrets("prefix_${{ secrets.MY_KEY }}_suffix")
        assert result == "prefix_resolved_value_suffix"

    @patch("claude_env.resolver.keychain")
    def test_missing_raises(self, mock_kc):
        mock_kc.get_secret.return_value = None
        with pytest.raises(SecretResolutionError, match="MY_KEY"):
            resolve_secrets("${{ secrets.MY_KEY }}")

    @patch("claude_env.resolver.keychain")
    def test_error_includes_context(self, mock_kc):
        mock_kc.get_secret.return_value = None
        with pytest.raises(SecretResolutionError, match="trello.TOKEN"):
            resolve_secrets("${{ secrets.TOKEN }}", context="trello.TOKEN")

    @patch("claude_env.resolver.keychain")
    def test_no_refs_passthrough(self, mock_kc):
        result = resolve_secrets("plain value")
        assert result == "plain value"
        mock_kc.get_secret.assert_not_called()


class TestResolveCommand:
    def test_tilde_expanded(self):
        result = resolve_command("~/.local/bin/test")
        assert not result.startswith("~")
        assert result.endswith(".local/bin/test")

    def test_absolute_unchanged(self):
        assert resolve_command("/usr/bin/test") == "/usr/bin/test"

    def test_bare_command_unchanged(self):
        assert resolve_command("npx") == "npx"
