# Organizer zajęć

Uczelniany plan zajęć z widokiem tygodnia, listą i [REST API](docs/api.md).
Po zalogowaniu możesz filtrować plan według grupy, prowadzącego i sali.
Administratorzy zarządzają kontami i układają plan. Przy zapisie aplikacja
sprawdza, czy sala, grupa lub prowadzący mają już zajęcia w danym terminie.

![Tygodniowy plan zajęć](docs/screenshots/plan.png)

## Wdrożenie

Potrzebujesz [compose.yaml](compose.yaml), pliku `.env` z domeną i sekretem
oraz lokalnego reverse proxy z HTTPS. Po [jednorazowej konfiguracji](docs/deploy.md)
ta sama komenda uruchamia aplikację i aktualizuje ją do najnowszego wydania.

```sh
docker compose up -d --wait
```

Compose pobiera obraz z GHCR. Kontener wykonuje migracje i uruchamia Gunicorn.
Baza SQLite pozostaje w wolumenie. Przed aktualizacją wykonaj
[kopię zapasową](docs/deploy.md#kopia-zapasowa).

## Uruchomienie lokalne

W katalogu projektu z Pythonem 3.12 i uv wykonaj poniższe polecenia.
Konto administratora utwórz tylko przy pierwszym uruchomieniu.

```sh
uv sync --locked
uv run python manage.py migrate
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

Otwórz [plan zajęć](http://127.0.0.1:8000/). Dodaj semestr, a w zakładce
„Zarządzanie” uzupełnij przedmioty, prowadzących, sale i grupy. Kliknij
wolne miejsce w planie, aby dodać zajęcia.

Django odczytuje zmienne środowiskowe procesu. Plik `.env` wczytuje Compose.
Lokalna baza to `db.sqlite3`. Ścieżkę możesz zmienić przez `DATABASE_PATH`.

## Kontrola jakości

```sh
uv run ruff check .
uv run ruff format --check .
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run pytest
```

## Licencja

[MIT](LICENSE)
