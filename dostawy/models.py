from decimal import Decimal

from django.db import models
from django.db.models import Q

from konta.models import Lokalizacja
from magazyn.models import Akcesorium, Skladnik, Stan, _liczba


class Dostawa(models.Model):
    """Cały proces dostawy do perfumerii: zgłoszenie, wysyłka z magazynu i przyjęcie."""

    class Status(models.TextChoices):
        ZGLOSZONA = "zgloszona", "Zgłoszona"
        WYSLANA = "wyslana", "W drodze"
        PRZYJETA = "przyjeta", "Przyjęta"
        PRZYJETA_ZE_STRATAMI = "przyjeta_ze_stratami", "Przyjęta ze stratami"

    perfumeria = models.ForeignKey(Lokalizacja, on_delete=models.PROTECT, related_name="dostawy")
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.ZGLOSZONA)
    zglosil = models.ForeignKey("konta.Uzytkownik", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    wyslal = models.ForeignKey("konta.Uzytkownik", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    przyjal = models.ForeignKey("konta.Uzytkownik", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    liczba_paczek = models.PositiveIntegerField("liczba paczek", null=True, blank=True)
    data_zgloszenia = models.DateTimeField("data zgłoszenia", null=True, blank=True)
    data_wyslania = models.DateTimeField("data wysłania", null=True, blank=True)
    data_przyjecia = models.DateTimeField("data przyjęcia", null=True, blank=True)
    uwagi = models.TextField(blank=True)
    rozbieznosc_wyjasniona = models.BooleanField(
        "rozbieżność wyjaśniona", default=False, help_text="Magazyn oznacza, że zajął się stratami z tej dostawy."
    )

    class Meta:
        verbose_name = "dostawa"
        verbose_name_plural = "dostawy"
        ordering = ["-id"]

    def __str__(self):
        return f"Dostawa nr {self.pk} do {self.perfumeria}"

    @property
    def w_drodze(self):
        return self.status == self.Status.WYSLANA

    @property
    def ma_straty(self):
        return self.status == self.Status.PRZYJETA_ZE_STRATAMI

    @property
    def data(self):
        return self.data_przyjecia or self.data_wyslania or self.data_zgloszenia


class PozycjaDostawy(models.Model):
    """Produkt w dostawie: o ile prosi perfumeria, ile wysłał magazyn i ile przepadło w transporcie.

    Ilości zapisujemy w jednostkach bazy: składniki w ml, akcesoria w ich jednostce (zwykle szt).
    """

    dostawa = models.ForeignKey(Dostawa, on_delete=models.CASCADE, related_name="pozycje")
    skladnik = models.ForeignKey(Skladnik, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    akcesorium = models.ForeignKey(Akcesorium, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    ilosc_prosba = models.DecimalField("ilość, o którą prosi perfumeria", max_digits=12, decimal_places=2, null=True, blank=True)
    piersiowka = models.ForeignKey(
        Akcesorium, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
        limit_choices_to={"rodzaj": Akcesorium.Rodzaj.PIERSIOWKA},
    )
    liczba_opakowan = models.PositiveIntegerField("liczba piersiówek lub baniaków", null=True, blank=True)
    ilosc_wyslana = models.DecimalField("ilość wysłana", max_digits=12, decimal_places=2, default=0)
    ilosc_stracona = models.DecimalField("ilość stracona", max_digits=12, decimal_places=2, default=0)
    powod_straty = models.CharField("powód straty", max_length=255, blank=True)

    class Meta:
        verbose_name = "pozycja dostawy"
        verbose_name_plural = "pozycje dostawy"
        ordering = ["akcesorium__rodzaj", "-skladnik__jest_alkoholem", "skladnik__nazwa", "akcesorium__nazwa"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(skladnik__isnull=False, akcesorium__isnull=True) | Q(skladnik__isnull=True, akcesorium__isnull=False)),
                name="pozycja_dostawy_skladnik_albo_akcesorium",
            ),
            models.CheckConstraint(condition=Q(ilosc_stracona__gte=0), name="strata_nieujemna"),
            models.CheckConstraint(condition=Q(ilosc_stracona__lte=models.F("ilosc_wyslana")), name="strata_nie_wieksza_niz_wyslane"),
        ]

    def __str__(self):
        return f"{self.produkt} ({self.dostawa})"

    @property
    def produkt(self):
        return self.skladnik or self.akcesorium

    @property
    def klucz_produktu(self):
        return f"s{self.skladnik_id}" if self.skladnik_id else f"a{self.akcesorium_id}"

    def _stan_wzor(self):
        # Niezapisany Stan służy tylko do formatowania ilości tak jak na liście stanów perfumerii.
        return Stan(lokalizacja=self.dostawa.perfumeria, skladnik=self.skladnik, akcesorium=self.akcesorium)

    def tekst(self, ilosc):
        if ilosc is None:
            return ""
        return self._stan_wzor().formatuj(ilosc)

    @property
    def prosba_tekst(self):
        return self.tekst(self.ilosc_prosba) if self.ilosc_prosba is not None else "bez ilości"

    @property
    def wyslana_tekst(self):
        tekst = self.tekst(self.ilosc_wyslana)
        if self.liczba_opakowan and self.skladnik_id:
            if self.piersiowka_id:
                tekst += f" ({self.liczba_opakowan} × {self.piersiowka.nazwa.lower()})"
        return tekst

    @property
    def ilosc_przyjeta(self):
        return self.ilosc_wyslana - self.ilosc_stracona

    @property
    def przyjeta_tekst(self):
        return self.tekst(self.ilosc_przyjeta)

    @property
    def stracona_tekst(self):
        return self.tekst(self.ilosc_stracona)

    @property
    def jednostka(self):
        """Jednostka, w której perfumeria wpisuje ilości (ml albo jednostka akcesorium)."""
        return self.akcesorium.jednostka if self.akcesorium_id else "ml"

    def wartosc_w_jednostce(self, ilosc):
        return _liczba(Decimal(ilosc)) if ilosc is not None else ""
