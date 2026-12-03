"""Real rclone + WinFsp test. Runs only on Windows when DRIVENEST_INTEGRATION=1."""
import os
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name != "nt" or os.environ.get("DRIVENEST_INTEGRATION") != "1",
                                reason="needs Windows, rclone and WinFsp")


def test_encrypt_setup_mount_write_unmount(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from app.core.cloud_manager import PROVIDERS, Provider, SetupSession
    from app.core.mount_manager import MountManager
    from app.core.process_manager import ProcessManager
    from app.core.rclone_manager import RcloneManager
    from app.core.security_manager import SecurityManager
    from app.models.account import Account
    from app.models.mount import MountState
    from app.utils.paths import ensure_dirs

    ensure_dirs()
    security, processes = SecurityManager(), ProcessManager()
    rclone = RcloneManager(security)
    security.ensure_encrypted(rclone.exe)
    assert security.is_encrypted()

    def finish(session):
        try:
            question = session.start()
            for _ in range(10):
                if not question:
                    return
                question = session.answer(question["State"], str(question["Option"].get("DefaultStr", "")))
            raise AssertionError("too many setup questions")
        finally:
            session.close()

    # A password-based provider (no network needed to save it).
    webdav = next(p for p in PROVIDERS if p.type == "webdav")
    finish(SetupSession(rclone, processes, "dav", webdav,
                        {"url": "https://example.invalid", "user": "u", "pass": "test-only"}))
    # A local folder stands in for cloud storage in the mount test.
    storage = tmp_path / "storage"
    storage.mkdir()
    finish(SetupSession(rclone, processes, "folder", Provider("Folder", "alias"), {"remote": str(storage)}))
    assert {"dav", "folder"} <= set(rclone.remotes())
    assert security.is_encrypted()

    letter = next(x for x in "ZYXWVUT" if not Path(f"{x}:\\").exists())
    manager = MountManager(rclone, processes)

    def wait(condition, message):
        for _ in range(90):
            manager.tick()
            if condition():
                return
            time.sleep(1)
        raise AssertionError(message)

    try:
        manager.mount(Account("folder", "Folder", "Test", letter))
        wait(lambda: manager.state("folder") == MountState.MOUNTED, manager.error("folder"))
        Path(f"{letter}:\\hello.txt").write_text("hello")
        seen = []

        def queued():
            status = manager.upload_status("folder")  # real vfs/queue and core/stats
            if status and status.active:
                seen.append(status)
            return bool(seen)

        wait(queued, "upload never appeared in the progress report")
        assert any(name.endswith("hello.txt") for name, _ in seen[0].files)

        # File Explorer icon: written, then removed.
        import winreg
        from app.core import explorer_icons
        key = rf"{explorer_icons.ROOT}\{letter}\DefaultIcon"
        assert explorer_icons.set_icon(letter, r"C:\test.ico")
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            assert winreg.QueryValueEx(k, "")[0] == r"C:\test.ico"
        explorer_icons.clear_icon(letter)
        with pytest.raises(FileNotFoundError):
            winreg.OpenKey(winreg.HKEY_CURRENT_USER, key)

        wait(lambda: manager.pending_uploads("folder") == 0 and (storage / "hello.txt").exists(),
             "file was not uploaded")
        assert (storage / "hello.txt").read_text() == "hello"

        # Real rclone cache records: after upload, cleaning must remove the cached copy.
        from app.core import cache_manager
        manager.unmount("folder")
        result = cache_manager.clean()
        assert result.removed >= 1 and result.errors == 0
        assert (storage / "hello.txt").read_text() == "hello"
    finally:
        manager.stop_all()
