from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from konta.models import Lokalizacja


class Skladnik(models.Model):
    """Olejek zapachowy albo alkohol. Stan liczony jest w ml olejku (1 l = 1 kg)."""

    nazwa = models.CharField(max_length=100, unique=True)
    czesci_alkoholu = models.DecimalField(
        "części alkoholu", max_digits=5, decimal_places=2, default=0,
        help_text="Proporcja rozrabiania: 1 część olejku na tyle części alkoholu (np. 4 oznacza 1:4).",
    )
    wysylany_rozrobiony = models.BooleanField(
        default=False, help_text="Perfumeria dostaje gotową mieszankę i receptura odejmuje ją bez przeliczania."
    )
    gestosc = models.DecimalField("gęstość (kg/l)", max_digits=5, decimal_places=3, default=Decimal("1"))
    jest_alkoholem = models.BooleanField("alkohol", default=False)
    baniak_ml = models.PositiveIntegerField(
        "pojemność baniaka (ml)", null=True, blank=True, help_text="Dla alkoholu: 5000."
    )
    aktywny = models.BooleanField(default=True)

    class Meta:
        verbose_name = "składnik"
        verbose_name_plural = "składniki"
        ordering = ["-jest_alkoholem", "nazwa"]

    def __str__(self):
        return self.nazwa


class Akcesorium(models.Model):
    class Rodzaj(models.TextChoices):
        BUTELKA = "butelka", "Butelka"
        ATOMIZER = "atomizer", "Atomizer"
        KOREK = "korek", "Korek"
        PIERSCIEN = "pierscien", "Pierścień"
        ETYKIETA = "etykieta", "Etykieta"
        PUDELKO = "pudelko", "Pudełko"
        TOREBKA = "torebka", "Torebka"
        PIERSIOWKA = "piersiowka", "Piersiówka"
        INNE = "inne", "Inne"

    nazwa = models.CharField(max_length=100, unique=True)
    rodzaj = models.CharField(max_length=20, choices=Rodzaj.choices)
    pojemnosc_ml = models.PositiveIntegerField("pojemność (ml)", null=True, blank=True)
    jednostka = models.CharField(max_length=10, default="szt")
    waga_sztuki_g = models.DecimalField("waga sztuki (g)", max_digits=8, decimal_places=2, null=True, blank=True)

    class Meta:
        verbose_name = "akcesorium"
        verbose_name_plural = "akcesoria"
        ordering = ["rodzaj", "pojemnosc_ml", "nazwa"]

    def __str__(self):
        return self.nazwa


class Pojemnosc(models.Model):
    class Typ(models.TextChoices):
        BUTELKA = "butelka", "Butelka"
        PROBKA = "probka", "Próbka"

    ml = models.PositiveIntegerField()
    typ = models.CharField(max_length=10, choices=Typ.choices, default=Typ.BUTELKA)
    akcesoria = models.ManyToManyField(Akcesorium, through="ZestawAkcesoriow", related_name="pojemnosci")

    class Meta:
        verbose_name = "pojemność"
        verbose_name_plural = "pojemności"
        ordering = ["typ", "ml"]
        constraints = [models.UniqueConstraint(fields=["ml", "typ"], name="unikalna_pojemnosc")]

    def __str__(self):
        return f"{self.get_typ_display()} {self.ml} ml"


class ZestawAkcesoriow(models.Model):
    """Akcesoria odejmowane automatycznie przy wykonaniu perfum o danej pojemności."""

    pojemnosc = models.ForeignKey(Pojemnosc, on_delete=models.CASCADE, related_name="zestaw")
    akcesorium = models.ForeignKey(Akcesorium, on_delete=models.PROTECT, related_name="w_zestawach")
    ilosc = models.PositiveIntegerField("ilość", default=1)

    class Meta:
        verbose_name = "pozycja zestawu akcesoriów"
        verbose_name_plural = "zestaw akcesoriów"
        constraints = [
            models.UniqueConstraint(fields=["pojemnosc", "akcesorium"], name="akcesorium_raz_w_zestawie")
        ]

    def __str__(self):
        return f"{self.pojemnosc}: {self.akcesorium} × {self.ilosc}"


def _liczba(x):
    """Ładny zapis liczby po polsku: 2.50 → 2,5; 3.00 → 3."""
    s = f"{Decimal(x).normalize():f}"
    return s.replace(".", ",")


def _baniaki(n):
    if n == 1:
        return "baniak"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "baniaki"
    return "baniaków"


class StanQuerySet(models.QuerySet):
    def ponizej_minimum(self):
        return self.filter(ilosc__lt=F("stan_minimalny"))


