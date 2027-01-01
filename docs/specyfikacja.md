# Założenia projektu

System wspiera układanie i przeglądanie planu zajęć na uczelni. Student wyszukuje
zajęcia grupy lub prowadzącego i sprawdza dostępność sal. Administrator układa plan
przez formularze lub API. Projekt bazuje na opisie Mateusza Nowaka i Łukasza Zawodzińskiego.

## Pierwsza wersja

Plan zawiera cotygodniowe terminy obowiązujące przez cały semestr. Każdy termin
ma jeden przedmiot, jednego prowadzącego, jedną grupę i jedną salę. Dni tygodnia
mają numery 1–7, od poniedziałku do niedzieli. Godziny oznaczają lokalny czas
uczelni w strefie Europe/Warsaw. Zajęcia zaczynają się i kończą tego samego dnia.

Odczyt jest publiczny. Konto Django z `is_staff=True` może zmieniać dane po
uwierzytelnieniu sesją w HTML lub tokenem w API. Zwykłe konto ma uprawnienia odczytu. Pierwsze konto tworzy się przez `createsuperuser`. Token przekazuje się w nagłówku `Authorization`.

## Dane

| Zasób | Pola użytkowe | Ograniczenia |
| --- | --- | --- |
| Semestr | nazwa, początek, koniec | unikalna nazwa, koniec od dnia początku |
| Przedmiot | nazwa | unikalna nazwa, do 150 znaków |
| Prowadzący | imię, nazwisko, e-mail | unikalny e-mail |
| Sala | nazwa | unikalna nazwa |
| Grupa | nazwa | unikalna nazwa |
| Termin zajęć | semestr, przedmiot, prowadzący, sala, grupa, dzień, godziny | początek przed końcem |

Pozostałe nazwy mają do 100 znaków. Wszystkie zasoby mają liczbowy identyfikator.
Pola są wymagane, puste napisy są odrzucane. Powiązania terminu wskazują istniejące
rekordy. Używane zasoby są chronione przed usunięciem.

## Kolizje

Dwie pozycje kolidują, jeśli mają wspólną salę, prowadzącego lub grupę,
wspólny dzień tygodnia i nakładające się godziny. Przedziały są prawostronnie
otwarte. Termin 10:00–11:30 może poprzedzać termin 11:30–13:00.

Przy porównaniu semestrów liczy się wspólny zakres dat wraz z oboma końcami.
Musi w nim wystąpić wskazany dzień tygodnia. Wspólna niedziela nie powoduje
kolizji poniedziałkowych zajęć. Wybrany dzień musi występować w semestrze.

API sprawdza kolizje przy tworzeniu i edycji zajęć, a także po zmianie dat
semestru. Błąd cofa całą zmianę. Wyszukiwanie wolnych sal korzysta z tej samej
funkcji porównującej przedziały. Kontrola dat grupuje terminy według dnia i zasobów.
Zmiana samej nazwy pomija przegląd planu.

Zapis odbywa się w transakcji SQLite `IMMEDIATE`. Blokada zapisu jest uzyskiwana
przed walidacją. Równoległe żądanie API czeka do 3 sekund, po czym otrzymuje `503`,
jeśli blokada nadal trwa. Klient może wtedy ponowić żądanie. Wywołania ORM poza
API wymagają jawnego użycia transakcji i `validate_schedule`.
Baza dodatkowo kontroluje kolejność dat i godzin, zakres dni oraz klucze obce.

## Dalsze etapy

Kolejne wersje mogą objąć wyjątki kalendarzowe i tygodnie parzyste.
Automatyczne generowanie planu i integracje z systemami uczelni wymagają osobnego
rozszerzenia zakresu. Obecny projekt udostępnia widoki Django, API i bazę SQLite.

## Dostęp i dane

Nowa instalacja ma pusty plan. Superużytkownik tworzy kolejne konta w zakładce
Konta. Aktywny administrator z prawem `timetable.manage_accounts` może zarządzać
kontami bez tego prawa. Własne konto i superużytkownicy są chronieni, więc osoba
wykonująca zmianę pozostaje aktywnym zarządcą. Przy odwołaniu delegacji usuń także
prawo odziedziczone przez grupę, jeżeli istnieje. Panel nie przyznaje delegacji.
Uprawniony operator może przyznać prawo wskazanemu administratorowi w konsoli
`uv run python manage.py shell` po decyzji superużytkownika.

```python
from django.contrib.auth.models import Permission, User

account = User.objects.get(username="LOGIN", is_active=True, is_staff=True)
right = Permission.objects.get(content_type__app_label="timetable", codename="manage_accounts")
account.user_permissions.add(right)
```

Odwołanie bezpośredniego nadania wykonuje `account.user_permissions.remove(right)`.
Role, aktywność i hasła zmieniaj przez panel. Masowe aktualizacje ORM lub SQL
pomijają sygnały unieważniające dostęp. Historię operacji panelu przechowuje
`AccountEvent` z identyfikatorami, czasem i wynikiem. Tokeny opisuje [API](api.md).

## Interfejs przeglądarkowy

Semestr z linku ma pierwszeństwo przed zapamiętanym, aktualnym i najnowszym.
W przypadku remisu pierwszeństwo ma późniejszy początek, następnie większe ID.
Gość zachowuje wybór w sesji. Zalogowany użytkownik ma własne preferencje.
Plan oferuje tydzień i listę, wspólne filtry grupy, sali i prowadzącego oraz
szczegóły terminu. Godziny w formularzach mają postać HH:MM. Administrator
otwiera okno z planu, szczegółów lub wyników wyszukiwania sal. Podgląd po 300 ms
sprawdza już wybrane zasoby. Zapis niezależnie sprawdza cały termin w transakcji.

Zakładki zarządzania pokazują po 30 wpisów. Zmiany w pięciu słownikach są
zatwierdzane osobno dla każdej karty, do 50 wierszy w transakcji. Konflikt
wersji wymaga porównania danych. Formularze pojedynczych zasobów i zajęć działają
także bez JavaScript. Profil produkcyjny opisuje [instrukcja wdrożenia](wdrozenie.md).
