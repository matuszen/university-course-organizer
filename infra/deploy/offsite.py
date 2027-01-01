"""Szyfrowane kopie Organizera na Strychu i odtworzenie w osobnym katalogu."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import sqlite3
import subprocess
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path("/var/lib/uco")
ENV = Path("/etc/uco/app.env")
NAME = re.compile(r"uco1-\d{8}T\d{12}Z-([0-9a-f]{64})\.age")
FILES = ("db.sqlite3", "current", "app.env")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate(folder):
    release = json.loads((folder / "current").read_text())
    if not re.fullmatch("[0-9a-f]{40}", release["sha"]) or not re.fullmatch(
        r"ghcr\.io/matuszen/university-course-organizer@sha256:[0-9a-f]{64}", release["digest"]
    ):
        raise ValueError("Invalid release metadata")
    with closing(sqlite3.connect((folder / "db.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        if (
            db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Invalid SQLite snapshot")
        for table in ("auth_user", "timetable_classsession", "django_migrations"):
            db.execute(f"SELECT 1 FROM {table} LIMIT 1")
    return release


def create(work, recipient):
    with (ROOT / "deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if (ROOT / "recovery").exists() or (ROOT / "data/maintenance").exists():
            raise RuntimeError("Maintenance in progress")
        with (
            closing(
                sqlite3.connect((ROOT / "data/db.sqlite3").as_uri() + "?mode=ro", uri=True)
            ) as live,
            closing(sqlite3.connect(work / "db.sqlite3")) as copy,
        ):
            live.backup(copy, pages=256)
        (work / "current").write_bytes((ROOT / "current").read_bytes())
        (work / "app.env").write_bytes(ENV.read_bytes())
        created = datetime.now(UTC)
    validate(work)
    plain = work / "snapshot.zip"
    with ZipFile(plain, "x", compression=ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.write(work / name, name)
        archive.writestr(
            "manifest.json",
            json.dumps(
                {
                    "version": 1,
                    "created": created.isoformat(),
                    "sha256": {name: digest(work / name) for name in FILES},
                }
            ),
        )
    sealed = work / "snapshot.age"
    subprocess.run(["age", "-r", recipient, "-o", sealed, plain], check=True)
    return sealed.rename(work / f"uco1-{created:%Y%m%dT%H%M%S%fZ}-{digest(sealed)}.age")


def sync(*args):
    return subprocess.check_output(
        [
            "rsync",
            "-e",
            "ssh -o BatchMode=yes -o StrictHostKeyChecking=yes",
            "--timeout=90",
            *args,
        ],
        text=True,
        timeout=150,
    )


def publish(archive, destination, keep):
    if keep < 1 or not re.fullmatch(r"[a-zA-Z0-9.-]+:university-course-organizer/", destination):
        raise ValueError("Invalid backup destination or retention")
    sync("--perms", archive, destination)
    readback = archive.parent / "readback"
    sync(destination + archive.name, readback)
    if digest(readback) != digest(archive):
        raise RuntimeError("Remote checksum mismatch")
    marker = archive.with_suffix(".age.ok")
    marker.touch(mode=0o600)
    sync("--perms", marker, destination)
    listing = sync("--list-only", destination)
    files = {line.split()[-1] for line in listing.splitlines() if line.startswith("-")}
    verified = sorted(name for name in files if NAME.fullmatch(name) and name + ".ok" in files)
    if not verified or verified[-1] != archive.name:
        raise RuntimeError("Missing or out-of-order backup")
    for old in verified[:-keep]:
        sync(
            "--delete-missing-args",
            archive.parent / (old + ".ok"),
            archive.parent / old,
            destination,
        )
    print(f"Uploaded and verified {archive.name} bytes={archive.stat().st_size}")


def restore(archive, identity, output):
    match = NAME.fullmatch(archive.name)
    if not match or digest(archive) != match[1]:
        raise ValueError("Archive checksum mismatch")
    if os.path.lexists(output):
        raise FileExistsError(output)
    with TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp).resolve()
        plain = work / "snapshot.zip"
        subprocess.run(["age", "-d", "-i", identity, "-o", plain, archive], check=True)
        stage = work / "recovered"
        stage.mkdir(mode=0o700)
        with ZipFile(plain) as package:
            meta = json.loads(package.read("manifest.json"))
            if meta["version"] != 1:
                raise ValueError("Unsupported backup version")
            for name in FILES:
                path = stage / name
                path.write_bytes(package.read(name))
                if digest(path) != meta["sha256"][name]:
                    raise ValueError("File checksum mismatch")
        release = validate(stage)
        stage.rename(output)
        print(f"Verified restore {release['sha']} {meta['created']}")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("backup")
    recovery = commands.add_parser("restore")
    for name in ("archive", "identity", "output"):
        recovery.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.action == "restore":
        restore(args.archive, args.identity, args.output)
    else:
        with TemporaryDirectory(dir=ROOT / "backups") as tmp:
            archive = create(Path(tmp), os.environ["UCO_RECIPIENT"])
            publish(archive, os.environ["UCO_DESTINATION"], int(os.environ["UCO_KEEP"]))


if __name__ == "__main__":
    main()
