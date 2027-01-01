# Testy ręczne Organizera zajęć

Pracuj na osobnej, pustej bazie. Uruchom migracje, utwórz superużytkownika
i uruchom serwer według README. Wprowadź dane ręcznie. Używaj fikcyjnych danych.

## Start i uprawnienia

1. Bez logowania sprawdź komunikat o niedostępnym planie. Wyszukiwanie sal
   i dodawanie terminu mają być niedostępne.
2. Zaloguj się jako superużytkownik. Utwórz dwa semestry o różnych zakresach.
   Wpisz po dwa zasoby w każdym słowniku. Zapisz i odśwież.
3. W Kontach sprawdź odrzucenie słabego hasła i różnego powtórzenia. Załóż konto
   zwykłe i administratora. Sprawdź odmowę zmian własnego konta.
4. W drugim profilu zaloguj użytkownika. Wybierz inny semestr, sprawdź odmowę
   wejścia do Zarządzania i wyloguj się. Pierwsza sesja ma pozostać aktywna.
5. Otwórz formularz administratora w dwóch kartach. W pierwszej zmień konto.
   Próba zapisu starego formularza w drugiej wymaga odświeżenia.
6. Sprawdź wygaśnięcie sesji i tokenu po zmianie roli lub hasła, także po
   przywróceniu uprawnień. Administrator bez delegacji nie widzi Kont.

## Plan, sale i klawiatura

1. Sprawdź szerokości 360 i 1280 px. Ustaw dwa równoległe terminy z rozłącznymi
   zasobami. Sprawdź położenie bloków i widoczność godzin przy przewijaniu.
2. Łącz filtry, wyczyść je, przełącz układ i semestr. Pusty identyfikator
   semestru w adresie nadal ma dać wyniki tylko jednego semestru.
3. Użyj Tab i Enter do otwarcia szczegółów. Zamknij okno Escape i sprawdź fokus.
   Kliknij wolną komórkę. Sprawdź dzień i godzinę oraz wskazówkę po usunięciu dnia.
4. Wprowadź wyłącznie dzień, godziny i zajętego prowadzącego. Przy polu ma
   pojawić się błąd. Sprawdź zmianę dnia, styk godzin i edycję własnego terminu.
   Wyłącz sieć, zmień pole i ponów walidację po przywróceniu połączenia.
5. Sprawdź salę w nakładającym się semestrze oraz poza zakresem wspólnych dni.
   Kliknij wolną salę i zapisz termin z uzupełnionym miejscem i czasem.
6. Powtórz edycję i usunięcie bez JavaScript. Sprawdź też odmowę zapisu po
   skasowaniu wybranego semestru w osobnej sesji.

## Tabele i równoległość

1. Wpisz dwa szkice, powtórz nazwę i zapisz. Popraw błąd bez utraty pierwszego
   wiersza. Escape ma cofać komórkę, Tab przechodzić do kolejnego pola.
2. Oznacz używany wpis do usunięcia. Sprawdź wycofanie całej paczki. Sprawdź
   zapis, odrzucenie i powrót przy opuszczaniu zakładki, a także dwuklik zapisu.
3. Dwaj administratorzy otwierają ten sam rekord. Po zapisie pierwszego drugi
   ma zobaczyć konflikt i móc porównać zmiany. Sprawdź również zajęcie sali
   po podglądzie, a przed zatwierdzeniem formularza.
4. W API powtórz zmianę ze starą wersją. Oczekuj 409 i bieżącego rekordu.
   Porównaj listę oraz szczegóły prowadzących z tokenem i bez niego.

Przed publikacją wykonaj także [próbę odtworzenia](testy-automatyczne.md)
i kontrole hosta z [instrukcji operatora](wdrozenie.md).
