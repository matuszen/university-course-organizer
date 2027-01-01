# Organizer zajęć — przegląd bezpieczeństwa i wydajności

Dokument bazowy sprzed zmian. Realizację i ograniczenia opisuje [odbiór](odbior.md).

Stan repozytorium `62f4713`. Przegląd obejmuje kod Django i DRF, ustawienia,
trasowanie, konfigurację kontenera, przykładowy Nginx, CI i testy lokalne.
Nie badano działającego serwera, faktycznego ruchu, konfiguracji TLS, danych
użytkowników ani aktualnego obrazu pod kątem znanych podatności. Nie określono
wymagań prawnych, docelowej liczby użytkowników ani umowy o poziomie usług.
Wynik nie potwierdza zgodności ze wszystkimi wymaganiami ani odporności na przeciążenie.

## Co sprawdzono

- `uv run pytest -q` — 61 zaliczonych testów. Wśród nich są kontrola uprawnień,
  CSRF, równoległa rezerwacja, wycofanie kolizji, limit logowań i tryb konserwacji.
- Na SQLite w pamięci, po migracjach, dwóch klientów testowych Django z osobnymi
  sesjami (`force_login`) dostało na `/manage/` odpowiednio 200 dla administratora
  i 403 dla użytkownika. Po wylogowaniu drugiego klienta wyniki to 200 i 302.
  To test izolacji sesji. Pełny przebieg logowania w przeglądarkach wymaga osobnego testu.
- Anonimowy odczyt listy prowadzących w tej bazie zwrócił pola
  `id`, `first_name`, `last_name` i `email`.
- Pomiar przez `CaptureQueriesContext` dla `validate_schedule()` po utworzeniu
  terminów w jednym semestrze, w tych samych godzinach, z rozłącznymi zasobami
  dał 11 zapytań dla 10 terminów i 101 dla 100. To pomiar liczby zapytań,
  z którego nie można wyznaczyć przepustowości serwera.
- `manage.py check --deploy` z profilem produkcyjnym, testowym hostem, losowym
  kluczem i domyślnym HSTS dał jedno ostrzeżenie `security.W004`.
  CI ustawia 300 sekund. Instrukcja wdrożenia zaczyna od zera do czasu sprawdzenia TLS.

## Priorytety

### 1. Przed udostępnieniem rzeczywistych danych

**Widoczność kontaktów.** Publiczny odczyt w `timetable/permissions.py` jest
zgodny z obecną specyfikacją. `LecturerSerializer` udostępnia też adres e-mail
na liście i w szczegółach. Brakuje uzasadnienia dla publikacji kontaktów.
Wydzielić reprezentację publiczną bez e-maila, zachować e-mail dla uprawnionych
administratorów, opisać zmianę kontraktu i sprawdzić oba zasoby dla każdej roli.
Przed publikacją potwierdzić zakres widoczności nazwisk i planów.

**Cykl życia dostępów.** `config/urls.py` korzysta ze standardowego wydawania
tokenów DRF. Brak w projekcie terminu wygaśnięcia i operacji odwołania przez UI.
Wylogowanie HTML dotyczy sesji. Przy zmianie roli, dezaktywacji lub resecie hasła
unieważniać tokeny i wcześniejsze sesje, również przed reaktywacją. Sprawdzić,
czy stare dostępy nie wracają po ponownym nadaniu uprawnień. Ograniczyć wydawanie
tokenów do potrzebnych kont i wprowadzić rotację. Dla panelu kont wymagać
osobnego uprawnienia, rejestrować wykonawcę, czas, obiekt i wynik bez sekretów.
Sprawdzić istniejące konta przed wdrożeniem. `check_accounts` obejmuje tylko
jeden historyczny wariant konta demonstracyjnego.

### 2. Przed dodaniem częstej walidacji i zapisu tabel

