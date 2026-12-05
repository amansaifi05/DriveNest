import sqlite3
import subprocess
import sys
from types import SimpleNamespace

import pytest

from app.core.cloud_manager import PROVIDERS, SetupSession
from app.core.config_manager import ConfigManager
from app.core.mount_manager import READY_TIMEOUT, RETRY_DELAYS, MountManager
from app.core.process_manager import ManagedProcess, RcError, free_port
from app.core.rclone_manager import RcloneManager
from app.core.security_manager import SecurityManager
from app.core.update_manager import UpdateManager
from app.models.account import Account, valid_remote_name
from app.models.mount import MountState


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))


def account(**kw):
    return Account(**{"remote": "gdrive", "provider": "Google Drive", "label": "G", "letter": "g:", **kw})


@pytest.mark.parametrize("name", ["", "-x", "a b", "../x", "a:b", "x" * 65])
def test_bad_remote_names(name):
    assert not valid_remote_name(name)


@pytest.mark.parametrize("kw", [{"letter": "C"}, {"cache_mode": "x"}, {"cache_max_gb": 0}])
def test_bad_accounts(kw):
    with pytest.raises(ValueError):
        account(**kw).validate()


def test_database_roundtrip_and_duplicate_letter(tmp_path):
    db = ConfigManager(tmp_path / "a.db")
    a = db.save(account())
    assert db.accounts()[0].letter == "G"
    with pytest.raises(ValueError):
        db.save(account(remote="other"))
    a.letter = "H"
    db.save(a)
    assert db.accounts()[0].letter == "H"
    db.remove(a.id)
    assert db.accounts() == []


def test_upgrades_old_database(tmp_path):
    path = tmp_path / "old.db"
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE accounts(id INTEGER PRIMARY KEY AUTOINCREMENT, remote TEXT UNIQUE, provider TEXT,"
              " label TEXT, letter TEXT, cache_mode TEXT, auto_mount INTEGER)")
    c.execute("INSERT INTO accounts VALUES(1,'old','Dropbox','Old','H','full',1)")
    c.commit()
    c.close()
    assert ConfigManager(path).accounts()[0].cache_max_gb == 10


def test_mount_command(tmp_path):
    rclone = RcloneManager(None, exe=tmp_path / "rclone.exe")
    command = rclone.mount_command(account(letter="G", cache_max_gb=25))
    assert command[1:4] == ["mount", "gdrive:", "G:"]
    assert command[command.index("--vfs-cache-max-size") + 1] == "25G"
    assert "--vfs-cache-max-size" not in rclone.mount_command(account(letter="G", cache_mode="off"))


class FakeProcess:
    def __init__(self, replies=None):
        self.up, self.replies, self.calls = True, {} if replies is None else replies, []
        self.popen = SimpleNamespace(kill=self.stop)

    def alive(self):
        return self.up

    def stop(self, timeout=0):
        self.up = False

    def call(self, method, params=None, timeout=0):
        self.calls.append((method, params))
        reply = self.replies.get(method, {})
        if isinstance(reply, list):
            reply = reply.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class Rig:
    def __init__(self):
        self.now, self.drive, self.started, self.replies = 0, False, [], {}
        rclone = SimpleNamespace(require=lambda: None, mount_command=lambda a: ["x"],
                                 log_path=lambda r: "log", security=SimpleNamespace(environment=dict))
        self.manager = MountManager(rclone, self, clock=lambda: self.now,
                                    drive_check=lambda letter: self.drive, platform_check=lambda: None)

    def start(self, command, env):
        self.started.append(FakeProcess(self.replies))
        return self.started[-1]


def mounted():
    rig = Rig()
    rig.manager.mount(account())
    rig.drive = True
    assert rig.manager.tick()[0][0] == "mounted"
    return rig


def test_ready_only_when_drive_appears():
    rig = Rig()
    rig.manager.mount(account())
    assert rig.manager.tick() == []
    assert rig.manager.state("gdrive") == MountState.STARTING
    rig.drive = True
    rig.manager.tick()
    assert rig.manager.state("gdrive") == MountState.MOUNTED


def test_letter_in_use():
    rig = Rig()
    rig.drive = True
    with pytest.raises(RuntimeError):
        rig.manager.mount(account())


def test_reconnects_after_crash():
    rig = mounted()
    rig.started[0].up = False
    rig.drive = False
    assert rig.manager.tick()[0][0] == "retry"
    rig.now += RETRY_DELAYS[0]
    rig.manager.tick()
    assert len(rig.started) == 2
    rig.drive = True
    rig.manager.tick()
    assert rig.manager.state("gdrive") == MountState.MOUNTED


