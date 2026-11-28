"""Encrypts the rclone config. Its password is protected with Windows DPAPI."""
import ctypes
import logging
import os
import secrets
import subprocess

from app.utils.paths import config_file, key_file

log = logging.getLogger(__name__)
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ENCRYPTED_MARK = b"RCLONE_ENCRYPT_V"


def _dpapi(data: bytes, protect: bool) -> bytes:
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = Blob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    # Flag 1 = CRYPTPROTECT_UI_FORBIDDEN. Scope is the current Windows user.
    if not fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(out)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel32.LocalFree(out.data)


class SecurityManager:
    def __init__(self, config=None, key=None, protect=None, unprotect=None, runner=subprocess.run):
        self.config = config or config_file()
        self.key = key or key_file()
        self._protect = protect or (lambda b: _dpapi(b, True))
        self._unprotect = unprotect or (lambda b: _dpapi(b, False))
        self._run = runner

    def password(self) -> str | None:
        if not self.key.exists():
            return None
        return self._unprotect(self.key.read_bytes()).decode()

    def is_encrypted(self) -> bool:
        return self.config.exists() and ENCRYPTED_MARK in self.config.read_bytes()[:512]

    def environment(self) -> dict:
        """Environment for rclone. Secrets travel here, never on a command line."""
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("RCLONE_")}
        env["RCLONE_ASK_PASSWORD"] = "false"
        password = self.password()
        if password:
            env["RCLONE_CONFIG_PASS"] = password
        return env

    def restrict_permissions(self, path) -> None:
        if os.name != "nt":
            os.chmod(path, 0o600)
            return
        try:
            out = self._run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True,
                            text=True, check=True, creationflags=NO_WINDOW).stdout.strip()
            sid = out.split('","')[-1].strip('"')
            self._run(["icacls", str(path), "/inheritance:r", "/grant:r", f"*{sid}:(F)"],
                      capture_output=True, check=True, creationflags=NO_WINDOW)
        except Exception:
            log.warning("Could not restrict permissions on %s", path, exc_info=True)

    def ensure_encrypted(self, rclone_exe) -> None:
        """Encrypt the config once. Raises if the result cannot be verified."""
        if self.is_encrypted():
            if not self.key.exists():
                raise RuntimeError("The rclone config is encrypted but its key file is missing.")
            return
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.touch(exist_ok=True)
        # Save the key BEFORE encrypting, so a crash cannot leave an unreadable config.
        if not self.key.exists():
            self.key.write_bytes(self._protect(secrets.token_urlsafe(32).encode()))
            self.restrict_permissions(self.key)
        env = self.environment()
        env.pop("RCLONE_CONFIG_PASS")
        env["DRIVENEST_NEW_PASS"] = self.password()
        # rclone runs this command to read the new password; it contains no secret itself.
        helper = "cmd /c echo %DRIVENEST_NEW_PASS%" if os.name == "nt" else "printenv DRIVENEST_NEW_PASS"
        result = self._run([str(rclone_exe), "--config", str(self.config), "config", "encryption", "set",
                            "--password-command", helper], env=env, capture_output=True, text=True,
                           timeout=60, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        if result.returncode or not self.is_encrypted():
            raise RuntimeError("Could not encrypt the rclone config: " + (result.stderr or "")[-500:])
        self.restrict_permissions(self.config)
