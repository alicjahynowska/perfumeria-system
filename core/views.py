from django.http import JsonResponse
from django.shortcuts import render


def strona_startowa(request):
    return render(request, "core/strona_startowa.html")


def health(request):
    """Prosty adres do sprawdzania, czy aplikacja działa (używany przez Azure)."""
    return JsonResponse({"status": "ok"})
