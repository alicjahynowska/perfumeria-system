import math
from decimal import ROUND_FLOOR, Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from konta.models import Lokalizacja, Uzytkownik
from magazyn.models import Skladnik

KROPLE_NA_ML = 40
KROK_ML = Decimal("0.25")
KROPLE_NA_KROK = 10  # każde pełne 10 kropel liczy się do sumy jako 0,25 ml


class Klient(models.Model):
    imie = models.CharField("imię", max_length=100, blank=True)
    nazwisko = models.CharField(max_length=150, blank=True, help_text="Albo nazwa firmy.")
    telefon = models.CharField(max_length=30, blank=True)
    zgoda_rodo = models.BooleanField("zgoda RODO", default=False)
    data_zgody = models.DateField("data zgody", null=True, blank=True)
    pierwsza_lokalizacja = models.ForeignKey(
        Lokalizacja, on_delete=models.PROTECT, related_name="klienci", verbose_name="pierwsza wizyta w"
    )
    data_dodania = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "klient"
        verbose_name_plural = "klienci"
        ordering = ["nazwisko", "imie"]
        constraints = [
            models.CheckConstraint(condition=~Q(imie="") | ~Q(nazwisko=""), name="klient_ma_imie_lub_nazwisko"),
        ]

    def clean(self):
        if not (self.imie or "").strip() and not (self.nazwisko or "").strip():
            raise ValidationError("Podaj imię lub nazwisko klienta (co najmniej jedno).")
        if self.zgoda_rodo and not self.data_zgody:
            raise ValidationError({"data_zgody": "Podaj datę zgody RODO."})

    def __str__(self):
        return " ".join(x for x in [self.imie, self.nazwisko] if x)


class AktywneReceptury(models.Manager):
    """Domyślnie pomija receptury usunięte z listy (zostają w bazie, bo mają wykonania w historii stanów)."""

    def get_queryset(self):
        return super().get_queryset().filter(usunieta__isnull=True)


class Receptura(models.Model):
    """Receptura bazowa, około 10 ml mieszanki."""

    klient = models.ForeignKey(Klient, on_delete=models.PROTECT, related_name="receptury")
    nazwa_zapachu = models.CharField("nazwa zapachu", max_length=150, blank=True)
    suma_ml = models.DecimalField("suma (ml)", max_digits=8, decimal_places=2, default=0)
    lokalizacja = models.ForeignKey(Lokalizacja, on_delete=models.PROTECT, related_name="receptury", verbose_name="powstała w")
    utworzona_przez = models.ForeignKey(Uzytkownik, on_delete=models.PROTECT, related_name="receptury")
    data_utworzenia = models.DateTimeField(auto_now_add=True)
    usunieta = models.DateTimeField("usunięta", null=True, blank=True)
    usunieta_przez = models.ForeignKey(
        Uzytkownik, on_delete=models.PROTECT, null=True, blank=True, related_name="+", verbose_name="usunięta przez"
    )

    objects = AktywneReceptury()
    wszystkie = models.Manager()

    class Meta:
        verbose_name = "receptura"
        verbose_name_plural = "receptury"
        ordering = ["-data_utworzenia"]

    def __str__(self):
        nazwa = self.nazwa_zapachu or "bez nazwy"
        return f"{nazwa} ({self.klient})"

    def przelicz_sume(self, zapisz=True):
        self.suma_ml = oblicz_sume(self.pozycje.all())
        if zapisz:
            self.save(update_fields=["suma_ml"])
        return self.suma_ml

    @property
    def suma_tekst(self):
        return formatuj_ilosc(self.suma_ml, PozycjaReceptury.Jednostka.ML)

    def mnoznik(self, pojemnosc_ml):
        return oblicz_mnoznik(self.suma_ml, pojemnosc_ml)


