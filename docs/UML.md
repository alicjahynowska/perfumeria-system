# Diagramy UML

System receptur i stanów magazynowych dla sieci perfumerii. Diagramy opisują **pierwszą wersję** systemu (zakres na zaliczenie, 12 stycznia 2027). Funkcje zaplanowane na dalszy rozwój są wymienione w [ERD.md](ERD.md).

Spis:
1. Diagram przypadków użycia
2. Diagram aktywności: wykonanie perfum
3. Diagram sekwencji: dostawa z magazynu do perfumerii
4. Diagram stanów: status dostawy
5. Diagram wdrożenia

---

## 1. Diagram przypadków użycia

Pokazuje, **kto korzysta z systemu i co może w nim zrobić**. Po lewej są aktorzy (role), po prawej przypadki użycia. Perfumiarz z dodatkiem "Inwentaryzacja" może wszystko to, co zwykły perfumiarz, i kilka rzeczy więcej. Administrator może wszystko, więc na diagramie są tylko funkcje dostępne wyłącznie dla niego.

> GitHub nie ma osobnego typu diagramu przypadków użycia, dlatego jest narysowany jako schemat blokowy: aktorzy to prostokąty, a przypadki użycia to zaokrąglone owale.

```mermaid
flowchart LR
    P["👤 Perfumiarz"]
    PI["👤 Perfumiarz z inwentaryzacją"]
    M["👤 Magazynier"]
    A["👤 Administrator"]

    PI -. "dziedziczy uprawnienia" .-> P
    A -. "dziedziczy uprawnienia" .-> M
    A -. "dziedziczy uprawnienia" .-> PI

    subgraph S["System receptur i stanów"]
        UC1(["Zaloguj się"])
        UC2(["Dodaj klienta"])
        UC3(["Zapisz recepturę"])
        UC4(["Wyszukaj recepturę"])
        UC5(["Wykonaj perfumy"])
        UC6(["Odejmij składniki i akcesoria"])
        UC7(["Pokaż ostrzeżenie o niskim stanie"])
        UC8(["Przeglądaj stany perfumerii"])
        UC9(["Przyjmij dostawę"])
        UC10(["Zaznacz straty w transporcie"])
        UC11(["Zgłoś zapotrzebowanie"])
        UC12(["Skoryguj stan produktu"])
        UC13(["Przeglądaj zgłoszenia ze wszystkich perfumerii"])
        UC14(["Wyślij dostawę"])
        UC15(["Przeglądaj straty w dostawach"])
        UC16(["Przeglądaj stany magazynu i perfumerii"])
        UC17(["Zarządzaj kontami, rolami i przypisaniami"])
        UC18(["Ustaw stany minimalne"])
        UC19(["Zarządzaj składnikami, akcesoriami i zestawami"])
    end

    P --- UC1
    P --- UC2
    P --- UC3
    P --- UC4
    P --- UC5
    P --- UC8
    P --- UC9
    PI --- UC11
    PI --- UC12
    M --- UC1
    M --- UC12
    M --- UC13
    M --- UC14
    M --- UC15
    M --- UC16
    A --- UC17
    A --- UC18
    A --- UC19

    UC5 -. "«include»" .-> UC6
    UC6 -. "«extend»" .-> UC7
    UC10 -. "«extend»" .-> UC9
```

**Jak czytać strzałki:**
- **«include»**: wykonanie perfum zawsze powoduje odjęcie składników i akcesoriów.
- **«extend»**: ostrzeżenie pojawia się tylko wtedy, gdy stan spadnie poniżej minimum. Straty zaznacza się tylko wtedy, gdy coś zostało uszkodzone.

---

## 2. Diagram aktywności: wykonanie perfum

Pokazuje **krok po kroku, co dzieje się od wybrania receptury do zapisania wykonania**, łącznie z decyzjami, które podejmuje system.

```mermaid
flowchart TD
    START((Start)) --> A1["Perfumiarz wyszukuje recepturę<br/>albo zapisuje nową"]
    A1 --> A2["Wybiera pojemność butelki<br/>(30, 50, 100 ml) i liczbę sztuk"]
    A2 --> A3["System liczy mnożnik<br/>np. 9,5 ml na 50 ml → × 6"]
    A3 --> A4["System liczy zużycie<br/>suma × mnożnik × liczba sztuk"]
    A4 --> D1{"Składnik wysyłany<br/>rozrobiony?"}
    D1 -- tak --> A5["Odejmij mieszankę<br/>bez przeliczania"]
    D1 -- nie --> A6["Przelicz według proporcji<br/>i odejmij olejek oraz alkohol"]
    A5 --> A7["Odejmij zestaw akcesoriów<br/>dla wybranej pojemności"]
    A6 --> A7
    A7 --> A8["Zapisz wykonanie i ruchy magazynowe"]
    A8 --> D2{"Któryś stan poniżej<br/>minimum albo zera?"}
    D2 -- tak --> A9["Pokaż ostrzeżenie<br/>i dodaj produkt do listy do zamówienia"]
    D2 -- nie --> KONIEC((Koniec))
    A9 --> KONIEC
```

