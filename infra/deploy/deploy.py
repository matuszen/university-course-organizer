"""Obsługa pojedynczego wdrożenia Organizera na Mikrusie."""

import fcntl
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

ROOT = Path("/var/lib/uco")
DATA = ROOT / "data"
DB = DATA / "db.sqlite3"
PAUSE = DATA / "maintenance"
BACKUPS = ROOT / "backups"
CURRENT = ROOT / "current"
PENDING = ROOT / "pending"
RECOVERY = ROOT / "recovery"
ENV = Path("/etc/uco/app.env")
SRC = Path("/opt/uco-src")
IMAGE = "ghcr.io/matuszen/university-course-organizer"
PORT = 18240
NAME = "uco-web"


def run(*args, timeout=90):
    return subprocess.check_output(args, timeout=timeout, text=True).strip()


@contextmanager
def lock(name):
    with (ROOT / name).open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def store(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value) + "\n")
    temp.replace(path)


def read(path):
    return json.loads(path.read_text()) if path.exists() else None


def head():
    if run("git", "-C", SRC, "branch", "--show-current") not in ("main", ""):
        raise RuntimeError("Only main can be deployed")
    sha = run("git", "-C", SRC, "rev-parse", "HEAD")
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise RuntimeError("Invalid commit")
    # Panel Mikrusa pobiera pojedynczy commit bez lokalnej gałęzi.
    remote = run(
        "git",
        "ls-remote",
        "--exit-code",
        "https://github.com/matuszen/university-course-organizer.git",
        "refs/heads/main",
        timeout=15,
    )
    if remote.split() != [sha, "refs/heads/main"]:
        raise RuntimeError("Checkout does not match GitHub main")
    return sha


def enqueue():
    with lock("queue.lock"):
        sha = head()
        pending = read(PENDING)
        if not pending or pending["sha"] != sha:
            store(PENDING, {"sha": sha, "until": time.time() + 1800})
    run("systemctl", "start", "--no-block", "uco-deploy.service")


def exists():
    return NAME in run("docker", "ps", "-a", "--format", "{{.Names}}").splitlines()


def check():
    if os.getuid() != 0 or ENV.stat().st_uid or ENV.stat().st_mode & 0o077:
        raise RuntimeError("Require root and a private root-owned app.env")
    if DATA.stat().st_uid != 10001 or not BACKUPS.is_dir() or not os.access(BACKUPS, os.W_OK):
        raise RuntimeError("Check data and backup permissions")
    if shutil.disk_usage(ROOT).free < 1024**3 + (DB.stat().st_size * 3 if DB.exists() else 0):
        raise RuntimeError("Insufficient free disk space")
    env = dict(
        line.split("=", 1)
        for line in ENV.read_text().splitlines()
        if line and not line.startswith("#")
    )
    host = env["DJANGO_ALLOWED_HOSTS"]
    secret = env["DJANGO_SECRET_KEY"]
    if (
        env.get("DJANGO_ENV") != "production"
        or env.get("DJANGO_TRUST_PROXY") != "1"
        or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host)
        or len(secret) < 50
        or len(set(secret)) < 10
        or secret.startswith("django-insecure-")
    ):
        raise RuntimeError("Invalid production environment")
    if exists():
        if run("docker", "inspect", "-f", '{{index .Config.Labels "uco.managed"}}', NAME) != "yes":
            raise RuntimeError("Container name in use")
    else:
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", PORT))
    return host


def backup(source, target):
    if target.exists():
        raise FileExistsError(target)
    with (
        closing(sqlite3.connect(f"file:{source}?mode=ro", uri=True)) as src,
        closing(sqlite3.connect(target)) as dst,
    ):
        src.backup(dst)
        if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise RuntimeError("SQLite integrity check failed")


def archive():
    with TemporaryDirectory(dir=BACKUPS) as tmp:
        snapshot = Path(tmp) / "db.sqlite3"
        backup(DB, snapshot)
        run("restic", "backup", "--tag", "uco", snapshot, CURRENT, timeout=900)
        run(
            "restic", "restore", "latest", "--tag", "uco", "--target", tmp + "/restore", timeout=900
        )
        restored = Path(tmp + "/restore") / snapshot.relative_to("/")
        backup(restored, Path(tmp) / "verified.sqlite3")


def probe(host):
    for base in (f"http://127.0.0.1:{PORT}", f"https://{host}"):
        for path, marker in (
            ("/healthz/", b'"ok"'),
            ("/login/", b'name="username"'),
            ("/static/uco/plan.css", b".lesson"),
            ("/static/uco/bootstrap.min.css", b"Bootstrap"),
            ("/static/uco/organizer.js", b"openDialog"),
        ):
            req = Request(base + path)
            req.add_header(
                "User-Agent",
                "University-Course-Organizer/1.0 (+https://github.com/matuszen/university-course-organizer)",
            )
            if base.startswith("http:"):
                req.add_header("Host", host)
                req.add_header("X-Forwarded-Proto", "https")
            with urlopen(req, timeout=5) as response:
                if (
                    response.status != 200
                    or response.url != base + path
                    or marker not in response.read()
                ):
                    raise RuntimeError(f"Probe failed: {path}")


