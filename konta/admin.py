from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Lokalizacja, Przypisanie, Uzytkownik


class PrzypisanieInline(admin.TabularInline):
    model = Przypisanie
    extra = 0


@admin.register(Uzytkownik)
class UzytkownikAdmin(UserAdmin):
    list_display = ("username", "first_name", "last_name", "rola", "is_active")
    list_filter = ("rola", "is_active")
    search_fields = ("username", "first_name", "last_name")
    inlines = [PrzypisanieInline]
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Dane osobowe", {"fields": ("first_name", "last_name", "email")}),
        ("Rola i dostęp", {"fields": ("rola", "is_active")}),
        ("Daty", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("username", "first_name", "last_name", "rola", "password1", "password2")}),
    )
    readonly_fields = ("last_login", "date_joined")
    actions = ["wylacz_konta", "wlacz_konta"]

    def has_delete_permission(self, request, obj=None):
        # Kont się nie usuwa, tylko wyłącza, żeby historia zawsze wskazywała autora.
        return False

    @admin.action(description="Wyłącz zaznaczone konta")
    def wylacz_konta(self, request, queryset):
        queryset.update(is_active=False)

    @admin.action(description="Włącz zaznaczone konta")
    def wlacz_konta(self, request, queryset):
        queryset.update(is_active=True)


@admin.register(Lokalizacja)
class LokalizacjaAdmin(admin.ModelAdmin):
    list_display = ("nazwa", "typ")
    list_filter = ("typ",)


admin.site.site_header = "System receptur i stanów: administracja"
admin.site.site_title = "Administracja"
admin.site.index_title = "Panel administratora"
