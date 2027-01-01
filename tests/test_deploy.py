import json
import sqlite3
import subprocess
from contextlib import closing
from unittest.mock import Mock

import pytest

from infra.deploy import deploy


@pytest.fixture
def local(tmp_path, monkeypatch):
    for key in ("DATA", "DB", "PAUSE", "BACKUPS", "PENDING", "RECOVERY", "CURRENT", "ROOT"):
        monkeypatch.setattr(
            deploy,
            key,
            tmp_path / getattr(deploy, key).relative_to(deploy.ROOT) if key != "ROOT" else tmp_path,
        )

    deploy.DATA.mkdir()
    deploy.BACKUPS.mkdir()
    monkeypatch.setattr(deploy, "check", lambda: "example.org")
    monkeypatch.setattr(deploy, "exists", lambda: False)
    monkeypatch.setattr(deploy, "stop", Mock())
    monkeypatch.setattr(deploy, "run", Mock())
    monkeypatch.setattr(deploy, "head", lambda: "a" * 40)
    monkeypatch.setattr(deploy, "start", Mock())
    deploy.enqueue()


def test_delayed_image_and_repeat(local, monkeypatch):
    sha = "a" * 40
    ref = deploy.IMAGE + "@sha256:" + "f" * 64
    deploy.run.side_effect = [
        subprocess.CalledProcessError(1, "docker"),
        "",
        json.dumps([ref]),
        sha,
        ref,
    ]
    deploy.apply()
    assert deploy.PENDING.exists() and not deploy.stop.called
    deploy.apply()
    assert deploy.read(deploy.CURRENT) == {"sha": sha, "digest": ref}
    assert not deploy.PENDING.exists()
    monkeypatch.setattr(deploy, "exists", lambda: True)
    monkeypatch.setattr(deploy, "probe", Mock())
    deploy.store(deploy.PENDING, {"sha": sha, "until": 1})
    deploy.apply()
    assert deploy.start.call_count == 1 and deploy.probe.called


def test_newer_push_and_timeout(local, monkeypatch):
    def pull(*args, **kwargs):
        monkeypatch.setattr(deploy, "head", lambda: "b" * 40)
        deploy.store(deploy.PENDING, {"sha": "b" * 40, "until": 1})

    ref = deploy.IMAGE + "@sha256:" + "f" * 64
    deploy.run.side_effect = lambda *a, **kw: (
        pull() if a[1] == "pull" else json.dumps([ref]) if "RepoDigests" in a[4] else "a" * 40
    )
    deploy.apply()
    assert deploy.read(deploy.PENDING)["sha"] == "b" * 40
    with pytest.raises(RuntimeError, match="deadline"):
        deploy.apply()
    assert not deploy.stop.called and not deploy.PENDING.exists()


def test_branch_rejected(monkeypatch):
    monkeypatch.setattr(deploy, "run", lambda *args: "feature")
    with pytest.raises(RuntimeError, match="main"):
        deploy.head()


def test_rollback_restores_previous_database(local, monkeypatch):
    monkeypatch.setattr(deploy.os, "chown", Mock())
    with closing(sqlite3.connect(deploy.DB)) as db:
        db.execute("create table original(id integer)")
    old = {"sha": "old", "digest": "previous"}
    deploy.store(deploy.CURRENT, old)

    def migrate(release, host):
        assert deploy.PAUSE.exists()
        if release != old:
            with closing(sqlite3.connect(deploy.DB)) as db:
                db.execute("drop table original")
            raise RuntimeError("failed probe")

    deploy.start.side_effect = migrate
    with pytest.raises(RuntimeError, match="failed probe"):
        deploy.replace({"sha": "new", "digest": "candidate"}, "example.org")
    deploy.start.assert_called_with(old, "example.org")
    with closing(sqlite3.connect(deploy.DB)) as db:
        assert db.execute("select * from original").fetchall() == []
    assert not deploy.PAUSE.exists() and deploy.read(deploy.CURRENT) == old
    with pytest.raises(RuntimeError, match="maintenance"):
        deploy.rollback("example.org")


def test_probe_identifies_application(monkeypatch):
    from unittest.mock import MagicMock

    urls = []

    def fetch(request, timeout):
        assert request.get_header("User-agent").startswith("University-Course-Organizer/")
        urls.append(request.full_url)
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = 200
        response.url = request.full_url
        response.read.return_value = b'"ok" name="username" openDialog .lesson Bootstrap "results"'
        return response

    monkeypatch.setattr(deploy, "urlopen", fetch)
    deploy.probe("example.org")
    assert len(urls) == 10
    assert "https://example.org/healthz/" in urls
    assert "http://127.0.0.1:18240/healthz/" in urls


@pytest.mark.parametrize("branch", ["", "main"])
def test_panel_checkout_requires_github_main(monkeypatch, branch):
    sha = "a" * 40
    remote = Mock(
        side_effect=[
            branch,
            sha,
            f"{sha}\trefs/heads/main",
            branch,
            "b" * 40,
            f"{sha}\trefs/heads/main",
        ]
    )
    monkeypatch.setattr(deploy, "run", remote)
    assert deploy.head() == sha
    assert remote.call_args.args[-1] == "refs/heads/main"
    with pytest.raises(RuntimeError, match="GitHub main"):
        deploy.head()


def test_worker_retries_immediately_after_publication(local, monkeypatch):
    sha = "a" * 40
    ref = deploy.IMAGE + "@sha256:" + "f" * 64
    deploy.run.side_effect = [
        subprocess.CalledProcessError(1, "docker"),
        "",
        json.dumps([ref]),
        sha,
    ]

    def wait(seconds):
        assert seconds == 5
        assert deploy.PENDING.exists()
        assert not deploy.stop.called
        with (deploy.ROOT / "deploy.lock").open("a") as stream:
            deploy.fcntl.flock(stream, deploy.fcntl.LOCK_EX | deploy.fcntl.LOCK_NB)

    sleep = Mock(side_effect=wait)
    monkeypatch.setattr(deploy.time, "sleep", sleep)
    deploy.main("--apply")
    sleep.assert_called_once_with(5)
    assert deploy.start.call_count == 1 and not deploy.PENDING.exists()
    deploy.main("--apply")
    assert deploy.start.call_count == 1
