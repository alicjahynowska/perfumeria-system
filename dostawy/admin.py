from django.contrib import admin

from .models import Dostawa, PozycjaDostawy


class PozycjaInline(admin.TabularInline):
    model = PozycjaDostawy
    extra = 0
    fields = ("skladnik", "akcesorium", "ilosc_prosba", "piersiowka", "liczba_opakowan", "ilosc_wyslana", "ilosc_stracona", "powod_straty")
    readonly_fields = fields
    can_delete = False


@admin.register(Dostawa)
class DostawaAdmin(admin.ModelAdmin):
    """Podgląd dostaw. Zmiany stanów robi się w aplikacji, żeby zawsze powstawał ruch magazynowy."""

    list_display = ("pk", "perfumeria", "status", "data_zgloszenia", "data_wyslania", "data_przyjecia", "rozbieznosc_wyjasniona")
    list_filter = ("status", "perfumeria", "rozbieznosc_wyjasniona")
    inlines = [PozycjaInline]
    readonly_fields = ("perfumeria", "status", "zglosil", "wyslal", "przyjal", "liczba_paczek",
                       "data_zgloszenia", "data_wyslania", "data_przyjecia")

    def has_add_permission(self, request):
        return False
