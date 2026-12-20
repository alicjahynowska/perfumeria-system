from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.core.paginator import Paginator
from django.db.models import Max, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from konta.models import Uzytkownik
from konta.uprawnienia import wymaga_roli

from magazyn.models import Pojemnosc

from .forms import KlientForm, PozycjeFormSet, RecepturaForm, WykonanieForm, WyszukiwanieForm, perfumerie_uzytkownika
from .models import Klient, PozycjaReceptury, Receptura, Wykonanie
from .wykonanie import BladWykonania, oblicz_zuzycie, zapisz_wykonanie

PERFUMIARZ = Uzytkownik.Rola.PERFUMIARZ


@wymaga_roli(PERFUMIARZ)
def lista(request):
    """Lista receptur: pole szukania i filtry nakładają się na siebie (każdy wypełniony warunek musi być spełniony)."""
    form = WyszukiwanieForm(request.GET or None)
    receptury = Receptura.objects.select_related("klient", "lokalizacja").prefetch_related("wykonania__pojemnosc")
    dane = form.cleaned_data if form.is_valid() else {}
    if form.is_bound and not form.is_valid():
        receptury = receptury.none()  # błędne filtry: pokazujemy komunikat, a nie wszystkie receptury
    q = (dane.get("q") or "").strip()
    for slowo in q.split():
        receptury = receptury.filter(
            Q(klient__imie__icontains=slowo) | Q(klient__nazwisko__icontains=slowo)
            | Q(klient__telefon__icontains=slowo.replace(" ", "")) | Q(nazwa_zapachu__icontains=slowo)
        )
    if dane.get("perfumeria"):
        receptury = receptury.filter(lokalizacja=dane["perfumeria"])
    for skladnik in dane.get("skladniki") or []:
        receptury = receptury.filter(pozycje__skladnik=skladnik)  # osobny filtr na każdy składnik: muszą być wszystkie
    pole_daty = "wykonania__data" if dane.get("data_dotyczy") == WyszukiwanieForm.DATA_WYKONANIA else "data_utworzenia"
    if dane.get("od"):
        receptury = receptury.filter(**{f"{pole_daty}__date__gte": dane["od"]})
    if dane.get("do"):
        receptury = receptury.filter(**{f"{pole_daty}__date__lte": dane["do"]})
    receptury = receptury.annotate(ostatnie_wykonanie=Max("wykonania__data")).distinct()
    if pole_daty == "wykonania__data" and (dane.get("od") or dane.get("do")):
        # Filtr po dacie wykonania zawęża też „ostatnie wykonanie” do wybranego okresu, więc data w tabeli zgadza się z filtrem.
        warunki = {}
        if dane.get("od"):
            warunki["wykonania__data__date__gte"] = dane["od"]
        if dane.get("do"):
            warunki["wykonania__data__date__lte"] = dane["do"]
        receptury = Receptura.objects.filter(pk__in=receptury.values("pk")).select_related("klient", "lokalizacja") \
            .prefetch_related("wykonania__pojemnosc") \
            .annotate(ostatnie_wykonanie=Max("wykonania__data", filter=Q(**warunki)))
    receptury = receptury.order_by("-data_utworzenia", "-pk")

    strona = Paginator(receptury, 50).get_page(request.GET.get("strona"))
    parametry = request.GET.copy()
    parametry.pop("strona", None)
    filtry_aktywne = any(dane.get(k) for k in ("perfumeria", "skladniki", "od", "do"))
    return render(request, "receptury/lista.html", {
        "form": form, "q": q, "strona": strona, "parametry": parametry.urlencode(), "filtry_aktywne": filtry_aktywne,
    })


@wymaga_roli(PERFUMIARZ)
def nowa(request):
    if not perfumerie_uzytkownika(request.user).exists():
        messages.error(request, "Nie masz przypisanej perfumerii, więc nie możesz zapisywać receptur.")
        return redirect("receptury")

    klient = None
    if request.GET.get("klient") or request.POST.get("klient_id"):
        klient = get_object_or_404(Klient, pk=request.GET.get("klient") or request.POST.get("klient_id"))

    if request.method == "POST":
        klient_form = None if klient else KlientForm(request.POST, prefix="klient")
        receptura_form = RecepturaForm(request.POST, uzytkownik=request.user)
        pozycje = PozycjeFormSet(request.POST, prefix="pozycje")
        poprawne = receptura_form.is_valid() & pozycje.is_valid() & (klient_form is None or klient_form.is_valid())
        if poprawne:
            with transaction.atomic():
                lokalizacja = receptura_form.cleaned_data["lokalizacja"]
                if klient is None:
                    klient = klient_form.save(commit=False)
                    klient.pierwsza_lokalizacja = lokalizacja
                    klient.save()
                receptura = Receptura.objects.create(
                    klient=klient,
                    nazwa_zapachu=receptura_form.cleaned_data["nazwa_zapachu"],
                    lokalizacja=lokalizacja,
                    utworzona_przez=request.user,
                )
                for d in pozycje.cleaned_data:
                    if d.get("skladnik"):
                        PozycjaReceptury.objects.create(
                            receptura=receptura, skladnik=d["skladnik"], ilosc=d["ilosc"], jednostka=d["jednostka"]
                        )
                receptura.przelicz_sume()
            messages.success(request, f"Zapisano recepturę. Suma: {receptura.suma_tekst}.")
            return redirect("receptura", pk=receptura.pk)
    else:
        klient_form = None if klient else KlientForm(prefix="klient")
        receptura_form = RecepturaForm(uzytkownik=request.user)
        pozycje = PozycjeFormSet(prefix="pozycje")

    return render(request, "receptury/nowa.html", {
        "klient": klient, "klient_form": klient_form, "receptura_form": receptura_form, "pozycje": pozycje,
    })


