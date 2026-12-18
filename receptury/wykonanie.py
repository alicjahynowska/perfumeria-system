"""Liczenie zużycia przy wykonaniu perfum i zapis wykonania razem z odjęciem stanów."""

from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction

from magazyn.models import RuchMagazynowy, Skladnik, Stan
from magazyn.uslugi import zmien_stan

from .models import Wykonanie, oblicz_mnoznik

GROSZ = Decimal("0.01")


class BladWykonania(Exception):
    pass


@dataclass
class PozycjaZuzycia:
    stan: Stan
    ilosc: Decimal = Decimal(0)
    skad: list = field(default_factory=list)

    @property
    def po(self):
        return self.stan.ilosc - self.ilosc

    @property
    def ponizej_zera(self):
        return self.po < 0

    @property
    def ponizej_minimum(self):
        return self.po < self.stan.stan_minimalny

    @property
    def ilosc_tekst(self):
        return self.stan.formatuj(self.ilosc)

    @property
    def po_tekst(self):
        return self.stan.formatuj(self.po)


def oblicz_zuzycie(receptura, pojemnosc, liczba_sztuk, lokalizacja):
    """Zwraca (mnożnik, lista PozycjaZuzycia) bez zmieniania stanów."""
    mnoznik = oblicz_mnoznik(receptura.suma_ml, pojemnosc.ml)
    if mnoznik is None:
        raise BladWykonania("Receptura ma sumę 0 ml, nie da się policzyć mnożnika.")
    alkohol = Skladnik.objects.filter(jest_alkoholem=True).first()
    pozycje = {}

    def dodaj(skladnik=None, akcesorium=None, ilosc=Decimal(0), skad=""):
        stan, _ = Stan.objects.select_related("lokalizacja", "skladnik", "akcesorium").get_or_create(
            lokalizacja=lokalizacja, skladnik=skladnik, akcesorium=akcesorium
        )
        p = pozycje.setdefault(stan.pk, PozycjaZuzycia(stan=stan))
        p.ilosc += ilosc
        if skad:
            p.skad.append(skad)

    for poz in receptura.pozycje.select_related("skladnik"):
        s = poz.skladnik
        mieszanka = poz.ilosc_ml * mnoznik * liczba_sztuk
        if s.jest_alkoholem or s.wysylany_rozrobiony or not s.czesci_alkoholu:
            dodaj(skladnik=s, ilosc=mieszanka)
        else:
            if alkohol is None:
                raise BladWykonania("W systemie nie ma składnika oznaczonego jako alkohol.")
            olejek = mieszanka / (1 + s.czesci_alkoholu)
            dodaj(skladnik=s, ilosc=olejek)
            dodaj(skladnik=alkohol, ilosc=mieszanka - olejek, skad=s.nazwa)

    for z in pojemnosc.zestaw.select_related("akcesorium"):
        a = z.akcesorium
        ilosc = Decimal(z.ilosc * liczba_sztuk)
        if a.jednostka == "g" and a.waga_sztuki_g:
            ilosc *= a.waga_sztuki_g
        dodaj(akcesorium=a, ilosc=ilosc)

    lista = list(pozycje.values())
    for p in lista:
        p.ilosc = p.ilosc.quantize(GROSZ)
    lista.sort(key=lambda p: (p.stan.akcesorium_id is not None, not (p.stan.skladnik and p.stan.skladnik.jest_alkoholem), str(p.stan.produkt)))
    return mnoznik, lista


@transaction.atomic
def zapisz_wykonanie(receptura, pojemnosc, liczba_sztuk, lokalizacja, uzytkownik, pierwsze=False):
    mnoznik, zuzycie = oblicz_zuzycie(receptura, pojemnosc, liczba_sztuk, lokalizacja)
    wykonanie = Wykonanie.objects.create(
        receptura=receptura, lokalizacja=lokalizacja, uzytkownik=uzytkownik, pojemnosc=pojemnosc,
        mnoznik=mnoznik, liczba_sztuk=liczba_sztuk, pierwsze=pierwsze,
    )
    for p in zuzycie:
        zmien_stan(p.stan, -p.ilosc, RuchMagazynowy.Rodzaj.WYKONANIE, uzytkownik,
                   notatka=f"Wykonanie: {receptura}", wykonanie=wykonanie)
    return wykonanie, zuzycie
