"""Claude Code path constants and utilities."""

from pathlib import Path


CLAUDE_DIR = Path.home() / ".claude"
CLAUDE_SETTINGS = CLAUDE_DIR / "settings.json"
CLAUDE_COMMANDS_DIR = CLAUDE_DIR / "commands"
CLAUDE_PROJECTS_DIR = CLAUDE_DIR / "projects"
MCP_CONFIG = Path.home() / ".mcp.json"
ENV_CONFIG = Path.home() / ".claude-env.yaml"


def project_dir_name(project_path: str) -> str:
    """Convert a filesystem path to Claude's project directory name.

    /Users/joshuahill/Mail → -Users-joshuahill-Mail
    ~ is expanded first.
    """
    expanded = str(Path(project_path).expanduser().resolve())
    return expanded.replace("/", "-")


def project_memory_dir(project_path: str) -> Path:
    """Return the memory directory for a given project path."""
    return CLAUDE_PROJECTS_DIR / project_dir_name(project_path) / "memory"