def stop():
    if exists():
        run("docker", "stop", "-t", "65", NAME)
        run("docker", "rm", NAME)


def start(release, host):
    run(
        "docker",
        "run",
        "-d",
        "--name",
        NAME,
        "--label",
        "uco.managed=yes",
        "--restart",
        "unless-stopped",
        "--env-file",
        ENV,
        "-e",
        "DATABASE_PATH=/data/db.sqlite3",
        "-v",
        f"{DATA}:/data",
        "-p",
        f"127.0.0.1:{PORT}:8000",
        release["digest"],
    )
    for _ in range(45):
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=1):
                pass
            probe(host)
            return
        except OSError:
            time.sleep(1)
    raise RuntimeError("Container readiness timeout")


def rollback(host):
    state = read(RECOVERY)
    if not state or not PAUSE.exists():
        raise RuntimeError("Automatic recovery requires uninterrupted maintenance")
    stop()
    folder = Path(state["folder"])
    if state["had_db"]:
        restored = folder / f"restore-{time.time_ns()}"
        backup(folder / "db.sqlite3", restored)
        os.chown(restored, 10001, 10001)
    for suffix in ("", "-journal", "-wal", "-shm"):
        file = Path(str(DB) + suffix)
        if file.exists():
            file.replace(folder / f"failed-{time.time_ns()}{suffix}")
    if state["had_db"]:
        restored.replace(DB)
    if state["previous"]:
        start(state["previous"], host)
        store(CURRENT, state["previous"])
    else:
        CURRENT.unlink(missing_ok=True)
    PAUSE.unlink()
    RECOVERY.unlink()
    print("Recovered", state["previous"])


def replace(candidate, host):
    if PAUSE.exists() or RECOVERY.exists():
        raise RuntimeError("Resolve unfinished maintenance first")
    previous = read(CURRENT)
    if exists() and not previous:
        raise RuntimeError("Missing previous release metadata")
    if previous and not DB.exists():
        raise RuntimeError("Missing live database")
    folder = BACKUPS / str(time.time_ns())
    folder.mkdir()
    PAUSE.touch()
    try:
        stop()
        if DB.exists():
            backup(DB, folder / "db.sqlite3")
        state = {"previous": previous, "folder": str(folder), "had_db": DB.exists()}
        store(folder / "release.json", state)
        store(RECOVERY, state)
    except Exception:
        if previous and not exists():
            start(previous, host)
        PAUSE.unlink()
        raise
    try:
        start(candidate, host)
        store(CURRENT, candidate)
    except Exception:
        rollback(host)
        raise
    PAUSE.unlink()
    RECOVERY.unlink()
    print("Deployed", candidate)


def apply():
    job = read(PENDING)
    if not job:
        return
    sha = job["sha"]
    host = check()
    current = read(CURRENT)
    if current and current["sha"] == sha and exists() and not PAUSE.exists():
        if run("docker", "inspect", "-f", "{{.Config.Image}}", NAME) == current["digest"]:
            probe(host)
            finish(job)
            print("Already running", current)
            return
    if time.time() >= job["until"]:
        finish(job)
        raise RuntimeError(f"Image deadline expired: {sha}")
    tag = f"{IMAGE}:{sha}"
    try:
        run("docker", "pull", tag, timeout=180)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        print("Image pending", sha)
        return
    refs = json.loads(run("docker", "image", "inspect", "-f", "{{json .RepoDigests}}", tag))
    digest = next(ref for ref in refs if re.fullmatch(IMAGE + r"@sha256:[0-9a-f]{64}", ref))
    revision = run(
        "docker",
        "image",
        "inspect",
        "-f",
        '{{index .Config.Labels "org.opencontainers.image.revision"}}',
        digest,
    )
    if revision != sha:
        raise RuntimeError("Image revision mismatch")
    with lock("queue.lock"):
        if job != read(PENDING) or sha != head():
            return
        PENDING.unlink()
    if time.time() >= job["until"]:
        raise RuntimeError(f"Image deadline expired: {sha}")
    print("Starting deployment", sha, digest, flush=True)
    replace({"sha": sha, "digest": digest}, host)


def finish(job):
    with lock("queue.lock"):
        if read(PENDING) == job:
            PENDING.unlink()


def process_pending():
    # Podczas oczekiwania na publikację nie blokujemy kopii ani nowszego zgłoszenia.
    while PENDING.exists():
        with lock("deploy.lock"):
            apply()
        if PENDING.exists():
            time.sleep(5)


def main(mode):
    if mode == "--apply":
        return process_pending()
    if mode == "--enqueue":
        return enqueue()
    with lock("deploy.lock"):
        if mode == "--check":
            check()
            run("docker", "manifest", "inspect", f"{IMAGE}:{head()}")
            print("Preflight passed")
        elif mode == "--rollback":
            rollback(check())
        elif mode == "--backup":
            archive()
        else:
            raise SystemExit("Unknown mode")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "--check")