def test_gives_up_after_limit():
    rig = Rig()
    rig.manager.mount(account())
    for _ in range(200):
        rig.now += READY_TIMEOUT + 1
        rig.manager.tick()
    assert rig.manager.state("gdrive") == MountState.FAILED
    assert len(rig.started) == len(RETRY_DELAYS) + 1


@pytest.mark.parametrize("reply,unsafe", [
    ({"diskCache": {"uploadsInProgress": 0, "uploadsQueued": 0, "erroredFiles": 0}}, False),
    ({"diskCache": {"uploadsInProgress": 1, "uploadsQueued": 2}}, True),
    ({"diskCache": {"erroredFiles": 1}}, True),
    ({}, True),
    (RcError("down"), True),
])
def test_upload_safety(reply, unsafe):
    rig = mounted()
    rig.replies["vfs/stats"] = reply
    assert bool(rig.manager.unsafe_to_stop()) is unsafe


def test_setup_asks_questions_and_saves(tmp_path):
    process = FakeProcess({"config/listremotes": {"remotes": []},
                           "config/create": {"State": "s1", "Option": {"Name": "q"}},
                           "config/update": {"State": ""}})
    rig = SimpleNamespace(require=lambda: None, setup_command=lambda: [],
                          security=SimpleNamespace(environment=dict))
    session = SetupSession(rig, SimpleNamespace(start=lambda c, e: process), "od", PROVIDERS[1], {})
    assert session.start()["State"] == "s1"
    assert session.answer("s1", "yes") is None
    session.close()
    assert "config/delete" not in [m for m, _ in process.calls]


@pytest.mark.parametrize("existing,fails", [(["GDrive"], True), ([], False)])
def test_setup_never_overwrites_and_cleans_up(existing, fails):
    process = FakeProcess({"config/listremotes": {"remotes": existing}, "config/create": {"State": "s"}})
    rclone = SimpleNamespace(require=lambda: None, setup_command=lambda: [],
                             security=SimpleNamespace(environment=dict))
    session = SetupSession(rclone, SimpleNamespace(start=lambda c, e: process), "gdrive", PROVIDERS[0], {})
    if fails:
        with pytest.raises(ValueError):
            session.start()
    else:
        session.start()
    session.close()
    assert ("config/delete" in [m for m, _ in process.calls]) is (not fails)


def make_security(tmp_path, encrypts):
    seen = []

    def runner(command, **kw):
        seen.append((command, kw))
        if encrypts and "encryption" in command:
            (tmp_path / "rclone.conf").write_text("# Encrypted\n\nRCLONE_ENCRYPT_V0:\nabc")
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    manager = SecurityManager(tmp_path / "rclone.conf", tmp_path / "key", lambda b: b[::-1],
                              lambda b: b[::-1], runner)
    return manager, seen


def test_encryption_keeps_password_off_command_line(tmp_path):
    manager, seen = make_security(tmp_path, True)
    manager.ensure_encrypted("rclone")
    password = manager.password()
    # Windows also runs permission commands, so select the encryption call by name.
    command, options = next(x for x in seen if "encryption" in x[0])
    assert password not in " ".join(map(str, command))
    assert options["env"]["DRIVENEST_NEW_PASS"] == password
    assert manager.environment()["RCLONE_CONFIG_PASS"] == password


def test_unverified_encryption_is_an_error(tmp_path):
    manager, _ = make_security(tmp_path, False)
    with pytest.raises(RuntimeError):
        manager.ensure_encrypted("rclone")


def test_rc_client_against_real_http_server(tmp_path):
    """ManagedProcess talks to a tiny stand-in that checks the password."""
    port = free_port()
    code = f"""
import base64, json
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_POST(s):
        ok = s.headers['Authorization'] == 'Basic ' + base64.b64encode(b'u:p').decode()
        s.rfile.read(int(s.headers['Content-Length']))
        s.send_response(200 if ok else 401); s.end_headers()
        s.wfile.write(json.dumps({{'v': 1}} if ok else {{'error': 'denied'}}).encode())
    def log_message(s, *a): pass
server = HTTPServer(('127.0.0.1', {port}), H); print('ready', flush=True); server.serve_forever()
"""
    popen = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
    try:
        popen.stdout.readline()
        assert ManagedProcess(popen, port, "u", "p").call("x") == {"v": 1}
        with pytest.raises(RcError, match="denied"):
            ManagedProcess(popen, port, "u", "wrong").call("x")
    finally:
        popen.kill()
        popen.wait()


def test_update_check():
    pages = {"https://downloads.rclone.org/version.txt": "rclone v1.80.0\n",
             "https://api.github.com/repos/a/b/releases/latest": '{"tag_name": "v0.3.0"}'}
    assert len(UpdateManager("0.2.0", "a/b", pages.get).check("v1.70.0")) == 2
    assert UpdateManager("0.2.0", "", pages.get).check("v1.80.0") == []


