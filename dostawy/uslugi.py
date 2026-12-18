"""Operacje na dostawach. Każda zmiana stanu idzie przez magazyn.uslugi.zmien_stan i zostawia ruch."""

import math
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from konta.models import Lokalizacja
from magazyn.models import Akcesorium, RuchMagazynowy, Stan
from magazyn.uslugi import zmien_stan

from .models import Dostawa, PozycjaDostawy


class BladDostawy(Exception):
    pass


def magazyn_glowny():
    magazyn = Lokalizacja.objects.filter(typ=Lokalizacja.Typ.MAGAZYN).order_by("pk").first()
    if magazyn is None:
        raise BladDostawy("W systemie nie ma magazynu głównego.")
    return magazyn


def stan_produktu(lokalizacja, skladnik=None, akcesorium=None):
    if skladnik is not None:
        return Stan.objects.select_related("lokalizacja", "skladnik").get_or_create(lokalizacja=lokalizacja, skladnik=skladnik)[0]
    return Stan.objects.select_related("lokalizacja", "akcesorium").get_or_create(lokalizacja=lokalizacja, akcesorium=akcesorium)[0]


@transaction.atomic
def utworz_zgloszenie(perfumeria, uzytkownik, pozycje, uwagi=""):
    """US7: perfumeria zgłasza, czego potrzebuje. pozycje = [(skladnik, akcesorium, ilosc albo None)]."""
    if not pozycje:
        raise BladDostawy("Zaznacz co najmniej jeden produkt.")
    dostawa = Dostawa.objects.create(
        perfumeria=perfumeria, status=Dostawa.Status.ZGLOSZONA, zglosil=uzytkownik,
        data_zgloszenia=timezone.now(), uwagi=uwagi,
    )
    for skladnik, akcesorium, ilosc in pozycje:
        PozycjaDostawy.objects.create(dostawa=dostawa, skladnik=skladnik, akcesorium=akcesorium, ilosc_prosba=ilosc)
    return dostawa


@dataclass
class PozycjaWysylki:
    skladnik: object = None
    akcesorium: object = None
    piersiowka: object = None  # dla składników; brak przy alkoholu oznacza baniak
    liczba: Decimal = Decimal(0)  # liczba piersiówek / baniaków albo sztuk akcesorium
    pozycja: PozycjaDostawy | None = None  # pozycja ze zgłoszenia, jeśli jest

    @property
    def ilosc(self):
        """Ilość w jednostkach bazy: ml dla składników, jednostka akcesorium dla akcesoriów."""
        if not self.liczba:
            return Decimal(0)
        if self.akcesorium is not None:
            return Decimal(self.liczba)
        if self.piersiowka is not None:
            return Decimal(self.liczba) * self.piersiowka.pojemnosc_ml
        return Decimal(self.liczba) * self.skladnik.baniak_ml


def podpowiedz_opakowanie(skladnik, ilosc_ml):
    """Podpowiedź dla magazyniera: ile piersiówek (albo baniaków) wysłać, żeby pokryć prośbę."""
    if ilosc_ml is None or ilosc_ml <= 0:
        return None, None
    if skladnik.jest_alkoholem and skladnik.baniak_ml:
        return None, math.ceil(ilosc_ml / skladnik.baniak_ml)
    piersiowki = list(Akcesorium.objects.filter(rodzaj=Akcesorium.Rodzaj.PIERSIOWKA, pojemnosc_ml__isnull=False).order_by("pojemnosc_ml"))
    if not piersiowki:
        return None, None
    for p in piersiowki:
        if p.pojemnosc_ml >= ilosc_ml:
            return p, 1
    najwieksza = piersiowki[-1]
    return najwieksza, math.ceil(ilosc_ml / najwieksza.pojemnosc_ml)


