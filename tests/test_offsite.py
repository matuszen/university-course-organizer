import shutil
import sqlite3
from contextlib import closing
from unittest.mock import Mock

import pytest

from infra.deploy import offsite

DESTINATION = "ms-strych:university-course-organizer/"


def generation(day):
    return f"uco1-202701{day:02d}T010101000000Z-{'a' * 64}.age"


def test_retention_only_removes_confirmed_uco_files(tmp_path, monkeypatch):
    archive = tmp_path / generation(4)
    archive.write_bytes(b"encrypted")
    names = [generation(1), generation(3), generation(4), "ms1-other.age"]

    def sync(*args):
        if args[0] == "--list-only":
            return "\n".join(
                f"-rw------- {n}" for n in [*names, *(n + ".ok" for n in names), generation(2)]
            )
        if args[0] == DESTINATION + archive.name:
            shutil.copyfile(archive, args[1])

    transfer = Mock(side_effect=sync)
    monkeypatch.setattr(offsite, "sync", transfer)
    offsite.publish(archive, DESTINATION, 2)
    deletes = [c.args for c in transfer.call_args_list if c.args[0] == "--delete-missing-args"]
    assert deletes == [
        (
            "--delete-missing-args",
            tmp_path / (generation(1) + ".ok"),
            tmp_path / generation(1),
            DESTINATION,
        )
    ]


def test_bad_readback_cannot_mark_or_prune(tmp_path, monkeypatch):
    archive = tmp_path / generation(1)
    archive.write_bytes(b"encrypted")
    (tmp_path / "readback").write_bytes(b"corrupt")
    transfer = Mock()
    monkeypatch.setattr(offsite, "sync", transfer)
    with pytest.raises(ValueError):
        offsite.publish(archive, "ms-strych:market-sentinel/", 7)
    with pytest.raises(RuntimeError, match="checksum"):
        offsite.publish(archive, DESTINATION, 7)
    assert transfer.call_count == 2
    assert not archive.with_suffix(".age.ok").exists()


def test_restore_and_reject_corruption(tmp_path, monkeypatch):
    monkeypatch.setattr(offsite, "ROOT", tmp_path)
    monkeypatch.setattr(offsite, "ENV", tmp_path / "production.env")
    offsite.ENV.write_text("DJANGO_ENV=production")
    (tmp_path / "data").mkdir()
    with closing(sqlite3.connect(tmp_path / "data/db.sqlite3")) as db:
        for name in ("auth_user", "timetable_classsession", "django_migrations"):
            db.execute(f"CREATE TABLE {name}(id integer)")
    (tmp_path / "current").write_text(
        '{"sha":"'
        + "a" * 40
        + '","digest":"ghcr.io/matuszen/university-course-organizer@sha256:'
        + "b" * 64
        + '"}'
    )
    work = tmp_path / "scratch"
    work.mkdir()
    # Test samego formatu paczki, szyfrowanie sprawdzamy w próbie z age.
    monkeypatch.setattr(
        offsite.subprocess, "run", lambda cmd, check: shutil.copyfile(cmd[-1], cmd[-2])
    )
    archive = offsite.create(work, "test")
    output = tmp_path / "restored"
    offsite.restore(archive, "identity", output)
    assert (output / "app.env").read_bytes() == offsite.ENV.read_bytes()
    assert offsite.validate(output)["sha"] == "a" * 40
    with pytest.raises(FileExistsError):
        offsite.restore(archive, "identity", output)
    archive.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="checksum"):
        offsite.restore(archive, "identity", tmp_path / "bad")
    assert not (tmp_path / "bad").exists()