@wymaga_roli(PERFUMIARZ)
def szczegoly(request, pk):
    receptura = get_object_or_404(
        Receptura.objects.select_related("klient", "lokalizacja", "utworzona_przez"), pk=pk
    )
    pozycje = list(receptura.pozycje.select_related("skladnik"))
    przeliczenia = []
    for p in Pojemnosc.objects.filter(typ=Pojemnosc.Typ.BUTELKA).order_by("ml"):
        m = receptura.mnoznik(p.ml)
        if m:
            przeliczenia.append({"pojemnosc": p, "mnoznik": m, "razem": receptura.suma_ml * m})
    for poz in pozycje:
        poz.przeliczone = [poz.tekst(x["mnoznik"]) for x in przeliczenia]
    return render(request, "receptury/szczegoly.html", {
        "receptura": receptura,
        "pozycje": pozycje,
        "przeliczenia": przeliczenia,
        "wykonania": receptura.wykonania.select_related("pojemnosc", "lokalizacja", "uzytkownik")[:20],
        "inne": receptura.klient.receptury.exclude(pk=receptura.pk),
    })


@require_POST
@wymaga_roli(PERFUMIARZ)
def usun(request, pk):
    """Receptura bez wykonań jest usuwana całkowicie. Z wykonaniami znika tylko z listy, a historia stanów zostaje."""
    receptura = get_object_or_404(Receptura.objects.select_related("klient"), pk=pk)
    nazwa = receptura.nazwa_zapachu or "Receptura bez nazwy"
    with transaction.atomic():
        if receptura.wykonania.exists():
            receptura.usunieta = timezone.now()
            receptura.usunieta_przez = request.user
            receptura.save(update_fields=["usunieta", "usunieta_przez"])
            messages.success(request, f"Usunięto z listy: {nazwa}. Historia wykonań i stanów została zachowana.")
        else:
            receptura.delete()
            messages.success(request, f"Usunięto recepturę: {nazwa}.")
    return redirect("receptury")


@wymaga_roli(PERFUMIARZ)
def wykonaj(request, pk):
    receptura = get_object_or_404(Receptura.objects.select_related("klient"), pk=pk)
    if not perfumerie_uzytkownika(request.user).exists():
        messages.error(request, "Nie masz przypisanej perfumerii.")
        return redirect("receptura", pk=pk)

    poczatkowe = {"pierwsze": not receptura.wykonania.exists()}
    form = WykonanieForm(request.POST or None, uzytkownik=request.user, initial=poczatkowe)
    podglad = None
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            if request.POST.get("akcja") == "zapisz":
                wykonanie, zuzycie = zapisz_wykonanie(
                    receptura, d["pojemnosc"], d["liczba_sztuk"], d["lokalizacja"], request.user, d["pierwsze"]
                )
                return redirect("wykonanie", pk=wykonanie.pk)
            mnoznik, zuzycie = oblicz_zuzycie(receptura, d["pojemnosc"], d["liczba_sztuk"], d["lokalizacja"])
            pozycje = list(receptura.pozycje.select_related("skladnik"))
            for poz in pozycje:
                poz.przeliczone = poz.tekst(mnoznik)
            podglad = {
                "mnoznik": mnoznik,
                "razem": receptura.suma_ml * mnoznik,
                "pozycje": pozycje,
                "zuzycie": zuzycie,
                "ostrzezenia": [p for p in zuzycie if p.ponizej_minimum],
            }
        except BladWykonania as e:
            form.add_error(None, str(e))
    return render(request, "receptury/wykonaj.html", {"receptura": receptura, "form": form, "podglad": podglad})


@wymaga_roli(PERFUMIARZ)
def wykonanie(request, pk):
    w = get_object_or_404(Wykonanie.objects.select_related("receptura__klient", "lokalizacja", "pojemnosc", "uzytkownik"), pk=pk)
    ruchy = list(w.ruchy.select_related("skladnik", "akcesorium", "lokalizacja"))
    stany = {(s.skladnik_id, s.akcesorium_id): s for s in w.lokalizacja.stany.select_related("skladnik", "akcesorium", "lokalizacja")}
    for r in ruchy:
        r.stan = stany.get((r.skladnik_id, r.akcesorium_id))
        r.zuzycie_tekst = r.stan.formatuj(-r.zmiana_ilosci) if r.stan else r.zmiana_ilosci
    ostrzezenia = [r.stan for r in ruchy if r.stan and r.stan.ponizej_minimum]
    return render(request, "receptury/wykonanie.html", {"w": w, "ruchy": ruchy, "ostrzezenia": ostrzezenia})
