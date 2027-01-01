"""Próby Chromium na bazie testowej pytest-django."""

import os
from pathlib import Path

import pytest
from django.contrib.auth.models import User
from playwright.sync_api import expect, sync_playwright

from timetable.models import ClassSession, Lecturer, Room, Semester, StudentGroup, Subject


@pytest.mark.django_db(transaction=True)
def test_browser(live_server, monkeypatch):
    # Playwright Sync uruchamia pętlę w wątku testu. Serwer ma osobne połączenie.
    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    password = "temporary-browser-pass"
    User.objects.create_superuser("operator", password=password)
    User.objects.create_user("student", password=password)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 920})
        other = browser.new_page(viewport={"width": 360, "height": 800})
        errors = []
        for tab, login in [(page, "operator"), (other, "student")]:
            tab.on("pageerror", lambda error: errors.append(str(error)))
            tab.set_default_timeout(5000)
            tab.goto(live_server.url + "/login/")
            tab.fill("[name=username]", login)
            tab.fill("[name=password]", password)
            tab.click("main button")
            tab.wait_for_url(live_server.url + "/")
        expect(other.locator("main")).to_contain_text("Plan nie jest jeszcze dostępny")
        page.click("text=Dodaj pierwszy semestr")
        page.fill("main [name=name]", "Zimowy 2026/27")
        page.fill("[name=start_date]", "2026-10-01")
        page.fill("[name=end_date]", "2027-02-01")
        page.click("main button")
        page.wait_for_url("**/manage/semesters/")
        term = Semester.objects.get()
        summer = Semester.objects.create(
            name="Letni 2027", start_date="2027-03-01", end_date="2027-06-30"
        )
        page.click(".sub a:text-is('Sale')")
        page.fill("tbody input", "B-204")
        page.keyboard.press("Escape")
        expect(page.locator("tbody input").first).to_have_value("")
        page.locator("tbody input").first.fill("B-204")
        page.locator("tbody input").nth(1).fill("B-204")
        page.click("#grid .btn-primary")
        expect(page.locator("#grid [role=status]")).to_contain_text("Nie zapisano")
        page.locator("tbody input").nth(1).fill("A-101")
        page.click("#grid .btn-primary")
        expect(page.locator("tr[data-id]")).to_have_count(2)
        room = Room.objects.get(name="B-204")
        group = StudentGroup.objects.create(name="INF 2A")
        teacher = Lecturer.objects.create(
            first_name="Anna", last_name="Nowak", email="a@example.org"
        )
        for day, start, name in [
            (1, 9, "Bazy danych"),
            (2, 11, "Algorytmy"),
            (3, 8, "Analiza"),
            (4, 10, "Sieci"),
            (5, 9, "Fizyka"),
            (1, 13, "Statystyka"),
            (3, 12, "Logika"),
            (4, 14, "Grafika"),
            (2, 15, "Systemy"),
            (5, 13, "Projekt"),
            (2, 11, "Algebra"),
        ]:
            parallel = name == "Algebra"
            ClassSession.objects.create(
                semester=term,
                subject=Subject.objects.create(name=name),
                lecturer=Lecturer.objects.create(
                    first_name="Jan", last_name="Lis", email="b@example.org"
                )
                if parallel
                else teacher,
                room=Room.objects.get(name="A-101") if parallel else room,
                group=StudentGroup.objects.create(name="INF 2B") if parallel else group,
                weekday=day,
                start_time=f"{start:02}:00",
                end_time=f"{start + 1:02}:30",
            )
        for tab, width in [(page, 1280), (other, 360)]:
            tab.goto(live_server.url + f"/?semester={term.pk}")
            expect(tab.locator(".lesson")).to_have_count(11)
            assert tab.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if os.environ.get("SCREENSHOTS"):
                tab.screenshot(path=Path("docs/screenshots") / f"plan-{width}.png", full_page=True)
        page.locator("#theme").press("Enter")
        expect(page.locator("html")).to_have_attribute("data-bs-theme", "dark")
        page.reload()
        expect(page.locator("#theme")).to_have_attribute("aria-pressed", "true")
        expect(other.locator("#theme")).to_have_attribute("aria-pressed", "false")
        if os.environ.get("SCREENSHOTS"):
            page.screenshot(path="docs/screenshots/plan-dark.png", full_page=True)
        page.click("#theme")
        expect(page.locator("html")).to_have_attribute("data-bs-theme", "light")
        other.emulate_media(color_scheme="dark")
        other.reload()
        expect(other.locator("#theme")).to_have_attribute("aria-pressed", "true")
        other.click("#theme")
        other.select_option("#term select", str(summer.pk))
        expect(other.locator(".lesson")).to_have_count(0)
        expect(page.locator("#term select")).to_have_value(str(term.pk))
        assert other.goto(live_server.url + "/manage/").status == 403
        other.go_back()
        other.click(".identity button")
        expect(other.locator(".login")).to_be_visible()
        page.locator(".lesson").first.press("Enter")
        page.click("dialog a:text-is('Edytuj')")
        expect(page.locator("#modal [type=submit]")).to_be_enabled()
        page.keyboard.press("Escape")
        expect(page.locator(".lesson").first).to_be_focused()
        page.click("#add")
        page.select_option("#id_weekday", "1")
        page.fill("#id_start_time", "09:15")
        page.fill("#id_end_time", "10:45")
        page.select_option("#id_lecturer", str(teacher.pk))
        expect(page.locator("#modal [data-error=lecturer]")).to_contain_text("ma już zajęcia")
        expect(page.locator("#modal [type=submit]")).to_be_disabled()
        if os.environ.get("SCREENSHOTS"):
            page.screenshot(path="docs/screenshots/validation.png")
        page.select_option("#id_weekday", "6")
        expect(page.locator("#feedback")).to_contain_text("Brak kolizji")
        page.select_option("#id_room", str(room.pk))
        page.select_option("#id_group", str(group.pk))
        page.select_option("#id_subject", index=1)
        page.click("#modal [type=submit]")
        expect(page.locator(".lesson")).to_have_count(12)
        day = page.locator('[data-day="6"]')
        day.click(position={"x": 30, "y": 180})
        expect(page.locator("#id_start_time")).to_have_value("11:00")
        expect(page.locator("#id_end_time")).to_have_value("12:30")
        expect(page.locator(".selection")).to_be_visible()
        page.keyboard.press("Escape")
        day.scroll_into_view_if_needed()
        box = day.bounding_box()
        page.mouse.move(box["x"] + 30, box["y"] + 240)
        page.mouse.down()
        page.mouse.move(box["x"] + 30, box["y"] + 360, steps=6)
        page.mouse.up()
        expect(page.locator("#id_start_time")).to_have_value("12:00")
        expect(page.locator("#id_end_time")).to_have_value("14:00")
        page.keyboard.press("Escape")
        expect(page.locator(".selection")).to_have_count(0)
        page.click("text=Zarządzanie")
        page.click(".sub a:text-is('Konta')")
        page.click("text=Dodaj konto")
        page.fill("#id_username", "planner")
        page.select_option("#id_role", "staff")
        page.fill("#id_password1", password)
        page.fill("#id_password2", password)
        page.click("main button")
        expect(page.locator("tbody")).to_contain_text("planner")
        other.goto(live_server.url + "/login/")
        other.fill("[name=username]", "planner")
        other.fill("[name=password]", password)
        other.click("main button")
        expect(other.locator("#add")).to_be_visible()
        for tab in (page, other):
            tab.goto(live_server.url + "/manage/rooms/")
            tab.locator("tbody input").first.fill("C-10" if tab == page else "C-20")
        if os.environ.get("SCREENSHOTS"):
            page.screenshot(path="docs/screenshots/management.png")
        page.click("#grid .btn-primary")
        expect(page.locator("#grid [role=status]")).to_contain_text("Zapisano")
        other.click("#grid .btn-primary")
        expect(other.locator("tbody")).to_contain_text("C-10")
        expect(other.locator("tbody input").first).to_have_value("C-20")
        other.click("text=Porównałem")
        other.click("#grid .btn-primary")
        expect(other.locator("#grid [role=status]")).to_contain_text("Zapisano")
        assert not errors
        browser.close()
