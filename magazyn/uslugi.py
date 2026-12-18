"""Operacje na stanach. Każda zmiana stanu przechodzi tędy i zostawia ruch magazynowy."""

from decimal import Decimal

from django.db import transaction
from django.db.models import F

from .models import RuchMagazynowy, Stan


@transaction.atomic
def zmien_stan(stan, zmiana, rodzaj, uzytkownik, notatka="", **powiazania):
    """Zmienia stan o podaną ilość (plus albo minus) i zapisuje ruch magazynowy."""
    zmiana = Decimal(zmiana)
    if zmiana == 0:
        return None
    Stan.objects.filter(pk=stan.pk).update(ilosc=F("ilosc") + zmiana)
    stan.refresh_from_db(fields=["ilosc"])
    return RuchMagazynowy.objects.create(
        lokalizacja_id=stan.lokalizacja_id,
        skladnik_id=stan.skladnik_id,
        akcesorium_id=stan.akcesorium_id,
        zmiana_ilosci=zmiana,
        rodzaj=rodzaj,
        uzytkownik=uzytkownik,
        notatka=notatka,
        **powiazania,
    )


@transaction.atomic
def ustaw_stan(stan, nowa_ilosc, uzytkownik, notatka=""):
    """Korekta: ustawia stan na podaną wartość. Różnica zapisuje się jako ruch typu korekta."""
    biezacy = Stan.objects.select_for_update().get(pk=stan.pk)
    return zmien_stan(biezacy, Decimal(nowa_ilosc) - biezacy.ilosc, RuchMagazynowy.Rodzaj.KOREKTA, uzytkownik, notatka)
