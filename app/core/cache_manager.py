"""Measures the local cache and removes only files that rclone has marked as uploaded.

rclone keeps data in <cache>/vfs/... and a matching JSON record in <cache>/vfsMeta/...
A record with "Dirty": true has changes that are not in the cloud yet.
Anything without a readable record that says "Dirty": false is kept.
"""
import json
import os
from dataclasses import dataclass
from pathlib import Path

from app.utils.paths import cache_root


@dataclass
class CleanResult:
    removed: int = 0
    freed: int = 0
    kept: int = 0
    errors: int = 0


def disk_size(path) -> int:
    """Space really used. In "full" mode cache files can be sparse on Windows."""
    try:
        if os.name != "nt":
            return os.lstat(path).st_size
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCompressedFileSizeW.restype = ctypes.c_uint32
        high = ctypes.c_uint32(0)
        ctypes.set_last_error(0)
        low = kernel32.GetCompressedFileSizeW(ctypes.c_wchar_p("\\\\?\\" + os.path.abspath(path)),
                                              ctypes.byref(high))
        if low == 0xFFFFFFFF and ctypes.get_last_error():
            return os.lstat(path).st_size
        return (high.value << 32) + low
    except OSError:
        return 0


def _files(root: Path):
    for folder, _, names in os.walk(root, followlinks=False):
        for name in names:
            yield Path(folder) / name


def cache_size(root=None) -> int:
    return sum(disk_size(p) for p in _files(root or cache_root()))


def _uploaded(meta: Path) -> bool:
    try:
        return json.loads(meta.read_text(encoding="utf-8"))["Dirty"] is False
    except (OSError, ValueError, KeyError, TypeError):
        return False


def clean_remote(folder: Path, result: CleanResult) -> None:
    """Clean one account's cache. The account must NOT be mounted."""
    data_root, meta_root = folder / "vfs", folder / "vfsMeta"
    for data in list(_files(data_root)):
        meta = meta_root / data.relative_to(data_root)
        if data.is_symlink() or not _uploaded(meta):
            result.kept += 1
            continue
        size = disk_size(data)
        try:
            data.unlink()
        except OSError:
            result.errors += 1
            continue
        result.removed += 1
        result.freed += size
        try:
            meta.unlink()
        except OSError:
            result.errors += 1


def clean(skip=(), root=None) -> CleanResult:
    root, result = root or cache_root(), CleanResult()
    if root.is_dir():
        for folder in root.iterdir():
            if folder.is_dir() and not folder.is_symlink() and folder.name not in skip:
                clean_remote(folder, result)
    return result
