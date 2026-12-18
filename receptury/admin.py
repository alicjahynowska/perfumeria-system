from django.contrib import admin

from .models import Klient, PozycjaReceptury, Receptura


class PozycjaInline(admin.TabularInline):
    model = PozycjaReceptury
    extra = 0


@admin.register(Receptura)
class RecepturaAdmin(admin.ModelAdmin):
    list_display = ("__str__", "suma_ml", "lokalizacja", "utworzona_przez", "data_utworzenia")
    list_filter = ("lokalizacja",)
    search_fields = ("nazwa_zapachu", "klient__imie", "klient__nazwisko", "klient__telefon")
    inlines = [PozycjaInline]
    readonly_fields = ("suma_ml",)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        form.instance.przelicz_sume()


@admin.register(Klient)
class KlientAdmin(admin.ModelAdmin):
    list_display = ("__str__", "telefon", "zgoda_rodo", "pierwsza_lokalizacja", "data_dodania")
    search_fields = ("imie", "nazwisko", "telefon")
