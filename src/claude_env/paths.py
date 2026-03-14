"""Claude Code path constants and utilities."""

import os
from pathlib import Path, PurePosixPath


CLAUDE_DIR = Path.home() / ".claude"
CLAUDE_SETTINGS = CLAUDE_DIR / "settings.json"
CLAUDE_COMMANDS_DIR = CLAUDE_DIR / "commands"
CLAUDE_PROJECTS_DIR = CLAUDE_DIR / "projects"
MCP_CONFIG = Path.home() / ".mcp.json"
ENV_CONFIG = Path.home() / ".claude-env.yaml"


def project_dir_name(project_path: str) -> str:
    """Convert a filesystem path to Claude's project directory name.

    /Users/joshuahill/Mail → -Users-joshuahill-Mail
    ~ is expanded first. Uses PurePosixPath parts to avoid platform-specific
    separator issues.
    """
    expanded = Path(project_path).expanduser().resolve()
    # Claude Code always uses forward-slash-to-dash conversion, even on Windows.
    # Use PurePosixPath to normalize, then replace / with -.
    posix = expanded.as_posix()
    return posix.replace("/", "-")


def project_memory_dir(project_path: str) -> Path:
    """Return the memory directory for a given project path."""
    return CLAUDE_PROJECTS_DIR / project_dir_name(project_path) / "memory"


def is_macos() -> bool:
    """Check if running on macOS."""
    return os.uname().sysname == "Darwin"


def is_linux() -> bool:
    """Check if running on Linux."""
    return os.uname().sysname == "Linux"
