from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError
from django.test import Client

pytestmark = pytest.mark.django_db


def test_readiness_and_maintenance(settings, tmp_path):
    client = Client()
    settings.MAINTENANCE_FILE = tmp_path / "pause"
    settings.MAINTENANCE_FILE.touch()
    assert client.post("/classes/new/").status_code == 503
    assert client.get("/healthz/").status_code == 200
    with patch("timetable.guard.Semester.objects.exists", side_effect=OperationalError("private")):
        result = client.get("/healthz/")
        assert result.status_code == 503 and b"private" not in result.content


def test_shared_rate_limit():
    client = Client()
    for _ in range(10):
        assert client.post("/login/").status_code == 200
    for url in ("/login/", "/api/v1/auth/token/"):
        assert client.post(url, HTTP_X_REAL_IP="192.0.2.1").status_code == 429
    assert client.post("/login/", REMOTE_ADDR="192.0.2.2").status_code == 200


def test_legacy_account(settings, django_user_model):
    settings.PRODUCTION = True
    django_user_model.objects.create_user("admin", password="admin", is_staff=True)
    with pytest.raises(CommandError):
        call_command("check_accounts")


def test_https_csrf(settings, staff):
    settings.SESSION_COOKIE_SECURE = settings.CSRF_COOKIE_SECURE = settings.SECURE_SSL_REDIRECT = (
        True
    )
    client = Client(enforce_csrf_checks=True)
    assert client.get("/").status_code == 301
    assert client.get("/login/", secure=True)["X-Frame-Options"] == "DENY"
    for path, body in [
        ("/login/", dict(username=staff.username, password="test-password")),
        ("/manage/rooms/new/", {"name": "301"}),
        ("/logout/", {}),
    ]:
        token = client.cookies["csrftoken"]
        assert token["secure"]
        assert (
            client.post(
                path,
                body,
                secure=True,
                HTTP_ORIGIN="https://testserver",
                HTTP_X_CSRFTOKEN=token.value,
            ).status_code
            == 302
        )
        if path == "/login/":
            assert client.cookies["sessionid"]["secure"]


def test_production_requires_secret_and_host():
    import os
    import secrets
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if not k.startswith("DJANGO_")}
    env.update(DJANGO_ENV="production", DJANGO_ALLOWED_HOSTS="example.org")

    def check():
        return subprocess.run([sys.executable, "manage.py", "check"], env=env, capture_output=True)

    assert b"DJANGO_SECRET_KEY" in check().stderr
    env.update(DJANGO_SECRET_KEY=secrets.token_hex(32), DJANGO_ALLOWED_HOSTS="*")
    assert b"exact production host" in check().stderr
    env.update(DJANGO_ALLOWED_HOSTS="example.org")
    assert check().returncode == 0
