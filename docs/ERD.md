# Diagram ERD bazy danych

System receptur i stanów magazynowych dla sieci perfumerii (10 perfumerii + magazyn główny w Warszawie).

```mermaid
erDiagram
    LOKALIZACJA ||--o{ PRZYPISANIE : "ma pracownikow"
    UZYTKOWNIK ||--o{ PRZYPISANIE : "pracuje w"

    LOKALIZACJA ||--o{ STAN : "ma stany"
    SKLADNIK |o--o{ STAN : "stan skladnika"
    AKCESORIUM |o--o{ STAN : "stan akcesorium"

    POJEMNOSC ||--o{ ZESTAW_AKCESORIOW : "wymaga"
    AKCESORIUM ||--o{ ZESTAW_AKCESORIOW : "wchodzi w sklad"

    LOKALIZACJA ||--o{ KLIENT : "pierwsza wizyta"
    KLIENT ||--o{ RECEPTURA : "ma"
    LOKALIZACJA ||--o{ RECEPTURA : "powstala w"
    UZYTKOWNIK ||--o{ RECEPTURA : "tworzy"
    RECEPTURA ||--|{ POZYCJA_RECEPTURY : "sklada sie z"
    SKLADNIK ||--o{ POZYCJA_RECEPTURY : "uzyty w"
    RECEPTURA ||--o{ ZMIANA_RECEPTURY : "historia edycji"
    UZYTKOWNIK ||--o{ ZMIANA_RECEPTURY : "edytowal"

    RECEPTURA ||--o{ WYKONANIE : "wykonywana"
    LOKALIZACJA ||--o{ WYKONANIE : "miejsce"
    UZYTKOWNIK ||--o{ WYKONANIE : "wykonuje"
    POJEMNOSC ||--o{ WYKONANIE : "butelka lub probka"
    AKCESORIUM |o--o{ WYKONANIE : "torebka"

    LOKALIZACJA ||--o{ DOSTAWA : "perfumeria"
    UZYTKOWNIK ||--o{ DOSTAWA : "zglasza, wysyla, przyjmuje"
    DOSTAWA ||--|{ POZYCJA_DOSTAWY : "zawiera"
    SKLADNIK |o--o{ POZYCJA_DOSTAWY : "dotyczy"
    AKCESORIUM |o--o{ POZYCJA_DOSTAWY : "dotyczy lub piersiowka"

    UZYTKOWNIK ||--o{ DOSTAWA_OD_DOSTAWCY : "przyjmuje"
    DOSTAWA_OD_DOSTAWCY ||--|{ POZYCJA_DOSTAWY_OD_DOSTAWCY : "zawiera"
    SKLADNIK |o--o{ POZYCJA_DOSTAWY_OD_DOSTAWCY : "dotyczy"
    AKCESORIUM |o--o{ POZYCJA_DOSTAWY_OD_DOSTAWCY : "dotyczy"

    LOKALIZACJA ||--o{ INWENTARYZACJA : "dotyczy"
    UZYTKOWNIK ||--o{ INWENTARYZACJA : "przeprowadza"

    LOKALIZACJA ||--o{ RUCH_MAGAZYNOWY : "gdzie"
    SKLADNIK |o--o{ RUCH_MAGAZYNOWY : "czego"
    AKCESORIUM |o--o{ RUCH_MAGAZYNOWY : "czego"
    UZYTKOWNIK ||--o{ RUCH_MAGAZYNOWY : "kto"
    WYKONANIE |o--o{ RUCH_MAGAZYNOWY : "powoduje"
    DOSTAWA |o--o{ RUCH_MAGAZYNOWY : "powoduje"
    DOSTAWA_OD_DOSTAWCY |o--o{ RUCH_MAGAZYNOWY : "powoduje"
    INWENTARYZACJA |o--o{ RUCH_MAGAZYNOWY : "powoduje"

    LOKALIZACJA {
        int id PK
        string nazwa "np. Krakow, Jozefa 12"
        string typ "perfumeria albo magazyn"
    }
    UZYTKOWNIK {
        int id PK
        string login
        string imie
        string nazwisko
        string email "opcjonalny"
        string haslo_hash
        string rola "perfumiarz, magazynier, administrator"
        bool aktywny
    }
    PRZYPISANIE {
        int id PK
        int uzytkownik_id FK
        int lokalizacja_id FK
        bool glowna
        bool inwentaryzacja "tylko w glownej"
    }
    SKLADNIK {
        int id PK
        string nazwa
        decimal czesci_alkoholu "4, 9, 10..."
        bool wysylany_rozrobiony
        decimal gestosc "kg na litr, na razie 1"
        bool jest_alkoholem
        int baniak_ml "5000 dla alkoholu"
        bool aktywny
    }
    AKCESORIUM {
        int id PK
        string nazwa
        string rodzaj "butelka, atomizer, korek, pierscien, etykieta, pudelko, torebka, piersiowka, inne"
        int pojemnosc_ml "opcjonalnie"
        string jednostka "szt, g albo wlasna"
        decimal waga_sztuki_g "opcjonalnie"
    }
    STAN {
        int id PK
        int lokalizacja_id FK
        int skladnik_id FK "albo"
        int akcesorium_id FK "albo"
        decimal ilosc "moze byc ponizej zera"
        decimal stan_minimalny "ustala administrator"
    }
    POJEMNOSC {
        int id PK
        int ml "30, 50, 100 albo 2, 3, 5, 8, 10"
        string typ "butelka albo probka"
    }
    ZESTAW_AKCESORIOW {
        int id PK
        int pojemnosc_id FK
        int akcesorium_id FK
        int ilosc
    }
    KLIENT {
        int id PK
        string imie "imie lub nazwisko wymagane"
        string nazwisko "albo nazwa firmy"
        string telefon "opcjonalny"
        bool zgoda_rodo
        date data_zgody
        int pierwsza_lokalizacja_id FK
        datetime data_dodania
    }
    RECEPTURA {
        int id PK
        int klient_id FK
        string nazwa_zapachu "opcjonalna"
        decimal suma_ml "receptura bazowa okolo 10 ml"
        int lokalizacja_id FK
        int utworzona_przez_id FK
        datetime data_utworzenia
    }
    POZYCJA_RECEPTURY {
        int id PK
        int receptura_id FK
        int skladnik_id FK
        decimal ilosc "ml co 0,25 albo krople"
        string jednostka "ml albo krople"
    }
    ZMIANA_RECEPTURY {
        int id PK
        int receptura_id FK
        int uzytkownik_id FK
        text poprzednia_wersja
        datetime data
    }
    WYKONANIE {
        int id PK
        int receptura_id FK
        int lokalizacja_id FK
        int uzytkownik_id FK
        int pojemnosc_id FK
        int mnoznik "dla butelki"
        int liczba_sztuk
        bool pierwsze "skomponowanie zapachu"
        int torebka_id FK "opcjonalnie"
        datetime data
    }
    DOSTAWA {
        int id PK
        int perfumeria_id FK
        string typ "towar albo zwrot piersiowek"
        string status "zgloszona, wyslana, przyjeta, przyjeta ze stratami"
        int zglosil_id FK
        int wyslal_id FK
        int przyjal_id FK
        int liczba_paczek
        datetime data_zgloszenia
        datetime data_wyslania
        datetime data_przyjecia
        string uwagi
    }
    POZYCJA_DOSTAWY {
        int id PK
        int dostawa_id FK
        int skladnik_id FK "albo"
        int akcesorium_id FK "albo"
        decimal ilosc_prosba "perfumeria, opcjonalnie"
        int piersiowka_id FK "rozmiar piersiowki"
        int liczba_piersiowek
        decimal ilosc_wyslana "magazynier"
        decimal ilosc_stracona "przy przyjeciu"
    }
    DOSTAWA_OD_DOSTAWCY {
        int id PK
        string dostawca "wpisywany recznie"
        int przyjal_id FK
        datetime data
    }
    POZYCJA_DOSTAWY_OD_DOSTAWCY {
        int id PK
        int dostawa_id FK
        int skladnik_id FK "albo"
        int akcesorium_id FK "albo"
        int liczba_baniakow
        decimal ilosc
        string numer_seryjny "widoczny tylko w magazynie"
    }
    INWENTARYZACJA {
        int id PK
        int lokalizacja_id FK
        int uzytkownik_id FK
        datetime data
    }
    RUCH_MAGAZYNOWY {
        int id PK
        int lokalizacja_id FK
        int skladnik_id FK "albo"
        int akcesorium_id FK "albo"
        decimal zmiana_ilosci "plus lub minus"
        string rodzaj "wykonanie, probka, wysylka, przyjecie, strata, dostawa od dostawcy, zwrot, korekta"
        int uzytkownik_id FK
        int wykonanie_id FK "opcjonalnie"
        int dostawa_id FK "opcjonalnie"
        int dostawa_od_dostawcy_id FK "opcjonalnie"
        int inwentaryzacja_id FK "opcjonalnie"
        string notatka "opcjonalna"
        datetime data
    }
```

