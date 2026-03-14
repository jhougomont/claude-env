"""Cross-platform secret storage via macOS Keychain or Linux secret-tool."""

import shutil
import subprocess
import sys

SERVICE = "claude-env"


# ---------------------------------------------------------------------------
# Platform detection
# ---------------------------------------------------------------------------

class _KeychainBackend:
    """Base class — subclassed per platform."""

    def set_secret(self, name: str, value: str) -> None:
        raise NotImplementedError

    def get_secret(self, name: str) -> str | None:
        raise NotImplementedError

    def delete_secret(self, name: str) -> bool:
        raise NotImplementedError

    def list_secrets(self, known_names: list[str] | None = None) -> list[str]:
        raise NotImplementedError


class _MacOSKeychain(_KeychainBackend):
    """macOS Keychain via the `security` CLI."""

    def __init__(self) -> None:
        self._bin = shutil.which("security")
        if not self._bin:
            raise RuntimeError(
                "Keychain not available: `security` command not found. "
                "This is unexpected on macOS — check your PATH."
            )

    def _run(
        self, args: list[str], *, check: bool = False, input: str | None = None
    ) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(
                args, capture_output=True, text=True, check=check, input=input,
            )
        except FileNotFoundError:
            raise RuntimeError(
                "Keychain not available: `security` command not found."
            )
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(
                f"Keychain error: {exc.stderr.strip() or exc}"
            )

    def set_secret(self, name: str, value: str) -> None:
        # Delete first so add-generic-password doesn't clash
        self._run(
            [self._bin, "delete-generic-password", "-s", SERVICE, "-a", name],
        )
        result = self._run([
            self._bin, "add-generic-password",
            "-s", SERVICE,
            "-a", name,
            "-w", value,
            "-U",
        ])
        if result.returncode != 0:
            raise RuntimeError(
                f"Failed to store secret '{name}': "
                f"{result.stderr.strip() or 'unknown error'}"
            )

    def get_secret(self, name: str) -> str | None:
        result = self._run(
            [self._bin, "find-generic-password", "-s", SERVICE, "-a", name, "-w"],
        )
        if result.returncode != 0:
            return None
        return result.stdout.strip()

    def delete_secret(self, name: str) -> bool:
        result = self._run(
            [self._bin, "delete-generic-password", "-s", SERVICE, "-a", name],
        )
        return result.returncode == 0

    def list_secrets(self, known_names: list[str] | None = None) -> list[str]:
        if known_names is not None:
            return sorted(n for n in known_names if self.get_secret(n) is not None)

        # Fallback: parse dump-keychain output (best-effort)
        try:
            result = self._run([self._bin, "dump-keychain"])
            if result.returncode != 0:
                return []

            names: list[str] = []
            current_acct: str | None = None
            current_svce: str | None = None

            for line in result.stdout.splitlines():
                stripped = line.strip()

                if stripped.startswith(("keychain:", "class:")):
                    if current_svce == SERVICE and current_acct:
                        names.append(current_acct)
                    current_acct = None
                    current_svce = None

                if '"acct"<blob>="' in stripped:
                    start = stripped.index('"acct"<blob>="') + len('"acct"<blob>="')
                    end = stripped.index('"', start)
                    current_acct = stripped[start:end]

                if '"svce"<blob>="' in stripped:
                    start = stripped.index('"svce"<blob>="') + len('"svce"<blob>="')
                    end = stripped.index('"', start)
                    current_svce = stripped[start:end]

            # Final block
            if current_svce == SERVICE and current_acct:
                names.append(current_acct)

            return sorted(set(names))
        except Exception:
            return []


class _LinuxSecretTool(_KeychainBackend):
    """Linux secret storage via `secret-tool` (libsecret / GNOME Keyring)."""

    def __init__(self) -> None:
        self._bin = shutil.which("secret-tool")
        if not self._bin:
            raise RuntimeError(
                "Keychain not available: `secret-tool` command not found. "
                "Install libsecret-tools (Debian/Ubuntu) or libsecret (Fedora) "
                "and ensure a keyring daemon (gnome-keyring or KeePassXC) is running."
            )

    def _run(
        self, args: list[str], *, check: bool = False, input: str | None = None
    ) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(
                args, capture_output=True, text=True, check=check, input=input,
            )
        except FileNotFoundError:
            raise RuntimeError(
                "Keychain not available: `secret-tool` command not found."
            )
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(
                f"Keychain error: {exc.stderr.strip() or exc}"
            )

    def set_secret(self, name: str, value: str) -> None:
        result = self._run(
            [
                self._bin, "store",
                "--label", f"{SERVICE}: {name}",
                "service", SERVICE,
                "account", name,
            ],
            input=value,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Failed to store secret '{name}': "
                f"{result.stderr.strip() or 'unknown error'}"
            )

    def get_secret(self, name: str) -> str | None:
        result = self._run(
            [self._bin, "lookup", "service", SERVICE, "account", name],
        )
        if result.returncode != 0:
            return None
        return result.stdout.strip()

    def delete_secret(self, name: str) -> bool:
        result = self._run(
            [self._bin, "clear", "service", SERVICE, "account", name],
        )
        return result.returncode == 0

    def list_secrets(self, known_names: list[str] | None = None) -> list[str]:
        if known_names is not None:
            return sorted(n for n in known_names if self.get_secret(n) is not None)

        # Fallback: secret-tool search returns attribute blocks we can parse
        try:
            result = self._run(
                [self._bin, "search", "service", SERVICE],
            )
            if result.returncode != 0:
                return []

            names: list[str] = []
            for line in result.stdout.splitlines():
                stripped = line.strip()
                if stripped.startswith("attribute.account = "):
                    account = stripped[len("attribute.account = "):]
                    if account:
                        names.append(account)

            return sorted(set(names))
        except Exception:
            return []


def _create_backend() -> _KeychainBackend:
    """Pick the right backend for the current OS."""
    if sys.platform == "darwin":
        return _MacOSKeychain()
    elif sys.platform.startswith("linux"):
        return _LinuxSecretTool()
    else:
        raise RuntimeError(
            f"Keychain not available: unsupported platform '{sys.platform}'. "
            "Only macOS and Linux are supported."
        )


_backend = _create_backend()


# ---------------------------------------------------------------------------
# Public API — module-level functions that delegate to the backend
# ---------------------------------------------------------------------------

def set_secret(name: str, value: str) -> None:
    """Store a secret in the system keychain."""
    _backend.set_secret(name, value)


def get_secret(name: str) -> str | None:
    """Retrieve a secret from the system keychain. Returns None if not found."""
    return _backend.get_secret(name)


def delete_secret(name: str) -> bool:
    """Delete a secret. Returns True if it existed."""
    return _backend.delete_secret(name)


def list_secrets(known_names: list[str] | None = None) -> list[str]:
    """List claude-env secret names in the system keychain.

    If *known_names* is provided, probe each name with get_secret() and
    return those that exist.  Otherwise fall back to platform-specific
    enumeration (best-effort, wrapped in try/except).
    """
    return _backend.list_secrets(known_names)
