# Organizer zajęć — plan zmian

Dokument bazowy sprzed zmian. Realizację i ograniczenia opisuje [odbiór](odbior.md).

Propozycja dla wersji `62f4713`. Obecny stan opisuje [specyfikacja](specyfikacja.md).
Kolejność uwzględnia [audyt bezpieczeństwa i wydajności](audyt-bezpieczenstwa.md).
Zostają Django, szablony i lokalny Bootstrap. Do interakcji wystarczą niewielkie
moduły JavaScript, natywne okno dialogowe i tabela HTML z polami formularza.

## 1. Dane i dostęp

- Usunąć polecenie `seed_demo`, plik SQL i dotyczącą ich regułę w AGENTS.md.
  Import obecnie jest ręczny. Usunięcie go nie powinno kasować ani zmieniać
  żadnego rekordu z istniejącej bazy. Nowa instalacja po migracjach ma pusty plan.
  Pierwszy administrator powstaje przez `createsuperuser`. Dane potrzebne
  lokalnie wprowadzamy ręcznie przez panel, bez zestawu startowego w repo.
- Zastąpić `tests/test_demo.py` testami pustej instalacji i zachowania istniejących
  danych. Pozostawić izolowane dane testowe tworzone na czas testów.
  W `infra/deploy/rehearse.sh` zastąpić import i oczekiwanie 12 zajęć oraz
  jednego semestru porównaniem stanu przed aktualizacją i po odtworzeniu.
  Użyć tymczasowego wpisu kontrolnego w bazie próby, aby sprawdzić odtworzenie
  także przy pustym planie. Zachować ochronę przed dawnym kontem demonstracyjnym.
  Poprawić README, opis kontenera, specyfikację, plan implementacji i testy ręczne.
- Wdrożyć ograniczenie widoczności kontaktów i zasady odwoływania dostępów
  z audytu. Przy zmianach API uaktualnić `docs/api.md` oraz testy kontraktu.
- Wprowadzić wersjonowanie zapisów przed tabelami i oknem zajęć. Dołączyć
  migracje i obsłużyć dotychczasowe rekordy. Przy konflikcie pokazać bieżącą
  wartość i umożliwić ponowienie po świadomym porównaniu zmian.

## 2. Konta i równoczesna praca

| Rola | Plan i wolne sale | Zmiany planu i słowników | Zakładka Konta |
| --- | --- | --- | --- |
| Gość | odczyt | brak | brak |
| Użytkownik | odczyt i własne preferencje widoku | brak | brak |
| Administrator planu | tak | tak | po nadaniu prawa zarządzania kontami |
| Superużytkownik | tak | tak | tak |

Zachować publiczny plan zgodnie z obecną specyfikacją. Własne preferencje
obejmą ostatni semestr i filtry. Po pierwszym wejściu domyślny jest tydzień.
Administrator planu odpowiada `is_staff`. Superużytkownik może nadać wybranym
administratorom osobne prawo zarządzania kontami. Sprawdzać je na serwerze
przy każdym żądaniu. Panel nie nadaje tego prawa ani statusu superużytkownika.

W zakładce **Konta** pokazać login, rolę i stan. Przy tworzeniu wybrać rolę
Użytkownik albo Administrator i ustawić hasło w osobnym formularzu z powtórzeniem
i walidacją Django. Nie zwracać haseł do tabeli. Zmianę roli i dezaktywację
potwierdzać. Chronić własne uprawnienia, konta nadrzędne i ostatniego aktywnego
zarządcę kont. Sprawdzać te warunki w transakcji. Zapisywać historię operacji.

Przyjęty zakres równoczesności to niezależne sesje na urządzeniach, w różnych
przeglądarkach lub profilach. Dwie zwykłe karty jednego profilu współdzielą
konto. Po zmianie konta w innej karcie stary formularz musi wymagać odświeżenia.
Test odbiorczy obejmie dwa logowania przez formularz, różne semestry, niezależne
wylogowanie, odmowę zapisu użytkownikowi i równoległą pracę dwóch administratorów.

## 3. Pasek i nawigacja

- Zmienić markę w `base.html` i tytuł karty na „Organizer zajęć”.
  Dodać lokalną ikonę kalendarza SVG w nagłówku i jako faviconę.
  Tytuł karty ma też wskazywać aktualny ekran.
- W pasku obok nawigacji umieścić jedyny selektor semestru bez pustej opcji.
  Wspólny mechanizm w `web.py` wybiera poprawny semestr z linku, ostatni wybór,
  semestr obejmujący dzisiejszą datę w Warszawie, a następnie najnowszy według
  daty rozpoczęcia i ID. Tak samo rozstrzygać kilka aktualnych semestrów.
  Pusty, błędny lub usunięty identyfikator nigdy nie rozszerza wyników.
- Przenosić identyfikator w linkach i formularzach, aby otwarte karty nie zmieniały
  sobie semestru przy zapisie. Zmiana w nagłówku odświeża plan lub wyniki sal,
  zachowując poprawne filtry. Na szczegółach przechodzi do planu nowego semestru.
  Ostrzegać przed utratą niezapisanych zmian. Formularz ze skasowanym semestrem
  zatrzymać z komunikatem, bez automatycznego przenoszenia zajęć.
- Przy braku semestrów pokazać administratorowi „Dodaj pierwszy semestr”,
  pozostałym „Plan nie jest jeszcze dostępny”. Wstrzymać dodawanie zajęć
  i wyszukiwanie sal. Po utworzeniu pierwszego semestru wybrać go automatycznie.
- Wymóg jednego semestru dotyczy interfejsu. Zachować dotychczasowe zapytania
  integracji API v1. Dodać opcjonalny filtr `room` do `ClassFilterSerializer`.

