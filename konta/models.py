from django.contrib.auth.models import AbstractUser, UserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class Lokalizacja(models.Model):
    """Perfumeria albo magazyn główny."""

    class Typ(models.TextChoices):
        PERFUMERIA = "perfumeria", "Perfumeria"
        MAGAZYN = "magazyn", "Magazyn"

    nazwa = models.CharField(max_length=100, unique=True)
    typ = models.CharField(max_length=20, choices=Typ.choices, default=Typ.PERFUMERIA)

    class Meta:
        verbose_name = "lokalizacja"
        verbose_name_plural = "lokalizacje"
        ordering = ["typ", "nazwa"]

    def __str__(self):
        return self.nazwa


class UzytkownikManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("rola", Uzytkownik.Rola.ADMINISTRATOR)
        return super().create_superuser(username, email, password, **extra_fields)


class Uzytkownik(AbstractUser):
    """Konto pracownika. Konto się wyłącza (pole is_active), a nie usuwa."""

    class Rola(models.TextChoices):
        PERFUMIARZ = "perfumiarz", "Perfumiarz"
        MAGAZYNIER = "magazynier", "Magazynier"
        ADMINISTRATOR = "administrator", "Administrator"

    rola = models.CharField(max_length=20, choices=Rola.choices, default=Rola.PERFUMIARZ)
    lokalizacje = models.ManyToManyField(
        Lokalizacja, through="Przypisanie", related_name="pracownicy", blank=True
    )

    objects = UzytkownikManager()
    REQUIRED_FIELDS = []  # email nie jest wymagany

    class Meta:
        verbose_name = "użytkownik"
        verbose_name_plural = "użytkownicy"

    def save(self, *args, **kwargs):
        # Administrator ma dostęp do panelu administracyjnego i wszystkich uprawnień.
        jest_admin = self.rola == self.Rola.ADMINISTRATOR
        self.is_staff = jest_admin
        self.is_superuser = jest_admin
        super().save(*args, **kwargs)

    @property
    def jest_perfumiarzem(self):
        return self.rola == self.Rola.PERFUMIARZ

    @property
    def jest_magazynierem(self):
        return self.rola == self.Rola.MAGAZYNIER

    @property
    def jest_administratorem(self):
        return self.rola == self.Rola.ADMINISTRATOR

    def ma_role(self, *role):
        """Administrator ma dostęp do wszystkiego."""
        return self.jest_administratorem or self.rola in role

    @property
    def glowna_perfumeria(self):
        p = self.przypisania.filter(glowna=True).select_related("lokalizacja").first()
        return p.lokalizacja if p else None

    @property
    def ma_inwentaryzacje(self):
        return self.przypisania.filter(glowna=True, inwentaryzacja=True).exists()

    def __str__(self):
        pelne = self.get_full_name()
        return f"{pelne} ({self.username})" if pelne else self.username


class Przypisanie(models.Model):
    """Perfumiarz może pracować w kilku perfumeriach. Jedna z nich jest główna."""

    uzytkownik = models.ForeignKey(Uzytkownik, on_delete=models.CASCADE, related_name="przypisania")
    lokalizacja = models.ForeignKey(Lokalizacja, on_delete=models.PROTECT, related_name="przypisania")
    glowna = models.BooleanField("główna", default=False)
    inwentaryzacja = models.BooleanField(
        default=False, help_text="Dodatek „Inwentaryzacja” można nadać tylko w głównej perfumerii."
    )

    class Meta:
        verbose_name = "przypisanie do perfumerii"
        verbose_name_plural = "przypisania do perfumerii"
        constraints = [
            models.UniqueConstraint(fields=["uzytkownik", "lokalizacja"], name="jedno_przypisanie_do_lokalizacji"),
            models.UniqueConstraint(
                fields=["uzytkownik"], condition=Q(glowna=True), name="jedna_glowna_perfumeria"
            ),
            models.CheckConstraint(
                condition=Q(inwentaryzacja=False) | Q(glowna=True),
                name="inwentaryzacja_tylko_w_glownej",
            ),
        ]

    def clean(self):
        if self.lokalizacja_id and self.lokalizacja.typ != Lokalizacja.Typ.PERFUMERIA:
            raise ValidationError({"lokalizacja": "Przypisać można tylko do perfumerii."})
        if self.inwentaryzacja and not self.glowna:
            raise ValidationError({"inwentaryzacja": "Inwentaryzację można nadać tylko w głównej perfumerii."})

    def __str__(self):
        return f"{self.uzytkownik} – {self.lokalizacja}"
