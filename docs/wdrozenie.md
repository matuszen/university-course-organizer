# Wdrożenie na Mikrusie

GitHub Actions publikuje obraz po testach, skanie Trivy i próbie uruchomienia.
GitHub Deploy synchronizuje wyłącznie `main` z repozytorium
`matuszen/university-course-organizer`. Oba procesy działają niezależnie.
Wymagaj PR i kontroli „Lint, migrations and tests” na main. Przed włączeniem
automatyzacji ustal osobę przeglądającą zmiany. Sprawdź konto wykonawcze panelu,
wolny port 18240 na loopback, RAM, miejsce na dysku i dostęp do GHCR.
Nie zmieniaj wpisu MarketSentinel ani konfiguracji n8n.

## Instalacja

Wymagane są Linux, systemd, Python od 3.10, Git, Docker, Nginx, restic, age, rsync i klient OpenSSH.
Przygotuj osobny checkout `/opt/uco-src` z dostępem GitHub tylko do odczytu.
Dla prywatnego pakietu użyj konta z prawem pobierania w GHCR.
Wykonaj jako root ze sprawdzonej wersji repozytorium. Instalacja skryptów
poza checkoutem wymaga powtórzenia przy ich zmianie.

```sh
install -d -m 700 /etc/uco /var/lib/uco /var/lib/uco/backups /usr/local/lib/uco
install -d -m 700 -o 10001 -g 10001 /var/lib/uco/data
install -m 700 infra/deploy/deploy.sh /usr/local/lib/uco/
install -m 600 infra/deploy/deploy.py infra/deploy/offsite.py /usr/local/lib/uco/
install -m 644 infra/deploy/uco-*.service infra/deploy/uco-*.timer /etc/systemd/system/
systemctl daemon-reload
```

Utwórz `/etc/uco/app.env` z właścicielem root i trybem 600. Wpisz po jednej
zmiennej na wiersz bez cudzysłowów. Wstaw faktyczny host i wynik
`openssl rand -hex 32` jako sekret. Nie zapisuj sekretów w Git ani panelu.

```dotenv
DJANGO_ENV=production
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=plan.example.org
DJANGO_SECRET_KEY=<wstaw-losowy-sekret>
DJANGO_TRUST_PROXY=1
DJANGO_HSTS_SECONDS=0
```

Skonfiguruj dedykowaną domenę i certyfikat. Dla lokalnej terminacji TLS
dołącz [strefy limitów](../infra/deploy/limits.conf) raz w bloku `http`, a następnie
wstaw [fragment Nginx](../infra/deploy/nginx.conf) do właściwego serwera
HTTPS. Na porcie HTTP przekierowuj do kanonicznego HTTPS. Odrzucaj obce
hosty. Przy terminacji TLS w panelu ogranicz ruch wejściowy do zaufanego
proxy i potwierdź nadpisywanie nagłówków protokołu oraz IP klienta na
każdym etapie. Fragment z `$scheme` zakłada TLS w samym Nginx.
Aplikacja ufa tym nagłówkom tylko przy `DJANGO_TRUST_PROXY=1`. Dostęp
do portu kontenera musi pozostać lokalny. Zweryfikuj `nginx -t` przed
przeładowaniem. Po weryfikacji TLS ustaw HSTS na 300 sekund, potem wydłuż
okres po kolejnej kontroli. Domyślna wartość w profilu produkcyjnym wynosi
300 s. Zero w przykładzie służy wyłącznie pierwszej próbie TLS. Monitoruj 429,
503, czas odpowiedzi i oczekiwania na SQLite. Limity na IP wynoszą 60 żądań/s
łącznie, 20/s dla podglądu i 100/min dla logowania, z krótkimi seriami.
Dostosuj je do liczby użytkowników za wspólnym adresem. Zmiany env wymagają odtworzenia kontenera
przy kolejnym wydaniu. Ostrzeżenia Django W005 i W021 pozostają świadomie
aktywne do decyzji właściciela domeny o subdomenach i preload.

## Pierwsze wydanie

Sprawdź, czy w panelu można skonfigurować osobną synchronizację gałęzi
`main` do `/opt/uco-src`. Pierwsza komenda panelu to wyłącznie
`/usr/local/lib/uco/deploy.sh --check`. Użytkownik wykonawczy musi mieć
uprawnienia do uruchomienia zainstalowanego skryptu jako root. Nie powierzaj
panelowi wykonywania dowolnego kodu z checkoutu jako root. Kontrola wymaga
już opublikowanego tagu SHA. Przed pierwszym wydaniem wyłącz konto demo
z wcześniejszych wersji, unieważnij jego token i wykonaj kopię istniejącej bazy.
Nowa instalacja zaczyna z pustym katalogiem danych.

