from django.urls import path

from . import views

urlpatterns = [
    path("", views.lista, name="receptury"),
    path("nowa/", views.nowa, name="receptura_nowa"),
    path("<int:pk>/", views.szczegoly, name="receptura"),
    path("<int:pk>/usun/", views.usun, name="receptura_usun"),
    path("<int:pk>/wykonaj/", views.wykonaj, name="wykonaj"),
    path("wykonania/<int:pk>/", views.wykonanie, name="wykonanie"),
]
