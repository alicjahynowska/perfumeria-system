from django.urls import path

from . import views

urlpatterns = [
    path("", views.lista, name="receptury"),
    path("nowa/", views.nowa, name="receptura_nowa"),
    path("<int:pk>/", views.szczegoly, name="receptura"),
]