Po udanej kontroli wykonaj próbę ręczną.

```sh
/usr/local/lib/uco/deploy.sh --enqueue
journalctl -u uco-deploy.service -n 50
cat /var/lib/uco/current
docker inspect -f '{{.Config.Image}}' uco-web
docker exec uco-web python manage.py check --deploy
docker exec -it uco-web python manage.py createsuperuser --username admin
```

Porównaj SHA z GitHub i digest z GHCR. Sprawdź logowanie, formularz
i wylogowanie po HTTPS. Włącz `systemctl enable --now uco-deploy.timer`
i zmień komendę panelu na `/usr/local/lib/uco/deploy.sh --enqueue`.
Hook atomowo aktualizuje oczekiwany SHA i uruchamia usługę bez oczekiwania.
Usługa od razu próbuje pobrać obraz. Po nieudanej próbie czeka pięć sekund
i sprawdza aktualne zgłoszenie ponownie. W czasie oczekiwania zwalnia
blokadę wdrożenia. Limit oczekiwania na publikację wynosi 30 minut.
Minutowy timer wznawia obsługę kolejki m.in. po restarcie VPS. Polecenie
`--apply` pod blokadą sprawdza etykietę rewizji, HEAD i kolejkę, a następnie
uruchamia obraz po digescie. Obecny kontener obsługuje ruch podczas
budowy, skanowania i pobierania obrazu. Po publikacji dolicz czas
transferu, kopii, migracji i sond. Ponowienie zdrowej wersji pomija restart.
Po błędzie CI lub przekroczeniu czasu sprawdź log i ponów `--enqueue`
po usunięciu przyczyny. Sprawdź także stan dotychczasowych usług VPS.

## Przerwa i odtworzenie

W czasie wymiany wersji plik `/var/lib/uco/data/maintenance` blokuje zapis.
Skrypt zatrzymuje jedyny kontener, kopiuje SQLite przez backup API, sprawdza
integralność i zapisuje poprzedni digest w `backups/<numer>/release.json`.
Po migracjach sprawdza lokalnie i po HTTPS plan, oba CSS, gotowość i listę
semestrów. Niepowodzenie przywraca poprzednią bazę i obraz w trakcie
przerwy. Przy przerwaniu procesu sprawdź dziennik, pliki `recovery` i
`data/maintenance`. Tylko przy nieprzerwanej blokadzie zapisów użyj
`/usr/local/lib/uco/deploy.sh --rollback`. Po otwarciu zapisów skrypt odmawia
nadpisania danych. Wtedy zatrzymaj automatyzację, wykonaj świeżą kopię,
przetestuj zgodność schematu na kopii i przygotuj wydanie naprawcze.
Odtworzenie starszej bazy wymaga osobnego uzgodnienia utraty lub przeniesienia
późniejszych zmian. Regularnie kontroluj miejsce i archiwizuj stare wydania.

## Kopie lokalne i poza VPS

Lokalny restic w `/var/lib/uco/restic` przechowuje SQLite i metadane wydania.
Ustaw `RESTIC_REPOSITORY`, `RESTIC_PASSWORD_FILE` i `RESTIC_CACHE_DIR` w
`/etc/uco/restic.env` (root, 600). Dla nowego repozytorium wykonaj `restic init`
w tym środowisku. Uruchom `systemctl start uco-backup.service` i sprawdź dziennik.
Włącz `systemctl enable --now uco-backup.timer`. Codziennie po 03:10 czasu
serwera usługa wykonuje kopię i test odtworzenia. Przechowuj hasło restic
także poza VPS i kontroluj zajętość dysku.

### Strych Mikrusa

Drugi timer `uco-offsite.timer` działa codziennie o 03:40 UTC. Po przestoju
nadrabia opuszczone wykonanie. Usługa pod blokadą wdrożenia kopiuje SQLite
przez backup API, konfigurację `app.env` oraz `current` z SHA i digestem.
Zwalnia blokadę przed kompresją i transferem. Archiwum zawiera sekrety
i dane użytkowników. Na Strych trafia wyłącznie zaszyfrowana paczka age
i pusty znacznik potwierdzenia.

1. Włącz Strych i skonfiguruj alias SSH z przypisanym kontem i zweryfikowanym
   kluczem hosta. Na obecnym VPS dostęp zapewnia alias `ms-strych`.
   Utwórz na Strychu osobny katalog `university-course-organizer` z prawami 700.
   Sprawdź wspólny limit miejsca z zapasem na co najmniej osiem pełnych kopii.
