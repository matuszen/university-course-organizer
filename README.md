# University Course Organizer

Aplikacja z interfejsem i API do zarządzania tygodniowym planem zajęć uczelni. System obsługuje
semestry, przedmioty, prowadzących, sale i grupy oraz kontroluje kolizje terminów
przy tworzeniu i aktualizacji planu.

**Stos technologiczny** - Python 3.12, Django 5.2, Django REST Framework, SQLite,
Gunicorn. Zależności są zarządzane przez uv i zapisane w `uv.lock`.

## Środowisko lokalne

Wymagane są Python 3.12 i uv. Polecenia wykonuje się z katalogu repozytorium.

```sh
uv sync --locked
uv run python manage.py migrate
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

API jest dostępne pod `http://127.0.0.1:8000/api/v1/`. Konto utworzone przez
`createsuperuser` ma uprawnienia do zapisu. Uwierzytelnianie, zasoby i formaty
żądań opisuje [kontrakt API](docs/api.md).

## Konfiguracja

Konfiguracja jest odczytywana ze zmiennych środowiskowych procesu.
`.env.example` zawiera wzór ustawień. Lokalne narzędzie uruchomieniowe musi
załadować plik `.env` do środowiska, a Docker przyjmuje go przez `--env-file`.

| Zmienna | Wartość domyślna | Znaczenie |
| --- | --- | --- |
| `DJANGO_DEBUG` | `0` | `1` włącza tryb debugowania |
| `DJANGO_SECRET_KEY` | klucz deweloperski | własny losowy sekret środowiska |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1]` | dozwolone hosty, rozdzielone przecinkami |
| `DATABASE_PATH` | `db.sqlite3` | ścieżka bazy SQLite, w obrazie `/data/db.sqlite3` |

W środowisku wdrożeniowym wymagane są własny sekret, poprawna lista hostów,
terminacja HTTPS na reverse proxy oraz kopie zapasowe bazy.

## Dane początkowe

Skrypt [`timetable/sql/seed_demo.sql`](timetable/sql/seed_demo.sql) definiuje
zestaw demonstracyjny. Po wykonaniu migracji można go załadować poleceniem

```sh
uv run python manage.py seed_demo
```

Import działa w jednej transakcji i sprawdza kolizje przed zatwierdzeniem.
Ponowne uruchomienie pomija istniejące rekordy. Zestaw obejmuje semestr zimowy
2026/2027, 5 przedmiotów, 4 prowadzących, 5 sal, grupy ABiBD1–ABiBD3 i 12 terminów. Termin demonstracyjny przypada w poniedziałki 10:00-11:30 w sali 204.

## Uruchomienie w Dockerze

Obraz zawiera aplikację, zależności wykonawcze i Gunicorn. Podczas startu wykonuje
migracje, a następnie uruchamia serwer na porcie 8000. Baza jest zapisywana
w wolumenie `/data`. Ładowanie danych demonstracyjnych jest osobną operacją.

[Instrukcja obsługi kontenera](docs/kontener.md) obejmuje budowę i uruchomienie
obrazu, konfigurację, tworzenie kont, import danych, logi, restart oraz aktualizację
aplikacji z zachowaniem bazy.

## Kontrola jakości

```sh
uv run ruff check .
uv run ruff format --check .
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run pytest -q
```

Testy korzystają z osobnej bazy SQLite. Szczegóły zawierają
[instrukcja testów automatycznych](docs/testy-automatyczne.md)
i [scenariusze ręczne](docs/testy-reczne.md).

## Interfejs przeglądarkowy

Po aktualizacji wykonaj `uv run python manage.py migrate`, aby utworzyć tabelę sesji.
Strona główna `/` pokazuje plan z filtrami semestru, dnia, grupy i prowadzącego.
Adres z filtrami można skopiować i udostępnić. Widok `/rooms/available/` wyszukuje
wolne sale w wybranym terminie.

Na telefonie filtry można rozwinąć. Przełącznik Lista / Tydzień zmienia układ
wyników. Kliknięcie nazwy otwiera szczegóły i wyszukiwanie innych sal.
Bootstrap 5.3.8 i własne style są dostarczane lokalnie przez WhiteNoise.

Konto zwykłe i gość mają dostęp do odczytu. Administrator (`is_staff`) po
zalogowaniu pod `/login/` uzupełnia pięć kategorii w `/manage/`, a następnie
dodaje, edytuje i usuwa zajęcia. Pola godzin przyjmują format 24-godzinny
`HH:MM`. Sesja przeglądarki i token API to osobne sposoby uwierzytelniania.

`seed_demo` importuje tylko dane planu. Dawna grupa I2 staje się ABiBD1,
jeżeli nazwa jest wolna. Przed wdrożeniem usuń dostęp starego konta
demonstracyjnego i unieważnij jego token. Używaj odrębnego administratora.
Publiczne API ujawnia adresy e-mail prowadzących. Do prezentacji używaj
fikcyjnych danych. Uzgodnij zakres odczytu przed importem danych uczelni.

## Wdrożenie i odbiór

[Instrukcja GitHub Deploy na Mikrusie](docs/wdrozenie.md) opisuje profil
`DJANGO_ENV=production`, proxy, publikację według SHA, kopie i odzyskiwanie.
[Protokół odbioru](docs/odbior.md) zawiera wyniki prób i zrzuty widoków.
