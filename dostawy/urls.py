from django.urls import path

from . import views

urlpatterns = [
    path("", views.lista, name="dostawy"),
    path("<int:pk>/", views.szczegoly, name="dostawa"),
    path("zglos/<int:lokalizacja_id>/", views.zglos, name="zglos"),
    path("nowa-wysylka/", views.wysylka, name="nowa_wysylka"),
    path("<int:pk>/wyslij/", views.wysylka, name="wyslij"),
    path("<int:pk>/przyjmij/", views.przyjecie, name="przyjmij"),
    path("<int:pk>/wyjasnij/", views.wyjasnij, name="wyjasnij"),
]
