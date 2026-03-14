"""Secret interpolation and path expansion."""

import re
from pathlib import Path

from . import keychain

SECRET_PATTERN = re.compile(r"\$\{\{\s*secrets\.(\w+)\s*\}\}")


def resolve_secrets(value: str) -> str:
    """Replace ${{ secrets.NAME }} with Keychain values."""

    def replacer(match: re.Match) -> str:
        name = match.group(1)
        secret = keychain.get_secret(name)
        if secret is None:
            raise ValueError(
                f"Secret '{name}' not found in Keychain. "
                f"Run: claude-env secrets set {name}"
            )
        return secret

    return SECRET_PATTERN.sub(replacer, value)


def has_secret_refs(value: str) -> bool:
    """Check if a string contains secret references."""
    return bool(SECRET_PATTERN.search(value))


def expand_path(path: str) -> Path:
    """Expand ~ and resolve a path."""
    return Path(path).expanduser().resolve()


def resolve_env(env: dict[str, str]) -> dict[str, str]:
    """Resolve all secret references in an env dict."""
    return {k: resolve_secrets(v) for k, v in env.items()}


def resolve_command(command: str) -> str:
    """Expand ~ in a command path."""
    if command.startswith("~"):
        return str(Path(command).expanduser())
    return command
