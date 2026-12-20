from decimal import Decimal
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from konta.models import Lokalizacja, Przypisanie, Uzytkownik

from .models import Akcesorium, Pojemnosc, Skladnik, Stan


DANE_TESTOWE = str(Path(__file__).resolve().parents[1] / "magazyn" / "dane" / "dane_testowe.json")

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


class ZmianaNazwLokalizacjiTest(TestCase):
    def test_stara_przykladowa_nazwa_zmienia_sie_na_prawdziwa_z_zachowaniem_stanow(self):
        stara = Lokalizacja.objects.create(nazwa="Perfumeria Kraków")
        bergamotka = Skladnik.objects.create(nazwa="Bergamot", czesci_alkoholu=4)
        Stan.objects.create(lokalizacja=stara, skladnik=bergamotka, ilosc=123)
        call_command("wczytaj_dane_startowe", stdout=StringIO())
        stara.refresh_from_db()
        self.assertEqual(stara.nazwa, "Kraków, Józefa 12")
        self.assertEqual(Stan.objects.get(lokalizacja=stara, skladnik=bergamotka).ilosc, 123)
        self.assertFalse(Lokalizacja.objects.filter(nazwa__startswith="Perfumeria ").exists())
        self.assertEqual(Lokalizacja.objects.count(), 11)


class WidokStanowTest(TestCase):
    def setUp(self):
        call_command("wczytaj_dane_startowe", plik=DANE_TESTOWE, stdout=StringIO())
        self.krakow = Lokalizacja.objects.get(nazwa="Kraków, Józefa 12")
        self.gdansk = Lokalizacja.objects.get(nazwa="Gdańsk, Świętego Ducha 21/23")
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


