"""Checks for new versions. It only reports them; it never installs unsigned downloads."""
import json
import re
import urllib.request

RCLONE_VERSION_URL = "https://downloads.rclone.org/version.txt"


def parse(version: str) -> tuple:
    found = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", version)
    if not found:
        raise ValueError(f"Unrecognised version: {version!r}")
    return tuple(int(x or 0) for x in found.groups())


def _fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "DriveNest"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.read(1_000_000).decode()


class UpdateManager:
    def __init__(self, current_app: str, repository: str = "", fetch=_fetch):
        self.current_app, self.repository, self.fetch = current_app, repository.strip(), fetch

    def check(self, current_rclone: str) -> list[str]:
        messages = []
        latest = self.fetch(RCLONE_VERSION_URL).split()[-1]
        if parse(latest) > parse(current_rclone):
            messages.append(f"Rclone {latest} is available (installed: {current_rclone}). "
                            "Install a newer DriveNest build to update it.")
        if re.fullmatch(r"[\w.-]+/[\w.-]+", self.repository):
            data = json.loads(self.fetch(f"https://api.github.com/repos/{self.repository}/releases/latest"))
            if parse(data["tag_name"]) > parse(self.current_app):
                messages.append(f"DriveNest {data['tag_name']} is available at "
                                f"https://github.com/{self.repository}/releases")
        return messages
