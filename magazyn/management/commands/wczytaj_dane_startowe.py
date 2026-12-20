import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import ProtectedError

from konta.models import Lokalizacja
from magazyn.models import Akcesorium, Pojemnosc, Skladnik, Stan, ZestawAkcesoriow

DOMYSLNY_PLIK = Path(__file__).resolve().parents[2] / "dane" / "dane_startowe.json"


class Command(BaseCommand):
    help = "Wczytuje lokalizacje, składniki, akcesoria i zestawy akcesoriów. Można uruchamiać wielokrotnie."

    def add_arguments(self, parser):
        parser.add_argument("--plik", default=str(DOMYSLNY_PLIK), help="Plik JSON z danymi startowymi")

    @transaction.atomic
    def handle(self, *args, **opcje):
        dane = json.loads(Path(opcje["plik"]).read_text(encoding="utf-8"))

        for l in dane["lokalizacje"]:
            # Zmiana nazwy: lokalizacja wczytana wcześniej pod starą nazwą zachowuje stany, przypisania i historię.
            stara = l.get("poprzednia_nazwa")
            if stara and not Lokalizacja.objects.filter(nazwa=l["nazwa"]).exists():
                Lokalizacja.objects.filter(nazwa=stara).update(nazwa=l["nazwa"])
            Lokalizacja.objects.update_or_create(nazwa=l["nazwa"], defaults={"typ": l["typ"]})
        for s in dane["skladniki"]:
            Skladnik.objects.update_or_create(nazwa=s["nazwa"], defaults={k: v for k, v in s.items() if k != "nazwa"})
        # Dawne przykładowe składniki: usuwamy, a jeśli są już użyte (receptury, historia), tylko wyłączamy.
        wycofane = 0
        for nazwa in dane.get("wycofane_skladniki", []):
            skladnik = Skladnik.objects.filter(nazwa=nazwa).first()
            if skladnik is None:
                continue
            try:
                with transaction.atomic():
                    skladnik.delete()
            except ProtectedError:
                Skladnik.objects.filter(pk=skladnik.pk).update(aktywny=False)
            wycofane += 1
        for a in dane["akcesoria"]:
            Akcesorium.objects.update_or_create(nazwa=a["nazwa"], defaults={k: v for k, v in a.items() if k != "nazwa"})
        for p in dane["pojemnosci"]:
            pojemnosc, _ = Pojemnosc.objects.get_or_create(ml=p["ml"], typ=p["typ"])
            for nazwa in p.get("zestaw", []):
                ZestawAkcesoriow.objects.get_or_create(pojemnosc=pojemnosc, akcesorium=Akcesorium.objects.get(nazwa=nazwa))

        # Każda lokalizacja dostaje pozycję stanu (na start 0) dla każdego produktu.
        nowe = 0
        for lokalizacja in Lokalizacja.objects.all():
            for s in Skladnik.objects.filter(aktywny=True):
                nowe += Stan.objects.get_or_create(lokalizacja=lokalizacja, skladnik=s)[1]
            for a in Akcesorium.objects.all():
                nowe += Stan.objects.get_or_create(lokalizacja=lokalizacja, akcesorium=a)[1]

        self.stdout.write(self.style.SUCCESS(
            f"Gotowe: {Lokalizacja.objects.count()} lokalizacji, {Skladnik.objects.count()} składników, "
            f"{Akcesorium.objects.count()} akcesoriów, {Pojemnosc.objects.count()} pojemności, nowych pozycji stanu: {nowe}, "
            f"wycofanych przykładowych składników: {wycofane}."
        ))
