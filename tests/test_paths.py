"""Tests for path utilities."""

from claude_env.paths import project_dir_name


def test_project_dir_name_home():
    """Home directory produces expected prefix."""
    result = project_dir_name("~")
    # Should start with - and contain the home dir components
    assert result.startswith("-")
    assert "-" in result
    # Should not contain /
    assert "/" not in result


def test_project_dir_name_subdir():
    """Subdirectory appends correctly."""
    home = project_dir_name("~")
    mail = project_dir_name("~/Mail")
    assert mail == home + "-Mail"


def test_project_dir_name_nested():
    """Deeply nested path works."""
    result = project_dir_name("~/a/b/c")
    assert result.endswith("-a-b-c")
    assert "/" not in result
