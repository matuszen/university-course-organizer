from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from django.contrib.auth.models import User
from django.core.management import get_commands
from django.db import close_old_connections, connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.authtoken.models import Token

from timetable.models import AccountEvent, ClassSession, Lecturer, Room, Semester, StudentGroup
from timetable.serializers import ClassSessionSerializer
from timetable.services import validate_schedule

pytestmark = pytest.mark.django_db


def create(payload):
    serializer = ClassSessionSerializer(data=payload)
    serializer.is_valid(raise_exception=True)
    return serializer.save()


def test_empty_install_and_existing_data(client, staff):
    assert "seed_demo" not in get_commands()
    assert not Semester.objects.exists()
    assert not ClassSession.objects.exists()

    client.force_login(staff)
    assert "Dodaj pierwszy semestr" in client.get("/").content.decode()
    original = Room.objects.create(name="Pierwotna")
    client.get("/manage/rooms/")
    original.refresh_from_db()
    assert original.version == 1 and original.name == "Pierwotna"


def test_contacts(client, payload, staff):
    for user in [
        User.objects.create_user("reader"),
        staff,
        User.objects.create_superuser("root"),
    ]:
        client.force_authenticate(user)
        url = "/api/v1/lecturers/"
        for data in (
            client.get(url).data["results"][0],
            client.get(url + str(payload["lecturer"]) + "/").data,
        ):
            assert ("email" in data) == bool(user and user.is_staff)


def test_token_rotation_and_expiry(client, staff):
    def issue():
        return client.post(
            "/api/v1/auth/token/", {"username": staff.username, "password": "test-password"}
        ).data["token"]

    old = issue()
    new = issue()
    assert old != new
    for key, status in [(old, 401), (new, 200)]:
        client.credentials(HTTP_AUTHORIZATION=f"Token {key}")
        assert client.get("/api/v1/rooms/").status_code == status
    Token.objects.update(created=timezone.now() - timedelta(days=1))
    assert client.get("/api/v1/rooms/").status_code == 401


def test_management_access_and_revocation(client, staff):
    path = "/manage/accounts/"
    client.force_login(staff)
    assert client.get(path).status_code == 200
    root = User.objects.create_superuser("chief")
    for user in (root, staff):
        assert client.post(f"{path}{user.pk}/edit/", {}).status_code == 403
    secret = "Temporary-complex-572"
    body = dict(username="new-admin", role="staff", password1=secret, password2=secret)
    assert client.post(path + "new/", dict(body, password2="bad")).status_code == 200
    assert client.post(path + "new/", body).status_code == 302
    user = User.objects.get(username="new-admin")
    assert (
        user.is_staff and not user.is_superuser and not user.has_perm("timetable.manage_accounts")
    )
    assert secret not in client.get(path).content.decode()
    stale = Client()
    stale.force_login(user)
    Token.objects.create(user=user)
    url = f"{path}{user.pk}/edit/"
    data = dict(role="reader", confirm="on", version=0)
    assert client.post(url, data).status_code == 302
    assert not Token.objects.filter(user=user).exists()
    assert client.post(url, data).status_code == 409
    assert client.post(url, dict(data, version=1, active="on", role="staff")).status_code == 302
    assert stale.get("/manage/").status_code == 403
    assert stale.get("/manage/").status_code == 302
    assert AccountEvent.objects.filter(success=True).count() == 3
    assert AccountEvent.objects.filter(success=False).count() == 4
    stale.force_login(user)
    Token.objects.create(user=user)
    assert (
        client.post(
            f"{path}{user.pk}/password/",
            dict(version=2, new_password1=secret + "x", new_password2=secret + "x"),
        ).status_code
        == 302
    )
    assert stale.get("/manage/").status_code == 302
    assert not Token.objects.filter(user=user).exists()


def test_session_and_csrf_change(staff):
    client = Client(enforce_csrf_checks=True)

    def login(user):
        client.get("/login/")
        assert (
            client.post(
                "/login/",
                dict(username=user.username, password="test-password"),
                HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value,
            ).status_code
            == 302
        )

    login(staff)
    old = client.cookies["csrftoken"].value
    login(User.objects.create_user("second", password="test-password", is_staff=True))
    for url in ("/manage/rooms/", "/classes/validate/", "/classes/new/"):
        assert client.post(url, {}, HTTP_X_CSRFTOKEN=old).status_code == 403


def test_version_and_filter(admin, payload):
    pk = create(payload).pk
    url = f"/api/v1/classes/{pk}/"
    assert admin.patch(url, {"version": 1, "weekday": 3}).status_code == 200
    for result in (admin.delete(url), admin.patch(url, {"version": 1, "weekday": 4})):
        assert result.status_code == 409
        assert result.data["current"]["weekday"] == 3
    assert (
        admin.get("/api/v1/classes/", {"room": Room.objects.create(name="B").pk}).data["count"] == 0
    )