## Opis tabel

| Tabela | Co reprezentuje |
|---|---|
| LOKALIZACJA | 10 perfumerii i magazyn główny (pole `typ`). Perfumerie nie wysyłają towaru między sobą. |
| UZYTKOWNIK | Każdy pracownik ma własne konto. Email nie jest wymagany. Konto się wyłącza (`aktywny`), a nie usuwa, żeby historia zmian zawsze wskazywała autora. |
| PRZYPISANIE | Perfumiarz może pracować w kilku perfumeriach, jedna jest główna. Dodatek "inwentaryzacja" dotyczy tylko głównej perfumerii. |
| SKLADNIK | Olejki zapachowe i alkohol. Stan liczony jest w olejku, a proporcja rozrabiania jest zapisana przy składniku. |
| AKCESORIUM | Butelki, atomizery, korki, pierścienie, etykiety, pudełka, torebki, piersiówki i inne. Akcesoria liczone w gramach mają wagę jednej sztuki. |
| STAN | Aktualna ilość każdego produktu w każdej lokalizacji i minimum ustalane przez administratora. |
| POJEMNOSC | Pojemności butelek (30, 50, 100 ml) i próbek (2, 3, 5, 8, 10 ml). |
| ZESTAW_AKCESORIOW | Akcesoria odejmowane automatycznie dla danej pojemności (np. 50 ml: butelka, atomizer, korek, pierścień, duża etykieta, pudełko). |
| KLIENT | Osoba albo firma (nazwa firmy w polu nazwisko). Zgoda RODO jest opcjonalna, z datą. |
| RECEPTURA | Receptura bazowa około 10 ml (np. 9,5 albo 13,25 ml). |
| POZYCJA_RECEPTURY | Składnik i ilość w ml (wielokrotności 0,25) albo w kroplach (małe ilości). |
| ZMIANA_RECEPTURY | Historia edycji receptur: kto, kiedy, jak było przed zmianą. |
| WYKONANIE | Wykonanie butelki albo próbki, z mnożnikiem, liczbą sztuk i ewentualną torebką. |
| DOSTAWA | Cały proces dostawy do perfumerii: zgłoszenie, wysyłka, przyjęcie. Również zwroty piersiówek do magazynu. |
| POZYCJA_DOSTAWY | Ilość, o którą prosi perfumeria, ilość wysłana przez magazyn (w piersiówkach) i ilość stracona w transporcie. |
| DOSTAWA_OD_DOSTAWCY | Przyjęcie towaru od dostawcy do magazynu. |
| POZYCJA_DOSTAWY_OD_DOSTAWCY | Składnik albo akcesorium, liczba baniaków, ilość i numer seryjny. |
| INWENTARYZACJA | Inwentaryzacja całej perfumerii naraz. Grupuje wszystkie korekty z jednego liczenia. |
| RUCH_MAGAZYNOWY | Każda zmiana stanu: kto, kiedy, gdzie, czego i o ile. Wypełniana automatycznie, nikt jej nie edytuje. |

