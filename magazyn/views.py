from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from konta.models import Lokalizacja

from .models import RuchMagazynowy, Stan, _liczba
from .uslugi import ustaw_stan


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
        "moze_wprowadzac": bool(wybrana) and moze_wprowadzac_stany(request.user, wybrana),
    })


def moze_wprowadzac_stany(uzytkownik, lokalizacja):
    """Perfumiarz z inwentaryzacją w swojej głównej perfumerii, magazynier w magazynie, administrator wszędzie."""
    if uzytkownik.jest_administratorem:
        return True
    if uzytkownik.jest_magazynierem:
        return lokalizacja.typ == Lokalizacja.Typ.MAGAZYN
    return uzytkownik.przypisania.filter(lokalizacja=lokalizacja, glowna=True, inwentaryzacja=True).exists()


def _odczytaj_liczbe(tekst):
    tekst = (tekst or "").strip().replace(" ", "").replace(",", ".")
    if tekst == "":
        return None
    wartosc = Decimal(tekst)
    if not wartosc.is_finite() or wartosc < 0:
        raise InvalidOperation
    return wartosc


def inwentaryzacja_zerowa(request, lokalizacja_id):
    lokalizacja = get_object_or_404(Lokalizacja, pk=lokalizacja_id)
    if not moze_wprowadzac_stany(request.user, lokalizacja):
        raise PermissionDenied

    pozycje = list(
        Stan.objects.filter(lokalizacja=lokalizacja)
        .select_related("lokalizacja", "skladnik", "akcesorium")
        .order_by("akcesorium__rodzaj", "-skladnik__jest_alkoholem", "skladnik__nazwa", "akcesorium__nazwa")
    )
    bledy = {}
    if request.method == "POST":
        nowe = {}
        for s in pozycje:
            surowe = request.POST.get(f"stan_{s.pk}")
            try:
                wartosc = _odczytaj_liczbe(surowe)
            except (InvalidOperation, ValueError):
                bledy[s.pk] = "Wpisz liczbę większą lub równą zero."
                continue
            if wartosc is not None:
                nowe[s] = s.na_ml(wartosc).quantize(Decimal("0.01"))
        if not bledy:
            with transaction.atomic():
                zmienione = 0
                for s, ilosc in nowe.items():
                    if ilosc != s.ilosc:
                        ustaw_stan(s, ilosc, request.user, "Inwentaryzacja zerowa")
                        zmienione += 1
            messages.success(request, f"Zapisano stany. Zmienione pozycje: {zmienione}.")
            return redirect(f"{reverse('stany')}?lokalizacja={lokalizacja.pk}")

    for s in pozycje:
        s.wartosc_formularza = request.POST.get(f"stan_{s.pk}") if request.method == "POST" else _liczba(s.z_ml(s.ilosc))
        s.blad = bledy.get(s.pk)
    return render(request, "magazyn/inwentaryzacja_zerowa.html", {
        "lokalizacja": lokalizacja,
        "skladniki": [s for s in pozycje if s.skladnik_id],
        "akcesoria": [s for s in pozycje if s.akcesorium_id],
        "bledy": bledy,
    })


def do_zamowienia(request):
    """Produkty poniżej stanu minimalnego, czyli lista do zamówienia z magazynu (US6)."""
    lokalizacje = [l for l in dostepne_lokalizacje(request.user) if l.typ == Lokalizacja.Typ.PERFUMERIA]
    wybrana = None
    if request.GET.get("lokalizacja"):
        wybrana = next((l for l in lokalizacje if str(l.pk) == request.GET["lokalizacja"]), None)
        if wybrana is None:
            raise Http404
    elif lokalizacje:
        wybrana = (request.user.glowna_perfumeria if request.user.jest_perfumiarzem else None) or lokalizacje[0]
    pozycje = []
    if wybrana:
        pozycje = list(
            Stan.objects.ponizej_minimum().filter(lokalizacja=wybrana)
            .select_related("lokalizacja", "skladnik", "akcesorium")
            .order_by("akcesorium__rodzaj", "skladnik__nazwa", "akcesorium__nazwa")
        )
        for s in pozycje:
            s.brakuje_tekst = s.formatuj(s.stan_minimalny - s.ilosc)
    return render(request, "magazyn/do_zamowienia.html", {
        "lokalizacje": lokalizacje, "wybrana": wybrana, "pozycje": pozycje,
        "moze_zglosic": bool(wybrana) and moze_wprowadzac_stany(request.user, wybrana),
    })


def korekta(request, stan_id):
    """US23: ręczna poprawka stanu jednego produktu, z opcjonalną notatką i historią zmian."""
    stan = get_object_or_404(Stan.objects.select_related("lokalizacja", "skladnik", "akcesorium"), pk=stan_id)
    if not moze_wprowadzac_stany(request.user, stan.lokalizacja):
        raise PermissionDenied
    blad = None
    wartosc = _liczba(stan.z_ml(stan.ilosc))
    notatka = ""
    if request.method == "POST":
        wartosc = request.POST.get("ilosc", "")
        notatka = request.POST.get("notatka", "").strip()[:200]
        try:
            nowa = _odczytaj_liczbe(wartosc)
        except (InvalidOperation, ValueError):
            nowa, blad = None, "Wpisz liczbę większą lub równą zero."
        else:
            if nowa is None:
                blad = "Wpisz nowy stan."
        if not blad:
            ilosc = stan.na_ml(nowa).quantize(Decimal("0.01"))
            if ilosc == stan.ilosc:
                messages.info(request, "Stan się nie zmienił.")
            else:
                ustaw_stan(stan, ilosc, request.user, "Korekta" + (f": {notatka}" if notatka else ""))
                stan.refresh_from_db()
                messages.success(request, f"Poprawiono stan: {stan.produkt} = {stan.ilosc_tekst}.")
            return redirect(f"{reverse('stany')}?lokalizacja={stan.lokalizacja_id}")
    ruchy = list(
        RuchMagazynowy.objects.filter(lokalizacja=stan.lokalizacja, skladnik=stan.skladnik, akcesorium=stan.akcesorium)
        .select_related("uzytkownik")[:15]
    )
    for r in ruchy:
        r.zmiana_tekst = ("+" if r.zmiana_ilosci > 0 else "") + stan.formatuj(r.zmiana_ilosci)
    return render(request, "magazyn/korekta.html", {
        "stan": stan, "wartosc": wartosc, "notatka": notatka, "blad": blad, "ruchy": ruchy,
    })
