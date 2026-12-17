from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from konta.models import Lokalizacja, Przypisanie, Uzytkownik

from .models import Akcesorium, Pojemnosc, Skladnik, Stan


class FormatowanieStanuTest(TestCase):
    def setUp(self):
        self.perfumeria = Lokalizacja.objects.create(nazwa="Kraków")
        self.magazyn = Lokalizacja.objects.create(nazwa="Magazyn", typ=Lokalizacja.Typ.MAGAZYN)
        self.alkohol = Skladnik.objects.create(nazwa="Alkohol", jest_alkoholem=True, baniak_ml=5000)
        self.bergamotka = Skladnik.objects.create(nazwa="Bergamotka", czesci_alkoholu=4)
        self.pudelko = Akcesorium.objects.create(nazwa="Pudełko 50 ml", rodzaj="pudelko")

    def tekst(self, lokalizacja, ilosc, skladnik=None, akcesorium=None):
        return Stan(lokalizacja=lokalizacja, skladnik=skladnik, akcesorium=akcesorium, ilosc=Decimal(ilosc)).ilosc_tekst

    def test_alkohol_w_baniakach(self):
        self.assertEqual(self.tekst(self.perfumeria, "17400", self.alkohol), "3 baniaki + 2,4 l")
        self.assertEqual(self.tekst(self.perfumeria, "5000", self.alkohol), "1 baniak")
        self.assertEqual(self.tekst(self.perfumeria, "25000", self.alkohol), "5 baniaków")
        self.assertEqual(self.tekst(self.perfumeria, "300", self.alkohol), "0,3 l")
        self.assertEqual(self.tekst(self.perfumeria, "-300", self.alkohol), "-0,3 l")

    def test_olejek_w_perfumerii_w_ml_a_w_magazynie_w_kg(self):
        self.assertEqual(self.tekst(self.perfumeria, "340.5", self.bergamotka), "340,5 ml")
        self.assertEqual(self.tekst(self.magazyn, "2500", self.bergamotka), "2,5 kg")

    def test_akcesorium_w_sztukach(self):
        self.assertEqual(self.tekst(self.perfumeria, "45", akcesorium=self.pudelko), "45 szt")

    def test_stan_musi_dotyczyc_skladnika_albo_akcesorium(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Stan.objects.create(lokalizacja=self.perfumeria)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Stan.objects.create(lokalizacja=self.perfumeria, skladnik=self.bergamotka, akcesorium=self.pudelko)

    def test_jeden_stan_produktu_w_lokalizacji(self):
        Stan.objects.create(lokalizacja=self.perfumeria, skladnik=self.bergamotka)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Stan.objects.create(lokalizacja=self.perfumeria, skladnik=self.bergamotka)

    def test_ponizej_minimum(self):
        s = Stan.objects.create(lokalizacja=self.perfumeria, skladnik=self.bergamotka, ilosc=50, stan_minimalny=100)
        Stan.objects.create(lokalizacja=self.magazyn, skladnik=self.bergamotka, ilosc=500, stan_minimalny=100)
        self.assertTrue(s.ponizej_minimum)
        self.assertEqual(list(Stan.objects.ponizej_minimum()), [s])


class DaneStartoweTest(TestCase):
    def test_wczytanie_i_ponowne_wczytanie(self):
        call_command("wczytaj_dane_startowe", stdout=StringIO())
        liczba_stanow = Stan.objects.count()
        self.assertEqual(Lokalizacja.objects.filter(typ="magazyn").count(), 1)
        self.assertEqual(Lokalizacja.objects.filter(typ="perfumeria").count(), 10)
        p50 = Pojemnosc.objects.get(ml=50, typ="butelka")
        self.assertEqual(
            sorted(p50.akcesoria.values_list("rodzaj", flat=True)),
            sorted(["butelka", "atomizer", "korek", "pierscien", "etykieta", "pudelko"]),
        )
        self.assertEqual(liczba_stanow, Lokalizacja.objects.count() * (Skladnik.objects.count() + Akcesorium.objects.count()))
        call_command("wczytaj_dane_startowe", stdout=StringIO())
        self.assertEqual(Stan.objects.count(), liczba_stanow)


class WidokStanowTest(TestCase):
    def setUp(self):
        call_command("wczytaj_dane_startowe", stdout=StringIO())
        self.krakow = Lokalizacja.objects.get(nazwa="Perfumeria Kraków")
        self.gdansk = Lokalizacja.objects.get(nazwa="Perfumeria Gdańsk")
        self.anna = Uzytkownik.objects.create_user("anna", password="x")
        Przypisanie.objects.create(uzytkownik=self.anna, lokalizacja=self.krakow, glowna=True)
        self.marek = Uzytkownik.objects.create_user("marek", password="x", rola=Uzytkownik.Rola.MAGAZYNIER)
        stan = Stan.objects.get(lokalizacja=self.krakow, skladnik__nazwa="Bergamotka")
        stan.ilosc, stan.stan_minimalny = 50, 200
        stan.save()

    def test_perfumiarz_widzi_swoja_perfumerie_i_wyroznienie(self):
        self.client.force_login(self.anna)
        odp = self.client.get(reverse("stany"))
        self.assertEqual(odp.context["wybrana"], self.krakow)
        self.assertContains(odp, "poniżej minimum")
        self.assertContains(odp, "0 baniaków")

    def test_perfumiarz_nie_widzi_cudzej_perfumerii(self):
        self.client.force_login(self.anna)
        odp = self.client.get(reverse("stany"), {"lokalizacja": self.gdansk.pk})
        self.assertEqual(odp.status_code, 404)

    def test_magazynier_widzi_wszystkie_lokalizacje(self):
        self.client.force_login(self.marek)
        odp = self.client.get(reverse("stany"), {"lokalizacja": self.gdansk.pk})
        self.assertEqual(odp.status_code, 200)
        self.assertEqual(len(odp.context["lokalizacje"]), 11)

    def test_perfumiarz_bez_przypisania(self):
        self.client.force_login(Uzytkownik.objects.create_user("nowy", password="x"))
        self.assertContains(self.client.get(reverse("stany")), "Nie masz przypisanej")

    def test_administrator_ustawia_minimum_w_panelu(self):
        admin = Uzytkownik.objects.create_superuser("szef", password="x")
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse("admin:magazyn_stan_changelist")).status_code, 200)
