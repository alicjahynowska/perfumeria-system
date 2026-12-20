from decimal import Decimal
from io import StringIO
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from konta.models import Lokalizacja, Przypisanie, Uzytkownik
from magazyn.models import RuchMagazynowy, Skladnik

from .models import Klient, PozycjaReceptury, Receptura, Wykonanie, formatuj_ilosc, oblicz_mnoznik, oblicz_sume, sprawdz_ilosc

ML, KR = PozycjaReceptury.Jednostka.ML, PozycjaReceptury.Jednostka.KROPLE


def poz(ilosc, jednostka=ML):
    return PozycjaReceptury(ilosc=Decimal(ilosc), jednostka=jednostka)


DANE_TESTOWE = str(Path(__file__).resolve().parents[1] / "magazyn" / "dane" / "dane_testowe.json")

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
        call_command("wczytaj_dane_startowe", plik=DANE_TESTOWE, stdout=StringIO())
        self.krakow = Lokalizacja.objects.get(nazwa="Kraków, Józefa 12")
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
        gdansk = Lokalizacja.objects.get(nazwa="Gdańsk, Świętego Ducha 21/23")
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


class WykonanieTest(TestCase):
    """Receptura 9,5 ml: Bergamotka 5 ml (1:4), Piżmo 2 ml (rozrobione), Alkohol 2 ml, Wanilia 20 kropel (1:9)."""

    def setUp(self):
        from magazyn.models import Pojemnosc, Stan
        self.Stan = Stan
        call_command("wczytaj_dane_startowe", plik=DANE_TESTOWE, stdout=StringIO())
        self.krakow = Lokalizacja.objects.get(nazwa="Kraków, Józefa 12")
        self.anna = Uzytkownik.objects.create_user("anna", password="x")
        Przypisanie.objects.create(uzytkownik=self.anna, lokalizacja=self.krakow, glowna=True)
        self.p50 = Pojemnosc.objects.get(ml=50, typ="butelka")
        klient = Klient.objects.create(imie="Ewa", pierwsza_lokalizacja=self.krakow)
        self.r = Receptura.objects.create(klient=klient, nazwa_zapachu="Test", lokalizacja=self.krakow, utworzona_przez=self.anna)
        for nazwa, ilosc, j in [("Bergamotka", "5", ML), ("Piżmo", "2", ML), ("Alkohol", "2", ML), ("Wanilia", "20", KR)]:
            PozycjaReceptury.objects.create(receptura=self.r, skladnik=Skladnik.objects.get(nazwa=nazwa), ilosc=Decimal(ilosc), jednostka=j)
        self.r.przelicz_sume()
        self.ustaw("Bergamotka", 100, minimum=95)
        self.ustaw("Alkohol", 10000)
        self.ustaw("Butelka 50 ml", 1, akcesorium=True)
        self.client.force_login(self.anna)

    def stan(self, nazwa, akcesorium=False):
        if akcesorium:
            return self.Stan.objects.get(lokalizacja=self.krakow, akcesorium__nazwa=nazwa)
        return self.Stan.objects.get(lokalizacja=self.krakow, skladnik__nazwa=nazwa)

    def ustaw(self, nazwa, ilosc, minimum=0, akcesorium=False):
        s = self.stan(nazwa, akcesorium)
        s.ilosc, s.stan_minimalny = ilosc, minimum
        s.save()

    def test_zuzycie_z_rozrabianiem_i_akcesoriami(self):
        from .wykonanie import oblicz_zuzycie
        self.assertEqual(self.r.suma_ml, Decimal("9.5"))
        mnoznik, zuzycie = oblicz_zuzycie(self.r, self.p50, 2, self.krakow)
        self.assertEqual(mnoznik, 6)
        z = {str(p.stan.produkt): p.ilosc for p in zuzycie}
        self.assertEqual(z["Bergamotka"], Decimal("12.00"))        # 5 × 6 × 2 = 60 ml mieszanki, 1:4 → 12 ml olejku
        self.assertEqual(z["Piżmo"], Decimal("24.00"))             # rozrobione: cała mieszanka
        self.assertEqual(z["Wanilia"], Decimal("0.60"))            # 0,5 ml × 12 = 6 ml, 1:9 → 0,6 ml
        self.assertEqual(z["Alkohol"], Decimal("77.40"))           # 48 + 24 + 5,4
        for a in ["Butelka 50 ml", "Atomizer", "Korek 50 ml", "Pierścień", "Etykieta duża", "Pudełko 50 ml"]:
            self.assertEqual(z[a], 2, a)
        self.assertNotIn("Butelka 30 ml", z)

    def test_zapis_wykonania_odejmuje_stany_i_tworzy_ruchy(self):
        odp = self.client.post(reverse("wykonaj", args=[self.r.pk]), {
            "lokalizacja": self.krakow.pk, "pojemnosc": self.p50.pk, "liczba_sztuk": 2, "akcja": "zapisz",
        })
        w = Wykonanie.objects.get()
        self.assertRedirects(odp, reverse("wykonanie", args=[w.pk]))
        self.assertEqual(w.mnoznik, 6)
        self.assertEqual(self.stan("Bergamotka").ilosc, Decimal("88"))
        self.assertEqual(self.stan("Alkohol").ilosc, Decimal("9922.60"))
        self.assertEqual(self.stan("Butelka 50 ml", True).ilosc, Decimal("-1"))  # stan może zejść poniżej zera
        self.assertEqual(w.ruchy.count(), 10)
        self.assertTrue(all(r.rodzaj == "wykonanie" and r.uzytkownik == self.anna for r in w.ruchy.all()))
        strona = self.client.get(reverse("wykonanie", args=[w.pk]))
        self.assertContains(strona, "Poniżej minimum")
        self.assertContains(strona, "stan poniżej zera")

    def test_przeliczenie_pokazuje_podglad_i_ostrzezenie_bez_zapisu(self):
        odp = self.client.post(reverse("wykonaj", args=[self.r.pk]), {
            "lokalizacja": self.krakow.pk, "pojemnosc": self.p50.pk, "liczba_sztuk": 2, "akcja": "przelicz",
        })
        self.assertContains(odp, "Mnożnik: × 6")
        self.assertContains(odp, "30 ml")        # Bergamotka 5 ml × 6
        self.assertContains(odp, "120 kropli")   # Wanilia 20 kropel × 6
        self.assertContains(odp, "spadną poniżej minimum")
        self.assertEqual(Wykonanie.objects.count(), 0)
        self.assertEqual(self.stan("Bergamotka").ilosc, Decimal("100"))

    def test_przeliczenie_na_pojemnosci_na_stronie_receptury(self):
        odp = self.client.get(reverse("receptura", args=[self.r.pk]))
        self.assertContains(odp, "30 ml (× 4)")
        self.assertContains(odp, "50 ml (× 6)")
        self.assertContains(odp, "100 ml (× 11)")

    def test_lista_do_zamowienia(self):
        from .wykonanie import zapisz_wykonanie
        zapisz_wykonanie(self.r, self.p50, 2, self.krakow, self.anna)
        odp = self.client.get(reverse("do_zamowienia"))
        self.assertContains(odp, "Bergamotka")
        self.assertContains(odp, "7 ml")  # minimum 95, stan 88
        self.assertContains(odp, "Butelka 50 ml")
        self.assertNotContains(odp, "Pudełko 30 ml")

    def test_wyszukiwarka_pokazuje_pojemnosc(self):
        from .wykonanie import zapisz_wykonanie
        zapisz_wykonanie(self.r, self.p50, 1, self.krakow, self.anna)
        self.assertContains(self.client.get(reverse("receptury")), "50 ml")


