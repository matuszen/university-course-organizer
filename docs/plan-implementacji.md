# Plan implementacji Organizera zajęć

Aktualny [plan zmian](plan-organizera.md) obejmuje dostęp, wersjonowanie,
semestr, tygodniową siatkę, walidację, edycję tabel i odbiór. Stan wdrożenia
w kodzie opisują [specyfikacja](specyfikacja.md) i [kontrakt API](api.md).
Wyniki zawiera [protokół odbioru](odbior.md).

## Historia pierwszej wersji

Poniższy zapis dotyczy poprzedniej wersji. Do uruchomienia używaj README.


Punktem odniesienia są opis „System zarządzania planem zajęć z kontrolą kolizji
i dostępności sal” (Nowak_Zawodzinski.pdf), [specyfikacja](specyfikacja.md)
i kod z rewizji `8aab43d`. To stan sprzed implementacji. Wyniki opisuje [protokół odbioru](odbior.md).
Publiczny odczyt przyjmujemy zgodnie ze specyfikacją. PDF nie wymaga logowania
do przeglądania planu ani osobnego panelu studenta.

## Zgodność z założeniami

| Wymaganie | Stan i dowód | Co pozostaje |
| --- | --- | --- |
| Tygodniowy plan wybranego semestru | Działa. [Modele](../timetable/models.py) i [widok planu](../timetable/web.py) obsługują dni 1–7, semestr i godziny. | Poprawić edycję i powrót do filtrowanego planu. |
| Dodawanie, edycja, usuwanie i odczyt zajęć | Dostępne w HTML i [REST API](api.md). Usunięcie w HTML wymaga potwierdzenia przez POST. | Edycja ma błąd wartości początkowej semestru. |
| Przedmioty, prowadzący, sale, grupy i semestry | Pełny CRUD w [API](../timetable/views.py), ochrona używanych rekordów. | Dodać obsługę w UI, aby administrator mógł rozpocząć pracę na pustej bazie. To rozszerzenie wygody obsługi. |
| Filtry dnia, prowadzącego i grupy, lista i szczegóły | Filtry i lista działają. [Routing](../config/urls.py) udostępnia szczegóły tylko w API. | Dodać publiczny widok HTML pojedynczego terminu i odnośnik z listy. |
| Kolizje, walidacja i wolne sale | [Wspólna logika](../timetable/services.py) uwzględnia salę, grupę, prowadzącego, daty semestrów i granice godzin. [Testy API](../tests/test_api.py) obejmują równoległy zapis i cofnięcie zmian. | Zachować tę logikę we wszystkich nowych formularzach. Poprawić wejście do wyszukiwarki. |
| Administrator i zwykły użytkownik | Sesja w HTML, token w API. Zapis dla `is_staff`, odczyt także anonimowy. | Pokazać na odbiorze oba typy kont i odmowę zapisu. |
| Django, DRF, SQLite, szablony i Bootstrap | Zgodne. Bootstrap obecnie zależy od CDN. | Zapewnić lokalne style w obrazie. |
| Git i dwa osobne konta | `git shortlog -sn HEAD` pokazuje 14 commitów jednego autora. To nie rozstrzyga, kto ma dostęp do repozytorium. | Potwierdzić dostęp obu osób i udokumentować rzeczywisty wkład z osobnych kont, np. przez osobne PR-y. |

Poza MVP pozostają generator harmonogramu i integracje uczelniane. Wyjątki
kalendarzowe i tygodnie parzyste również można odłożyć. Do ukończenia projektu
nie trzeba zmieniać bazy ani frameworka.

## Wyniki weryfikacji

Ruff, formatowanie, `manage.py check` i kontrola migracji przeszły. Pytest
zaliczył 38 testów. GitHub Actions dla push tej rewizji zakończył się sukcesem.
[Workflow](../.github/workflows/ci.yml) obejmuje budowę, Trivy, próbny start
z pustą bazą i publikację do GHCR. Nie zawiera aktualizacji VPS.

Na bazie SQLite w pamięci po migracji i dawnym imporcie klient testowy Django wykazał:

- GET `/api/v1/classes/<id>/` zwraca 200, a GET `/classes/<id>/` zwraca 404 dla tego samego terminu.
- GET edycji jako administrator bez parametrów zwraca pole semestru z wartością
  `None`. W `web.edit` parametr `initial` nadpisuje wartość obiektu.
- GET `/rooms/available/?semester=<id>` od razu zgłasza brak dnia i obu godzin.
  Link z planu przekazuje filtry, a `web.rooms` traktuje każdy parametr jak wysłanie formularza.

Weryfikacja obejmowała kod i klienta Django. Pozostają testy w przeglądarce,
próba wdrożenia i kontrola konfiguracji panelu Mikrusa.

## Kolejność implementacji

### 1. Domknięcie funkcji z PDF-u i naprawy (4–6 h)

- Zacząć od testów regresji w [testach HTML](../tests/test_web.py).
  Ustawiać semestr z URL tylko przy tworzeniu. Przy edycji zachować semestr
  obiektu, również gdy URL zawiera inny identyfikator.