@transaction.atomic
def wyslij(perfumeria, uzytkownik, pozycje, liczba_paczek, uwagi="", dostawa=None):
    """US10: magazyn wysyła towar. Stan magazynu spada od razu, dostawa dostaje status „w drodze”."""
    if dostawa is not None:
        dostawa = Dostawa.objects.select_for_update().get(pk=dostawa.pk)
        if dostawa.status != Dostawa.Status.ZGLOSZONA:
            raise BladDostawy("Ta dostawa została już wysłana.")
    if not any(p.ilosc > 0 for p in pozycje):
        raise BladDostawy("Wpisz co najmniej jeden wysyłany produkt.")
    magazyn = magazyn_glowny()
    if dostawa is None:
        dostawa = Dostawa(perfumeria=perfumeria)
    dostawa.status = Dostawa.Status.WYSLANA
    dostawa.wyslal = uzytkownik
    dostawa.data_wyslania = timezone.now()
    dostawa.liczba_paczek = liczba_paczek
    if uwagi:
        dostawa.uwagi = f"{dostawa.uwagi}\n{uwagi}".strip() if dostawa.uwagi else uwagi
    dostawa.save()

    for p in pozycje:
        pozycja = p.pozycja or PozycjaDostawy(dostawa=dostawa, skladnik=p.skladnik, akcesorium=p.akcesorium)
        pozycja.piersiowka = p.piersiowka if p.skladnik is not None else None
        pozycja.liczba_opakowan = int(p.liczba) if p.skladnik is not None and p.liczba else None
        pozycja.ilosc_wyslana = p.ilosc
        pozycja.save()
        if p.ilosc > 0:
            stan = stan_produktu(magazyn, p.skladnik, p.akcesorium)
            zmien_stan(stan, -p.ilosc, RuchMagazynowy.Rodzaj.WYSYLKA, uzytkownik,
                       f"Wysyłka do: {perfumeria}", dostawa=dostawa)
    return dostawa


@transaction.atomic
def przyjmij(dostawa, uzytkownik, straty=None):
    """US14 i US15: perfumeria przyjmuje dostawę. straty = {pozycja_pk: (ilosc, powod)}.

    Do stanu dodawana jest ilość wysłana, a ewentualna strata zapisuje się osobnym ruchem
    typu „strata”, dzięki czemu w historii widać, co przyszło i co przepadło.
    """
    dostawa = Dostawa.objects.select_for_update().get(pk=dostawa.pk)
    if dostawa.status != Dostawa.Status.WYSLANA:
        raise BladDostawy("Tę dostawę można przyjąć tylko wtedy, gdy jest w drodze.")
    straty = {k: v for k, v in (straty or {}).items() if v[0] and v[0] > 0}
    for pozycja in dostawa.pozycje.select_related("skladnik", "akcesorium"):
        if pozycja.ilosc_wyslana <= 0:
            continue
        stan = stan_produktu(dostawa.perfumeria, pozycja.skladnik, pozycja.akcesorium)
        zmien_stan(stan, pozycja.ilosc_wyslana, RuchMagazynowy.Rodzaj.PRZYJECIE, uzytkownik,
                   f"Przyjęcie dostawy nr {dostawa.pk}", dostawa=dostawa)
        if pozycja.pk in straty:
            ilosc, powod = straty[pozycja.pk]
            if ilosc > pozycja.ilosc_wyslana:
                raise BladDostawy(f"{pozycja.produkt}: strata nie może być większa niż ilość wysłana.")
            pozycja.ilosc_stracona = ilosc
            pozycja.powod_straty = powod
            pozycja.save(update_fields=["ilosc_stracona", "powod_straty"])
            zmien_stan(stan, -ilosc, RuchMagazynowy.Rodzaj.STRATA, uzytkownik,
                       f"Strata w dostawie nr {dostawa.pk}" + (f": {powod}" if powod else ""), dostawa=dostawa)
    dostawa.status = Dostawa.Status.PRZYJETA_ZE_STRATAMI if straty else Dostawa.Status.PRZYJETA
    dostawa.przyjal = uzytkownik
    dostawa.data_przyjecia = timezone.now()
    dostawa.save(update_fields=["status", "przyjal", "data_przyjecia"])
    return dostawa
