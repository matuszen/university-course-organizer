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
    response = client.post(f"/classes/{second.pk}/edit/", payload)
    assert response.status_code == 200
    assert "kolizja" in response.content.decode().lower()
    second.refresh_from_db()
    assert second.start_time.hour == 12
    assert original.pk
    response = client.post(
        f"/classes/{second.pk}/edit/", {**payload, "start_time": "11:30", "end_time": "12:30"}
    )
    assert response.status_code == 302
    assert client.get(f"/classes/{second.pk}/delete/").status_code == 200
    assert ClassSession.objects.filter(pk=second.pk).exists()
    assert client.post(f"/classes/{second.pk}/delete/").status_code == 302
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
    assert "Brak semestrów" in response.content.decode()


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


def test_active_navigation_and_24_hour_fields():
    client = Client()
    plan = client.get("/").content.decode()
    rooms = client.get("/rooms/available/").content.decode()
    assert 'aria-current="page" href="/"' in plan
    assert 'aria-current="page" href="/rooms/available/"' in rooms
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
    target = client.post(url + "edit/" + query, payload).url
    assert f"semester={session.semester_id}" in target
    assert "weekday=1&group=1" in target and "next" not in target
    assert "weekday=1&group=1" in client.post(url + "delete/" + query).url


def test_window_only_validates_on_search(payload):
    query = {"semester": payload["semester"], "weekday": 2}
    client = Client()
    form = client.get("/rooms/available/", query).context["form"]
    assert not form.is_bound and form["weekday"].value() == "2"
    form = client.get("/rooms/available/", {**query, "search": 1}).context["form"]
    assert "start_time" in form.errors
