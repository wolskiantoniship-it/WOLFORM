# WOLFORM
Stwórz lokalny system ERP do zarządzania zadniami w prawdziwej firmie.
Zaproponuj pipeline zanim napiszesz jakikolwiek kod
Sprawdź czy istnieją darmowe  rozwiązania open source które można by tu użyć zamiast wymyślać koło na nowo

## ZAłOŻENIA PROJEKTOWE
1. Aplikacja desktopowa w języku niskiego (bądź adekwatnego) poziomu dla sprawnegodziałania na windowsie 11 lub 10, drobnym didodatkowym atutem byłoby działanie na linuxie
2. Wszystkie dane są przechowywane na lokalnym serwerze (baza sql? inna forma też jest możliwa)
3. System jest bezpieczny na ataki z zewnątrz
4. Na programie będzie pracowało około 5 osób
5. Kod jest dostatecznie z objektywizowany co pozwola na efketywne zmiany
7. Da się go w łatwy sposób aktualizować zdalnie
(np. spullować z gita/githuba na komputer bez pobierania i usuwania) ale musi być przyjazny dla obsługi przez nie informatyczne osoby (być może prosty plik .bat albo .bs jeśli nie da się ominąć instalowania gita na urządzeniach pracowników, zdałby egzamin)
8. Jako Agent nie implementujesz nowy featurów bez mojego polecania, możesz je zato proponować
### FEATURES:
* System na ten moment posiada tylko panel administatora,
* Okienkowy wygląd pozwola na dodawanie zlecenia, 
* Zleceniu nadawany jest odpowiedni numer, częściowo zależny od bazy klientów do której admin może wprowadzać nowych i usuwać starych
* Do zlecenia można dodawać: wycena - z wyszczególnieniem poszczególnych kategorii, standardowe to: materiał, robocizna, transport, admin ma możliwość dodawania nowych kategorii, zlecenie ma date rozpoczęcia, planowany termin zakończenia, priorytet
* Najważniejszym elementem są statystyki:
 - program pozwala generować raporty w pdfie z wykresami
 - szczegóły jakie statystyki mnie interesują jeszcze określę
* W przyszłości musi być możliwość rozbudowania systemu o widok usera - bez dostępu do otwierania nowych zleceń dla całej firmy, z możliwością edytowania przydzielonych zleceń przez admina
* Program umożliwia podgląda aktualnych zleceń w widoku głównym - z kolorami


numer zlecenia:
00001
- nazwa wewnętrzna narzędzia
- termin przyjęcia zlecania
- termin rozpoczęcia prac, zakończenia
- kosztorys, obróbka mechaniczna, montaż, zakupy,transport, kooperacja zewnętrzna,

Zakładka Zamówienia - pdf - mail - 
Sortowanie po miesiącu
Jak dodać customową ikonkę pliku
