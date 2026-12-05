"""Cloud providers and account setup through rclone's remote-control API.

Passwords and keys are sent in the request body to a private localhost process,
so they never appear on a command line or in DriveNest's logs.
"""
import json
import secrets
import time
from dataclasses import dataclass

from app.core import google_client
from app.core.process_manager import RcError
from app.models.account import valid_remote_name


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    secret: bool = False
    default: str = ""
    required: bool = True


@dataclass(frozen=True)
class Provider:
    name: str
    type: str
    fields: tuple = ()
    parameters: tuple = ()


PROVIDERS = (
    Provider("Google Drive", "drive"),
    Provider("Microsoft OneDrive", "onedrive"),
    Provider("Dropbox", "dropbox"),
    Provider("Box", "box"),
    Provider("Amazon S3", "s3", (
        Field("access_key_id", "Access key ID"),
        Field("secret_access_key", "Secret access key", True),
        Field("region", "Region", default="ap-south-1")), (("provider", "AWS"),)),
    Provider("MEGA", "mega", (Field("user", "Email"), Field("pass", "Password", True))),
    Provider("WebDAV", "webdav", (
        Field("url", "Server URL (https://...)"), Field("user", "User name", required=False),
        Field("pass", "Password", True, required=False)), (("vendor", "other"),)),
)


class SetupSession:
    """One 'add account' conversation. Methods block, so run them off the GUI thread."""

    def __init__(self, rclone, processes, name: str, provider: Provider, values: dict):
        if not valid_remote_name(name):
            raise ValueError("Account ID may use only letters, numbers, '-' and '_'.")
        for f in provider.fields:
            if f.required and not values.get(f.key):
                raise ValueError(f"{f.label} is required.")
        self.rclone, self.processes = rclone, processes
        self.name, self.provider, self.values = name, provider, dict(values)
        self.process = None
        self.created = self.finished = False

    def _wait_ready(self):
        for _ in range(100):
            if not self.process.alive():
                raise RuntimeError("Rclone stopped while starting account setup.")
            try:
                return self.process.call("config/listremotes")
            except RcError:
                time.sleep(0.1)
        raise RuntimeError("Rclone did not respond.")

    def start(self) -> dict | None:
        """Return the next question, or None when the account is saved."""
        self.rclone.require()
        self.process = self.processes.start(self.rclone.setup_command(), self.rclone.security.environment())
        existing = self._wait_ready().get("remotes") or []
        if self.name.lower() in (r.lower() for r in existing):
            # config/create would silently overwrite it.
            raise ValueError(f"An rclone remote named '{self.name}' already exists. Choose another ID.")
        parameters = dict(self.provider.parameters)
        if self.provider.type == "drive":
            parameters.update(google_client.parameters())
        parameters.update({k: v for k, v in self.values.items() if v})
        self.created = True
        return self._send("config/create", {
            "name": self.name, "type": self.provider.type, "parameters": parameters,
            "opt": {"nonInteractive": True, "obscure": True}})

    def answer(self, state: str, result: str) -> dict | None:
        return self._send("config/update", {
            "name": self.name, "parameters": {},
            "opt": {"nonInteractive": True, "continue": True, "state": state, "result": result}})

    def _send(self, method: str, body: dict) -> dict | None:
        # Long timeout: this call waits while the user signs in using the browser.
        reply = self.process.call(method, body, timeout=600)
        if reply.get("State"):
            return reply
        if reply.get("Error"):
            raise RuntimeError(reply["Error"])
        self.finished = True
        return None

    def close(self) -> None:
        """Stop the helper and remove a half-created account."""
        if not self.process:
            return
        if self.created and not self.finished and self.process.alive():
            try:
                self.process.call("config/delete", {"name": self.name}, timeout=3)
                self.created = False
            except RcError:
                pass
        self.process.stop(timeout=3)
        if self.created and not self.finished:
            # The helper was busy with browser sign-in; clean up from the command line.
            try:
                self.rclone.run("config", "delete", self.name)
            except Exception:
                pass

    def cancel(self) -> None:
        """Abort from another thread while a sign-in call is waiting."""
        if self.process and self.process.alive():
            self.process.popen.kill()


def new_remote_id(provider_type: str) -> str:
    """Never reused, so one account can never inherit another account's cached files."""
    return f"{provider_type}_{secrets.token_hex(5)}"


class CloudManager:
    def __init__(self, config, rclone, processes):
        self.config, self.rclone, self.processes = config, rclone, processes

    def new_session(self, name, provider, values) -> SetupSession:
        return SetupSession(self.rclone, self.processes, name, provider, values)

    def check(self, remote: str) -> None:
        """Raise unless the cloud account answers. Blocks; call off the GUI thread."""
        self.rclone.run("lsd", f"{remote}:", "--max-depth", "1", "--retries", "1",
                        "--low-level-retries", "2", "--contimeout", "15s", timeout=60)

    def usage(self, remote: str) -> tuple:
        """(used, total) bytes this provider reports, each None if it doesn't report that figure."""
        try:
            data = json.loads(self.rclone.run("about", f"{remote}:", "--json", timeout=20))
        except Exception:
            return None, None

        def number(key, minimum):
            value = data.get(key)
            return int(value) if isinstance(value, (int, float)) and value >= minimum else None

        return number("used", 0), number("total", 1)

    def unimported_remotes(self) -> list[str]:
        known = {a.remote for a in self.config.accounts()}
        return [r for r in self.rclone.remotes() if r not in known]

    def remove(self, account, delete_credentials: bool) -> None:
        if delete_credentials:
            self.rclone.run("config", "delete", account.remote)
        self.config.remove(account.id)
