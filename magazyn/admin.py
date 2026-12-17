from django.contrib import admin

from .models import Akcesorium, Pojemnosc, Skladnik, Stan, ZestawAkcesoriow


@admin.register(Skladnik)
class SkladnikAdmin(admin.ModelAdmin):
    list_display = ("nazwa", "czesci_alkoholu", "wysylany_rozrobiony", "jest_alkoholem", "aktywny")
    list_filter = ("jest_alkoholem", "wysylany_rozrobiony", "aktywny")
    search_fields = ("nazwa",)


@admin.register(Akcesorium)
class AkcesoriumAdmin(admin.ModelAdmin):
    list_display = ("nazwa", "rodzaj", "pojemnosc_ml", "jednostka")
    list_filter = ("rodzaj",)
    search_fields = ("nazwa",)


class ZestawInline(admin.TabularInline):
    model = ZestawAkcesoriow
    extra = 0
    autocomplete_fields = ["akcesorium"]


@admin.register(Pojemnosc)
class PojemnoscAdmin(admin.ModelAdmin):
    list_display = ("__str__", "ml", "typ")
    list_filter = ("typ",)
    inlines = [ZestawInline]


@admin.register(Stan)
class StanAdmin(admin.ModelAdmin):
    """Tu administrator ustawia stany minimalne, osobno dla każdej lokalizacji."""

    list_display = ("lokalizacja", "produkt", "ilosc_tekst", "stan_minimalny")
    list_editable = ("stan_minimalny",)
    list_filter = ("lokalizacja", "akcesorium__rodzaj", "skladnik__jest_alkoholem")
    search_fields = ("skladnik__nazwa", "akcesorium__nazwa")
    list_select_related = ("lokalizacja", "skladnik", "akcesorium")
    readonly_fields = ("ilosc",)
    list_per_page = 100

    @admin.display(description="produkt")
    def produkt(self, obj):
        return obj.produkt

    @admin.display(description="ilość")
    def ilosc_tekst(self, obj):
        return obj.ilosc_tekst