class InwentaryzacjaZerowaTest(TestCase):
    def setUp(self):
        from .models import RuchMagazynowy
        self.Ruch = RuchMagazynowy
        call_command("wczytaj_dane_startowe", plik=DANE_TESTOWE, stdout=StringIO())
        self.krakow = Lokalizacja.objects.get(nazwa="Kraków, Józefa 12")
        self.gdansk = Lokalizacja.objects.get(nazwa="Gdańsk, Świętego Ducha 21/23")
        self.magazyn = Lokalizacja.objects.get(typ="magazyn")
        self.anna = Uzytkownik.objects.create_user("anna", password="x")
        Przypisanie.objects.create(uzytkownik=self.anna, lokalizacja=self.krakow, glowna=True, inwentaryzacja=True)
        Przypisanie.objects.create(uzytkownik=self.anna, lokalizacja=self.gdansk)
        self.bez_inw = Uzytkownik.objects.create_user("bartek", password="x")
        Przypisanie.objects.create(uzytkownik=self.bez_inw, lokalizacja=self.krakow, glowna=True)
        self.marek = Uzytkownik.objects.create_user("marek", password="x", rola=Uzytkownik.Rola.MAGAZYNIER)

    def url(self, lok):
        return reverse("inwentaryzacja_zerowa", args=[lok.pk])

    def stan(self, lok, nazwa):
        return Stan.objects.get(lokalizacja=lok, skladnik__nazwa=nazwa) if Skladnik.objects.filter(nazwa=nazwa).exists() \
            else Stan.objects.get(lokalizacja=lok, akcesorium__nazwa=nazwa)

    def test_uprawnienia(self):
        self.client.force_login(self.anna)
        self.assertEqual(self.client.get(self.url(self.krakow)).status_code, 200)
        self.assertEqual(self.client.get(self.url(self.gdansk)).status_code, 403)  # nie główna
        self.assertEqual(self.client.get(self.url(self.magazyn)).status_code, 403)
        self.client.force_login(self.bez_inw)
        self.assertEqual(self.client.get(self.url(self.krakow)).status_code, 403)  # bez dodatku inwentaryzacja
        self.client.force_login(self.marek)
        self.assertEqual(self.client.get(self.url(self.magazyn)).status_code, 200)
        self.assertEqual(self.client.get(self.url(self.krakow)).status_code, 403)

    def test_zapis_w_jednostkach_z_polki_i_ruchy(self):
        self.client.force_login(self.anna)
        bergamotka = self.stan(self.krakow, "Bergamotka")
        alkohol = self.stan(self.krakow, "Alkohol")
        pudelko = self.stan(self.krakow, "Pudełko 50 ml")
        odp = self.client.post(self.url(self.krakow), {
            f"stan_{bergamotka.pk}": "340,5",
            f"stan_{alkohol.pk}": "17,4",   # litry
            f"stan_{pudelko.pk}": "45",
        })
        self.assertRedirects(odp, f"{reverse('stany')}?lokalizacja={self.krakow.pk}")
        bergamotka.refresh_from_db(); alkohol.refresh_from_db(); pudelko.refresh_from_db()
        self.assertEqual(bergamotka.ilosc, Decimal("340.5"))
        self.assertEqual(alkohol.ilosc, Decimal("17400"))
        self.assertEqual(alkohol.ilosc_tekst, "3 baniaki + 2,4 l")
        self.assertEqual(pudelko.ilosc, 45)
        ruchy = self.Ruch.objects.filter(lokalizacja=self.krakow)
        self.assertEqual(ruchy.count(), 3)
        self.assertTrue(all(r.rodzaj == "korekta" and r.uzytkownik == self.anna for r in ruchy))

    def test_magazyn_wpisuje_olejki_w_kg(self):
        self.client.force_login(self.marek)
        bergamotka = self.stan(self.magazyn, "Bergamotka")
        self.client.post(self.url(self.magazyn), {f"stan_{bergamotka.pk}": "2,5"})
        bergamotka.refresh_from_db()
        self.assertEqual(bergamotka.ilosc, Decimal("2500"))

    def test_ponowny_zapis_bez_zmian_nie_tworzy_ruchow(self):
        self.client.force_login(self.anna)
        bergamotka = self.stan(self.krakow, "Bergamotka")
        self.client.post(self.url(self.krakow), {f"stan_{bergamotka.pk}": "100"})
        self.client.post(self.url(self.krakow), {f"stan_{bergamotka.pk}": "100"})
        self.assertEqual(self.Ruch.objects.count(), 1)
        self.client.post(self.url(self.krakow), {f"stan_{bergamotka.pk}": "90"})
        self.assertEqual(list(self.Ruch.objects.values_list("zmiana_ilosci", flat=True)), [Decimal("-10"), Decimal("100")])

    def test_bledna_wartosc_nic_nie_zapisuje(self):
        self.client.force_login(self.anna)
        bergamotka = self.stan(self.krakow, "Bergamotka")
        wanilia = self.stan(self.krakow, "Wanilia")
        odp = self.client.post(self.url(self.krakow), {f"stan_{bergamotka.pk}": "100", f"stan_{wanilia.pk}": "-5"})
        self.assertEqual(odp.status_code, 200)
        self.assertContains(odp, "Wpisz liczbę większą lub równą zero.")
        self.assertEqual(self.Ruch.objects.count(), 0)
        odp = self.client.post(self.url(self.krakow), {f"stan_{wanilia.pk}": "abc"})
        self.assertContains(odp, "Wpisz liczbę")

    def test_przycisk_widoczny_tylko_z_uprawnieniem(self):
        self.client.force_login(self.anna)
        self.assertContains(self.client.get(reverse("stany")), "inwentaryzacja zerowa")
        self.client.force_login(self.bez_inw)
        self.assertNotContains(self.client.get(reverse("stany")), "inwentaryzacja zerowa")

    def test_historia_w_panelu_tylko_do_odczytu(self):
        admin = Uzytkownik.objects.create_superuser("szef", password="x")
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse("admin:magazyn_ruchmagazynowy_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:magazyn_ruchmagazynowy_add")).status_code, 403)


