"""Manage ~/.claude/commands/ symlinks from source directory."""

from pathlib import Path

from ..paths import CLAUDE_COMMANDS_DIR
from ..resolver import expand_path


def generate(source: str | None, *, dry_run: bool = False) -> dict:
    """Sync command files as symlinks. Returns status dict."""
    if source is None:
        return {"changed": False, "skipped": "no commands source configured"}

    source_dir = expand_path(source)
    if not source_dir.is_dir():
        return {"changed": False, "error": f"Source dir not found: {source_dir}"}

    CLAUDE_COMMANDS_DIR.mkdir(parents=True, exist_ok=True)

    changes: list[str] = []
    source_files = {f.name: f for f in source_dir.iterdir() if f.is_file()}

    # Create/update symlinks for source files
    for name, src_file in sorted(source_files.items()):
        target = CLAUDE_COMMANDS_DIR / name
        desired_link = src_file.resolve()

        if target.is_symlink():
            try:
                current_target = target.resolve()
            except OSError:
                # Broken symlink — remove and recreate
                if not dry_run:
                    target.unlink()
                changes.append(f"fix broken symlink: {name}")
                if not dry_run:
                    target.symlink_to(desired_link)
                continue

            if current_target == desired_link:
                continue
            if not dry_run:
                target.unlink()
            changes.append(f"update symlink: {name}")
        elif target.exists():
            # Regular file exists — back it up with a unique suffix, then replace
            backup = _unique_backup_path(target)
            if not dry_run:
                target.rename(backup)
            changes.append(f"backup ({backup.name}) + symlink: {name}")
        else:
            changes.append(f"create symlink: {name}")

        if not dry_run:
            target.symlink_to(desired_link)

    # Remove symlinks that point into the source dir but no longer have a source file
    for existing in CLAUDE_COMMANDS_DIR.iterdir():
        if existing.is_symlink():
            try:
                link_target = existing.resolve()
            except OSError:
                continue  # Broken symlink pointing elsewhere; leave it alone
            if link_target.parent == source_dir.resolve() and existing.name not in source_files:
                changes.append(f"remove stale symlink: {existing.name}")
                if not dry_run:
                    existing.unlink()

    return {"changed": bool(changes), "changes": changes}


def _unique_backup_path(path: Path) -> Path:
    """Generate a unique backup path so we never overwrite an existing backup."""
    backup = path.with_suffix(path.suffix + ".bak")
    counter = 1
    while backup.exists():
        backup = path.with_suffix(f"{path.suffix}.bak.{counter}")
        counter += 1
    return backup