- Przekazywać do wyszukiwarki semestr i opcjonalnie dzień jako wartości początkowe.
  Walidować po użyciu „Sprawdź”. Zachować działanie bezpośrednich linków z godzinami.
- Dodać `/classes/<int:pk>/` z nazwą przedmiotu, dniem, godzinami, semestrem
  i zakresem dat, grupą, salą i prowadzącym. Udostępnić powrót do wyników,
  sprawdzenie innych sal na ten termin i akcje administracyjne dla personelu.
- Zachować dozwolone filtry po zapisie, anulowaniu i usunięciu. Budować lokalny
  adres z parametrów filtrów. Po przeniesieniu terminu wskazać docelowy semestr.

**Odbiór** — użytkownik otwiera szczegóły z filtrowanej listy i wraca do tych
samych wyników. Nieistniejący termin daje 404. Edycja bez zmian zachowuje semestr.
Pierwsze wejście do wolnych sal nie pokazuje błędów, błędny zakres po wysłaniu tak.

### 2. Ulepszenie UI i obsługa słowników (10–16 h)

- Na komputerze umieścić zwarte filtry nad planem i przełącznik „Lista / Tydzień”.
  Widok tygodnia grupuje terminy w kolumnach dni, równoległe zajęcia wyświetla
  osobno. Na telefonie domyślnie pokazać listę z nagłówkami dni i zwijanymi
  filtrami. Wyróżnić godziny i salę, dodać liczbę wyników i czytelne puste stany.
- Pokazywać w błędzie kolizji nazwę zasobu, godziny i link do kolidujących zajęć.
  Z wyniku wyszukiwania sal administrator może otworzyć formularz z uzupełnionym
  terminem i salą. Ponownie sprawdzić dostępność przy zapisie.
- Dodać sekcję „Zarządzanie” dla personelu z listami, formularzami i potwierdzaniem
  usunięcia pięciu typów danych. Użyć istniejących serializerów i `save_resource`
  w transakcji obejmującej walidację i zapis. Obsłużyć ochronę powiązań,
  blokady SQLite i cofnięcie kolizyjnej zmiany dat semestru.
- Dostarczać Bootstrap i własne style lokalnie przez Django staticfiles,
  WhiteNoise i `collectstatic` podczas budowy obrazu. Zaktualizować zależności,
  blokadę uv i Dockerfile. Sprawdzić działanie przy wyłączonym debugowaniu.

**Odbiór** — na szerokościach 360 i 1280 px da się przejść cały scenariusz
bez obciętych akcji, także klawiaturą, z widocznym fokusem i opisanymi błędami.
Administrator od pustej bazy tworzy plan bez konsoli i tokenu. Zwykłe konto
nie zapisze danych również po bezpośrednim POST. Test obejmuje równoległe
zajęcia różnych grup i dzień bez wyników.

### 3. Przygotowanie publicznego środowiska (3–5 h)

- Lokalny `manage.py check --deploy` zgłosił sześć ostrzeżeń. Dodać ochronę
  przed osadzaniem w ramkach, silny sekret wymagany w produkcji, bezpieczne
  ciasteczka sesji i CSRF, przekierowanie HTTPS i po sprawdzeniu TLS włączyć HSTS.
  Ustawić dokładny host, wyłączyć debugowanie i ufać nagłówkowi protokołu
  wyłącznie od proxy, które go nadpisuje. Powtórzyć kontrolę w profilu produkcji
  i udokumentować zabezpieczenia realizowane przez proxy.
- Rozdzielić dane demonstracyjne i tworzenie konta z przewidywalnym hasłem.
  Zablokować tworzenie takiego konta w produkcji. Zachować powtarzalność SQL,
  transakcję i ochronę istniejących danych. Utworzyć osobnego administratora.
- Ograniczyć częstotliwość prób logowania i wydawania tokenów. Publiczny
  serializer prowadzących zwraca adresy e-mail. Do prezentacji używać wyłącznie
  danych fikcyjnych. Przed użyciem prawdziwych danych uzgodnić zakres odczytu
  i przy zmianie API zaktualizować kontrakt oraz testy.
- Dodać `/healthz/` sprawdzające odczyt tabeli po migracji, ze statusem 200
  lub 503 bez szczegółów błędów. Rozszerzyć test obrazu o HTML, CSS i stan bazy.

**Odbiór** — logowanie, formularze CSRF i wylogowanie działają przez HTTPS,
brak sekretu blokuje start, konto demonstracyjne nie daje dostępu, niedostępna
baza powoduje negatywny wynik kontroli gotowości.

### 4. GitHub Deploy na Mikrusie (5–9 h)