def test_partial_validation_and_boundaries(staff, client, payload):
    item = create(payload)
    url = "/classes/validate/"
    args = {k: payload[k] for k in ("semester", "weekday", "start_time", "end_time", "lecturer")}
    client.force_login(User.objects.create_user("guest"))
    assert client.post(url, args).status_code == 403
    client.force_login(staff)

    def errors(**changes):
        return client.post(url, dict(args, **changes)).json()["errors"]

    assert "poniedziałek" in errors()["lecturer"][0]
    assert not errors(editing=item.pk)
    assert not errors(weekday=2)
    assert not errors(start_time="11:30", end_time="12:30")
    other = Semester.objects.create(name="Inny", start_date="2027-01-30", end_date="2027-02-01")
    assert "lecturer" in errors(semester=other.pk)
    assert ClassSession.objects.count() == 1


def test_semester_preference_and_filters(client, payload, staff):
    item = create(payload)
    other = Semester.objects.create(
        name="Późniejszy", start_date="2030-01-01", end_date="2030-03-01"
    )
    create(dict(payload, semester=other.pk))
    client.force_login(staff)
    client.get("/", {"semester": other.pk, "room": item.room_id})
    client.logout()
    client.force_login(staff)
    for invalid in ("", "bad", "999999"):
        ctx = client.get("/", {"semester": invalid}).context
        assert ctx["week"] and ctx["term"] == other
        assert len(ctx["sessions"]) == 1 and ctx["sessions"][0].semester == other
        assert ctx["form"].cleaned_data["room"] == item.room


def test_batch_atomic_swap_protection(client, staff, payload):
    create(payload)
    client.force_login(staff)

    def save(*rows):
        return client.post("/manage/rooms/", list(rows), content_type="application/json")

    a = dict(id=payload["room"], name="B", version=1)
    b = dict(id=Room.objects.create(name="B").pk, name="204", version=1)
    assert save(a, b).status_code == 200
    assert save(a).status_code == 409
    assert save(dict(b, version=2, name="C"), dict(a, version=2, delete=True)).status_code == 409
    assert save(dict(b, version=2, name="C"), dict(name="C")).status_code == 400
    assert set(Room.objects.values_list("name", flat=True)) == {"B", "204"}
    assert save(*[{"name": str(i)} for i in range(51)]).status_code == 400


@pytest.mark.parametrize("size", [10, 100])
def test_query_budget(payload, size):
    for i in range(size):
        create(
            dict(
                payload,
                room=Room.objects.create(name=str(i)).pk,
                lecturer=Lecturer.objects.create(
                    first_name="A", last_name="B", email=f"x{i}@example.org"
                ).pk,
                group=StudentGroup.objects.create(name=str(i)).pk,
            )
        )
    with CaptureQueriesContext(connection) as queries:
        validate_schedule()
    assert len(queries) == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_grid_edit(staff):
    room = Room.objects.create(name="A")
    barrier = Barrier(2)

    def write(user):
        close_old_connections()
        try:
            session = Client()
            session.force_login(user)
            barrier.wait(timeout=10)
            return session.post(
                "/manage/rooms/",
                [dict(id=room.pk, name=user.username, version=1)],
                content_type="application/json",
            ).status_code
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(
            pool.map(write, [staff, User.objects.create_user("another", is_staff=True)])
        ) == [200, 409]
    room.refresh_from_db()
    assert room.version == 2


def test_html_version_conflict_and_retry(client, staff, payload):
    client.force_login(staff)
    item = create(payload)
    path = f"/classes/{item.pk}/edit/"
    assert client.post(path, dict(payload, version=1, weekday=2)).status_code == 302
    response = client.post(path, dict(payload, version=1, weekday=3))
    assert response.status_code == 409
    assert response.context["current"]["weekday"] == 2
    assert response.context["form"]["weekday"].value() == "3"
    assert client.post(path, dict(payload, version=2, weekday=3)).status_code == 302
    item.refresh_from_db()
    assert item.weekday == 3 and item.version == 3


def test_token_self_service_and_access_boundaries(client, staff):
    token = Token.objects.create(user=staff)
    client.force_login(staff)
    assert client.post("/manage/tokens/", {"revoke": "legacy"}).status_code == 302
    assert not Token.objects.filter(pk=token.pk).exists()


def test_session_and_login_lock(client, payload):
    from unittest.mock import patch

    from django.contrib.sessions.backends.base import UpdateError
    from django.db import OperationalError

    with patch("timetable.guard.attempts_remaining", side_effect=OperationalError("locked")):
        assert client.post("/login/").status_code == 503
    user = User.objects.create_user("locked", password="test-password")
    client.force_login(user)
    with patch("django.contrib.sessions.backends.db.SessionStore.save", side_effect=UpdateError):
        assert (
            client.post(
                "/login/", {"username": user.username, "password": "test-password"}
            ).status_code
            == 503
        )