class Stan(models.Model):
    """Aktualna ilość produktu w lokalizacji. Składniki w ml, akcesoria w swojej jednostce."""

    lokalizacja = models.ForeignKey(Lokalizacja, on_delete=models.CASCADE, related_name="stany")
    skladnik = models.ForeignKey(Skladnik, on_delete=models.CASCADE, null=True, blank=True, related_name="stany")
    akcesorium = models.ForeignKey(Akcesorium, on_delete=models.CASCADE, null=True, blank=True, related_name="stany")
    ilosc = models.DecimalField("ilość", max_digits=12, decimal_places=2, default=0, help_text="Może zejść poniżej zera.")
    stan_minimalny = models.DecimalField("stan minimalny", max_digits=12, decimal_places=2, default=0)

    objects = StanQuerySet.as_manager()

    class Meta:
        verbose_name = "stan"
        verbose_name_plural = "stany"
        ordering = ["lokalizacja", "skladnik__nazwa", "akcesorium__nazwa"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(skladnik__isnull=False, akcesorium__isnull=True) | Q(skladnik__isnull=True, akcesorium__isnull=False)),
                name="stan_skladnika_albo_akcesorium",
            ),
            models.UniqueConstraint(fields=["lokalizacja", "skladnik"], name="jeden_stan_skladnika", condition=Q(skladnik__isnull=False)),
            models.UniqueConstraint(fields=["lokalizacja", "akcesorium"], name="jeden_stan_akcesorium", condition=Q(akcesorium__isnull=False)),
        ]

    def clean(self):
        if bool(self.skladnik_id) == bool(self.akcesorium_id):
            raise ValidationError("Wybierz składnik albo akcesorium (dokładnie jedno).")

    @property
    def produkt(self):
        return self.skladnik or self.akcesorium

    @property
    def ponizej_minimum(self):
        return self.ilosc < self.stan_minimalny

    @property
    def ponizej_zera(self):
        return self.ilosc < 0

    def formatuj(self, ilosc):
        """Zapis ilości tak, jak liczy się ją w firmie."""
        if self.akcesorium_id:
            return f"{_liczba(ilosc)} {self.akcesorium.jednostka}"
        s = self.skladnik
        if s.jest_alkoholem and s.baniak_ml:
            znak = "-" if ilosc < 0 else ""
            ml = abs(Decimal(ilosc))
            cale, reszta = divmod(ml, s.baniak_ml)
            cale = int(cale)
            tekst = f"{cale} {_baniaki(cale)}" if cale else ""
            if reszta:
                tekst += (" + " if tekst else "") + f"{_liczba(reszta / 1000)} l"
            return znak + (tekst or "0 baniaków")
        if self.lokalizacja.typ == Lokalizacja.Typ.MAGAZYN:
            return f"{_liczba(Decimal(ilosc) * s.gestosc / 1000)} kg"
        return f"{_liczba(ilosc)} ml"

    @property
    def jednostka_wprowadzania(self):
        """Jednostka, w której pracownik wpisuje ilość (taka, w jakiej liczy na półce)."""
        if self.akcesorium_id:
            return self.akcesorium.jednostka
        if self.skladnik.jest_alkoholem:
            return "l"
        if self.lokalizacja.typ == Lokalizacja.Typ.MAGAZYN:
            return "kg"
        return "ml"

    def na_ml(self, wartosc):
        """Zamienia ilość wpisaną w jednostce_wprowadzania na jednostkę bazy (ml albo sztuki)."""
        wartosc = Decimal(wartosc)
        j = self.jednostka_wprowadzania
        if j == "l":
            return wartosc * 1000
        if j == "kg":
            return wartosc * 1000 / self.skladnik.gestosc
        return wartosc

    def z_ml(self, ilosc):
        ilosc = Decimal(ilosc)
        j = self.jednostka_wprowadzania
        if j == "l":
            return ilosc / 1000
        if j == "kg":
            return ilosc * self.skladnik.gestosc / 1000
        return ilosc

    @property
    def ilosc_tekst(self):
        return self.formatuj(self.ilosc)

    @property
    def minimum_tekst(self):
        return self.formatuj(self.stan_minimalny)

    def __str__(self):
        return f"{self.lokalizacja}: {self.produkt} = {self.ilosc_tekst}"


class RuchMagazynowy(models.Model):
    """Każda zmiana stanu: kto, kiedy, gdzie, czego i o ile. Tworzona tylko przez system."""

    class Rodzaj(models.TextChoices):
        WYKONANIE = "wykonanie", "Wykonanie perfum"
        WYSYLKA = "wysylka", "Wysyłka"
        PRZYJECIE = "przyjecie", "Przyjęcie dostawy"
        STRATA = "strata", "Strata w transporcie"
        KOREKTA = "korekta", "Korekta"

    lokalizacja = models.ForeignKey(Lokalizacja, on_delete=models.PROTECT, related_name="ruchy")
    skladnik = models.ForeignKey(Skladnik, on_delete=models.PROTECT, null=True, blank=True, related_name="ruchy")
    akcesorium = models.ForeignKey(Akcesorium, on_delete=models.PROTECT, null=True, blank=True, related_name="ruchy")
    zmiana_ilosci = models.DecimalField("zmiana ilości", max_digits=12, decimal_places=2)
    rodzaj = models.CharField(max_length=20, choices=Rodzaj.choices)
    uzytkownik = models.ForeignKey("konta.Uzytkownik", on_delete=models.PROTECT, related_name="ruchy")
    wykonanie = models.ForeignKey("receptury.Wykonanie", on_delete=models.PROTECT, null=True, blank=True, related_name="ruchy")
    dostawa = models.ForeignKey("dostawy.Dostawa", on_delete=models.PROTECT, null=True, blank=True, related_name="ruchy")
    notatka = models.CharField(max_length=255, blank=True)
    data = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "ruch magazynowy"
        verbose_name_plural = "ruchy magazynowe"
        ordering = ["-data", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(skladnik__isnull=False, akcesorium__isnull=True) | Q(skladnik__isnull=True, akcesorium__isnull=False)),
                name="ruch_skladnika_albo_akcesorium",
            ),
        ]

    @property
    def produkt(self):
        return self.skladnik or self.akcesorium

    def __str__(self):
        return f"{self.data:%Y-%m-%d %H:%M} {self.lokalizacja}: {self.produkt} {self.zmiana_ilosci:+}"
