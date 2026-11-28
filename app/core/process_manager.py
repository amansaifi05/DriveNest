"""Starts hidden rclone processes, each with a private, password-protected local API."""
import base64
import json
import secrets
import socket
import subprocess
import urllib.error
import urllib.request

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Never route localhost API calls through a system proxy.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class RcError(RuntimeError):
    pass


class ManagedProcess:
    def __init__(self, popen, port: int, user: str, password: str):
        self.popen, self.port = popen, port
        self._auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()

    def alive(self) -> bool:
        return self.popen.poll() is None

    def call(self, method: str, params: dict | None = None, timeout: float = 5) -> dict:
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/{method}", data=json.dumps(params or {}).encode(),
            headers={"Content-Type": "application/json", "Authorization": self._auth})
        try:
            with _OPENER.open(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as e:
            try:
                message = json.load(e).get("error", str(e))
            except ValueError:
                message = str(e)
            raise RcError(message) from None
        except (OSError, ValueError) as e:
            raise RcError(f"Cannot reach rclone: {e}") from None

    def stop(self, timeout: float = 10) -> None:
        if not self.alive():
            return
        try:
            self.call("core/quit", timeout=3)
            self.popen.wait(timeout=timeout)
        except (RcError, subprocess.TimeoutExpired):
            self.popen.terminate()
            try:
                self.popen.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.popen.kill()


class ProcessManager:
    def start(self, command: list[str], env: dict) -> ManagedProcess:
        port, user, password = free_port(), "drivenest", secrets.token_urlsafe(24)
        env = {**env, "RCLONE_RC_USER": user, "RCLONE_RC_PASS": password}
        popen = subprocess.Popen([*command, "--rc-addr", f"127.0.0.1:{port}"], env=env,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        return ManagedProcess(popen, port, user, password)
