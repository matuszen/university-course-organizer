import pytest
from django.test import Client

from timetable.models import ClassSession, Room
from timetable.serializers import ClassSessionSerializer

pytestmark = pytest.mark.django_db


def create_session(data):
    serializer = ClassSessionSerializer(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.save()


def test_public_plan_and_rooms(payload):
    session = create_session(payload)
    Room.objects.create(name="205")
    client = Client()
    response = client.get("/")
    assert response.status_code == 200
    assert "Bazy danych" in response.content.decode()
    response = client.get("/rooms/available/", payload)
    assert [room.name for room in response.context["rooms"]] == ["205"]
    assert not client.get("/", {"group": 999}).context["form"].is_valid()
    assert session.pk


def test_edit_collision_rolls_back(payload, staff):
    original = create_session(payload)
    second = create_session({**payload, "start_time": "12:00", "end_time": "13:00"})
    client = Client()
    client.force_login(staff)
    response = client.post(f"/classes/{second.pk}/edit/", {**payload, "version": 1})
    assert response.status_code == 409
    assert "kolizja" in response.content.decode().lower()
    second.refresh_from_db()
    assert second.start_time.hour == 12
    assert original.pk
    response = client.post(
        f"/classes/{second.pk}/edit/",
        {**payload, "version": 1, "start_time": "11:30", "end_time": "12:30"},
    )
    assert response.status_code == 302
    assert client.get(f"/classes/{second.pk}/delete/").status_code == 200
    assert ClassSession.objects.filter(pk=second.pk).exists()
    assert client.post(f"/classes/{second.pk}/delete/", {"version": 2}).status_code == 302
    assert not ClassSession.objects.filter(pk=second.pk).exists()


def test_permissions_and_csrf(payload, django_user_model, staff):
    client = Client(enforce_csrf_checks=True)
    assert client.get("/classes/new/").status_code == 302
    user = django_user_model.objects.create_user("reader", password="test-password")
    client.force_login(user)
    assert client.get("/classes/new/").status_code == 403
    client.force_login(staff)
    assert client.post("/classes/new/", payload).status_code == 403
    assert client.get("/logout/").status_code == 405


def test_empty_and_create(payload, staff):
    client = Client()
    assert "Brak zajęć" in client.get("/").content.decode()
    client.force_login(staff)
    assert client.post("/classes/new/", payload).status_code == 302
    assert ClassSession.objects.count() == 1


def test_empty_database():
    response = Client().get("/")
    assert response.status_code == 200
    assert "Plan nie jest jeszcze dostępny" in response.content.decode()


def test_invalid_window_and_login(payload, staff):
    client = Client()
    response = client.get("/rooms/available/", {**payload, "end_time": "09:00"})
    assert response.context["form"].errors["end_time"]
    assert response.context["rooms"] is None
    assert (
        client.post(
            "/login/", {"username": staff.username, "password": "test-password"}
        ).status_code
        == 302
    )
    assert client.get("/classes/new/").status_code == 200
    assert client.post("/logout/").status_code == 302
    assert client.get("/classes/new/").status_code == 302


def test_active_navigation_and_24_hour_fields(payload):
    client = Client()
    plan = client.get("/").content.decode()
    rooms = client.get("/rooms/available/").content.decode()
    assert 'aria-current="page" href="/?semester=1"' in plan
    assert 'aria-current="page" href="/rooms/available/?semester=1"' in rooms
    assert 'placeholder="HH:MM"' in rooms
    assert 'type="time"' not in rooms


def test_detail_and_filter_navigation(payload, staff):
    session = create_session(payload)
    client = Client()
    url = f"/classes/{session.pk}/"
    query = "?semester=999&weekday=1&group=1&next=https://example.org"
    response = client.get(url + query)
    assert response.status_code == 200
    assert "Bazy danych" in response.content.decode()
    assert "example.org" not in response.content.decode()
    assert client.get("/classes/999/").status_code == 404
    client.force_login(staff)
    for suffix in ("", query):
        form = client.get(url + "edit/" + suffix).context["form"]
        assert form["semester"].value() == session.semester_id
    target = client.post(url + "edit/" + query, {**payload, "version": 1}).url
    assert f"semester={session.semester_id}" in target
    assert "group=1" in target and "next" not in target
    assert "group=1" in client.post(url + "delete/" + query, {"version": 2}).url


def test_window_only_validates_on_search(payload):
    query = {"semester": payload["semester"], "weekday": 2}
    client = Client()
    form = client.get("/rooms/available/", query).context["form"]
    assert not form.is_bound and form["weekday"].value() == "2"
    form = client.get("/rooms/available/", {**query, "search": 1}).context["form"]
    assert "start_time" in form.errors


def test_manage_from_empty_database(staff, django_user_model):
    client = Client()
    client.force_login(staff)
    data = {
        "semesters": dict(name="Lato", start_date="2027-03-01", end_date="2027-06-30"),
        "subjects": {"name": "Analiza"},
        "rooms": {"name": "A1"},
        "groups": {"name": "G1"},
        "lecturers": dict(first_name="Anna", last_name="Kot", email="a@example.org"),
    }
    for kind, body in data.items():
        url = f"/manage/{kind}/"
        assert client.get(url).status_code == 200
        assert client.post(url + "new/", body).url.startswith(url)
        assert client.post(url + "1/edit/", {**body, "version": 1}).url.startswith(url)
        assert client.get(url + "1/delete/").status_code == 200
    payload = dict(
        semester=1,
        subject=1,
        room=1,
        group=1,
        lecturer=1,
        weekday=1,
        start_time="08:00",
        end_time="09:00",
    )
    assert client.post("/classes/new/", payload).status_code == 302
    assert "używany" in client.post("/manage/rooms/1/delete/", {"version": 2}).content.decode()
    client.force_login(django_user_model.objects.create_user("student"))
    assert client.post("/manage/rooms/new/", {"name": "B"}).status_code == 403
    assert client.post("/classes/new/", payload).status_code == 403
    assert Room.objects.count() == 1


def test_management_conflict(payload, staff):
    from timetable.models import Semester

    original = create_session(payload)
    other = Semester.objects.create(name="Lato", start_date="2027-03-01", end_date="2027-06-30")
    create_session({**payload, "semester": other.pk})
    client = Client()
    client.force_login(staff)
    response = client.post(
        f"/manage/semesters/{other.pk}/edit/",
        dict(version=1, name="Lato", start_date="2027-01-01", end_date="2027-06-30"),
    )
    assert "Sala 204" in response.content.decode()
    assert "/classes/" in response.content.decode()
    other.refresh_from_db()
    assert other.start_date.month == 3 and original.pk


def test_room_prefill_and_parallel_week(payload, staff):
    from timetable.models import Lecturer, StudentGroup

    create_session(payload)
    room = Room.objects.create(name="205")
    client = Client()
    client.force_login(staff)
    query = {**payload, "room": room.pk}
    assert "room=" in client.get("/rooms/available/", payload).content.decode()
    form = client.get("/classes/new/", query).context["form"]
    assert form["room"].value() == str(room.pk)
    create_session(
        {
            **query,
            "group": StudentGroup.objects.create(name="B").pk,
            "lecturer": Lecturer.objects.create(
                first_name="A", last_name="B", email="b@example.org"
            ).pk,
        }
    )
    assert client.get("/?view=week").content.decode().count('class="lesson"') == 2
    assert "Bazy danych" in client.get("/?view=week&weekday=2").content.decode()
    assert "kolizja" in client.post("/classes/new/", query).content.decode().lower()


def test_management_lock_and_delete(staff):
    from unittest.mock import patch

    from django.db import OperationalError

    client = Client()
    client.force_login(staff)
    url = "/manage/rooms/"
    with patch("timetable.web.save_resource", side_effect=OperationalError("database is locked")):
        response = client.post(url + "new/", {"name": "301"})
        assert "Baza jest zajęta" in response.content.decode()
    assert not Room.objects.exists()
    room = Room.objects.create(name="301")
    assert client.post(f"{url}{room.pk}/delete/", {"version": 1}).url == url
    assert not Room.objects.exists()


def test_cannot_move_to_another_semester(payload, staff):
    from timetable.models import Semester

    original = create_session(payload)
    other = Semester.objects.create(name="Lato", start_date="2027-03-01", end_date="2027-06-30")
    client = Client()
    client.force_login(staff)
    response = client.post(
        f"/classes/{original.pk}/edit/?semester=1&weekday=1&view=week",
        {**payload, "semester": other.pk, "version": 1},
    )
    assert "Semestr zmienił" in response.content.decode()
    original.refresh_from_db()
    assert original.semester_id == payload["semester"]