## Zasady biznesowe

**Role i uprawnienia**

| Rola | Uprawnienia |
|---|---|
| Perfumiarz | receptury i wykonania w przypisanych perfumeriach, wgląd w receptury całej sieci, przyjmowanie dostaw do przypisanych perfumerii, wgląd w ich stany |
| + Inwentaryzacja (dodatek, tylko główna perfumeria) | ręczne korekty stanów, inwentaryzacja całej perfumerii, zgłaszanie zapotrzebowania, zwrot piersiówek |
| Magazynier | jedyny dostęp do stanów magazynu, wysyłki, dostawy od dostawców, wgląd w stany wszystkich perfumerii |
| Administrator | wszystko, w tym konta, stany minimalne, zestawy akcesoriów i kalkulator zamówień firmowych |

**Receptury i zużycie składników**
- Receptura bazowa ma około 10 ml. Ilości w ml są wielokrotnościami 0,25 ml, a małe ilości zapisuje się w kroplach (40 kropel = 1 ml).
- Suma receptury: wszystkie ml plus każde pełne 10 kropel liczone jako 0,25 ml. Reszta kropel poniżej 10 nie wchodzi do sumy.
- Mnożnik to najmniejsza liczba całkowita, przy której perfumy mają co najmniej pojemność butelki (np. 9,5 ml na 50 ml daje × 6).
- Wykonanie butelki zużywa: suma × mnożnik × liczba sztuk. Mieszanka bazowa z komponowania jest częścią butelki.
- Przy pierwszej wizycie klient dostaje albo butelkę, albo próbkę. Próbka zużywa składniki całej mieszanki bazowej (reszta jest wylewana) oraz butelkę próbki i korek do jej pojemności.
- Składniki w recepturze to mieszanki z alkoholem. Ze stanu schodzi olejek i alkohol według proporcji składnika (np. 1:4 → 10 ml mieszanki = 2 ml olejku + 8 ml alkoholu).
- Składniki wysyłane rozrobione są liczone w perfumerii jako mieszanka i receptura odejmuje je bez przeliczania.
- Stan może zejść poniżej zera, a system pokazuje wtedy ostrzeżenie.