class UsuwanieRecepturyTest(TestCase):
    """Receptura bez wykonań znika całkowicie, z wykonaniami tylko z listy. Mogą to robić perfumiarze i administrator."""

    stan = WykonanieTest.stan
    ustaw = WykonanieTest.ustaw

    def setUp(self):
        WykonanieTest.setUp(self)  # te same dane i receptura co w testach wykonania

    def zrob_wykonanie(self):
        from .wykonanie import zapisz_wykonanie
        zapisz_wykonanie(self.r, self.p50, 1, self.krakow, self.anna, pierwsze=False)

    def test_bez_wykonan_usuwa_calkowicie(self):
        pk = self.r.pk
        odp = self.client.post(reverse("receptura_usun", args=[pk]))
        self.assertRedirects(odp, reverse("receptury"))
        self.assertFalse(Receptura.wszystkie.filter(pk=pk).exists())
        self.assertFalse(PozycjaReceptury.objects.filter(receptura_id=pk).exists())
        self.assertTrue(Klient.objects.filter(imie="Ewa").exists())

    def test_z_wykonaniami_znika_z_listy_ale_historia_zostaje(self):
        self.zrob_wykonanie()
        wykonanie = self.r.wykonania.get()
        self.assertContains(self.client.get(reverse("receptura", args=[self.r.pk])), "zniknie tylko z listy")
        self.client.post(reverse("receptura_usun", args=[self.r.pk]))
        self.r = Receptura.wszystkie.get(pk=self.r.pk)
        self.assertIsNotNone(self.r.usunieta)
        self.assertEqual(self.r.usunieta_przez, self.anna)
        self.assertNotContains(self.client.get(reverse("receptury")), "Test (Ewa)")
        self.assertEqual(self.client.get(reverse("receptura", args=[self.r.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("wykonaj", args=[self.r.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("wykonanie", args=[wykonanie.pk])).status_code, 200)  # historia stanów działa
        self.assertTrue(RuchMagazynowy.objects.filter(wykonanie=wykonanie).exists())

    def test_kto_moze_usuwac(self):
        self.client.force_login(Uzytkownik.objects.create_user("marek", password="x", rola=Uzytkownik.Rola.MAGAZYNIER))
        self.assertEqual(self.client.post(reverse("receptura_usun", args=[self.r.pk])).status_code, 403)
        self.client.force_login(Uzytkownik.objects.create_user("admin", password="x", rola=Uzytkownik.Rola.ADMINISTRATOR))
        self.assertEqual(self.client.post(reverse("receptura_usun", args=[self.r.pk])).status_code, 302)
        self.assertFalse(Receptura.wszystkie.filter(pk=self.r.pk).exists())

    def test_usuwanie_tylko_przez_post(self):
        self.assertEqual(self.client.get(reverse("receptura_usun", args=[self.r.pk])).status_code, 405)
        self.assertTrue(Receptura.objects.filter(pk=self.r.pk).exists())


class FiltryRecepturTest(TestCase):
    """Pole szukania i filtry nakładają się na siebie (warunek I, nie LUB)."""

    def setUp(self):
        from datetime import datetime, timezone as tz
        call_command("wczytaj_dane_startowe", plik=DANE_TESTOWE, stdout=StringIO())
        self.krakow = Lokalizacja.objects.get(nazwa="Kraków, Józefa 12")
        self.gdansk = Lokalizacja.objects.get(nazwa="Gdańsk, Świętego Ducha 21/23")
        self.anna = Uzytkownik.objects.create_user("anna", password="x")
        Przypisanie.objects.create(uzytkownik=self.anna, lokalizacja=self.krakow, glowna=True)
        self.berg = Skladnik.objects.get(nazwa="Bergamotka")
        self.wan = Skladnik.objects.get(nazwa="Wanilia")

        def receptura(imie, zapach, lok, skladniki, data):
            klient = Klient.objects.create(imie=imie, pierwsza_lokalizacja=lok)
            r = Receptura.objects.create(klient=klient, nazwa_zapachu=zapach, lokalizacja=lok, utworzona_przez=self.anna)
            for s in skladniki:
                PozycjaReceptury.objects.create(receptura=r, skladnik=s, ilosc=Decimal("2"), jednostka=ML)
            r.przelicz_sume()
            Receptura.objects.filter(pk=r.pk).update(data_utworzenia=datetime(*data, 12, tzinfo=tz.utc))
            return r

        self.ewa_gd = receptura("Ewa", "Morze", self.gdansk, [self.berg, self.wan], (2026, 3, 10))
        self.ewa_kr = receptura("Ewa", "Las", self.krakow, [self.wan], (2026, 5, 1))
        self.jan_gd = receptura("Jan", "Wiatr", self.gdansk, [self.berg], (2026, 5, 20))
        self.client.force_login(self.anna)

    def zapachy(self, **parametry):
        odp = self.client.get(reverse("receptury"), parametry)
        self.assertEqual(odp.status_code, 200)
        return {r.nazwa_zapachu for r in odp.context["strona"]}

    def test_bez_filtrow_wszystkie(self):
        self.assertEqual(self.zapachy(), {"Morze", "Las", "Wiatr"})

    def test_perfumeria_i_skladnik_razem(self):
        self.assertEqual(self.zapachy(perfumeria=self.gdansk.pk), {"Morze", "Wiatr"})
        self.assertEqual(self.zapachy(skladniki=self.wan.pk), {"Morze", "Las"})
        self.assertEqual(self.zapachy(perfumeria=self.gdansk.pk, skladniki=self.wan.pk), {"Morze"})  # wspólne cechy

    def test_kilka_skladnikow_oznacza_wszystkie_naraz(self):
        self.assertEqual(self.zapachy(skladniki=[self.berg.pk, self.wan.pk]), {"Morze"})

    def test_filtry_nakladaja_sie_na_pole_szukania(self):
        self.assertEqual(self.zapachy(q="Ewa"), {"Morze", "Las"})
        self.assertEqual(self.zapachy(q="Ewa", perfumeria=self.krakow.pk), {"Las"})
        self.assertEqual(self.zapachy(q="Jan", skladniki=self.wan.pk), set())
        self.assertEqual(self.zapachy(q="Ewa", perfumeria=self.gdansk.pk, skladniki=self.wan.pk, od="2026-03-01", do="2026-03-31"), {"Morze"})

    def test_data_utworzenia(self):
        self.assertEqual(self.zapachy(od="2026-05-01"), {"Las", "Wiatr"})
        self.assertEqual(self.zapachy(do="2026-05-01"), {"Morze", "Las"})
        self.assertEqual(self.zapachy(od="2026-05-02", do="2026-05-31"), {"Wiatr"})

    def test_data_wykonania_i_kolumna_ostatnie_wykonanie(self):
        from datetime import datetime, timezone as tz
        from magazyn.models import Pojemnosc
        from .wykonanie import zapisz_wykonanie
        p50 = Pojemnosc.objects.get(ml=50, typ="butelka")
        w = zapisz_wykonanie(self.ewa_kr, p50, 1, self.krakow, self.anna)[0]
        Wykonanie.objects.filter(pk=w.pk).update(data=datetime(2026, 6, 15, 10, tzinfo=tz.utc))
        self.assertEqual(self.zapachy(data_dotyczy="wykonania", od="2026-06-01"), {"Las"})
        self.assertEqual(self.zapachy(data_dotyczy="wykonania", do="2026-05-31"), set())
        self.assertEqual(self.zapachy(od="2026-06-01"), set())  # data utworzenia: nic z czerwca
        odp = self.client.get(reverse("receptury"), {"q": "Las"})
        self.assertContains(odp, "Ostatnie wykonanie")
        self.assertContains(odp, "15.06.2026")
        odp = self.client.get(reverse("receptury"), {"q": "Morze"})
        self.assertEqual([r.ostatnie_wykonanie for r in odp.context["strona"]], [None])

    def test_bledny_zakres_dat(self):
        odp = self.client.get(reverse("receptury"), {"od": "2026-06-01", "do": "2026-05-01"})
        self.assertContains(odp, "nie może być późniejsza")
        self.assertNotContains(odp, "Znaleziono receptur")

    def test_strony_po_50(self):
        for i in range(55):
            klient = Klient.objects.create(imie=f"K{i}", pierwsza_lokalizacja=self.krakow)
            Receptura.objects.create(klient=klient, lokalizacja=self.krakow, utworzona_przez=self.anna)
        odp = self.client.get(reverse("receptury"))
        self.assertContains(odp, "Znaleziono receptur: 58.")
        self.assertEqual(len(odp.context["strona"]), 50)
        self.assertEqual(len(self.client.get(reverse("receptury"), {"strona": 2}).context["strona"]), 8)