## 4. Plan i wolne sale

Proponowany układ na dużym ekranie

    Organizer zajęć   Plan zajęć   Wolne sale   Zarządzanie    [Semestr ▾]   Konto
    Plan zajęć                                         [Tydzień | Lista] [+ Dodaj zajęcia]
    [Grupa ▾]            [Prowadzący ▾]            [Sala ▾]               Wyczyść filtry
    Godzina     Pon        Wt         Śr         Czw        Pt         Sob        Niedz
    08:00       ┌────────┐
    09:00       └────────┘            ┌────────┐
    10:00                             └────────┘

- Bez filtra dnia i semestru w treści, licznika i przycisku „Sprawdź wolne sale”.
  Trzy filtry działają łącznie i odświeżają wyniki po zmianie. Wyczyszczenie
  zachowuje semestr i układ. Lista pozostaje dostępna.
- Siedem kolumn dni, stała oś godzin i linie co pół godziny. Pozycja i wysokość
  odpowiadają rzeczywistym minutom. Zakres uwzględnia najwcześniejsze i najpóźniejsze
  zajęcia. Równoległe terminy w sąsiednich kolumnach w obrębie dnia. Krótkie
  bloki mają skrót i pełne szczegóły po kliknięciu lub Enter. Na telefonie
  przewijanie dni z widoczną osią czasu i szybki dostęp do listy.
- Kliknięcie wolnego pola przez administratora otwiera okno z dniem i godziną.
  Kliknięcie zajęć pokazuje szczegóły oraz dozwolone akcje. Dodać delikatne
  przejścia i wyróżnienie zapisanego terminu, respektując ograniczenie ruchu.
- W „Wolnych salach” zostają dzień, początek i koniec. Wybranie sali z wyniku
  otwiera okno na tej samej stronie z uzupełnionym terminem i salą.

## 5. Okno zajęć i walidacja podczas wpisywania

1. „Dodaj zajęcia” i „Edytuj” otwierają dialog. Semestr widoczny tylko do odczytu.
   Po zamknięciu przywrócić fokus, filtry i pozycję przewijania. Zachować
   formularz serwerowy jako ścieżkę awaryjną bez JavaScript.
2. Dzień wynika z klikniętej komórki lub wyboru w formularzu. Bez dnia
   nie da się stwierdzić kolizji tygodniowej. Pokazać wskazówkę, aby go wybrać.
   Po podaniu dnia i godzin sprawdzać każdy dostępny zasób niezależnie,
   bez czekania na przedmiot, grupę lub salę.
3. Dodać sesyjny POST `/classes/validate/` dla administratora z CSRF, bez zapisu.
   Przyjmować semestr, dzień, godziny i opcjonalne identyfikatory zasobów.
   Przy edycji wykluczać tylko edytowane zajęcia po kontroli dostępu.
   Zwracać błędy według pola. Wydzielić wspólną funkcję w `services.py`
   dla podglądu i zapisu, zachować `overlapping_sessions` dla wolnych sal.
   Uwzględnić inne semestry ze wspólnym dniem w zakresie dat.
4. Odczekać około 300 ms po zmianie, anulować poprzednie zapytanie i ignorować
   spóźnione odpowiedzi. Przy polu wyświetlić np. „Prowadzący ma już zajęcia
   w poniedziałek od 10:00 do 11:30”. Ogłaszać błędy czytnikom ekranu.
   Nie blokować edycji. Zablokować zapis niepełnych lub błędnych danych.
   Awarię podglądu wyraźnie oznaczyć i umożliwić ponowienie.
5. Przy zapisie ponownie zweryfikować komplet danych i kolizje w transakcji.
   Jeśli w międzyczasie ktoś zajął salę, zachować formularz i wskazać pole.
   Testować też styk godzin, zmianę dnia, usunięcie błędu i własny termin.

## 6. Zarządzanie w tabelach

Zakładki **Semestry · Przedmioty · Prowadzący · Sale · Grupy · Konta**.
Adres strony wskazuje aktywną zakładkę. Słowniki pozostają wspólne dla semestrów.

- Nad tabelą „Zapisz” i „Cofnij zmiany”. Edycja w komórce, Tab przechodzi
  do kolejnego pola, Escape cofa edycję komórki. Oznaczyć zmienione wiersze.
- Rozpoczęcie wpisywania na dole tworzy lokalny szkic i kolejny pusty wiersz.
  Pustych wierszy nie wysyłać. Usunięcia oznaczyć do zatwierdzenia.
  Przy zmianie strony lub zakładki zaoferować zapis, odrzucenie lub powrót.
- Wysyłać tylko zmienione wiersze bieżącej zakładki z ich wersjami.
  Walidować cały zestaw, w tym duplikaty, zależności i daty. Jeden błąd
  wycofuje całą paczkę. Zachować szkice i wskazać wiersz oraz komórkę.
  Operacje na kontach wykonywać osobno z potwierdzeniem uprawnień.
- Po powodzeniu odświeżyć tabelę i selektor semestru, wyświetlić krótki
  komunikat. Testować ochronę używanych rekordów, równoległy zapis,
  powtórne kliknięcie i poprawianie błędu bez utraty pozostałych zmian.

## 7. Warunki wydania

Uruchomić kontrole Ruff, Django, migracji i pełny pytest. Dodać testy przeglądarkowe
dla dwóch sesji, klawiatury, telefonu 360 px i ekranu 1280 px. Sprawdzić pustą
bazę, przełączanie semestrów, nakładające się bloki i walidację po zmianie pól.
Odświeżyć zrzuty, scenariusze odbioru i dokumentację API. Przeprowadzić próbę
odtworzenia oraz pomiary opisane w audycie przed wdrożeniem.