class HistoriaZmianTest(TestCase):
    """US22: historia zmian stanów z filtrami."""

    def setUp(self):
        from .uslugi import ustaw_stan
        call_command("wczytaj_dane_startowe", plik=DANE_TESTOWE, stdout=StringIO())
        self.krakow = Lokalizacja.objects.get(nazwa="Kraków, Józefa 12")
        self.gdansk = Lokalizacja.objects.get(nazwa="Gdańsk, Świętego Ducha 21/23")
        self.anna = Uzytkownik.objects.create_user("anna", password="x", first_name="Anna")
        Przypisanie.objects.create(uzytkownik=self.anna, lokalizacja=self.krakow, glowna=True, inwentaryzacja=True)
        self.marek = Uzytkownik.objects.create_user("marek", password="x", rola=Uzytkownik.Rola.MAGAZYNIER)
        self.bergamotka = Skladnik.objects.get(nazwa="Bergamotka")
        self.butelka = Akcesorium.objects.get(nazwa="Butelka 50 ml")
        ustaw_stan(Stan.objects.get(lokalizacja=self.krakow, skladnik=self.bergamotka), 120, self.anna, "Liczenie półki")
        ustaw_stan(Stan.objects.get(lokalizacja=self.krakow, akcesorium=self.butelka), 15, self.anna)
        ustaw_stan(Stan.objects.get(lokalizacja=self.gdansk, akcesorium=self.butelka), 99, self.marek, "Gdańsk")

    def test_perfumiarz_widzi_historie_swojej_perfumerii(self):
        self.client.force_login(self.anna)
        odp = self.client.get(reverse("historia"))
        self.assertContains(odp, "Znaleziono zmian: 2.")
        self.assertContains(odp, "+120 ml")
        self.assertContains(odp, "Liczenie półki")
        self.assertNotContains(odp, "+99 szt")  # Gdańsk nie jest jej perfumerią
        self.assertContains(self.client.get(reverse("historia") + f"?lokalizacja={self.gdansk.pk}"), "Brak zmian")

    def test_filtr_po_produkcie_rodzaju_i_dacie(self):
        self.client.force_login(self.marek)
        odp = self.client.get(reverse("historia") + f"?produkt=a{self.butelka.pk}")
        self.assertContains(odp, "Znaleziono zmian: 2.")
        self.assertContains(odp, f'value="a{self.butelka.pk}" selected')
        self.assertContains(self.client.get(reverse("historia") + "?rodzaj=wysylka"), "Brak zmian")
        self.assertContains(self.client.get(reverse("historia") + "?od=2000-01-01&do=2000-01-02"), "Brak zmian")
        odp = self.client.get(reverse("historia") + "?od=2000-01-01")
        self.assertContains(odp, "Znaleziono zmian: 3.")
        self.assertContains(self.client.get(reverse("historia") + "?od=zle"), "Nieprawidłowa data.")


class PrawdziweSkladnikiTest(TestCase):
    def test_lista_bez_duplikatow_i_wycofanie_przykladowych(self):
        uzyta = Skladnik.objects.create(nazwa="Piżmo", czesci_alkoholu=9)
        krakow = Lokalizacja.objects.create(nazwa="Kraków, Józefa 12")
        anna = Uzytkownik.objects.create_user("anna", password="x")
        from .uslugi import zmien_stan
        zmien_stan(Stan.objects.create(lokalizacja=krakow, skladnik=uzyta), 10, "korekta", anna)  # ma historię
        Skladnik.objects.create(nazwa="Wanilia", czesci_alkoholu=9)  # nieużyta
        call_command("wczytaj_dane_startowe", stdout=StringIO())
        nazwy = list(Skladnik.objects.filter(aktywny=True).values_list("nazwa", flat=True))
        self.assertEqual(len(nazwy), 421)
        self.assertEqual(len({n.lower() for n in nazwy}), len(nazwy))
        for n in ("Boisee", "Boisee x iso", "Boisee x oud", "Iso e Super", "Lilly of the Valley", "Vetiveryle Acetate", "L'ombre Solaire", "Orris & Wood"):
            self.assertIn(n, nazwy)
        for n in ("Iso E Super", "lily of the valley", "BoiseeOUD", "CassisCassis"):
            self.assertNotIn(n, nazwy)
        self.assertFalse(Skladnik.objects.filter(nazwa="Wanilia").exists())
        uzyta.refresh_from_db()
        self.assertFalse(uzyta.aktywny)
