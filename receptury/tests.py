from decimal import Decimal
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from konta.models import Lokalizacja, Przypisanie, Uzytkownik
from magazyn.models import Skladnik

from .models import Klient, PozycjaReceptury, Receptura, formatuj_ilosc, oblicz_mnoznik, oblicz_sume, sprawdz_ilosc

ML, KR = PozycjaReceptury.Jednostka.ML, PozycjaReceptury.Jednostka.KROPLE


def poz(ilosc, jednostka=ML):
    return PozycjaReceptury(ilosc=Decimal(ilosc), jednostka=jednostka)


class ZasadyRecepturTest(TestCase):
    def test_suma_ml_i_krople(self):
        # 9 ml + 25 kropel (2 pełne dziesiątki = 0,5 ml, reszta 5 kropel pomijana)
        self.assertEqual(oblicz_sume([poz("5"), poz("4"), poz("15", KR), poz("10", KR)]), Decimal("9.5"))
        self.assertEqual(oblicz_sume([poz("13.25")]), Decimal("13.25"))
        self.assertEqual(oblicz_sume([poz("9", KR)]), Decimal("0"))

    def test_mnoznik(self):
        self.assertEqual(oblicz_mnoznik(Decimal("9.5"), 50), 6)
        self.assertEqual(oblicz_mnoznik(Decimal("10"), 50), 5)
        self.assertEqual(oblicz_mnoznik(Decimal("13.25"), 30), 3)
        self.assertEqual(oblicz_mnoznik(Decimal("60"), 50), 1)
        self.assertIsNone(oblicz_mnoznik(Decimal("0"), 50))

    def test_ml_co_025_i_krople_calkowite(self):
        sprawdz_ilosc(Decimal("1.75"), ML)
        sprawdz_ilosc(Decimal("12"), KR)
        for ilosc, j in [("1.3", ML), ("0", ML), ("-1", ML), ("2.5", KR)]:
            with self.assertRaises(ValidationError):
                sprawdz_ilosc(Decimal(ilosc), j)

    def test_formatowanie(self):
        self.assertEqual(formatuj_ilosc(Decimal("1.50"), ML), "1,5 ml")
        self.assertEqual(formatuj_ilosc(Decimal("3"), KR), "3 krople")
        self.assertEqual(formatuj_ilosc(Decimal("15"), KR), "15 kropli")
        self.assertEqual(formatuj_ilosc(Decimal("1"), KR), "1 kropla")

    def test_klient_musi_miec_imie_lub_nazwisko(self):
        lok = Lokalizacja.objects.create(nazwa="Kraków")
        with self.assertRaises(ValidationError):
            Klient(pierwsza_lokalizacja=lok).full_clean()
        Klient(nazwisko="Firma XYZ", pierwsza_lokalizacja=lok).full_clean()