class PozycjaReceptury(models.Model):
    class Jednostka(models.TextChoices):
        ML = "ml", "ml"
        KROPLE = "krople", "krople"

    receptura = models.ForeignKey(Receptura, on_delete=models.CASCADE, related_name="pozycje")
    skladnik = models.ForeignKey(Skladnik, on_delete=models.PROTECT, related_name="w_recepturach")
    ilosc = models.DecimalField("ilość", max_digits=8, decimal_places=2)
    jednostka = models.CharField(max_length=10, choices=Jednostka.choices, default=Jednostka.ML)

    class Meta:
        verbose_name = "składnik receptury"
        verbose_name_plural = "składniki receptury"
        ordering = ["id"]

    def clean(self):
        sprawdz_ilosc(self.ilosc, self.jednostka)

    @property
    def ilosc_ml(self):
        """Ilość mieszanki w ml (krople przeliczone: 40 kropel = 1 ml)."""
        if self.jednostka == self.Jednostka.KROPLE:
            return Decimal(self.ilosc) / KROPLE_NA_ML
        return Decimal(self.ilosc)

    def ilosc_po_pomnozeniu(self, mnoznik):
        return Decimal(self.ilosc) * mnoznik

    def tekst(self, mnoznik=1):
        return formatuj_ilosc(self.ilosc_po_pomnozeniu(mnoznik), self.jednostka)

    def __str__(self):
        return f"{self.skladnik}: {self.tekst()}"


def sprawdz_ilosc(ilosc, jednostka):
    if ilosc is None or ilosc <= 0:
        raise ValidationError({"ilosc": "Ilość musi być większa od zera."})
    if jednostka == PozycjaReceptury.Jednostka.KROPLE:
        if ilosc != ilosc.to_integral_value():
            raise ValidationError({"ilosc": "Krople wpisuje się jako liczbę całkowitą."})
    elif (ilosc / KROK_ML) != (ilosc / KROK_ML).to_integral_value():
        raise ValidationError({"ilosc": "Ilość w ml musi być wielokrotnością 0,25 ml."})


def oblicz_sume(pozycje):
    """Suma receptury: wszystkie ml plus każde pełne 10 kropel (łącznie w recepturze) jako 0,25 ml."""
    ml = sum((Decimal(p.ilosc) for p in pozycje if p.jednostka == PozycjaReceptury.Jednostka.ML), Decimal(0))
    krople = sum((int(p.ilosc) for p in pozycje if p.jednostka == PozycjaReceptury.Jednostka.KROPLE), 0)
    return ml + (krople // KROPLE_NA_KROK) * KROK_ML


def oblicz_mnoznik(suma_ml, pojemnosc_ml):
    """Najmniejsza liczba całkowita, przy której perfumy mają co najmniej pojemność butelki."""
    suma_ml = Decimal(suma_ml)
    if suma_ml <= 0:
        return None
    return max(1, math.ceil(Decimal(pojemnosc_ml) / suma_ml))


def formatuj_ilosc(ilosc, jednostka):
    ilosc = Decimal(ilosc)
    if jednostka == PozycjaReceptury.Jednostka.KROPLE:
        n = int(ilosc.to_integral_value(rounding=ROUND_FLOOR))
        return f"{n} {'kropla' if n == 1 else 'krople' if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else 'kropli'}"
    s = f"{ilosc.normalize():f}".replace(".", ",")
    return f"{s} ml"


class Wykonanie(models.Model):
    """Wykonanie butelek perfum z receptury. Zapis odejmuje składniki i akcesoria ze stanu perfumerii."""

    receptura = models.ForeignKey(Receptura, on_delete=models.PROTECT, related_name="wykonania")
    lokalizacja = models.ForeignKey(Lokalizacja, on_delete=models.PROTECT, related_name="wykonania", verbose_name="perfumeria")
    uzytkownik = models.ForeignKey(Uzytkownik, on_delete=models.PROTECT, related_name="wykonania", verbose_name="perfumiarz")
    pojemnosc = models.ForeignKey("magazyn.Pojemnosc", on_delete=models.PROTECT, related_name="wykonania", verbose_name="pojemność")
    mnoznik = models.PositiveIntegerField("mnożnik")
    liczba_sztuk = models.PositiveIntegerField("liczba sztuk", default=1)
    pierwsze = models.BooleanField("skomponowanie zapachu", default=False,
                                   help_text="Pierwsza wizyta: mieszanka bazowa z komponowania jest częścią butelki.")
    data = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "wykonanie perfum"
        verbose_name_plural = "wykonania perfum"
        ordering = ["-data"]

    def __str__(self):
        return f"{self.receptura} – {self.pojemnosc} × {self.liczba_sztuk}"
