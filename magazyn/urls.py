from django.urls import path

from . import views

urlpatterns = [
    path("", views.stany, name="stany"),
    path("do-zamowienia/", views.do_zamowienia, name="do_zamowienia"),
    path("historia/", views.historia, name="historia"),
    path("korekta/<int:stan_id>/", views.korekta, name="korekta"),
    path("<int:lokalizacja_id>/inwentaryzacja-zerowa/", views.inwentaryzacja_zerowa, name="inwentaryzacja_zerowa"),
]
