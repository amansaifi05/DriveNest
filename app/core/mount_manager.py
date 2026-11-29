"""Mount lifecycle: readiness checks, automatic reconnection and safe unmounting.

Nothing here blocks while connecting: call tick() about once a second.
"""
import logging
import time
from dataclasses import dataclass, field

from app.core import drives, winfsp
from app.core.process_manager import RcError
from app.core.transfers import UploadStatus, UploadTracker
from app.models.account import Account
from app.models.mount import MountState
from app.utils.paths import cache_root

log = logging.getLogger(__name__)
READY_TIMEOUT = 60
RETRY_DELAYS = (5, 10, 20, 40, 60, 60, 60, 60, 60, 60)
STABLE_AFTER = 120


class DriveInUse(RuntimeError):
    pass


@dataclass
class Mount:
    account: Account
    state: MountState = MountState.STOPPED
    process: object = None
    since: float = 0.0
    retry_at: float = 0.0
    attempts: int = 0
    error: str = ""
    tracker: UploadTracker = field(default_factory=UploadTracker)


class MountManager:
    def __init__(self, rclone, processes, clock=time.monotonic, drive_check=drives.exists,
                 platform_check=winfsp.require):
        self.rclone, self.processes = rclone, processes
        self.clock, self.drive_check, self.platform_check = clock, drive_check, platform_check
        self.mounts: dict[str, Mount] = {}

    def state(self, remote: str) -> MountState:
        m = self.mounts.get(remote)
        return m.state if m else MountState.STOPPED

    def error(self, remote: str) -> str:
        m = self.mounts.get(remote)
        return m.error if m else ""

    def active(self, remote: str) -> bool:
        return self.state(remote) in (MountState.STARTING, MountState.MOUNTED, MountState.RETRYING)

    def mount(self, account: Account) -> None:
        account.validate()
        self.platform_check()
        self.rclone.require()
        if self.active(account.remote):
            raise RuntimeError(f"{account.label} is already mounted or connecting.")
        if any(m.account.letter == account.letter and self.active(r) for r, m in self.mounts.items()):
            raise RuntimeError(f"{account.letter}: is being used by another DriveNest account.")
        if self.drive_check(account.letter):
            message = (f"{account.letter}: is already used by another drive on this PC "
                       "(a disk, USB device or another cloud app).")
            self.mounts[account.remote] = Mount(account, MountState.FAILED, error=message)
            raise DriveInUse(message)
        m = self.mounts[account.remote] = Mount(account)
        self._launch(m)

    def _launch(self, m: Mount) -> None:
        (cache_root() / m.account.remote).mkdir(parents=True, exist_ok=True)
        m.process = self.processes.start(self.rclone.mount_command(m.account),
                                         self.rclone.security.environment())
        m.state, m.since = MountState.STARTING, self.clock()

    def _schedule_retry(self, m: Mount, reason: str) -> tuple[str, str]:
        m.error = f"{reason} See the log: {self.rclone.log_path(m.account.remote)}"
        if m.attempts >= len(RETRY_DELAYS):
            m.state = MountState.FAILED
            return ("failed", f"{m.account.label}: could not reconnect. {m.error}")
        m.retry_at = self.clock() + RETRY_DELAYS[m.attempts]
        m.attempts += 1
        m.state = MountState.RETRYING
        return ("retry" if m.attempts == 1 else "quiet", f"{m.account.label}: {reason} Retrying.")

    def tick(self) -> list[tuple[str, str]]:
        """Advance every mount; return (kind, message) events worth showing the user."""
        events = []
        for m in list(self.mounts.values()):
            now = self.clock()
            try:
                if m.state == MountState.STARTING:
                    if not m.process.alive():
                        events.append(self._schedule_retry(m, "Rclone stopped while connecting."))
                    elif self.drive_check(m.account.letter):
                        m.state, m.since, m.error = MountState.MOUNTED, now, ""
                        events.append(("mounted", f"{m.account.label} is ready at {m.account.letter}:"))
                    elif now - m.since > READY_TIMEOUT:
                        m.process.stop()
                        events.append(self._schedule_retry(m, "Timed out waiting for the drive."))
                elif m.state == MountState.MOUNTED:
                    if not m.process.alive():
                        events.append(self._schedule_retry(m, "The drive disconnected."))
                    elif now - m.since > STABLE_AFTER:
                        m.attempts = 0
                elif m.state == MountState.RETRYING and now >= m.retry_at:
                    if self.drive_check(m.account.letter):
                        events.append(self._schedule_retry(m, "The drive letter is in use."))
                    else:
                        self._launch(m)
            except Exception as e:
                log.exception("Mount monitoring failed for %s", m.account.remote)
                events.append(self._schedule_retry(m, f"{e}."))
        return [e for e in events if e[0] != "quiet"]

    def pending_uploads(self, remote: str) -> int | None:
        """Files not yet uploaded. None means it cannot be confirmed."""
        m = self.mounts.get(remote)
        if not m or not m.process or not m.process.alive():
            # A dead process may have left files in the cache; they resume on the next mount.
            return 0
        try:
            disk = m.process.call("vfs/stats").get("diskCache")
        except RcError:
            return None
        if disk is None:
            return None  # cache mode "off": open writes cannot be checked
        return sum(int(disk.get(k, 0)) for k in ("uploadsInProgress", "uploadsQueued", "erroredFiles"))

    def upload_status(self, remote: str) -> UploadStatus | None:
        """Live upload progress, or None if unavailable. Safe to call from a worker thread."""
        m = self.mounts.get(remote)
        if not m or m.state != MountState.MOUNTED or m.account.cache_mode == "off":
            return None
        try:
            queue = m.process.call("vfs/queue", timeout=3).get("queue") or []
            disk = m.process.call("vfs/stats", timeout=3).get("diskCache") or {}
            moving = m.process.call("core/stats", timeout=3).get("transferring") or []
        except RcError:
            return None
        return m.tracker.update(queue, moving, int(disk.get("erroredFiles", 0)))

    def unsafe_to_stop(self, remotes=None) -> list[str]:
        """Describe active mounts that may still be uploading."""
        problems = []
        for remote in remotes if remotes is not None else list(self.mounts):
            if self.state(remote) != MountState.MOUNTED:
                continue
            count = self.pending_uploads(remote)
            label = self.mounts[remote].account.label
            if count is None:
                problems.append(f"{label}: upload status cannot be confirmed")
            elif count:
                problems.append(f"{label}: {count} file(s) not yet uploaded")
        return problems

    def unmount(self, remote: str) -> None:
        m = self.mounts.pop(remote, None)
        if m and m.process:
            m.process.stop()

    def stop_all(self) -> None:
        for remote in list(self.mounts):
            self.unmount(remote)
