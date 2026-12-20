from decimal import Decimal
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from konta.models import Lokalizacja, Przypisanie, Uzytkownik
from magazyn.models import Akcesorium, RuchMagazynowy, Skladnik, Stan

from .models import Dostawa, PozycjaDostawy


DANE_TESTOWE = str(Path(__file__).resolve().parents[1] / "magazyn" / "dane" / "dane_testowe.json")

class DostawyTest(TestCase):
    """Cały proces: zgłoszenie z perfumerii → wysyłka z magazynu → przyjęcie (ze stratami lub bez)."""

    @classmethod
    def setUpTestData(cls):
        call_command("wczytaj_dane_startowe", plik=DANE_TESTOWE, stdout=StringIO())
        cls.krakow = Lokalizacja.objects.get(nazwa="Kraków, Józefa 12")
        cls.gdansk = Lokalizacja.objects.get(nazwa="Gdańsk, Świętego Ducha 21/23")
        cls.magazyn = Lokalizacja.objects.get(typ=Lokalizacja.Typ.MAGAZYN)
        cls.anna = Uzytkownik.objects.create_user("anna", password="x")  # inwentaryzacja w Krakowie
        Przypisanie.objects.create(uzytkownik=cls.anna, lokalizacja=cls.krakow, glowna=True, inwentaryzacja=True)
        cls.ewa = Uzytkownik.objects.create_user("ewa", password="x")  # Kraków bez inwentaryzacji
        Przypisanie.objects.create(uzytkownik=cls.ewa, lokalizacja=cls.krakow, glowna=True)
        cls.piotr = Uzytkownik.objects.create_user("piotr", password="x")  # inna perfumeria
        Przypisanie.objects.create(uzytkownik=cls.piotr, lokalizacja=cls.gdansk, glowna=True, inwentaryzacja=True)
        cls.marek = Uzytkownik.objects.create_user("marek", password="x", rola=Uzytkownik.Rola.MAGAZYNIER)

        cls.bergamotka = Skladnik.objects.get(nazwa="Bergamotka")
        cls.alkohol = Skladnik.objects.get(jest_alkoholem=True)
        cls.butelka = Akcesorium.objects.get(nazwa="Butelka 50 ml")
        cls.p500 = Akcesorium.objects.get(nazwa="Piersiówka 500 ml")
        cls.p200 = Akcesorium.objects.get(nazwa="Piersiówka 200 ml")
        for produkt, ilosc in [(cls.bergamotka, 10000), (cls.alkohol, 50000), (cls.butelka, 500)]:
            Stan.objects.filter(pk=cls.stan(cls.magazyn, produkt).pk).update(ilosc=ilosc)
        Stan.objects.filter(pk=cls.stan(cls.krakow, cls.bergamotka).pk).update(ilosc=50, stan_minimalny=200)
        Stan.objects.filter(pk=cls.stan(cls.krakow, cls.butelka).pk).update(ilosc=3, stan_minimalny=10)

    @staticmethod
    def stan(lokalizacja, produkt):
        pole = "skladnik" if isinstance(produkt, Skladnik) else "akcesorium"
        return Stan.objects.select_related("lokalizacja", "skladnik", "akcesorium").get(lokalizacja=lokalizacja, **{pole: produkt})

    def ilosc(self, lokalizacja, produkt):
        return self.stan(lokalizacja, produkt).ilosc

    # ---------- pomocnicze kroki procesu ----------

    def zglos(self):
        sb, sbut = self.stan(self.krakow, self.bergamotka), self.stan(self.krakow, self.butelka)
        self.client.force_login(self.anna)
        odp = self.client.post(reverse("zglos", args=[self.krakow.pk]), {
            f"zamow_{sb.pk}": "1", f"ilosc_{sb.pk}": "150",
            f"zamow_{sbut.pk}": "1", f"ilosc_{sbut.pk}": "",
            "uwagi": "Pilne przed weekendem",
        })
        dostawa = Dostawa.objects.get()
        self.assertRedirects(odp, reverse("dostawa", args=[dostawa.pk]))
        return dostawa

    def wyslij(self, dostawa, wiersze_dodatkowe=None):
        pb = dostawa.pozycje.get(skladnik=self.bergamotka)
        pbut = dostawa.pozycje.get(akcesorium=self.butelka)
        dane = {
            "pozycja_0": pb.pk, "produkt_0": f"s{self.bergamotka.pk}", "opakowanie_0": self.p500.pk, "liczba_0": "2",
            "pozycja_1": pbut.pk, "produkt_1": f"a{self.butelka.pk}", "opakowanie_1": "", "liczba_1": "7",
            "produkt_2": f"s{self.alkohol.pk}", "opakowanie_2": "baniak", "liczba_2": "1",
            "produkt_3": "", "opakowanie_3": "", "liczba_3": "",
            "liczba_paczek": "2",
        }
        dane.update(wiersze_dodatkowe or {})
        self.client.force_login(self.marek)
        return self.client.post(reverse("wyslij", args=[dostawa.pk]), dane)

    # ---------- US7 ----------

    def test_zgloszenie_podpowiada_produkty_ponizej_minimum(self):
        self.client.force_login(self.anna)
        odp = self.client.get(reverse("zglos", args=[self.krakow.pk]))
        sb = self.stan(self.krakow, self.bergamotka)
        self.assertContains(odp, f'name="zamow_{sb.pk}" id="zamow_{sb.pk}" value="1" checked')
        self.assertContains(odp, f'name="ilosc_{sb.pk}" value="150"')
        self.assertNotContains(odp, "Piersiówka 500 ml")  # piersiówek się nie zamawia

    def test_zgloszenie_zapisuje_pozycje_z_iloscia_opcjonalna(self):
        dostawa = self.zglos()
        self.assertEqual(dostawa.status, Dostawa.Status.ZGLOSZONA)
        self.assertEqual(dostawa.zglosil, self.anna)
        self.assertEqual(dostawa.pozycje.get(skladnik=self.bergamotka).ilosc_prosba, Decimal("150"))
        self.assertIsNone(dostawa.pozycje.get(akcesorium=self.butelka).ilosc_prosba)
        self.assertEqual(RuchMagazynowy.objects.count(), 0)  # zgłoszenie nie zmienia stanów

    def test_zglosic_moze_tylko_perfumiarz_z_inwentaryzacja_w_swojej_perfumerii(self):
        for kto in (self.ewa, self.piotr, self.marek):
            self.client.force_login(kto)
            self.assertEqual(self.client.get(reverse("zglos", args=[self.krakow.pk])).status_code, 403)

    # ---------- US9, US10 ----------

    def test_magazyn_widzi_zgloszenie_i_podpowiedz_opakowania(self):
        dostawa = self.zglos()
        self.client.force_login(self.marek)
        odp = self.client.get(reverse("magazyn"))
        self.assertContains(odp, "Zgłoszenia z perfumerii")
        self.assertContains(odp, reverse("dostawa", args=[dostawa.pk]))
        odp = self.client.get(reverse("wyslij", args=[dostawa.pk]))
        # 150 ml mieści się w piersiówce 200 ml
        self.assertContains(odp, f'<option value="{self.p200.pk}" selected>')
        self.assertContains(odp, "150 ml")

    def test_wysylka_zmniejsza_stan_magazynu_a_perfumeria_czeka(self):
        dostawa = self.zglos()
        odp = self.wyslij(dostawa)
        self.assertRedirects(odp, reverse("dostawa", args=[dostawa.pk]))
        dostawa.refresh_from_db()
        self.assertEqual(dostawa.status, Dostawa.Status.WYSLANA)
        self.assertEqual(dostawa.liczba_paczek, 2)
        self.assertEqual(self.ilosc(self.magazyn, self.bergamotka), Decimal("9000"))
        self.assertEqual(self.ilosc(self.magazyn, self.alkohol), Decimal("45000"))
        self.assertEqual(self.ilosc(self.magazyn, self.butelka), Decimal("493"))
        self.assertEqual(self.ilosc(self.krakow, self.bergamotka), Decimal("50"))  # jeszcze nie przyjęta
        self.assertEqual(RuchMagazynowy.objects.filter(rodzaj="wysylka", dostawa=dostawa).count(), 3)
        p = dostawa.pozycje.get(skladnik=self.bergamotka)
        self.assertEqual((p.ilosc_wyslana, p.liczba_opakowan, p.piersiowka), (Decimal("1000"), 2, self.p500))
        self.assertIn("2 × piersiówka 500 ml", p.wyslana_tekst)

    def test_wysylka_bez_zgloszenia(self):
        self.client.force_login(self.marek)
        self.assertContains(self.client.get(reverse("nowa_wysylka")), "Dalej")
        odp = self.client.post(reverse("nowa_wysylka"), {
            "perfumeria": self.gdansk.pk,
            "produkt_0": f"a{self.butelka.pk}", "opakowanie_0": "", "liczba_0": "20",
            "liczba_paczek": "1",
        })
        dostawa = Dostawa.objects.get()
        self.assertRedirects(odp, reverse("dostawa", args=[dostawa.pk]))
        self.assertEqual((dostawa.perfumeria, dostawa.status, dostawa.zglosil), (self.gdansk, Dostawa.Status.WYSLANA, None))
        self.assertEqual(self.ilosc(self.magazyn, self.butelka), Decimal("480"))

    def test_wysylka_bledy_formularza_nic_nie_zmieniaja(self):
        dostawa = self.zglos()
        odp = self.wyslij(dostawa, {"opakowanie_0": ""})  # olejek bez piersiówki
        self.assertContains(odp, "Wybierz piersiówkę.")
        odp = self.wyslij(dostawa, {"produkt_3": f"a{self.butelka.pk}", "liczba_3": "1"})  # ten sam produkt dwa razy
        self.assertContains(odp, "Każdy produkt może wystąpić tylko raz.")
        odp = self.wyslij(dostawa, {"liczba_paczek": "0"})
        self.assertContains(odp, "Liczba paczek")
        self.assertEqual(RuchMagazynowy.objects.count(), 0)
        self.assertEqual(Dostawa.objects.get().status, Dostawa.Status.ZGLOSZONA)

    def test_perfumiarz_nie_wysyla(self):
        dostawa = self.zglos()
        self.client.force_login(self.anna)
        self.assertEqual(self.client.get(reverse("wyslij", args=[dostawa.pk])).status_code, 403)

    # ---------- US13, US14, US15, US16 ----------

    def test_dostawa_w_drodze_widoczna_tylko_w_swojej_perfumerii(self):
        dostawa = self.zglos()
        self.wyslij(dostawa)
        self.client.force_login(self.ewa)
        odp = self.client.get(reverse("dostawy"))
        self.assertContains(odp, "W drodze")
        self.assertContains(odp, reverse("dostawa", args=[dostawa.pk]))
        self.client.force_login(self.piotr)
        self.assertNotContains(self.client.get(reverse("dostawy")), reverse("dostawa", args=[dostawa.pk]))
        self.assertEqual(self.client.get(reverse("dostawa", args=[dostawa.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("przyjmij", args=[dostawa.pk])).status_code, 404)

    def test_przyjecie_jednym_kliknieciem(self):
        dostawa = self.zglos()
        self.wyslij(dostawa)
        self.client.force_login(self.ewa)  # przyjąć może każdy perfumiarz z tej perfumerii
        self.assertContains(self.client.get(reverse("dostawa", args=[dostawa.pk])), "Przyjmij dostawę")
        odp = self.client.post(reverse("przyjmij", args=[dostawa.pk]), {"akcja": "calosc", "strata_1": "5"})
        self.assertRedirects(odp, reverse("dostawa", args=[dostawa.pk]))
        dostawa.refresh_from_db()
        self.assertEqual((dostawa.status, dostawa.przyjal), (Dostawa.Status.PRZYJETA, self.ewa))
        self.assertEqual(self.ilosc(self.krakow, self.bergamotka), Decimal("1050"))
        self.assertEqual(self.ilosc(self.krakow, self.butelka), Decimal("10"))
        self.assertEqual(self.ilosc(self.krakow, self.alkohol), Decimal("5000"))
        # drugi raz nie można przyjąć
        self.client.post(reverse("przyjmij", args=[dostawa.pk]), {"akcja": "calosc"})
        self.assertEqual(self.ilosc(self.krakow, self.butelka), Decimal("10"))

    def test_przyjecie_ze_stratami_i_rozbieznosc_w_magazynie(self):
        dostawa = self.zglos()
        self.wyslij(dostawa)
        pbut = dostawa.pozycje.get(akcesorium=self.butelka)
        self.client.force_login(self.anna)
        odp = self.client.post(reverse("przyjmij", args=[dostawa.pk]), {
            "akcja": "straty", f"strata_{pbut.pk}": "2", f"powod_{pbut.pk}": "zbite w transporcie",
        })
        self.assertRedirects(odp, reverse("dostawa", args=[dostawa.pk]))
        dostawa.refresh_from_db()
        self.assertEqual(dostawa.status, Dostawa.Status.PRZYJETA_ZE_STRATAMI)
        self.assertEqual(self.ilosc(self.krakow, self.butelka), Decimal("8"))  # 3 + 7 − 2
        self.assertEqual(self.ilosc(self.krakow, self.bergamotka), Decimal("1050"))
        strata = RuchMagazynowy.objects.get(rodzaj="strata")
        self.assertEqual((strata.zmiana_ilosci, strata.dostawa), (Decimal("-2"), dostawa))
        self.assertIn("zbite w transporcie", strata.notatka)

        self.client.force_login(self.marek)
        odp = self.client.get(reverse("magazyn"))
        self.assertContains(odp, "Butelka 50 ml: 2 szt (zbite w transporcie)")
        odp = self.client.get(reverse("nowa_wysylka") + f"?ponownie={dostawa.pk}")
        self.assertContains(odp, "Ponowna wysyłka")
        self.assertContains(odp, 'name="liczba_0" value="2"')
        self.client.post(reverse("wyjasnij", args=[dostawa.pk]))
        self.assertContains(self.client.get(reverse("magazyn")), "Brak niewyjaśnionych strat.")

    def test_strata_wieksza_niz_wyslane_jest_bledem(self):
        dostawa = self.zglos()
        self.wyslij(dostawa)
        pbut = dostawa.pozycje.get(akcesorium=self.butelka)
        self.client.force_login(self.anna)
        odp = self.client.post(reverse("przyjmij", args=[dostawa.pk]), {"akcja": "straty", f"strata_{pbut.pk}": "8"})
        self.assertContains(odp, "Wysłano tylko 7 szt")
        odp = self.client.post(reverse("przyjmij", args=[dostawa.pk]), {"akcja": "straty"})
        self.assertContains(odp, "Wpisz ilość straconą")
        self.assertEqual(Dostawa.objects.get().status, Dostawa.Status.WYSLANA)
        self.assertEqual(self.ilosc(self.krakow, self.butelka), Decimal("3"))

    # ---------- US12 ----------

    def test_magazyn_ostrzega_o_niskim_stanie(self):
        Stan.objects.filter(pk=self.stan(self.magazyn, self.bergamotka).pk).update(stan_minimalny=20000)
        self.client.force_login(self.marek)
        odp = self.client.get(reverse("magazyn"))
        self.assertContains(odp, "Niski stan w magazynie")
        self.assertContains(odp, "10 kg")  # brakuje 10 kg do minimum


class KorektaStanuTest(TestCase):
    """US23: ręczna korekta pojedynczego produktu."""

    def setUp(self):
        call_command("wczytaj_dane_startowe", plik=DANE_TESTOWE, stdout=StringIO())
        self.krakow = Lokalizacja.objects.get(nazwa="Kraków, Józefa 12")
        self.magazyn = Lokalizacja.objects.get(typ=Lokalizacja.Typ.MAGAZYN)
        self.anna = Uzytkownik.objects.create_user("anna", password="x")
        Przypisanie.objects.create(uzytkownik=self.anna, lokalizacja=self.krakow, glowna=True, inwentaryzacja=True)
        self.ewa = Uzytkownik.objects.create_user("ewa", password="x")
        Przypisanie.objects.create(uzytkownik=self.ewa, lokalizacja=self.krakow, glowna=True)
        self.marek = Uzytkownik.objects.create_user("marek", password="x", rola=Uzytkownik.Rola.MAGAZYNIER)
        self.stan = Stan.objects.get(lokalizacja=self.krakow, skladnik__nazwa="Bergamotka")
        Stan.objects.filter(pk=self.stan.pk).update(ilosc=50)

    def test_korekta_zapisuje_ruch_z_notatka(self):
        self.client.force_login(self.anna)
        self.assertContains(self.client.get(reverse("stany")), reverse("korekta", args=[self.stan.pk]))
        odp = self.client.post(reverse("korekta", args=[self.stan.pk]), {"ilosc": "40,5", "notatka": "rozlany olejek"})
        self.assertRedirects(odp, f"{reverse('stany')}?lokalizacja={self.krakow.pk}")
        self.stan.refresh_from_db()
        self.assertEqual(self.stan.ilosc, Decimal("40.5"))
        ruch = RuchMagazynowy.objects.get()
        self.assertEqual((ruch.rodzaj, ruch.zmiana_ilosci, ruch.uzytkownik), ("korekta", Decimal("-9.5"), self.anna))
        self.assertEqual(ruch.notatka, "Korekta: rozlany olejek")
        odp = self.client.get(reverse("korekta", args=[self.stan.pk]))
        self.assertContains(odp, "Ostatnie zmiany")
        self.assertContains(odp, "-9,5 ml")

    def test_kto_moze_poprawiac(self):
        self.client.force_login(self.ewa)
        self.assertEqual(self.client.get(reverse("korekta", args=[self.stan.pk])).status_code, 403)
        self.assertNotContains(self.client.get(reverse("stany")), "Popraw")
        self.client.force_login(self.marek)
        self.assertEqual(self.client.get(reverse("korekta", args=[self.stan.pk])).status_code, 403)
        stan_magazynu = Stan.objects.get(lokalizacja=self.magazyn, skladnik__nazwa="Bergamotka")
        odp = self.client.post(reverse("korekta", args=[stan_magazynu.pk]), {"ilosc": "2,5"})
        stan_magazynu.refresh_from_db()
        self.assertEqual(stan_magazynu.ilosc, Decimal("2500"))  # magazyn wpisuje olejki w kg