**Blokady i koszt zapytań.** W `timetable/views.py` transakcja zapisu obejmuje
cały przebieg DRF, w tym uwierzytelnienie i sprawdzenie uprawnień. SQLite
`IMMEDIATE` ma limit oczekiwania 20 s, a Dockerfile uruchamia dwa procesy
Gunicorn. Przenieść początek transakcji za kontrolę dostępu i odczyt żądania.
W transakcji ponownie pobierać stan rekordu, weryfikować wersję, uprawnienia
do zmiany, kolizje i zapis. Zachować test równoległych rezerwacji i odpowiedź
503 przy blokadzie. Objąć obsługą zajętej bazy także logowanie i zapis sesji.

W `timetable/services.py` każda zmiana semestru sprawdza cały plan, nawet
zmiana nazwy. Przy wielu równoległych terminach liczba porównań może rosnąć
kwadratowo. Pominąć kontrolę dat przy zmianie samej nazwy. Dla zmiany dat
sprawdzać raz końcowy stan zmienionych semestrów względem wszystkich
przecinających się zakresów. Grupować kandydatów według dnia i zasobu.
W `web.errors` zastąpić pobranie osobno dla każdej kolizji jednym zapytaniem.
Zachować wspólną semantykę dla sal, podglądu i zapisu.

**Ograniczenia ruchu.** `guard.py` współdzieli 10 prób na minutę na adres
dla logowania HTML i API, wliczając udane próby. To może utrudniać logowanie
z sieci uczelni. Każda próba dotyka bazy. Przykład Nginx nadpisuje nagłówki
proxy, ale nie definiuje limitów ruchu. Potwierdzić, że tylko proxy ma dostęp
do portu aplikacji. Dobrać limity żądań, rozmiaru danych i czasu obsługi dla
logowania, odczytów i walidacji. Uwzględnić wspólny adres uczelni. Monitorować
429, 503 i czas oczekiwania na bazę. API stronicuje wyniki po 100, HTML planu
i zarządzania pobiera całe zbiory. Stronicować tabele, ograniczyć rozmiar
paczki zapisu i mierzyć koszt renderowania pełnego tygodnia.

**Równoległa edycja.** Transakcja chroni spójność terminów, lecz formularze
nie wykrywają nieaktualnej wersji wiersza. Dodać wersję i kontrolę przy
aktualizacji oraz usuwaniu w HTML i API. Dwa zapisy z tej samej wersji mają
dać jeden sukces i jeden konflikt 409 z zachowaniem lokalnych poprawek.

### 3. Odbiór wdrożenia

- Zweryfikować HTTPS, ciasteczka Secure, przekierowanie i nagłówki na właściwym
  hoście. Po sprawdzeniu TLS włączyć HSTS według instrukcji. Sprawdzić wynik
  skanowania Trivy dla wydawanego obrazu, dodać okresową kontrolę zależności
  i przypiąć zewnętrzne akcje CI do zweryfikowanych rewizji.
- Na odizolowanej instancji z konfiguracją docelową przejść od dwóch sesji
  do spodziewanego szczytu i dwukrotności szczytu. Zmierzyć osobno odczyt
  tygodnia, wyszukiwanie sal, podgląd kolizji, zapis i zmianę dat semestru.
  Użyć danych tymczasowych bez informacji osobowych. Rejestrować p95, odsetek
  błędów, CPU, pamięć, blokady oraz czas powrotu do normy.
- Proponowane kryteria przy uzgodnionym szczycie to p95 do 500 ms dla podglądu
  i do 1 s dla odczytu planu, bez 5xx i utraconych zmian. Przy przeciążeniu
  oczekiwać kontrolowanej odmowy i zachowania spójności. Jeżeli po optymalizacji
  ograniczeniem pozostaną zapisy SQLite, ocenić PostgreSQL wraz z nową
  strategią blokowania zasobów i testami równoległości.
- Przed wydaniem sprawdzić przywrócenie kopii, działanie po migracji i powrót
  do poprzedniego wydania. Nie zapisywać haseł, tokenów ani treści formularzy
  w logach. Zweryfikować zasady retencji i dostęp do kopii.

## Punkty odniesienia

[Lista wdrożeniowa Django](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/),
[uwierzytelnianie DRF](https://www.django-rest-framework.org/api-guide/authentication/#tokenauthentication)
i [OWASP API4 — zużycie zasobów](https://owasp.org/API-Security/editions/2023/en/0xa4-unrestricted-resource-consumption/).