Stan może zejść poniżej zera. System nie blokuje wtedy wykonania, bo perfumiarz pracuje z klientem, a różnica mogła powstać np. przez niepoprawioną inwentaryzację. Pokazuje tylko ostrzeżenie.

---

## 3. Diagram sekwencji: dostawa z magazynu do perfumerii

Pokazuje **kolejność komunikatów między osobami a systemem** w całym procesie dostawy: od zgłoszenia, przez wysyłkę, do przyjęcia.

```mermaid
sequenceDiagram
    actor PI as Perfumiarz z inwentaryzacją
    actor M as Magazynier
    actor P as Perfumiarz w perfumerii
    participant S as System
    participant DB as Baza danych

    PI->>S: Zgłoś zapotrzebowanie (produkty, opcjonalnie ilości)
    S->>DB: Zapisz dostawę ze statusem "zgłoszona"
    S-->>PI: Potwierdzenie zgłoszenia

    M->>S: Otwórz listę zgłoszeń ze wszystkich perfumerii
    S-->>M: Zgłoszenia i stany perfumerii
    M->>S: Wpisz ilości wysłane i liczbę paczek, kliknij "wysłane"
    S->>DB: Zmniejsz stan magazynu, zapisz ruchy "wysyłka"
    S->>DB: Zmień status na "wysłana"
    S-->>M: Dostawa w drodze

    P->>S: Otwórz dostawy w drodze
    S-->>P: Lista dostaw do perfumerii
    alt Wszystko dotarło nienaruszone
        P->>S: Kliknij "Wszystko dotarło w stanie nienaruszonym"
        S->>DB: Zwiększ stan perfumerii o całą wysłaną ilość
        S->>DB: Zmień status na "przyjęta"
    else Część uszkodzona
        P->>S: Zaznacz uszkodzone produkty i ilość straconą
        S->>DB: Zwiększ stan perfumerii tylko o to, co dotarło całe
        S->>DB: Zapisz ruchy "strata", status "przyjęta ze stratami"
        S-->>M: Informacja o stratach w dostawie
    end
    S-->>P: Dostawa przyjęta
```

Magazynier może też wysłać dostawę bez zgłoszenia. Wtedy proces zaczyna się od kroku "Wpisz ilości wysłane".

---

## 4. Diagram stanów: status dostawy

Pokazuje, **przez jakie statusy przechodzi jedna dostawa** i co powoduje każdą zmianę.

```mermaid
stateDiagram-v2
    [*] --> Zgloszona: perfumiarz z inwentaryzacją zgłasza zapotrzebowanie
    [*] --> Wyslana: magazynier wysyła bez zgłoszenia
    Zgloszona --> Wyslana: magazynier wpisuje ilości i klika "wysłane"
    Wyslana --> Przyjeta: perfumeria potwierdza "wszystko nienaruszone"
    Wyslana --> PrzyjetaZeStratami: perfumeria zaznacza uszkodzone produkty
    Przyjeta --> [*]
    PrzyjetaZeStratami --> [*]

    Zgloszona: Zgłoszona
    Wyslana: Wysłana (w drodze)
    Przyjeta: Przyjęta
    PrzyjetaZeStratami: Przyjęta ze stratami
```

Stan magazynu zmniejsza się przy przejściu do "Wysłana", a stan perfumerii zwiększa dopiero przy przyjęciu.

---

## 5. Diagram wdrożenia

Pokazuje, **gdzie działa system i jak trafia do niego nowa wersja kodu**.

```mermaid
flowchart LR
    subgraph U["Perfumerie i magazyn"]
        B["💻 Przeglądarka internetowa"]
    end

    subgraph AZ["Chmura Microsoft Azure"]
        APP["Kontener z aplikacją webową"]
        DB[("PostgreSQL")]
    end

    subgraph GH["GitHub"]
        REPO["Repozytorium<br/>perfumeria-system"]
        CI["GitHub Actions<br/>testy i budowanie"]
    end

    J["Jira<br/>zadania i sprinty"]

    B -- "HTTPS, logowanie" --> APP
    APP -- "zapytania SQL" --> DB
    REPO -- "push do main" --> CI
    CI -- "wdrożenie nowej wersji" --> APP
    J -. "powiązanie zadań z commitami" .- REPO
```
