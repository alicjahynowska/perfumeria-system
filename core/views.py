from django.contrib.auth.decorators import login_not_required
from django.http import JsonResponse
from django.shortcuts import render

from konta.models import Uzytkownik
from konta.uprawnienia import wymaga_roli


def strona_startowa(request):
    przypisania = request.user.przypisania.select_related("lokalizacja").order_by("-glowna", "lokalizacja__nazwa")
    return render(request, "core/strona_startowa.html", {"przypisania": przypisania})


@wymaga_roli(Uzytkownik.Rola.MAGAZYNIER)
def magazyn(request):
    return render(request, "core/magazyn.html")


@login_not_required
def health(request):
    """Prosty adres do sprawdzania, czy aplikacja działa (używany przez Azure)."""
    return JsonResponse({"status": "ok"})