Wzorzec z MarketSentinel opisują `docs/OPERATIONS.md`, sekcja „Mikrus GitHub
Deploy”, i `infra/deploy/deploy.sh` w tamtym repozytorium. Panel synchronizuje
`main` do osobnego katalogu i uruchamia skrypt. GitHub Actions działa niezależnie.
Pierwsze uruchomienie sprawdza konfigurację, kolejne stosują zmiany. Wynik
potwierdza się przez SHA, log i stan usługi. Aktualnego ustawienia panelu
MarketSentinel ani synchronizacji po ostatnim scaleniu nie potwierdzono.

**Adaptacja dla Organizera** — wykorzystać obraz z GHCR. Hook po push może
wykonać się przed publikacją obrazu. Wdrożenie ma czekać na zweryfikowaną
wersję bez blokowania panelu i bez pobierania `latest`.

1. Sprawdzić w panelu możliwość osobnej konfiguracji repozytorium, konto
   wykonawcze, domenę, wolny port lokalny, RAM i dysk obok MarketSentinel.
   Zachować istniejące wdrożenia. Przygotować odrębny checkout tylko do odczytu
   z GitHub w `/opt/uco-src`, sekrety w `/etc/uco/app.env`, dane w
   `/var/lib/uco/data` montowane jako `/data` dla UID 10001, osobny katalog kopii
   i osobną usługę. W razie prywatnego GHCR nadać dostęp tylko do pobierania.
2. Przygotować skrypt `infra/deploy/deploy.sh` z trybami `--check`, `--apply`
   i `--rollback`. Chronić `main` przeglądem i CI. Na VPS zainstalować
   sprawdzoną wersję skryptu poza checkoutem. Pierwsza synchronizacja ma
   wykonać tylko `--check` uprawnień, konfiguracji, Dockera, portu, miejsca
   i dostępu do rejestru. Nie wypisywać sekretów.
3. Po próbie ręcznej skonfigurować GitHub Deploy dla `matuszen/university-course-organizer`,
   gałąź `main`. Hook zapisuje atomowo oczekiwany SHA z checkoutu i uruchamia
   dedykowaną usługę systemd. Timer ponawia oczekujące wdrożenie przez ograniczony
   czas. Usługa pod blokadą `flock` pobiera
   `ghcr.io/matuszen/university-course-organizer:<SHA>`, zapisuje digest
   i przed zmianą sprawdza, czy SHA jest nadal aktualny. Brak obrazu po limicie
   kończy próbę błędem i pozostawia działającą wersję. Ponowienie tego samego
   działającego wydania nie restartuje kontenera.
4. Przed zmianą wstrzymać zapisy, wykonać spójną kopię SQLite przez mechanizm
   backup i sprawdzić integralność. Zachować poprzedni digest i powiązanie
   z kopią. Uruchomić jeden kontener na loopback za proxy HTTPS. Obecny
   entrypoint wykonuje migracje przy starcie, więc nie uruchamiać jednocześnie
   dwóch wersji na tej samej bazie. Zaplanować krótką przerwę techniczną.
5. Przed wznowieniem zapisów sprawdzić lokalnie z poprawnym nagłówkiem Host
   oraz przez HTTPS `/healthz/`, plan, CSS i `/api/v1/semesters/`. Zapisać
   SHA, digest i wynik w dzienniku. Przy błędzie zatrzymać kandydata i przywrócić
   poprzedni obraz z pasującą bazą. Po wznowieniu zapisów nie nadpisywać bazy
   automatycznie starszą kopią. Ustawić cykliczne kopie poza VPS i próbę odtworzenia.

**Odbiór** — sprawdzić push do gałęzi roboczej bez wdrożenia, scalenie na
`main` z opóźnioną publikacją obrazu, dwa szybkie scalenia i brak obrazu po
błędzie CI. Potwierdzić zgodność SHA i digestu na VPS, zachowanie danych
po restarcie i działanie pozostałych usług. Na kopii bazy wymusić nieudany
start po migracji i wykazać skuteczne odtworzenie.

### 5. Odbiór projektu (2–4 h)

- Ujednolicić [README](../README.md), specyfikację, [obsługę kontenera](kontener.md)
  i [scenariusze ręczne](testy-reczne.md). Usunąć ze specyfikacji zapowiedź
  frontendu jako przyszłego etapu. Opisać obsługę dwóch ról, wdrożenie i powrót
  do poprzedniego wydania.
- Wykonać pełny zestaw kontroli z README i próbę od czystej instalacji.
  Pokazać filtrowanie, szczegóły, odmowę zapisu dla studenta, trzy rodzaje
  kolizji, wolną salę, poprawny zapis, edycję i usunięcie. Dołączyć wyniki
  testów, zrzuty obu szerokości, linki do wkładu autorów i identyfikator wydania.

Łącznie **24–40 roboczogodzin** dla jednej osoby przy dostępnym VPS, działającym
Dockerze i gotowej domenie. To szacunek obejmujący rozszerzenia UI i wdrożenie,
bez oczekiwania na dostęp, DNS lub przeglądy. Etap 1 i potwierdzenie współpracy
mają pierwszeństwo przy odbiorze według PDF-u. Etapy 3–4 są wymagane przed
udostępnieniem aplikacji publicznie w proponowanym rozwiązaniu.
