"""Secret interpolation and path expansion."""

import os
import re
from pathlib import Path

from . import keychain

SECRET_PATTERN = re.compile(r"\$\{\{\s*secrets\.(\w+)\s*\}\}")


class SecretResolutionError(Exception):
    """Raised when a secret cannot be resolved."""

    def __init__(self, secret_name: str, context: str = ""):
        self.secret_name = secret_name
        msg = f"Secret '{secret_name}' not found in Keychain."
        if context:
            msg += f" (referenced in {context})"
        msg += f"\n  Run: claude-env secrets set {secret_name}"
        super().__init__(msg)


def resolve_secrets(value: str, *, context: str = "") -> str:
    """Replace ${{ secrets.NAME }} with Keychain values.

    Args:
        value: String potentially containing secret references.
        context: Description of where this value came from, for error messages.
    """
    def replacer(match: re.Match) -> str:
        name = match.group(1)
        secret = keychain.get_secret(name)
        if secret is None:
            raise SecretResolutionError(name, context)
        return secret

    return SECRET_PATTERN.sub(replacer, value)


def has_secret_refs(value: str) -> bool:
    """Check if a string contains secret references."""
    return bool(SECRET_PATTERN.search(value))


def extract_secret_names(value: str) -> list[str]:
    """Extract all secret names referenced in a string."""
    return SECRET_PATTERN.findall(value)


def _expand(value: str) -> str:
    """Expand $VAR/${VAR} (env), then ~ (home). Undefined vars left literal."""
    return os.path.expanduser(os.path.expandvars(value))


def expand_path(path: str) -> Path:
    """Expand env vars ($VAR/${VAR}) and ~, then resolve a path."""
    return Path(_expand(path)).resolve()


def resolve_env(env: dict[str, str], *, server_name: str = "") -> dict[str, str]:
    """Resolve all secret references in an env dict."""
    return {
        k: resolve_secrets(v, context=f"{server_name}.{k}" if server_name else k)
        for k, v in env.items()
    }


def resolve_command(command: str) -> str:
    """Expand env vars ($VAR/${VAR}) and ~ in a command path.

    Bare commands (e.g. ``npx``) and absolute paths pass through unchanged.
    """
    return _expand(command)