2. Na zaufanej maszynie poza VPS i repozytorium, w nowym katalogu 700,
   wykonaj `umask 077`, `age-keygen -o identity` oraz `age-keygen -y identity`.
   Zachowaj klucz prywatny w niezależnym bezpiecznym miejscu. Nie umieszczaj
   go na VPS ani Strychu. Do `/etc/uco/offsite.env` na VPS (root, 600)
   wstaw wyłącznie odbiorcę publicznego i parametry transferu.

```dotenv
UCO_RECIPIENT=<publiczny-odbiorca-age>
UCO_DESTINATION=ms-strych:university-course-organizer/
UCO_KEEP=7
```

3. Wykonaj `systemctl start uco-offsite.service` i sprawdź
   `journalctl -u uco-offsite.service -n 10`. Zapisz niezależnie nazwę z wpisu
   `Uploaded and verified`. Usługa pobiera paczkę z powrotem i porównuje
   SHA-256. Dopiero wtedy tworzy znacznik `.age.ok` i usuwa nadmiarowe
   potwierdzone generacje Organizera. Brak znacznika wymaga ręcznego
   wyjaśnienia. Błąd pobierania lub sumy blokuje rotację.
4. Po udanym odtworzeniu włącz `systemctl enable --now uco-offsite.timer`.
   Sprawdzaj `systemctl list-timers 'uco-*'` i dziennik. Brak udanej
   kopii przez ponad dobę wymaga sprawdzenia miejsca i połączenia oraz
   ponowienia usługi po usunięciu przyczyny.

### Odtwarzanie ze Strychu

Pobierz przez rsync po zweryfikowanym SSH plik z odpowiadającym mu znacznikiem
`.ok`. Porównaj nazwę z niezależnym zapisem z dziennika. Na maszynie
odzyskiwania z Pythonem 3.12 i age użyj bezwzględnych ścieżek do archiwum,
klucza i nowego katalogu poza repozytorium.

```sh
python3 -I infra/deploy/offsite.py restore "$ARCHIVE" "$IDENTITY" "$OUTPUT"
```

Narzędzie sprawdza sumę paczki, odszyfrowuje ją, weryfikuje manifest,
sumy plików, integralność SQLite, klucze obce i obecność tabel aplikacji.
Odmówi nadpisania istniejącego katalogu. Porównaj wydanie z GitHub i GHCR,
sprawdź plan na kopii bez ruchu publicznego. Przed przywróceniem na VPS
zatrzymaj wdrożenia i kontener, zabezpiecz najnowsze dane i uzgodnij
przeniesienie późniejszych zmian. Baza wymaga właściciela 10001, pliki
`current` i `app.env` właściciela root, wszystkie trybu 600.

## Proxy Mikrusa i obsługa kolejki

Dla dynamicznej subdomeny `<serwer>-<port>.mikrus.cloud` TLS kończy się
na proxy operatora. Nginx przyjmuje ruch na dedykowanym porcie IPv6 wyłącznie
z adresu proxy dopuszczonego w zaporze. Wymaga zgodnego hosta, przekierowuje
HTTP kodem 308, a do kontenera wysyła protokół HTTPS oraz adres klienta
z nadpisanego przez proxy nagłówka Cloudflare. Przed zmianą dostawcy
lub jego adresu ponownie sprawdź reguły i pochodzenie nagłówków. Po zmianie
reguł zapory zweryfikuj licznik wejść dla Organizera.

Sondy wysyłają nazwę aplikacji i adres projektu w User-Agent. Domyślne
żądania urllib mogą otrzymać od Cloudflare 403. Kontrola dostępności
portu pozwala ponownie wykorzystać adres po zamknięciu połączeń TCP.
Jeśli synchronizacja panelu zakończyła się sukcesem, sprawdź też
`git -C /opt/uco-src rev-parse HEAD`, `/var/lib/uco/current` oraz dziennik
usługi. Sam sukces hooka oznacza przyjęcie zgłoszenia do kolejki.

Panel Mikrusa pobiera pojedynczy commit bez lokalnej gałęzi (detached HEAD).
Skrypt dopuszcza ten stan i lokalne `main` po porównaniu SHA z aktualną
referencją `refs/heads/main` przez HTTPS na GitHubie. Wymaga to dostępu
do publicznego repozytorium z VPS. Inna gałąź lub niezgodny SHA blokuje
wdrożenie. W przypadku błędu sprawdź różnicę między `git -C /opt/uco-src
rev-parse HEAD` a `git ls-remote https://github.com/matuszen/university-course-organizer.git refs/heads/main`.
