"""Package installer abstraction for pipx, npm, and uvx."""

from __future__ import annotations

import platform
import shutil
import subprocess

from .models import McpServer


def _is_macos() -> bool:
    return platform.system() == "Darwin"


def _install_hint(tool: str) -> str:
    """Return a platform-appropriate install suggestion for a missing tool."""
    hints: dict[str, tuple[str, str]] = {
        # tool -> (macOS hint, Linux/other hint)
        "pipx": ("brew install pipx", "pip install pipx"),
        "npx": ("brew install node", "Install Node.js from https://nodejs.org"),
        "node": ("brew install node", "Install Node.js from https://nodejs.org"),
        "uvx": ("brew install uv", "pip install uv"),
        "uv": ("brew install uv", "pip install uv"),
    }
    mac_hint, other_hint = hints.get(tool, (f"install {tool}", f"install {tool}"))
    return mac_hint if _is_macos() else other_hint


def is_tool_available(tool: str) -> bool:
    """Check if a CLI tool (pipx, npx, uvx, uv, node, etc.) is on PATH."""
    return shutil.which(tool) is not None


def is_installed(method: str, package: str) -> bool:
    """Check if a package is already installed via the given method."""
    if method == "pipx":
        if not is_tool_available("pipx"):
            return False
        try:
            result = subprocess.run(
                ["pipx", "list", "--short"],
                capture_output=True, text=True, check=False,
            )
        except (OSError, FileNotFoundError):
            return False
        if result.returncode == 0:
            for line in result.stdout.splitlines():
                if line.strip().startswith(package):
                    return True
        return False

    elif method == "npx":
        # npx packages are fetched on-demand — but npx itself must be present
        return is_tool_available("npx")

    elif method == "uvx":
        # uvx packages are fetched on-demand — but uvx or uv must be present
        return is_tool_available("uvx") or is_tool_available("uv")

    return False


def install(method: str, package: str, *, dry_run: bool = False) -> str | None:
    """Install a package. Returns a status message, or None if already installed."""
    if method == "npx":
        if not is_tool_available("npx"):
            hint = _install_hint("npx")
            raise RuntimeError(
                f"npx not found — needed to run {package}. Install with: {hint}"
            )
        return None

    if method == "uvx":
        if not (is_tool_available("uvx") or is_tool_available("uv")):
            hint = _install_hint("uvx")
            raise RuntimeError(
                f"uvx/uv not found — needed to run {package}. Install with: {hint}"
            )
        return None

    if method == "pipx":
        if is_installed("pipx", package):
            return None

        if dry_run:
            return f"Would install: pipx install {package}"

        if not is_tool_available("pipx"):
            hint = _install_hint("pipx")
            raise RuntimeError(
                f"pipx not found — needed to install {package}. Install with: {hint}"
            )

        result = subprocess.run(
            ["pipx", "install", package],
            capture_output=True, text=True, check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"pipx install {package} failed:\n{result.stderr}")
        return f"Installed {package} via pipx"

    raise ValueError(f"Unknown install method: {method}")


def check_prerequisites(servers: dict[str, McpServer]) -> list[str]:
    """Check that all CLI tools needed by the given MCP servers are available.

    Returns a list of human-readable warning strings for any missing tools.
    Example: "pipx not found — needed for apple-mail. Install with: brew install pipx"
    """
    warnings: list[str] = []
    # Track which tools we've already warned about to avoid duplicates
    warned: set[str] = set()

    for name, server in servers.items():
        if server.install is None:
            # No install spec — check if the command itself is available
            cmd = server.command
            if cmd and not is_tool_available(cmd):
                if cmd not in warned:
                    warned.add(cmd)
                    warnings.append(
                        f"{cmd} not found — needed for {name}."
                    )
            continue

        method = server.install.method

        if method == "pipx":
            tool = "pipx"
            if tool in warned:
                continue
            if not is_tool_available(tool):
                warned.add(tool)
                hint = _install_hint(tool)
                warnings.append(
                    f"{tool} not found — needed for {name}. Install with: {hint}"
                )

        elif method == "npx":
            tool = "npx"
            if tool in warned:
                continue
            if not is_tool_available(tool):
                warned.add(tool)
                hint = _install_hint(tool)
                warnings.append(
                    f"{tool} not found — needed for {name}. Install with: {hint}"
                )

        elif method == "uvx":
            if "uvx" in warned:
                continue
            if not (is_tool_available("uvx") or is_tool_available("uv")):
                warned.add("uvx")
                hint = _install_hint("uvx")
                warnings.append(
                    f"uvx/uv not found — needed for {name}. Install with: {hint}"
                )

    return warnings
