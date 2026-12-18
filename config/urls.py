from django.contrib import admin
from django.urls import include, path

from core import views
from dostawy import views as dostawy_views

urlpatterns = [
    path("", views.strona_startowa, name="strona_startowa"),
    path("magazyn/", dostawy_views.panel_magazynu, name="magazyn"),
    path("health/", views.health, name="health"),
    path("receptury/", include("receptury.urls")),
    path("stany/", include("magazyn.urls")),
    path("dostawy/", include("dostawy.urls")),
    path("konto/", include("konta.urls")),
    path("admin/", admin.site.urls),
]
