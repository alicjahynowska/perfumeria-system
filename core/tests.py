from django.test import TestCase
from django.urls import reverse


class StronaStartowaTest(TestCase):
    def test_strona_startowa_wyswietla_sie(self):
        odpowiedz = self.client.get(reverse("strona_startowa"))
        self.assertEqual(odpowiedz.status_code, 200)
        self.assertContains(odpowiedz, "System receptur i stanów")

    def test_health_zwraca_ok(self):
        odpowiedz = self.client.get(reverse("health"))
        self.assertEqual(odpowiedz.status_code, 200)
        self.assertEqual(odpowiedz.json(), {"status": "ok"})
