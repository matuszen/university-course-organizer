# Odbiór Organizera

Rewizja funkcjonalna i wdrożeniowa [df19e6a](https://github.com/matuszen/university-course-organizer/commit/df19e6a).
Wydanie w GHCR identyfikuje pełny SHA z [udanego przebiegu publikacji na main](https://github.com/matuszen/university-course-organizer/actions/workflows/ci.yml?query=branch%3Amain+event%3Apush).

| Próba | Wynik lokalny |
| --- | --- |
| Ruff, formatowanie, Django, migracje | Kontrole przeszły |
| Pytest | 54 testy, w tym trzy rodzaje kolizji, równoległość, 403 dla studenta, blokada bazy i cofnięcie zmiany semestru |
| Chromium 360 i 1280 px | Nowa baza, migracje, import demo, widoczny fokus po Tab, filtrowanie, szczegóły i powrót, logowanie, dodanie sali, utworzenie zajęć z wolnej sali, edycja, usunięcie i wylogowanie bez poziomego przewijania |
| Django z HTTPS w kliencie testowym | Sesja, CSRF, formularz, wylogowanie i przekierowanie działają |
| Docker z poprzednim obrazem 8aab43d | Po symulowanej awarii za migracją wróciło 12 zajęć. Sprawdzono poprzedni obraz oraz ponowną migrację, restart, HTML, CSS, API i gotowość |
| Kontrola produkcji z HSTS 300 s | W005 i W021 dotyczą subdomen i preload. Decyzja po weryfikacji domeny |
| Kolejka Mikrusa | Symulacje opóźnienia, zmiany SHA, braku obrazu, odrzucenia innej gałęzi, ponowienia i rollbacku przeszły |

## Widoki

[Lista na telefonie, 360 px](screenshots/plan-360.png) ·
[Tydzień na komputerze, 1280 px](screenshots/plan-1280.png)

## Współpraca i środowisko

GitHub potwierdził dostęp kont [matuszen](https://github.com/matuszen/university-course-organizer/commits/main/?author=matuszen)
i [LukasZaw](https://github.com/matuszen/university-course-organizer/commits/main/?author=LukasZaw).
W chwili kontroli w historii main był widoczny wkład pierwszego konta.
Wkład drugiego autora wymaga odrębnej zmiany z jego konta.

Na Mikrusie potwierdzono synchronizację GitHub Deploy po zmianie main,
publiczne HTTPS, zgodność SHA i digestu z GHCR, logowanie i wylogowanie
oraz zachowanie planu po wymianie kontenera. Zaszyfrowaną kopię ze Strychu
odtworzono poza VPS. SQLite potwierdził integralność bazy, 12 zajęć
i jedno konto personelu. Szczegóły zawiera [instrukcja operatora](wdrozenie.md).
