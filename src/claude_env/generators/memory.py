"""Copy memory files to Claude's project memory directories."""

import shutil

from ..models import MemorySource
from ..paths import project_memory_dir
from ..resolver import expand_path


def generate(
    sources: list[MemorySource], *, dry_run: bool = False
) -> dict:
    """Copy memory files from source dirs to Claude project memory dirs.

    Uses file-copy (not symlinks) because Claude writes to memory during
    conversations; symlinks would dirty the source repo.

    Copies only if source is newer than destination (timestamp-aware).
    """
    if not sources:
        return {"changed": False, "skipped": "no memory sources configured"}

    all_changes: list[str] = []
    warnings: list[str] = []

    for mem in sources:
        source_dir = expand_path(mem.source)
        target_dir = project_memory_dir(mem.project_path)

        if not source_dir.is_dir():
            warnings.append(f"source not found: {source_dir} (for {mem.project_path})")
            continue

        target_dir.mkdir(parents=True, exist_ok=True)

        for src_file in sorted(source_dir.iterdir()):
            if not src_file.is_file():
                continue

            dst_file = target_dir / src_file.name

            try:
                if dst_file.exists():
                    src_mtime = src_file.stat().st_mtime
                    dst_mtime = dst_file.stat().st_mtime

                    if src_mtime <= dst_mtime:
                        continue

                    all_changes.append(
                        f"update {mem.project_path}/{src_file.name} "
                        f"(source newer)"
                    )
                else:
                    all_changes.append(f"copy {mem.project_path}/{src_file.name}")

                if not dry_run:
                    shutil.copy2(src_file, dst_file)
            except OSError as e:
                warnings.append(f"failed to copy {src_file.name}: {e}")

    result = {"changed": bool(all_changes), "changes": all_changes}
    if warnings:
        result["warnings"] = warnings
    return result
