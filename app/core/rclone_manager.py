"""Builds rclone commands (always argument lists, never shell strings)."""
import subprocess

from app.core.process_manager import NO_WINDOW
from app.utils.paths import cache_root, config_file, logs_root, rclone_exe


def volume_name(account) -> str:
    """The name File Explorer shows for the drive."""
    text = "".join(c for c in account.label if c.isalnum() or c in " -_()").strip()
    return text[:32] or "DriveNest"


class RcloneManager:
    def __init__(self, security, exe=None, config=None):
        self.security = security
        self.exe = exe or rclone_exe()
        self.config = config or config_file()

    def require(self) -> None:
        if not self.exe.exists():
            raise RuntimeError(f"rclone.exe was not found at {self.exe}.")

    def run(self, *args: str, timeout: int = 30) -> str:
        self.require()
        r = subprocess.run([str(self.exe), "--config", str(self.config), *args], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           env=self.security.environment(), stdin=subprocess.DEVNULL,
                           creationflags=NO_WINDOW)
        if r.returncode:
            raise RuntimeError((r.stderr or r.stdout or "rclone failed")[-2000:])
        return r.stdout.strip()

    def remotes(self) -> list[str]:
        return [x.strip().rstrip(":") for x in self.run("listremotes").splitlines() if x.strip()]

    def version(self) -> str:
        first = self.run("version").splitlines()[0]
        return first.split()[-1]

    def log_path(self, remote: str):
        return logs_root() / f"rclone-{remote}.log"

    def mount_command(self, account) -> list[str]:
        args = [str(self.exe), "mount", f"{account.remote}:", f"{account.letter}:",
                "--config", str(self.config),
                "--vfs-cache-mode", account.cache_mode,
                "--cache-dir", str(cache_root() / account.remote),
                "--dir-cache-time", "5m",
                "--log-level", "INFO", "--log-file", str(self.log_path(account.remote)),
                "--log-file-max-size", "5M",
                "--volname", volume_name(account),
                "--rc"]
        if account.cache_mode != "off":
            args += ["--vfs-cache-max-size", f"{int(account.cache_max_gb)}G", "--vfs-write-back", "5s",
                     # Drop cached copies about a minute after last use. rclone keeps
                     # files that are open or not uploaded yet.
                     "--vfs-cache-max-age", "1m", "--vfs-cache-poll-interval", "30s"]
        return args

    def setup_command(self) -> list[str]:
        return [str(self.exe), "rcd", "--config", str(self.config)]

    def open_console(self) -> None:
        """Advanced setup using rclone's own interactive wizard."""
        self.require()
        subprocess.Popen([str(self.exe), "--config", str(self.config), "config"],
                         env=self.security.environment(),
                         creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
