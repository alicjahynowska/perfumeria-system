from django.urls import path

from . import views

urlpatterns = [
    path("", views.stany, name="stany"),
    path("<int:lokalizacja_id>/inwentaryzacja-zerowa/", views.inwentaryzacja_zerowa, name="inwentaryzacja_zerowa"),
]
