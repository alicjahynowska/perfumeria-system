# perfumeria-system

[![Wdrożenie](https://github.com/alicjahynowska/perfumeria-system/actions/workflows/wdrozenie.yml/badge.svg)](https://github.com/alicjahynowska/perfumeria-system/actions/workflows/wdrozenie.yml)

System łączący bazę receptur perfum ze stanami magazynowymi sieci perfumerii.

Dokumentacja: [diagram ERD](docs/ERD.md), [diagramy UML](docs/UML.md).

## Technologie
- Python 3.13, Django 5.2 (LTS)
- PostgreSQL 17
- Docker, gunicorn, whitenoise
- GitHub Actions (testy i wdrożenie), Microsoft Azure (hosting)

## Uruchomienie na swoim komputerze

Potrzebny jest [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```
docker compose up --build
```

Aplikacja będzie dostępna pod adresem http://localhost:8000. Docker uruchamia też lokalną bazę PostgreSQL.
Zatrzymanie: `Ctrl + C`, a potem `docker compose down`.

### Pierwsze konto administratora

```
docker compose run --rm web python manage.py createsuperuser
```

Polecenie zapyta o login i hasło. Takie konto ma rolę **Administrator** i dostęp do panelu `/admin/`,
gdzie zakłada się konta pozostałych pracowników, nadaje role i przypisuje perfumiarzy do perfumerii.

### Dane startowe

```
docker compose run --rm web python manage.py wczytaj_dane_startowe
```

Wczytuje lokalizacje, składniki, akcesoria i zestawy akcesoriów dla pojemności 30, 50 i 100 ml
z pliku `magazyn/dane/dane_startowe.json` i tworzy pozycje stanów (na start 0).
Polecenie można uruchamiać wielokrotnie, niczego nie dubluje.

## Testy

```
docker compose run --rm web python manage.py test
```

Testy uruchamiają się też automatycznie w GitHub Actions przy każdym pull requeście i każdej zmianie w `main`
(plik `.github/workflows/testy.yml`). Wynik widać w pull requeście i w zakładce **Actions**.

## Wdrożenie (Azure)

Aplikacja działa w **Azure Container Apps**, a baza w **Azure Database for PostgreSQL**.
Po każdej zmianie w `main` workflow `.github/workflows/wdrozenie.yml`:
1. uruchamia testy,
2. buduje obraz Dockera i wysyła go do GitHub Container Registry (`ghcr.io/alicjahynowska/perfumeria-system`),
3. loguje się do Azure bez hasła (OpenID Connect) i podmienia wersję aplikacji,
4. sprawdza, czy nowa wersja odpowiada pod `/health/`.

Jednorazowe przygotowanie Azure wykonuje skrypt `scripts/azure_przygotowanie.sh` uruchamiany w Azure Cloud Shell.
Hasło do bazy i klucz aplikacji są przechowywane tylko jako sekrety aplikacji w Azure.

## Konfiguracja

Ustawienia są czytane ze zmiennych środowiskowych (wzór w pliku `.env.example`).
Hasła i klucze nie są zapisywane w kodzie.

| Zmienna | Co oznacza |
|---|---|
| `DJANGO_SECRET_KEY` | tajny klucz aplikacji |
| `DJANGO_DEBUG` | `true` tylko lokalnie |
| `DJANGO_ALLOWED_HOSTS` | adresy, pod którymi działa aplikacja, po przecinku |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | pełne adresy z https, np. `https://perfumeria.azurewebsites.net` |
| `DATABASE_URL` | adres bazy, np. `postgres://uzytkownik:haslo@host:5432/perfumeria` |

## Struktura

| Folder | Zawartość |
|---|---|
| `config/` | ustawienia i adresy URL projektu |
| `konta/` | użytkownicy, role, lokalizacje i przypisania do perfumerii, logowanie |
| `magazyn/` | składniki, akcesoria, pojemności, zestawy akcesoriów, stany i dane startowe |
| `receptury/` | klienci, receptury, składniki receptur (ml i krople), suma i mnożnik, wyszukiwanie |
| `core/` | strona startowa, strona magazynu, adres `/health/` |
| `templates/` | wspólny szablon stron |
| `docs/` | dokumentacja projektu |
