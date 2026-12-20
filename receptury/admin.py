from django.contrib import admin

from .models import Klient, PozycjaReceptury, Receptura, Wykonanie


class PozycjaInline(admin.TabularInline):
    model = PozycjaReceptury
    extra = 0


@admin.register(Receptura)
class RecepturaAdmin(admin.ModelAdmin):
    list_display = ("__str__", "suma_ml", "lokalizacja", "utworzona_przez", "data_utworzenia")
    list_filter = ("lokalizacja", "usunieta")
    search_fields = ("nazwa_zapachu", "klient__imie", "klient__nazwisko", "klient__telefon")
    inlines = [PozycjaInline]
    readonly_fields = ("suma_ml", "usunieta", "usunieta_przez")

    def get_queryset(self, request):
        return Receptura.wszystkie.all()  # w panelu administratora widać też receptury usunięte z listy

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        form.instance.przelicz_sume()


@admin.register(Klient)
class KlientAdmin(admin.ModelAdmin):
    list_display = ("__str__", "telefon", "zgoda_rodo", "pierwsza_lokalizacja", "data_dodania")
    search_fields = ("imie", "nazwisko", "telefon")


@admin.register(Wykonanie)
class WykonanieAdmin(admin.ModelAdmin):
    list_display = ("data", "receptura", "pojemnosc", "liczba_sztuk", "mnoznik", "lokalizacja", "uzytkownik")
    list_filter = ("lokalizacja", "pojemnosc")
    date_hierarchy = "data"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