def test_free_letters_skip_windows_and_account_drives():
    from app.core.drives import best_letter, free_letters
    accounts = [account(letter="H", id=1)]
    free = free_letters(accounts, in_use={"C", "D", "G"})
    assert not {"D", "G", "H"} & set(free) and best_letter(free) == "I"
    assert "H" in free_letters(accounts, keep_id=1, in_use=set())


def test_remote_ids_are_never_reused():
    from app.core.cloud_manager import new_remote_id
    ids = {new_remote_id("drive") for _ in range(100)}
    assert len(ids) == 100 and all(valid_remote_name(i) for i in ids)


def test_letter_in_use_is_shown_as_failed():
    rig = Rig()
    rig.drive = True
    with pytest.raises(RuntimeError):
        rig.manager.mount(account())
    assert rig.manager.state("gdrive") == MountState.FAILED
    assert "already used" in rig.manager.error("gdrive")


@pytest.mark.parametrize("text,expected", [
    ('{"client_id": "id", "client_secret": "s"}', {"client_id": "id", "client_secret": "s"}),
    ('{"client_id": "id", "client_secret": ""}', {}), ("broken", {})])
def test_google_client_file(tmp_path, monkeypatch, text, expected):
    from app.core import google_client
    (tmp_path / "g.json").write_text(text)
    monkeypatch.setattr(google_client, "client_file", lambda: tmp_path / "g.json")
    assert google_client.parameters() == expected


def test_upload_progress_counts_finished_files_and_ignores_downloads():
    from app.core.transfers import UploadTracker, describe
    tracker = UploadTracker()
    queue = [{"name": "a", "size": 100, "uploading": True}, {"name": "b", "size": 300}]
    first = tracker.update(queue, [{"name": "a", "bytes": 50, "speed": 10},
                                   {"name": "download", "bytes": 9, "speed": 99}])
    assert (first.uploading, first.waiting, first.percent, first.remaining, first.speed) == (1, 1, 12, 350, 10)
    assert "about 0m 35s" in describe(first)
    assert tracker.update(queue[1:], []).percent == 25  # "a" finished
    done = tracker.update([], [])
    assert not done.active and not tracker.batch
    assert tracker.update([], [], failed=2).active


def test_volume_name_is_readable():
    from app.core.rclone_manager import volume_name
    assert volume_name(account(label="My Photos: 2026/<x>")) == "My Photos 2026x"
    assert volume_name(account(label="///")) == "DriveNest"


def test_every_source_file_compiles():
    from pathlib import Path
    for path in Path("app").rglob("*.py"):
        compile(path.read_text(encoding="utf-8"), str(path), "exec")


def _cached(root, name, record):
    data, meta = root / "drive_a" / "vfs" / "r" / name, root / "drive_a" / "vfsMeta" / "r" / name
    for path, text in ((data, "12345"), (meta, record)):
        if text is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
    return data


def test_clean_removes_only_confirmed_uploads(tmp_path):
    from app.core.cache_manager import cache_size, clean
    done = _cached(tmp_path, "done", '{"Dirty": false}')
    kept = [_cached(tmp_path, "dirty", '{"Dirty": true}'), _cached(tmp_path, "nometa", None),
            _cached(tmp_path, "broken", "{"), _cached(tmp_path, "unknown", "{}"),
            _cached(tmp_path, "odd", '{"Dirty": 0}'), _cached(tmp_path, "list", "[]")]
    assert cache_size(tmp_path) > 0
    assert clean(skip={"drive_a"}, root=tmp_path).removed == 0 and done.exists()
    result = clean(root=tmp_path)
    assert (result.removed, result.freed, result.kept, result.errors) == (1, 5, 6, 0)
    assert not done.exists() and all(p.exists() for p in kept)


def test_cache_is_dropped_soon_after_use(tmp_path):
    command = RcloneManager(None, exe=tmp_path / "r").mount_command(account(letter="G"))
    assert command[command.index("--vfs-cache-max-age") + 1] == "1m"


@pytest.mark.parametrize("payload,expected", [
    ('{"total": 16106127360, "used": 2400000000}', (2400000000, 16106127360)),
    ('{"used": 1000}', (1000, None)), ("not json", (None, None)),
    ('{"total": 0, "used": -1}', (None, None)), ('{"total": "x", "used": null}', (None, None))])
def test_usage_parses_used_and_total_or_none(payload, expected):
    from app.core.cloud_manager import CloudManager
    rclone = SimpleNamespace(run=lambda *a, **k: payload)
    assert CloudManager(None, rclone, None).usage("gdrive") == expected


def test_usage_swallows_unsupported_backend():
    from app.core.cloud_manager import CloudManager

    def boom(*a, **k):
        raise RuntimeError("about is not supported by this backend")

    assert CloudManager(None, SimpleNamespace(run=boom), None).usage("s3") == (None, None)
