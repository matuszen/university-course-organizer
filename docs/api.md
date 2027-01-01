# REST API

Adres bazowy to `/api/v1/`. Żądania zapisu przyjmują JSON. Odpowiedzi są w JSON.
Ścieżki kończą się ukośnikiem. Pola `id` są tylko do odczytu.

## Uwierzytelnianie

`POST /api/v1/auth/token/` przyjmuje `username` i `password`, zwraca administratorowi
`token` i `expires_in` (86400 sekund). Kolejne wydanie odwołuje poprzedni token.
Zwykłe konto otrzymuje 403. Zmiana hasła, roli albo aktywności w panelu
unieważnia wcześniejsze tokeny i sesje. Wylogowanie dotyczy jednej sesji.
Odczyt zasobów, w tym wyszukiwanie wolnych sal, również wymaga tokenu.

W zakładce „Tokeny API” administrator może utworzyć wiele niezależnych kluczy.
Wybiera nazwę, odczyt lub odczyt z zapisem i przyszłą datę z godziną w strefie
Europe/Warsaw. Domyślna ważność wynosi 30 dni. Pełny klucz pojawia się raz,
w bazie pozostaje jego skrót. Klucz tylko do odczytu zwraca 403 przy zapisie.
Wydanie tokenu przez API rotuje wyłącznie token 24-godzinny. Oba rodzaje
można odwołać w tej samej zakładce.

```sh
curl -X POST http://127.0.0.1:8000/api/v1/auth/token/ \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"wlasne-haslo"}'
```

W kolejnych żądaniach podaj `Authorization: Token WARTOSC_TOKENU`. Przy wdrożeniu
udostępniaj API przez HTTPS. Konto z `is_staff=True` może wykonywać zapis.

## Wersje i kontakty

Każdy rekord ma pole `version` od 1. Przy `PUT`, `PATCH` i `DELETE` przekaż
wersję z odczytu w JSON albo w nagłówku `If-Match: "1"`. Nagłówek ma pierwszeństwo.
Udany zapis podnosi wersję o jeden. Brak lub niezgodność wersji daje 409
z `detail` i `current` zawierającym bieżący rekord. Przed ponowieniem porównaj zmiany.
Usunięty obiekt zwraca 404. Te zasady dotyczą wszystkich sześciu zasobów.

Klucze administratora uwzględniają `email` prowadzącego także przy samym odczycie.

## Zasoby

| Ścieżka | Pola zapisu |
| --- | --- |
| `semesters/` | `name`, `start_date`, `end_date` |
| `subjects/` | `name` |
| `lecturers/` | `first_name`, `last_name`, `email` |
| `rooms/` | `name` |
| `groups/` | `name` |
| `classes/` | `semester`, `subject`, `lecturer`, `room`, `group`, `weekday`, `start_time`, `end_time` |

Każda ścieżka obsługuje `GET` listy i `POST`. Szczegóły pod `zasob/ID/` obsługują
`GET`, `PUT`, `PATCH` i `DELETE`. `PUT` wymaga wszystkich pól, `PATCH` zmienia
wskazane pola. Powiązania podaje się jako liczbowe identyfikatory. Daty mają
format `YYYY-MM-DD`, godziny `HH:MM` lub `HH:MM:SS`.

Przykładowe ciało żądania dodania zajęć, przy istniejących zasobach o ID 1.

```json
{
  "semester": 1,
  "subject": 1,
  "lecturer": 1,
  "room": 1,
  "group": 1,
  "weekday": 1,
  "start_time": "10:00",
  "end_time": "11:30"
}
```

Odpowiedź `201` zawiera te same pola, `id` nowego terminu oraz godziny zapisane
z sekundami. Usunięcie zwraca `204` z pustym ciałem.

## Listy i dostępność

Listy mają strukturę `count`, `next`, `previous`, `results`. Strona ma do 100
rekordów, numer kolejnej podaje się parametrem `page`. Zajęcia są sortowane według
początku semestru, ID semestru, dnia, godziny i ID terminu. Pozostałe listy mają
stały porządek według nazwy, nazwiska lub początku semestru oraz ID.

`GET classes/?semester=1&weekday=1&lecturer=1&group=1&room=1` łączy podane filtry.
Każdy z nich jest opcjonalny. Niepoprawna wartość lub nieistniejący identyfikator
filtra zwraca `400`. Nieznane parametry są pomijane.

`GET rooms/available/?semester=1&weekday=1&start_time=10:00&end_time=11:30`
zwraca paginowaną listę wolnych sal. Wszystkie cztery parametry są wymagane.
Uwzględniane są także kolidujące zajęcia z innych semestrów o wspólnych datach.

## Błędy

| Kod | Znaczenie |
| --- | --- |
| `400` | niepoprawne lub brakujące dane |
| `401` | brak prawidłowego tokenu przy odczycie lub zapisie |
| `403` | konto ma za małe uprawnienia |
| `404` | brak wskazanego zasobu |
| `409` | nieaktualna wersja, kolizja albo próba usunięcia używanego wpisu |
| `503` | przekroczony czas oczekiwania na blokadę bazy |

Błędy walidacji przypisane są do nazw pól lub `non_field_errors`. Błędy dostępu
zawierają `detail`. Przykład kolizji z terminem o ID 7.

```json
{
  "detail": "Kolizja terminów zajęć.",
  "conflicts": [{"resource": "room", "class_id": 7}]
}
```

`resource` przyjmuje `room`, `lecturer` lub `group`. Lista może wskazać kilka
zasobów. Przy usuwaniu używanego rekordu odpowiedź ma samo pole `detail`.

## Dostępność i ograniczenia

POST na `/login/` i `/api/v1/auth/token/` ma wspólny limit 10 prób na parę adres IP i login oraz 100 prób na IP
na minutę zegarową. Kolejne żądania zwracają 429 z nagłówkiem `Retry-After: 60`.
Podczas wdrożenia operacje zapisu mogą zwrócić 503. Publiczne `GET /healthz/`
sprawdza odczyt tabeli semestrów i zwraca 200 lub 503 bez szczegółów awarii.
Limit treści za proxy wynosi 256 KiB. Proxy może zwrócić 429 wcześniej.

## Żądania interfejsu HTML

Te operacje wymagają sesji administratora i CSRF. `POST /classes/validate/`
przyjmuje formularz z polami `semester`, `weekday`, `start_time`, `end_time`
oraz opcjonalnymi `room`, `lecturer`, `group` i `editing` (ID zajęć w tym semestrze).
Zwraca JSON z mapą `errors` od pola do listy komunikatów. Nie zapisuje danych.

`POST /manage/rooms/` i odpowiedniki pozostałych czterech słowników przyjmują
tablicę JSON do 50 wierszy. Nowy wpis zawiera pola zasobu, edycja dodatkowo
`id` i `version`, usunięcie tylko `id`, `version` i `delete: true`. Sukces zwraca
`{"saved":true}`. Błąd cofa paczkę i zwraca `index` od zera, `errors` i ewentualnie
`current`. Konta mają osobne formularze.