**Magazyn i dostawy**
- Magazyn liczy olejki w kg (na razie 1 l = 1 kg), alkohol w baniakach po 5 l. Wysyłki do perfumerii są w ml, w piersiówkach 1 l / 500 / 200 / 100 ml (wpisywane np. 2 × 500 ml).
- Perfumeria potwierdza dostawę jednym kliknięciem ("wszystko dotarło nienaruszone") albo zaznacza uszkodzone produkty i ich ilość.
- Puste piersiówki perfumerie odsyłają do magazynu, a magazyn potwierdza ich przyjęcie.

## Zakres pierwszej wersji (projekt na zaliczenie)

Diagram pokazuje docelowy system. W pierwszej wersji, oddawanej 12 stycznia 2027, realizowane są tabele:

LOKALIZACJA, UZYTKOWNIK, PRZYPISANIE, SKLADNIK, AKCESORIUM, STAN, POJEMNOSC, ZESTAW_AKCESORIOW, KLIENT, RECEPTURA, POZYCJA_RECEPTURY, WYKONANIE, DOSTAWA, POZYCJA_DOSTAWY, RUCH_MAGAZYNOWY.

Na dalszy rozwój zaplanowane są:

| Funkcja | Tabele / pola |
|---|---|
| Próbki i torebki | WYKONANIE: próbka (pojemności typu "probka"), torebka_id |
| Zwroty piersiówek | DOSTAWA typu "zwrot piersiowek" |
| Inwentaryzacja całej perfumerii | INWENTARYZACJA |
| Dostawy od dostawców z numerami seryjnymi | DOSTAWA_OD_DOSTAWCY, POZYCJA_DOSTAWY_OD_DOSTAWCY |
| Historia edycji receptur | ZMIANA_RECEPTURY |
| Kalkulator zamówień firmowych | bez nowych tabel (liczony z RECEPTURA, ZESTAW_AKCESORIOW i STAN) |

W pierwszej wersji stany magazynu zwiększa się przez korektę ręczną (inwentaryzacja zerowa i korekty pojedynczych produktów).
