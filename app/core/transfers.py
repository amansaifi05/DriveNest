"""Turns rclone's upload queue and transfer statistics into one progress summary."""
from dataclasses import dataclass


@dataclass(frozen=True)
class UploadStatus:
    files: tuple = ()      # (name, percent or None if waiting), uploading files first
    uploading: int = 0
    waiting: int = 0
    failed: int = 0
    percent: int = 0       # of all bytes in the current batch
    remaining: int = 0     # bytes
    speed: float = 0.0     # bytes per second

    @property
    def active(self) -> bool:
        return bool(self.uploading or self.waiting or self.failed)


class UploadTracker:
    """Remembers the batch size so finished files still count towards the percentage."""

    def __init__(self):
        self.batch = {}

    def update(self, queue: list, transferring: list, failed: int = 0) -> UploadStatus:
        live = {t.get("name"): t for t in transferring}
        if not queue:
            self.batch.clear()
            return UploadStatus(failed=failed)
        files, remaining, speed, uploading = [], 0, 0.0, 0
        for item in queue:
            name, size = item["name"], max(int(item.get("size", 0)), 0)
            self.batch[name] = size
            done, percent = 0, None
            if item.get("uploading"):
                uploading += 1
                # Only names in the upload queue are matched, so downloads are ignored.
                stats = live.get(name, {})
                done = min(int(stats.get("bytes", 0)), size)
                speed += float(stats.get("speed", 0))
                percent = done * 100 // size if size else 0
            remaining += size - done
            files.append((name, percent))
        total = sum(self.batch.values())
        files.sort(key=lambda f: f[1] is None)
        return UploadStatus(tuple(files), uploading, len(queue) - uploading, failed,
                            (total - remaining) * 100 // total if total else 0, remaining, speed)


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def describe(s: UploadStatus) -> str:
    if not s.uploading and not s.waiting:
        return f"{s.failed} file(s) have upload errors. Keep your originals and check the logs."
    text = f"{s.uploading} uploading  ·  {s.waiting} waiting  ·  {human_size(s.remaining)} left"
    if s.speed >= 1:
        seconds = int(s.remaining / s.speed)
        eta = f"{seconds // 3600}h {seconds % 3600 // 60}m" if seconds >= 3600 else f"{seconds // 60}m {seconds % 60}s"
        text += f"  ·  {human_size(s.speed)}/s  ·  about {eta}"
    if s.failed:
        text += f"  ·  {s.failed} with errors"
    return text
