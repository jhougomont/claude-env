"""Package installer abstraction for pipx, npm, and uvx."""

import shutil
import subprocess


def is_installed(method: str, package: str) -> bool:
    """Check if a package is already installed."""
    if method == "pipx":
        # Check if the binary exists in ~/.local/bin/
        result = subprocess.run(
            ["pipx", "list", "--short"],
            capture_output=True, text=True, check=False,
        )
        if result.returncode == 0:
            # pipx list --short outputs "package x.y.z"
            for line in result.stdout.splitlines():
                if line.strip().startswith(package):
                    return True
        return False

    elif method == "npx":
        # npx packages are fetched on-demand, always "installed"
        return True

    elif method == "uvx":
        # uvx packages are fetched on-demand, always "installed"
        return True

    return False


def install(method: str, package: str, *, dry_run: bool = False) -> str | None:
    """Install a package. Returns a status message, or None if already installed."""
    if method == "npx" or method == "uvx":
        # These are run-on-demand, no install needed
        return None

    if method == "pipx":
        if is_installed("pipx", package):
            return None

        if dry_run:
            return f"Would install: pipx install {package}"

        if not shutil.which("pipx"):
            raise RuntimeError("pipx not found. Install with: brew install pipx")

        result = subprocess.run(
            ["pipx", "install", package],
            capture_output=True, text=True, check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"pipx install {package} failed:\n{result.stderr}")
        return f"Installed {package} via pipx"

    raise ValueError(f"Unknown install method: {method}")
