"""Safe ZIP extraction: blocks zip-slip, symlinks, zip bombs. Never executes anything."""
import os
import stat
import zipfile
from pathlib import Path


class UnsafeArchive(Exception):
    pass


def safe_extract(zip_path: str | Path, dest: str | Path, max_files: int, max_unzipped_bytes: int,
                 skip: set[str] | None = None) -> tuple[int, list[str]]:
    """Extract an archive safely.

    Entries whose name is in ``skip`` (secret-bearing files) are never written: their bytes are
    dropped here, so they cannot reach the disk, the scanner, a report or a log.
    Returns (files extracted, skipped entry names).
    """
    dest = Path(dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    try:
        zf = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as e:
        raise UnsafeArchive("File is not a valid ZIP archive") from e
    count = 0
    skipped: list[str] = []
    skip = {s.replace("\\", "/") for s in (skip or set())}
    with zf:
        infos = zf.infolist()
        if len(infos) > max_files:
            raise UnsafeArchive(f"Archive has {len(infos):,} entries; the limit is {max_files:,}. "
                                "Zip the source without node_modules, .git or build output.")
        total = sum(i.file_size for i in infos)
        if total > max_unzipped_bytes:
            raise UnsafeArchive(f"Archive extracts to {total / 1048576:.0f} MB; the limit is "
                                f"{max_unzipped_bytes / 1048576:.0f} MB. Zip the source without node_modules "
                                "or build output.")
        for info in infos:
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or (len(name) > 1 and name[1] == ":"):
                raise UnsafeArchive("Absolute paths are not allowed in archive")
            target = (dest / name).resolve()
            if target != dest and dest not in target.parents:
                raise UnsafeArchive("Path traversal detected in archive")
            mode = info.external_attr >> 16
            if mode and stat.S_ISLNK(mode):
                continue  # skip symlinks
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if name in skip:
                skipped.append(name)  # credential file: contents never touch the disk
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                written = 0
                while chunk := src.read(65536):
                    written += len(chunk)
                    if written > max_unzipped_bytes:
                        raise UnsafeArchive(f"Archive extracts to more than {max_unzipped_bytes / 1048576:.0f} MB, "
                                            "which is the limit")
                    out.write(chunk)
            os.chmod(target, 0o644)  # never executable
            count += 1
    return count, sorted(skipped)
