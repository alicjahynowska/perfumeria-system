from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .models import Lokalizacja, Przypisanie, Uzytkownik

HASLO = "TrudneHaslo-123"


def utworz(login, rola=Uzytkownik.Rola.PERFUMIARZ, **kw):
    return Uzytkownik.objects.create_user(login, password=HASLO, rola=rola, **kw)


class LogowanieTest(TestCase):
    def setUp(self):
        self.perfumiarz = utworz("anna")

    def test_bez_logowania_strona_przekierowuje_do_logowania(self):
        odp = self.client.get(reverse("strona_startowa"))
        self.assertRedirects(odp, reverse("logowanie") + "?next=/")

    def test_health_dostepny_bez_logowania(self):
        self.assertEqual(self.client.get(reverse("health")).status_code, 200)

    def test_poprawne_logowanie(self):
        odp = self.client.post(reverse("logowanie"), {"username": "anna", "password": HASLO})
        self.assertRedirects(odp, reverse("strona_startowa"))

    def test_bledne_haslo_i_nieistniejacy_login_daja_ten_sam_komunikat(self):
        zle_haslo = self.client.post(reverse("logowanie"), {"username": "anna", "password": "zle"})
        brak_loginu = self.client.post(reverse("logowanie"), {"username": "nikt", "password": "zle"})
        for odp in (zle_haslo, brak_loginu):
            self.assertEqual(odp.status_code, 200)
            self.assertContains(odp, "Nieprawidłowy login lub hasło.")

    def test_wylaczone_konto_nie_moze_sie_zalogowac(self):
        self.perfumiarz.is_active = False
        self.perfumiarz.save()
        odp = self.client.post(reverse("logowanie"), {"username": "anna", "password": HASLO})
        self.assertContains(odp, "Nieprawidłowy login lub hasło.")

    def test_wylogowanie(self):
        self.client.force_login(self.perfumiarz)
        self.assertContains(self.client.get(reverse("strona_startowa")), "Wyloguj")
        odp = self.client.post(reverse("wylogowanie"))
        self.assertRedirects(odp, reverse("logowanie"))
        self.assertEqual(self.client.get(reverse("strona_startowa")).status_code, 302)


class RoleTest(TestCase):
    def setUp(self):
        self.perfumiarz = utworz("anna")
        self.magazynier = utworz("marek", Uzytkownik.Rola.MAGAZYNIER)
        self.admin = utworz("ola", Uzytkownik.Rola.ADMINISTRATOR)

    def test_perfumiarz_nie_widzi_magazynu_ani_administracji(self):
        self.client.force_login(self.perfumiarz)
        self.assertEqual(self.client.get(reverse("magazyn")).status_code, 403)
        self.assertNotEqual(self.client.get(reverse("admin:index")).status_code, 200)

    def test_magazynier_widzi_magazyn_ale_nie_administracje(self):
        self.client.force_login(self.magazynier)
        self.assertEqual(self.client.get(reverse("magazyn")).status_code, 200)
        self.assertNotEqual(self.client.get(reverse("admin:index")).status_code, 200)

    def test_administrator_widzi_wszystko(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("magazyn")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)

    def test_tylko_administrator_ma_panel(self):
        self.assertTrue(self.admin.is_staff and self.admin.is_superuser)
        self.assertFalse(self.perfumiarz.is_staff or self.magazynier.is_staff)

    def test_zmiana_roli_odbiera_panel(self):
        self.admin.rola = Uzytkownik.Rola.PERFUMIARZ
        self.admin.save()
        self.assertFalse(self.admin.is_staff)

    def test_createsuperuser_tworzy_administratora(self):
        u = Uzytkownik.objects.create_superuser("szef", password=HASLO)
        self.assertEqual(u.rola, Uzytkownik.Rola.ADMINISTRATOR)

    def test_email_jest_opcjonalny(self):
        u = utworz("bez_maila")
        u.full_clean()


class PrzypisanieTest(TestCase):
    def setUp(self):
        self.krakow = Lokalizacja.objects.create(nazwa="Kraków")
        self.gdansk = Lokalizacja.objects.create(nazwa="Gdańsk")
        self.magazyn = Lokalizacja.objects.create(nazwa="Magazyn główny", typ=Lokalizacja.Typ.MAGAZYN)
        self.anna = utworz("anna")

    def test_kilka_perfumerii_jedna_glowna(self):
        Przypisanie.objects.create(uzytkownik=self.anna, lokalizacja=self.krakow, glowna=True, inwentaryzacja=True)
        Przypisanie.objects.create(uzytkownik=self.anna, lokalizacja=self.gdansk)
        self.assertEqual(self.anna.glowna_perfumeria, self.krakow)
        self.assertTrue(self.anna.ma_inwentaryzacje)
        self.assertEqual(self.anna.lokalizacje.count(), 2)

    def test_nie_mozna_miec_dwoch_glownych(self):
        Przypisanie.objects.create(uzytkownik=self.anna, lokalizacja=self.krakow, glowna=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Przypisanie.objects.create(uzytkownik=self.anna, lokalizacja=self.gdansk, glowna=True)

    def test_inwentaryzacja_tylko_w_glownej(self):
        p = Przypisanie(uzytkownik=self.anna, lokalizacja=self.gdansk, inwentaryzacja=True)
        with self.assertRaises(ValidationError):
            p.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            p.save()

    def test_nie_mozna_przypisac_do_magazynu(self):
        with self.assertRaises(ValidationError):
            Przypisanie(uzytkownik=self.anna, lokalizacja=self.magazyn).full_clean()

    def test_strona_startowa_pokazuje_glowna_perfumerie(self):
        Przypisanie.objects.create(uzytkownik=self.anna, lokalizacja=self.krakow, glowna=True, inwentaryzacja=True)
        self.client.force_login(self.anna)
        odp = self.client.get(reverse("strona_startowa"))
        self.assertContains(odp, "Kraków")
        self.assertContains(odp, "z inwentaryzacją")
