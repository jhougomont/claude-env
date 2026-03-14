"""macOS Keychain integration via the `security` CLI."""

import subprocess

SERVICE = "claude-env"


def _run(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        args, capture_output=True, text=True, check=check
    )


def set_secret(name: str, value: str) -> None:
    """Store a secret in the login Keychain."""
    # Delete existing entry first (ignore errors if not found)
    _run(
        ["security", "delete-generic-password", "-s", SERVICE, "-a", name],
        check=False,
    )
    _run([
        "security", "add-generic-password",
        "-s", SERVICE,
        "-a", name,
        "-w", value,
        "-U",  # update if exists
    ])


def get_secret(name: str) -> str | None:
    """Retrieve a secret from the login Keychain. Returns None if not found."""
    result = _run(
        ["security", "find-generic-password", "-s", SERVICE, "-a", name, "-w"],
        check=False,
    )
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def delete_secret(name: str) -> bool:
    """Delete a secret. Returns True if it existed."""
    result = _run(
        ["security", "delete-generic-password", "-s", SERVICE, "-a", name],
        check=False,
    )
    return result.returncode == 0


def list_secrets() -> list[str]:
    """List all claude-env secret names in the Keychain."""
    result = _run(
        ["security", "dump-keychain"],
        check=False,
    )
    if result.returncode != 0:
        return []

    names = []
    # Parse blocks: each entry has both "acct" and "svce" attributes.
    # Collect both per block, emit name if svce matches.
    current_acct = None
    current_svce = None

    for line in result.stdout.splitlines():
        stripped = line.strip()

        if stripped.startswith("keychain:") or stripped.startswith("class:"):
            # End of block — check if this was ours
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
