# Organizer zajęć

Aplikacja z interfejsem i API do zarządzania tygodniowym planem zajęć uczelni. System obsługuje
semestry, przedmioty, prowadzących, sale i grupy oraz kontroluje kolizje terminów
przy tworzeniu i aktualizacji planu.

Zakres przebudowy opisują [plan zmian interfejsu i kont](docs/plan-organizera.md)
oraz [audyt bezpieczeństwa i wydajności](docs/audyt-bezpieczenstwa.md).

**Stos technologiczny** - Python 3.12, Django 5.2, Django REST Framework, SQLite,
Gunicorn. Zależności są zarządzane przez uv i zapisane w `uv.lock`.

## Środowisko lokalne

Wymagane są Python 3.12 i uv. Polecenia wykonuje się z katalogu repozytorium.

```sh
uv sync --locked
uv run python manage.py migrate
uv run python manage.py createsuperuser --username admin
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

Po migracjach nowa baza ma pusty plan. Pierwszy superużytkownik tworzy
semestr i uzupełnia słowniki w zakładce Zarządzanie. Aktualizacja istniejącej
bazy zachowuje wpisy. Przed aktualizacją wykonaj kopię.

## Uruchomienie w Dockerze

Obraz zawiera aplikację, zależności wykonawcze i Gunicorn. Podczas startu wykonuje
migracje, a następnie uruchamia serwer na porcie 8000. Baza jest zapisywana
w wolumenie `/data`.

[Instrukcja obsługi kontenera](docs/kontener.md) obejmuje budowę i uruchomienie
obrazu, konfigurację, tworzenie kont, logi, restart oraz aktualizację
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

Przycisk z księżycem lub słońcem w nagłówku przełącza jasny i ciemny motyw.
Przy pierwszej wizycie strona używa ustawienia systemowego. Wybór zostaje
w profilu przeglądarki i obowiązuje także po wylogowaniu.

W nagłówku wybierz semestr. Plan otwiera tydzień, który można filtrować
po grupie, prowadzącym i sali lub przełączyć na listę. Kliknij zajęcia, aby
otworzyć szczegóły. Kliknięcie wolnego pola wybiera 90 minut, przeciągnięcie
zaznacza zakres co 15 minut w jednym dniu. W formularzu możesz zmienić czas
z dokładnością do minuty. Kolizje pojawiają się przy odpowiednich polach.

Plan wymaga logowania. Każdy administrator może zarządzać innymi kontami
poza superużytkownikami Django. W Zarządzaniu znajdziesz również własne tokeny
API oraz kartę „Stan i historia” z rozmiarem pliku SQLite, logami i zmianami.
Szczegóły zawiera [specyfikacja](docs/specyfikacja.md).

**Zmiana kontraktu API**. Odczyt i zapis wymagają tokenu. Aktualizacja i usunięcie
wymagają wersji rekordu. Wyszukiwanie wolnych sal pozostaje dostępne przez API.

## Wdrożenie i odbiór

[Instrukcja GitHub Deploy na Mikrusie](docs/wdrozenie.md) opisuje profil
`DJANGO_ENV=production`, proxy, publikację według SHA, kopie i odzyskiwanie.
[Protokół odbioru](docs/odbior.md) zawiera wyniki prób i zrzuty widoków.
