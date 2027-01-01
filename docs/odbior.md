# Odbiór Organizera zajęć

## Prywatny plan i panel administratora

Lokalnie przeszły 74 testy pytest i scenariusz Chromium. Sprawdzono m.in.
obowiązek logowania, zakresy kluczy API, usuwanie kont, historię zajęć,
wybór 90 minut kliknięciem i zaznaczanie przedziału przeciągnięciem.
Zrzuty poniżej pochodzą z bazy testowej.

## Poprzedni odbiór przed wprowadzeniem prywatnego planu

| Próba | Wynik |
| --- | --- |
| Ruff, formatowanie, Django, kompletność migracji | Bez błędów |
| Pytest | 73 testy, w tym aktualizacja istniejącego planu, uprawnienia, unieważnienie dostępów, konkurencyjny zapis i atomowość zmian |
| Chromium, osobne konteksty, szerokości 360 i 1280 px | Pusta baza, dwa logowania, semestry, niezależne wylogowanie, Enter, Escape, równoległe bloki, walidacja, rezerwacja, tworzenie administratora oraz konflikt dwóch edycji sali z ponowieniem |
| Docker | Migracja z wersji 0002, symulowana awaria, odtworzenie i sprawdzenie poprzedniego obrazu, ponowna migracja i restart. Porównano z kopią tabele zajęć, semestrów oraz wpis kontrolny |
| Nginx | Oba fragmenty przeszły `nginx -t` w izolowanym kontenerze |
| Trivy 0.76.2 i pip-audit | Brak wykrytych HIGH/CRITICAL w lokalnym obrazie i znanych podatności w sprawdzonych zależnościach |
| Profil produkcyjny Django | HSTS 300 s. W005 i W021 pozostają do decyzji właściciela domeny po sprawdzeniu subdomen i warunków preload |

## Interfejs

[Tydzień na komputerze](screenshots/plan-1280.png) ·
[Ciemny motyw](screenshots/plan-dark.png) ·
[Tydzień na telefonie](screenshots/plan-360.png) ·
[Kolizja podczas wpisywania](screenshots/validation.png) ·
[Edycja sal](screenshots/management.png)

## Pomiary

Pełna walidacja 10 i 100 równoległych zajęć z rozłącznymi zasobami wymagała
po jednym zapytaniu SQL. W poprzednim pomiarze było to odpowiednio 11 i 101.

Lokalne p95 w milisekundach, 40 żądań na operację i poziom współbieżności.
Dwa procesy synchroniczne Gunicorna, profil produkcyjny, SQLite z 100 terminami,
loopback i nagłówek symulujący HTTPS za proxy. Odczyty i podgląd korzystały
z sesji. Zapis i zmiana dat korzystały z tokenów i osobnych rekordów.
Daty zmieniano w osobnych semestrach bez zajęć.

| Sesje | Tydzień | Sale | Podgląd | Zapis zajęć | Zmiana dat |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 21,6 | 8,3 | 4,5 | 17,7 | 16,9 |
| 4 | 42,6 | 13,8 | 8,2 | 43,2 | 42,4 |
| 8 | 80,3 | 29,4 | 15,4 | 72,2 | 61,9 |
| 2 po obciążeniu | 21,1 | 7,3 | 4,5 | 17,7 | 16,7 |

Wszystkie 800 odpowiedzi miało status 200. Walidacja końcowa przeszła.
Łączny czas CPU procesów potomnych wyniósł około 7 s, maksymalny RSS pojedynczego
procesu około 50 MiB. Nie wystąpiło przekroczenie czasu blokady. Nie mierzono
oddzielnie czasu oczekiwania na blokady. W pierwszej serii po powrocie do dwóch
sesji p95 wróciło do poziomu początkowego.

## Przed wydaniem

Testy nie ustalają pojemności VPS. Po uzgodnieniu ruchu szczytowego powtórz
pomiary na izolowanej instancji docelowej do dwukrotności szczytu, z rzeczywistym
proxy, obserwacją blokad, 429 i 503. Sprawdź certyfikat, przekierowanie, nagłówki,
dostęp do portu, konta, retencję kopii i dopuszczalny zakres publikacji nazwisk.
[Instrukcja operatora](wdrozenie.md) opisuje czynności wdrożeniowe.
Obecna próba nie obejmowała publikacji ani zmian na serwerze.

## Historyczny odbiór poprzedniej wersji

Rewizja funkcjonalna i wdrożeniowa [df19e6a](https://github.com/matuszen/university-course-organizer/commit/df19e6a).
Wydanie w GHCR identyfikuje pełny SHA z [udanego przebiegu publikacji na main](https://github.com/matuszen/university-course-organizer/actions/workflows/ci.yml?query=branch%3Amain+event%3Apush).

GitHub potwierdził dostęp kont [matuszen](https://github.com/matuszen/university-course-organizer/commits/main/?author=matuszen)
i [LukasZaw](https://github.com/matuszen/university-course-organizer/commits/main/?author=LukasZaw).
W chwili kontroli w historii main był widoczny wkład pierwszego konta.
Wkład drugiego autora wymaga odrębnej zmiany z jego konta.

Na Mikrusie potwierdzono synchronizację GitHub Deploy po zmianie main,
publiczne HTTPS, zgodność SHA i digestu z GHCR, logowanie i wylogowanie
oraz zachowanie planu po wymianie kontenera. Zaszyfrowaną kopię ze Strychu
odtworzono poza VPS. SQLite potwierdził integralność bazy, 12 zajęć
i jedno konto personelu. Szczegóły zawiera [instrukcja operatora](wdrozenie.md).
