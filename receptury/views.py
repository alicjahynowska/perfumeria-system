from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from konta.models import Uzytkownik
from konta.uprawnienia import wymaga_roli

from .forms import KlientForm, PozycjeFormSet, RecepturaForm, WyszukiwanieForm, perfumerie_uzytkownika
from .models import Klient, PozycjaReceptury, Receptura

PERFUMIARZ = Uzytkownik.Rola.PERFUMIARZ


@wymaga_roli(PERFUMIARZ)
def lista(request):
    form = WyszukiwanieForm(request.GET or None)
    receptury = Receptura.objects.select_related("klient", "lokalizacja")
    q = ""
    if form.is_valid():
        q = form.cleaned_data["q"].strip()
    if q:
        warunek = Q()
        for slowo in q.split():
            warunek &= (
                Q(klient__imie__icontains=slowo) | Q(klient__nazwisko__icontains=slowo)
                | Q(klient__telefon__icontains=slowo.replace(" ", "")) | Q(nazwa_zapachu__icontains=slowo)
            )
        receptury = receptury.filter(warunek)
    return render(request, "receptury/lista.html", {"form": form, "q": q, "receptury": receptury[:50]})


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
    return render(request, "receptury/szczegoly.html", {
        "receptura": receptura,
        "pozycje": receptura.pozycje.select_related("skladnik"),
        "inne": receptura.klient.receptury.exclude(pk=receptura.pk),
    })
