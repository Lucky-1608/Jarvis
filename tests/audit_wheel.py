"""Inspect a fresh non-editable installation and serve it from an empty working directory.

Run using the *new* environment's Python with the current directory outside site-packages.
"""

from __future__ import annotations

import csv
import os
import secrets
import signal
import socket
import subprocess
import sys
import time
from importlib.metadata import distribution
from pathlib import Path
from urllib.request import ProxyHandler, build_opener


def main() -> None:
    record = distribution("jarvis-os").read_text("RECORD")
    assert record, "Use a non-editable wheel"
    names = {row[0].lower() for row in csv.reader(record.splitlines())}
    forbidden = {"node_modules", "target", ".gradle", "auth_info_baileys", ".wwebjs_auth"}
    assert not any(forbidden.intersection(name.split("/")) for name in names)
    assert not any(
        Path(name).name.startswith(".env")
        or name.endswith((".db", ".id", ".key", ".log", ".pem", "/creds.json", "/token.json"))
        for name in names
    )
    assert not any(name.startswith("jarvis/frontend/android/") for name in names)
    assert "jarvis/frontend/dist/index.html" in names
    assert "jarvis/automation/desktop/native/bin/jarvis_desktop.dll" not in names
    print("wheel record entries", len(names), flush=True)
    exe = Path(sys.executable).with_name("jarvis.exe" if os.name == "nt" else "jarvis")
    root = Path("build", "wheel-" + secrets.token_hex(5)).resolve()
    root.mkdir(parents=True)
    files = root / "files"
    files.mkdir()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "PATH",
            "PATHEXT",
            "APPDATA",
            "LOCALAPPDATA",
            "USERPROFILE",
            "PROGRAMFILES",
            "WINDIR",
            "SYSTEMDRIVE",
            "COMSPEC",
            "PROGRAMDATA",
        }
    }
    env.update(
        JARVIS_SECRET_KEY=secrets.token_urlsafe(32),
        JARVIS_REQUIRE_AUTH="true",
        JARVIS_DATABASE_URL=f"sqlite+aiosqlite:///{root.as_posix()}/clean.db",
        JARVIS_AUTO_MIGRATE="true",
        JARVIS_DEPLOYMENT_PROFILE="personal_prod",
        JARVIS_START_BRIDGES="false",
        JARVIS_FILE_ROOT=str(files),
        GRAPHIFY_DATA_DIR=str(root / "graphs"),
        EMBEDDINGS_ENABLED="false",
        HF_HUB_OFFLINE="1",
        TEMP=str(root),
        TMP=str(root),
        PYTHONUTF8="1",
    )
    # A refused configuration must still exit nonzero without binding.
    denied = subprocess.run(
        [str(exe), "serve", "--host", "192.0.2.1", "--port", str(port)],
        cwd=root,
        env={**env, "JARVIS_SECRET_KEY": "", "JARVIS_REQUIRE_AUTH": "false"},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=20,
    )
    assert denied.returncode != 0 and b"Refusing to expose" in denied.stderr
    print("unsafe bind refused", denied.returncode, flush=True)
    base = f"http://127.0.0.1:{port}"
    opener = build_opener(ProxyHandler({}))
    print(root.name, flush=True)
    with (root / "server.log").open("wb") as log:
        child = subprocess.Popen(
            [str(exe), "serve", "--host", "127.0.0.1", "--port", str(port)],
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
        try:
            for _ in range(240):
                if child.poll() is not None:
                    raise RuntimeError("Installed CLI exited before readiness")
                try:
                    with opener.open(base + "/api/health/ready", timeout=2) as res:
                        if res.status == 200 and b"ready" in res.read():
                            break
                except OSError:
                    pass
                time.sleep(0.25)
            else:
                raise TimeoutError("CLI readiness failed")
            with opener.open(base + "/", timeout=5) as res:
                assert res.status == 200 and b'id="root"' in res.read()
            print("installed CLI ready and serving web UI", flush=True)
        finally:
            if child.poll() is None:
                try:
                    child.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
                    child.wait(timeout=15)
                except (OSError, subprocess.TimeoutExpired):
                    import psutil

                    for worker in psutil.Process(child.pid).children(recursive=True):
                        worker.terminate()
                    child.terminate()
                    child.wait(timeout=10)
                    raise
            print("CLI exit", child.returncode)
    # A Windows operator stop must not look like a startup failure to a supervisor.
    assert child.returncode in ({0} if os.name == "nt" else {0, -signal.SIGINT})
    assert b"Application shutdown complete." in (root / "server.log").read_bytes()


if __name__ == "__main__":
    main()
