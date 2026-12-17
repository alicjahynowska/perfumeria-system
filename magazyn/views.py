from django.http import Http404
from django.shortcuts import render

from konta.models import Lokalizacja

from .models import Stan


def dostepne_lokalizacje(uzytkownik):
    """Perfumiarz widzi swoje perfumerie, magazynier i administrator wszystkie lokalizacje."""
    if uzytkownik.jest_perfumiarzem:
        return Lokalizacja.objects.filter(przypisania__uzytkownik=uzytkownik).order_by("-przypisania__glowna", "nazwa")
    return Lokalizacja.objects.all()


def stany(request):
    lokalizacje = list(dostepne_lokalizacje(request.user))
    wybrana = None
    if request.GET.get("lokalizacja"):
        wybrana = next((l for l in lokalizacje if str(l.pk) == request.GET["lokalizacja"]), None)
        if wybrana is None:
            raise Http404
    elif lokalizacje:
        wybrana = request.user.glowna_perfumeria if request.user.jest_perfumiarzem else None
        wybrana = wybrana or lokalizacje[0]

    lista = Stan.objects.none()
    if wybrana:
        lista = (
            Stan.objects.filter(lokalizacja=wybrana)
            .select_related("lokalizacja", "skladnik", "akcesorium")
            .order_by("akcesorium__rodzaj", "-skladnik__jest_alkoholem", "skladnik__nazwa", "akcesorium__nazwa")
        )
    skladniki = [s for s in lista if s.skladnik_id]
    akcesoria = [s for s in lista if s.akcesorium_id]
    return render(request, "magazyn/stany.html", {
        "lokalizacje": lokalizacje,
        "wybrana": wybrana,
        "skladniki": skladniki,
        "akcesoria": akcesoria,
        "liczba_ponizej": sum(1 for s in lista if s.ponizej_minimum),
    })