class WidokiRecepturTest(TestCase):
    def setUp(self):
        call_command("wczytaj_dane_startowe", stdout=StringIO())
        self.krakow = Lokalizacja.objects.get(nazwa="Perfumeria Kraków")
        self.anna = Uzytkownik.objects.create_user("anna", password="x")
        Przypisanie.objects.create(uzytkownik=self.anna, lokalizacja=self.krakow, glowna=True)
        self.bergamotka = Skladnik.objects.get(nazwa="Bergamotka")
        self.wanilia = Skladnik.objects.get(nazwa="Wanilia")
        self.client.force_login(self.anna)

    def dane(self, pozycje, **inne):
        d = {
            "klient-imie": "Ewa", "klient-nazwisko": "Nowak", "klient-telefon": "600100200",
            "nazwa_zapachu": "Letni ogród", "lokalizacja": self.krakow.pk,
            "pozycje-TOTAL_FORMS": "12", "pozycje-INITIAL_FORMS": "0",
            "pozycje-MIN_NUM_FORMS": "0", "pozycje-MAX_NUM_FORMS": "1000",
        }
        for i in range(12):
            d[f"pozycje-{i}-jednostka"] = "ml"
        for i, (s, ilosc, j) in enumerate(pozycje):
            d.update({f"pozycje-{i}-skladnik": s.pk, f"pozycje-{i}-ilosc": ilosc, f"pozycje-{i}-jednostka": j})
        d.update(inne)
        return d

    def test_zapis_receptury_z_nowym_klientem(self):
        odp = self.client.post(reverse("receptura_nowa"), self.dane([(self.bergamotka, "9,25", "ml"), (self.wanilia, "12", "krople")]))
        r = Receptura.objects.get()
        self.assertRedirects(odp, reverse("receptura", args=[r.pk]))
        self.assertEqual(r.suma_ml, Decimal("9.5"))
        self.assertEqual(r.lokalizacja, self.krakow)
        self.assertEqual(r.utworzona_przez, self.anna)
        self.assertEqual(r.klient.pierwsza_lokalizacja, self.krakow)
        szczegoly = self.client.get(reverse("receptura", args=[r.pk]))
        self.assertContains(szczegoly, "9,25 ml")
        self.assertContains(szczegoly, "12 kropli")

    def test_bledy_formularza(self):
        odp = self.client.post(reverse("receptura_nowa"), self.dane([(self.bergamotka, "1,3", "ml")]))
        self.assertContains(odp, "wielokrotnością 0,25")
        odp = self.client.post(reverse("receptura_nowa"), self.dane([]))
        self.assertContains(odp, "co najmniej jeden składnik")
        odp = self.client.post(reverse("receptura_nowa"), self.dane([(self.bergamotka, "1", "ml")], **{"klient-imie": "", "klient-nazwisko": ""}))
        self.assertContains(odp, "imię lub nazwisko")
        odp = self.client.post(reverse("receptura_nowa"), self.dane([(self.bergamotka, "1", "ml"), (self.bergamotka, "2", "ml")]))
        self.assertContains(odp, "tylko raz")
        self.assertEqual(Receptura.objects.count(), 0)

    def test_receptura_dla_istniejacego_klienta(self):
        klient = Klient.objects.create(imie="Ewa", pierwsza_lokalizacja=self.krakow)
        d = self.dane([(self.bergamotka, "10", "ml")], klient_id=klient.pk)
        self.client.post(reverse("receptura_nowa") + f"?klient={klient.pk}", d)
        self.assertEqual(Klient.objects.count(), 1)
        self.assertEqual(klient.receptury.count(), 1)

    def test_wyszukiwanie(self):
        self.client.post(reverse("receptura_nowa"), self.dane([(self.bergamotka, "10", "ml")]))
        for q in ["nowak", "Ewa Nowak", "600100", "ogród"]:
            self.assertContains(self.client.get(reverse("receptury"), {"q": q}), "Letni ogród", msg_prefix=q)
        self.assertContains(self.client.get(reverse("receptury"), {"q": "Kowalski"}), "Nie znaleziono")

    def test_receptury_widoczne_w_calej_sieci(self):
        self.client.post(reverse("receptura_nowa"), self.dane([(self.bergamotka, "10", "ml")]))
        gdansk = Lokalizacja.objects.get(nazwa="Perfumeria Gdańsk")
        jan = Uzytkownik.objects.create_user("jan", password="x")
        Przypisanie.objects.create(uzytkownik=jan, lokalizacja=gdansk, glowna=True)
        self.client.force_login(jan)
        self.assertContains(self.client.get(reverse("receptury")), "Letni ogród")

    def test_magazynier_nie_widzi_receptur(self):
        self.client.force_login(Uzytkownik.objects.create_user("marek", password="x", rola=Uzytkownik.Rola.MAGAZYNIER))
        self.assertEqual(self.client.get(reverse("receptury")).status_code, 403)

    def test_perfumiarz_bez_perfumerii_nie_zapisze(self):
        self.client.force_login(Uzytkownik.objects.create_user("nowy", password="x"))
        self.assertRedirects(self.client.get(reverse("receptura_nowa")), reverse("receptury"))
