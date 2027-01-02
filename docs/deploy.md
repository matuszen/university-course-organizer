# Wdrożenie

Na serwerze z Dockerem i wtyczką Compose utwórz osobny katalog, np. `/opt/uco`.
Skopiuj tam [compose.yaml](../compose.yaml). Wykonuj polecenia w tym samym
katalogu, ponieważ od jego nazwy zależy nazwa wolumenu z bazą.

## Pierwsze uruchomienie

Jeśli przenosisz istniejącą bazę, przed pierwszym startem wykonaj kroki
z sekcji [Odtwarzanie](#odtwarzanie). Pomiń tworzenie konta, jeśli masz już administratora.

Zastąp `plan.example.org` swoją domeną. Wygeneruj sekret tylko raz.
Przechowuj kopię `.env` poza serwerem w bezpiecznym miejscu.

```sh
(
  umask 077
  set -C
  printf 'DJANGO_ALLOWED_HOSTS=plan.example.org\nDJANGO_SECRET_KEY=%s\n' "$(openssl rand -hex 32)" > .env
)
docker compose up -d --wait
docker compose exec web python manage.py createsuperuser
```

## Domena i HTTPS

Kontener nasłuchuje na hoście pod `127.0.0.1:18240`. W lokalnym reverse proxy
skonfiguruj certyfikat, przekierowanie HTTP na HTTPS i obsługę wyłącznie
właściwej domeny. Przykład dla bloku `server` w Nginx kończącym TLS na VPS-ie.

```nginx
location / {
    client_max_body_size 256k;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_pass http://127.0.0.1:18240;
}
```

Aplikacja ufa nagłówkom protokołu i IP. Proxy musi je nadpisywać.
Nie wystawiaj portu kontenera bezpośrednio do internetu.
Jeśli TLS kończy się przed VPS-em, dopuść połączenia wyłącznie od zaufanego
proxy i przekaż oryginalny protokół oraz IP klienta z tego źródła.

Sprawdź `https://plan.example.org/healthz/` (oczekiwane `{"status":"ok"}`),
a następnie zaloguj się na stronie głównej. W razie problemów sprawdź
`docker compose ps` i `docker compose logs --tail=100 web`.

## Aktualizacja

Po wykonaniu kopii uruchom `docker compose up -d --wait`. Compose pobiera
`ghcr.io/matuszen/university-course-organizer:latest` i wymienia kontener,
jeśli obraz się zmienił. Podczas wymiany występuje krótka przerwa.
GitHub Actions publikuje obraz po testach i skanowaniu na gałęzi `main`.

Aby przypiąć wydanie, ustaw w `.env` zmienną
`UCO_IMAGE=ghcr.io/matuszen/university-course-organizer:SHA`, zastępując
`SHA` pełnym identyfikatorem opublikowanego commita. Przy cofnięciu migracji
użyj zgodnej kopii bazy i odpowiadającego jej obrazu.

Do sprawdzenia nieopublikowanych zmian w katalogu repozytorium z osobnym
`.env` i wolnym portem 18240 użyj lokalnego obrazu.

```sh
docker build -t uco:local .
UCO_IMAGE=uco:local docker compose up -d --pull never --wait
```

## Kopia zapasowa

Wolumen `data` przechowuje `/data/db.sqlite3`. Polecenie `docker compose down -v`
usuwa również bazę. Compose nie wykonuje automatycznych kopii. Poniższe
polecenia tworzą spójną kopię działającej bazy. Po udanym zakończeniu
przenieś ją do zabezpieczonego magazynu poza VPS-em.

```sh
umask 077
backup="uco-$(date +%Y%m%d-%H%M%S).sqlite3"
docker compose exec -T web python -c '
import shutil, sqlite3, sys, tempfile
with tempfile.TemporaryDirectory() as tmp:
    path = tmp + "/copy.sqlite3"
    sqlite3.connect("/data/db.sqlite3").backup(sqlite3.connect(path))
    with open(path, "rb") as copy:
        shutil.copyfileobj(copy, sys.stdout.buffer)
' > "$backup"
```

## Odtwarzanie

Zatrzymaj poprzednią usługę i wyłącz jej automatyczne wdrożenia. Przygotuj
nowy katalog z `compose.yaml`, zachowanym `.env` i kopią SQLite. Użyj nowej
nazwy katalogu, aby zachować poprzedni wolumen. Podaj nazwę swojej kopii.
Polecenie importu odmówi nadpisania istniejącego pliku bazy.

```sh
backup=moja-kopia.sqlite3
docker compose pull
docker compose run --rm -T --pull never --entrypoint sh web \
  -c 'set -C; cat > /data/db.sqlite3' < "$backup"
docker compose up -d --wait
```

Sprawdź logowanie i zawartość planu przed usunięciem poprzedniej instalacji.
