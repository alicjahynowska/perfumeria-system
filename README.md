# perfumeria-system

[![Testy](https://github.com/alicjahynowska/perfumeria-system/actions/workflows/testy.yml/badge.svg)](https://github.com/alicjahynowska/perfumeria-system/actions/workflows/testy.yml)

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

## Testy

```
docker compose run --rm web python manage.py test
```

Testy uruchamiają się też automatycznie w GitHub Actions przy każdym pull requeście i każdej zmianie w `main`
(plik `.github/workflows/testy.yml`). Wynik widać w pull requeście i w zakładce **Actions**.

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
| `core/` | aplikacja główna: strona startowa, adres `/health/` |
| `templates/` | wspólny szablon stron |
| `docs/` | dokumentacja projektu |