def test_final_dates_batch(client, staff, payload):
    create(payload)
    second = Semester.objects.create(name="Drugi", start_date="2027-03-01", end_date="2027-06-30")
    create(dict(payload, semester=second.pk))
    client.force_login(staff)

    def save(rows):
        return client.post("/manage/semesters/", rows, content_type="application/json")

    first = dict(
        id=payload["semester"],
        name="Pierwszy",
        version=1,
        start_date="2027-03-01",
        end_date="2027-05-01",
    )
    assert save([first]).status_code == 409
    other = dict(
        id=second.pk, name="Drugi", version=1, start_date="2027-01-01", end_date="2027-02-01"
    )
    assert save([first, other]).status_code == 200
    validate_schedule()


@pytest.mark.django_db(transaction=True)
def test_migration_preserves_existing_schedule():
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(connection)
    before = [("timetable", "0002_loginwindow")]
    after = executor.loader.graph.leaf_nodes()
    executor.migrate(before)
    try:
        apps = executor.loader.project_state(before).apps

        def add(model, **kwargs):
            return apps.get_model("timetable", model).objects.create(**kwargs)

        item = add(
            "ClassSession",
            semester=add("Semester", name="S", start_date="2027-01-01", end_date="2027-02-01"),
            subject=add("Subject", name="P"),
            lecturer=add("Lecturer", first_name="A", last_name="B", email="x@example.org"),
            group=add("StudentGroup", name="G"),
            room=add("Room", name="R"),
            weekday=3,
            start_time="07:15",
            end_time="08:30",
        )
        old = type(item).objects.values().get(pk=item.pk)
    finally:
        MigrationExecutor(connection).migrate(after)
    assert ClassSession.objects.values().get(pk=item.pk) == dict(old, version=1)
    validate_schedule()


def test_named_keys(client, staff, payload):
    from timetable.models import ApiKey

    url = "/manage/tokens/"
    client.force_login(staff)

    def issue(scope, days=1):
        expires = timezone.localtime() + timedelta(days=days)
        return client.post(
            url, dict(scope=scope, name="Integracja", expires=expires.strftime("%Y-%m-%dT%H:%M"))
        )

    assert issue("read", -1).context["form"].errors["expires"]
    read = issue("read").context["secret"]
    write = issue("write").context["secret"]
    assert read not in client.get(url).content.decode()
    key = ApiKey.objects.get(digest=ApiKey.hash_key(read))
    api = type(client)()
    api.credentials(HTTP_AUTHORIZATION=f"Token {read}")
    assert api.get("/api/v1/classes/").status_code == 200
    assert api.post("/api/v1/classes/", payload).status_code == 403
    client.force_login(User.objects.create_user("other", is_staff=True))
    assert client.post(url, {"revoke": key.pk}).status_code == 404
    client.force_login(staff)
    assert client.post(url, {"revoke": key.pk}).status_code == 302
    assert api.get("/api/v1/classes/").status_code == 401
    api.credentials(HTTP_AUTHORIZATION=f"Token {write}")
    assert api.post("/api/v1/classes/", payload).status_code == 201
    ApiKey.objects.update(expires=timezone.now())
    assert api.get("/api/v1/classes/").status_code == 401
    issue("write")
    staff.is_staff = False
    staff.save()
    assert not ApiKey.objects.filter(revoked=None).exists()


def test_peer_delete_and_activity(client, staff, payload):
    client.force_login(staff)
    peer = User.objects.create_user("second", is_staff=True)
    url = f"/manage/accounts/{peer.pk}/"
    assert (
        client.post(url + "edit/", dict(role="reader", active="on", version=0)).status_code == 302
    )
    assert client.get(url + "delete/").status_code == 200
    assert client.post(url + "delete/", {"version": 0}).status_code == 409
    assert client.post(url + "delete/", {"version": 1}).status_code == 302
    assert not User.objects.filter(pk=peer.pk).exists()
    assert client.post(f"/manage/accounts/{staff.pk}/delete/", {"version": 0}).status_code == 403
    assert client.post("/classes/new/", payload).status_code == 302
    pk = ClassSession.objects.get().pk
    assert (
        client.post(f"/classes/{pk}/edit/", dict(payload, version=1, weekday=2)).status_code == 302
    )
    assert client.post(f"/classes/{pk}/delete/", {"version": 2}).status_code == 302
    body = client.get("/manage/activity/").content.decode()
    for word in (
        "SQLite",
        "Logowanie",
        "Dodano",
        "Edytowano",
        "Usunięto",
        "Bazy danych",
        "second",
        "admin",
    ):
        assert word in body
    client.force_login(User.objects.create_user("viewer"))
    for kind in ("activity", "tokens", "accounts"):
        assert client.get(f"/manage/{kind}/").status_code == 403
