from django.contrib.auth import views as auth_views
from django.urls import path

urlpatterns = [
    path("logowanie/", auth_views.LoginView.as_view(template_name="konta/logowanie.html", redirect_authenticated_user=True), name="logowanie"),
    path("wylogowanie/", auth_views.LogoutView.as_view(), name="wylogowanie"),
]
