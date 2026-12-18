from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from konta.models import Lokalizacja, Uzytkownik
from konta.uprawnienia import wymaga_roli
from magazyn.models import Akcesorium, Skladnik, Stan, _liczba
from magazyn.views import _odczytaj_liczbe, dostepne_lokalizacje, moze_wprowadzac_stany

from .models import Dostawa, PozycjaDostawy
from .uslugi import BladDostawy, PozycjaWysylki, podpowiedz_opakowanie, przyjmij, utworz_zgloszenie, wyslij

MAGAZYNIER = Uzytkownik.Rola.MAGAZYNIER
BANIAK = "baniak"


def _dostawy_uzytkownika(uzytkownik):
    dostawy = Dostawa.objects.select_related("perfumeria", "zglosil", "wyslal", "przyjal")
    if uzytkownik.jest_perfumiarzem:
        dostawy = dostawy.filter(perfumeria__przypisania__uzytkownik=uzytkownik)
    return dostawy


def moze_przyjac(uzytkownik, dostawa):
    """Przyjąć dostawę może perfumiarz przypisany do tej perfumerii (i administrator)."""
    if uzytkownik.jest_administratorem:
        return True
    return uzytkownik.jest_perfumiarzem and uzytkownik.przypisania.filter(lokalizacja=dostawa.perfumeria).exists()


def _kolejnosc(qs):
    return qs.order_by("akcesorium__rodzaj", "-skladnik__jest_alkoholem", "skladnik__nazwa", "akcesorium__nazwa")


# ---------- Lista i szczegóły ----------

def lista(request):
    """US13: dostawy w drodze do moich perfumerii, zgłoszenia i ostatnie przyjęcia."""
    dostawy = _dostawy_uzytkownika(request.user)
    perfumerie = [l for l in dostepne_lokalizacje(request.user) if l.typ == Lokalizacja.Typ.PERFUMERIA]
    zglaszalne = [l for l in perfumerie if moze_wprowadzac_stany(request.user, l)]
    return render(request, "dostawy/lista.html", {
        "w_drodze": dostawy.filter(status=Dostawa.Status.WYSLANA).order_by("data_wyslania"),
        "zgloszone": dostawy.filter(status=Dostawa.Status.ZGLOSZONA).order_by("data_zgloszenia"),
        "przyjete": dostawy.filter(status__in=[Dostawa.Status.PRZYJETA, Dostawa.Status.PRZYJETA_ZE_STRATAMI]).order_by("-data_przyjecia")[:20],
        "zglaszalne": zglaszalne,
    })


def szczegoly(request, pk):
    dostawa = get_object_or_404(_dostawy_uzytkownika(request.user), pk=pk)
    pozycje = list(_kolejnosc(dostawa.pozycje.select_related("skladnik", "akcesorium", "piersiowka")))
    for p in pozycje:
        p.dostawa = dostawa
    return render(request, "dostawy/szczegoly.html", {
        "dostawa": dostawa,
        "pozycje": pozycje,
        "moze_przyjac": dostawa.w_drodze and moze_przyjac(request.user, dostawa),
        "moze_wyslac": dostawa.status == Dostawa.Status.ZGLOSZONA and request.user.ma_role(MAGAZYNIER),
        "moze_wyjasnic": dostawa.ma_straty and not dostawa.rozbieznosc_wyjasniona and request.user.ma_role(MAGAZYNIER),
    })


# ---------- US7: zgłoszenie zapotrzebowania ----------

def zglos(request, lokalizacja_id):
    perfumeria = get_object_or_404(Lokalizacja, pk=lokalizacja_id, typ=Lokalizacja.Typ.PERFUMERIA)
    if not moze_wprowadzac_stany(request.user, perfumeria):
        raise PermissionDenied
    stany = list(
        Stan.objects.filter(lokalizacja=perfumeria)
        .select_related("lokalizacja", "skladnik", "akcesorium")
        .exclude(akcesorium__rodzaj=Akcesorium.Rodzaj.PIERSIOWKA)
        .order_by("akcesorium__rodzaj", "-skladnik__jest_alkoholem", "skladnik__nazwa", "akcesorium__nazwa")
    )
    bledy = {}
    if request.method == "POST":
        wybrane = []
        for s in stany:
            if not request.POST.get(f"zamow_{s.pk}"):
                continue
            try:
                wartosc = _odczytaj_liczbe(request.POST.get(f"ilosc_{s.pk}"))
            except (InvalidOperation, ValueError):
                bledy[s.pk] = "Wpisz liczbę albo zostaw puste."
                continue
            ilosc = s.na_ml(wartosc).quantize(Decimal("0.01")) if wartosc else None
            wybrane.append((s.skladnik, s.akcesorium, ilosc))
        if not bledy:
            try:
                dostawa = utworz_zgloszenie(perfumeria, request.user, wybrane, request.POST.get("uwagi", "").strip())
            except BladDostawy as e:
                messages.error(request, str(e))
            else:
                messages.success(request, f"Wysłano zgłoszenie do magazynu ({len(wybrane)} poz.).")
                return redirect("dostawa", pk=dostawa.pk)

    for s in stany:
        if request.method == "POST":
            s.zaznaczony = bool(request.POST.get(f"zamow_{s.pk}"))
            s.wartosc_formularza = request.POST.get(f"ilosc_{s.pk}", "")
        else:
            s.zaznaczony = s.ponizej_minimum
            s.wartosc_formularza = _liczba(s.z_ml(s.stan_minimalny - s.ilosc)) if s.ponizej_minimum else ""
        s.blad = bledy.get(s.pk)
    return render(request, "dostawy/zglos.html", {
        "perfumeria": perfumeria,
        "skladniki": [s for s in stany if s.skladnik_id],
        "akcesoria": [s for s in stany if s.akcesorium_id],
        "liczba_ponizej": sum(1 for s in stany if s.ponizej_minimum),
        "uwagi": request.POST.get("uwagi", ""),
    })


# ---------- US9, US12, US16: panel magazynu ----------

@wymaga_roli(MAGAZYNIER)
def panel_magazynu(request):
    dostawy = Dostawa.objects.select_related("perfumeria", "zglosil", "wyslal", "przyjal")
    magazyn = Lokalizacja.objects.filter(typ=Lokalizacja.Typ.MAGAZYN).first()
    niskie = []
    if magazyn:
        niskie = list(
            Stan.objects.ponizej_minimum().filter(lokalizacja=magazyn)
            .select_related("lokalizacja", "skladnik", "akcesorium")
            .order_by("akcesorium__rodzaj", "skladnik__nazwa", "akcesorium__nazwa")
        )
        for s in niskie:
            s.brakuje_tekst = s.formatuj(s.stan_minimalny - s.ilosc)
    rozbieznosci = list(
        dostawy.filter(status=Dostawa.Status.PRZYJETA_ZE_STRATAMI, rozbieznosc_wyjasniona=False)
        .prefetch_related("pozycje__skladnik", "pozycje__akcesorium").order_by("data_przyjecia")
    )
    for d in rozbieznosci:
        d.stracone = [p for p in d.pozycje.all() if p.ilosc_stracona > 0]
    return render(request, "dostawy/panel_magazynu.html", {
        "magazyn": magazyn,
        "zgloszenia": dostawy.filter(status=Dostawa.Status.ZGLOSZONA).order_by("data_zgloszenia"),
        "w_drodze": dostawy.filter(status=Dostawa.Status.WYSLANA).order_by("data_wyslania"),
        "rozbieznosci": rozbieznosci,
        "niskie": niskie,
        "perfumerie": Lokalizacja.objects.filter(typ=Lokalizacja.Typ.PERFUMERIA),
    })


@require_POST
@wymaga_roli(MAGAZYNIER)
def wyjasnij(request, pk):
    dostawa = get_object_or_404(Dostawa, pk=pk, status=Dostawa.Status.PRZYJETA_ZE_STRATAMI)
    dostawa.rozbieznosc_wyjasniona = True
    dostawa.save(update_fields=["rozbieznosc_wyjasniona"])
    messages.success(request, f"Rozbieżność w dostawie nr {dostawa.pk} oznaczona jako wyjaśniona.")
    return redirect("magazyn")


# ---------- US10: wysyłka ----------

def _produkty():
    """Lista produktów do wyboru w wysyłce: klucz s<id> dla składnika, a<id> dla akcesorium."""
    skladniki = list(Skladnik.objects.filter(aktywny=True))
    akcesoria = list(Akcesorium.objects.exclude(rodzaj=Akcesorium.Rodzaj.PIERSIOWKA))
    produkty = {f"s{s.pk}": s for s in skladniki}
    produkty.update({f"a{a.pk}": a for a in akcesoria})
    return produkty, skladniki, akcesoria


class Wiersz:
    """Jeden wiersz formularza wysyłki (zwykłe pola HTML, bez JavaScriptu)."""

    def __init__(self, nr, pozycja=None, produkt="", opakowanie="", liczba=""):
        self.nr = nr
        self.pozycja = pozycja
        self.produkt = produkt
        self.opakowanie = opakowanie
        self.liczba = liczba
        self.blad = None


def _wiersze_poczatkowe(dostawa, ponowna_z):
    wiersze = []
    zrodlo = []
    if dostawa is not None:
        zrodlo = [(p, p.ilosc_prosba) for p in _kolejnosc(dostawa.pozycje.select_related("skladnik", "akcesorium"))]
    elif ponowna_z is not None:
        zrodlo = [(p, p.ilosc_stracona) for p in _kolejnosc(ponowna_z.pozycje.filter(ilosc_stracona__gt=0).select_related("skladnik", "akcesorium"))]
    for nr, (p, ilosc) in enumerate(zrodlo):
        opakowanie, liczba = "", ""
        if p.skladnik_id:
            piersiowka, n = podpowiedz_opakowanie(p.skladnik, ilosc)
            if n:
                opakowanie, liczba = (str(piersiowka.pk) if piersiowka else BANIAK), str(n)
        elif ilosc:
            liczba = _liczba(ilosc)
        wiersze.append(Wiersz(nr, pozycja=p if dostawa is not None else None, produkt=p.klucz_produktu, opakowanie=opakowanie, liczba=liczba))
    return wiersze


def _odczytaj_wiersze(post, dostawa, produkty, piersiowki):
    """Zamienia pola formularza na PozycjaWysylki. Zwraca (wiersze, pozycje, czy_bledy)."""
    pozycje_zgloszenia = {str(p.pk): p for p in dostawa.pozycje.all()} if dostawa else {}
    wiersze, pozycje, bledy = [], [], False
    nr = 0
    while f"produkt_{nr}" in post:
        w = Wiersz(nr, pozycja=pozycje_zgloszenia.get(post.get(f"pozycja_{nr}", "")),
                   produkt=post.get(f"produkt_{nr}", ""), opakowanie=post.get(f"opakowanie_{nr}", ""),
                   liczba=post.get(f"liczba_{nr}", ""))
        wiersze.append(w)
        nr += 1
        if w.pozycja is not None:
            w.produkt = w.pozycja.klucz_produktu
        try:
            liczba = _odczytaj_liczbe(w.liczba)
        except (InvalidOperation, ValueError):
            w.blad = "Wpisz liczbę większą lub równą zero."
            bledy = True
            continue
        if not w.produkt:
            if liczba:
                w.blad = "Wybierz produkt."
                bledy = True
            continue
        produkt = produkty.get(w.produkt)
        if produkt is None:
            w.blad = "Nieznany produkt."
            bledy = True
            continue
        liczba = liczba or Decimal(0)
        if isinstance(produkt, Akcesorium):
            pozycje.append(PozycjaWysylki(akcesorium=produkt, liczba=liczba, pozycja=w.pozycja))
            continue
        if liczba != liczba.to_integral_value():
            w.blad = "Liczba piersiówek lub baniaków musi być całkowita."
            bledy = True
            continue
        piersiowka = piersiowki.get(w.opakowanie)
        if piersiowka is None and not (w.opakowanie == BANIAK and produkt.jest_alkoholem and produkt.baniak_ml):
            if liczba:
                w.blad = "Wybierz piersiówkę." if not produkt.jest_alkoholem else "Wybierz baniak albo piersiówkę."
                bledy = True
                continue
        pozycje.append(PozycjaWysylki(skladnik=produkt, piersiowka=piersiowka, liczba=liczba, pozycja=w.pozycja))
    wybrane = [w.produkt for w in wiersze if w.produkt]
    if len(wybrane) != len(set(wybrane)):
        return wiersze, pozycje, "Każdy produkt może wystąpić tylko raz."
    return wiersze, pozycje, bledy


@wymaga_roli(MAGAZYNIER)
def wysylka(request, pk=None):
    dostawa = None
    if pk is not None:
        dostawa = get_object_or_404(Dostawa.objects.select_related("perfumeria"), pk=pk)
        if dostawa.status != Dostawa.Status.ZGLOSZONA:
            messages.error(request, "Ta dostawa została już wysłana.")
            return redirect("dostawa", pk=dostawa.pk)
        perfumeria = dostawa.perfumeria
    else:
        perfumeria_id = request.POST.get("perfumeria") or request.GET.get("perfumeria")
        perfumeria = Lokalizacja.objects.filter(pk=perfumeria_id, typ=Lokalizacja.Typ.PERFUMERIA).first() if perfumeria_id else None
    ponowna_z = None
    if dostawa is None and request.GET.get("ponownie"):
        ponowna_z = get_object_or_404(Dostawa, pk=request.GET["ponownie"], status=Dostawa.Status.PRZYJETA_ZE_STRATAMI)
        perfumeria = ponowna_z.perfumeria

    produkty, skladniki, akcesoria = _produkty()
    piersiowki = {str(a.pk): a for a in Akcesorium.objects.filter(rodzaj=Akcesorium.Rodzaj.PIERSIOWKA, pojemnosc_ml__isnull=False).order_by("-pojemnosc_ml")}

    blad_ogolny = None
    liczba_paczek = request.POST.get("liczba_paczek", "1")
    uwagi = request.POST.get("uwagi", "")
    if request.method == "POST":
        wiersze, pozycje, bledy = _odczytaj_wiersze(request.POST, dostawa, produkty, piersiowki)
        if isinstance(bledy, str):
            blad_ogolny, bledy = bledy, True
        try:
            paczki = int(liczba_paczek)
            if paczki < 1:
                raise ValueError
        except ValueError:
            blad_ogolny = blad_ogolny or "Liczba paczek musi być liczbą całkowitą większą od zera."
            bledy = True
        if perfumeria is None:
            blad_ogolny = "Wybierz perfumerię."
            bledy = True
        if not bledy:
            try:
                nowa = wyslij(perfumeria, request.user, pozycje, paczki, uwagi.strip(), dostawa=dostawa)
            except BladDostawy as e:
                blad_ogolny = str(e)
            else:
                ponizej = [p for p in pozycje if p.ilosc > 0 and Stan.objects.filter(
                    lokalizacja__typ=Lokalizacja.Typ.MAGAZYN, skladnik=p.skladnik, akcesorium=p.akcesorium, ilosc__lt=0).exists()]
                messages.success(request, f"Wysłano dostawę nr {nowa.pk} do: {perfumeria}. Czeka na przyjęcie w perfumerii.")
                if ponizej:
                    messages.warning(request, "Uwaga: stan magazynu zszedł poniżej zera dla: " + ", ".join(str(p.skladnik or p.akcesorium) for p in ponizej) + ".")
                return redirect("dostawa", pk=nowa.pk)
    else:
        wiersze = _wiersze_poczatkowe(dostawa, ponowna_z)

    # Puste wiersze na dodatkowe produkty spoza zgłoszenia.
    while len([w for w in wiersze if not w.pozycja and not w.produkt]) < 5:
        wiersze.append(Wiersz(len(wiersze)))
    for w in wiersze:
        w.produkt_obiekt = produkty.get(w.produkt)
        if w.pozycja is not None:
            w.pozycja.dostawa = dostawa

    return render(request, "dostawy/wysylka.html", {
        "dostawa": dostawa,
        "ponowna_z": ponowna_z,
        "perfumeria": perfumeria,
        "perfumerie": Lokalizacja.objects.filter(typ=Lokalizacja.Typ.PERFUMERIA),
        "wiersze": wiersze,
        "skladniki": skladniki,
        "akcesoria": akcesoria,
        "piersiowki": list(piersiowki.values()),
        "BANIAK": BANIAK,
        "liczba_paczek": liczba_paczek,
        "uwagi": uwagi,
        "blad_ogolny": blad_ogolny,
    })


# ---------- US14, US15: przyjęcie ----------

def przyjecie(request, pk):
    dostawa = get_object_or_404(_dostawy_uzytkownika(request.user), pk=pk)
    if not moze_przyjac(request.user, dostawa):
        raise PermissionDenied
    if not dostawa.w_drodze:
        messages.error(request, "Ta dostawa nie jest w drodze, więc nie można jej przyjąć.")
        return redirect("dostawa", pk=dostawa.pk)
    pozycje = list(_kolejnosc(dostawa.pozycje.filter(ilosc_wyslana__gt=0).select_related("skladnik", "akcesorium", "piersiowka")))
    for p in pozycje:
        p.dostawa = dostawa
    bledy = {}
    blad_ogolny = None
    if request.method == "POST":
        straty = {}
        if request.POST.get("akcja") == "straty":
            for p in pozycje:
                try:
                    ilosc = _odczytaj_liczbe(request.POST.get(f"strata_{p.pk}"))
                except (InvalidOperation, ValueError):
                    bledy[p.pk] = "Wpisz liczbę albo zostaw puste."
                    continue
                if ilosc and ilosc > p.ilosc_wyslana:
                    bledy[p.pk] = f"Wysłano tylko {p.wyslana_tekst}."
                    continue
                if ilosc:
                    straty[p.pk] = (ilosc.quantize(Decimal("0.01")), request.POST.get(f"powod_{p.pk}", "").strip()[:255])
            if not bledy and not straty:
                blad_ogolny = "Wpisz ilość straconą przy co najmniej jednym produkcie albo kliknij „Wszystko dotarło w stanie nienaruszonym”."
        if not bledy and not blad_ogolny:
            try:
                przyjmij(dostawa, request.user, straty)
            except BladDostawy as e:
                blad_ogolny = str(e)
            else:
                if straty:
                    messages.success(request, "Przyjęto dostawę ze stratami. Magazyn widzi zgłoszone straty.")
                else:
                    messages.success(request, "Przyjęto dostawę. Produkty zostały dodane do stanu perfumerii.")
                return redirect("dostawa", pk=dostawa.pk)
    for p in pozycje:
        p.wartosc_straty = request.POST.get(f"strata_{p.pk}", "")
        p.wartosc_powodu = request.POST.get(f"powod_{p.pk}", "")
        p.blad = bledy.get(p.pk)
    return render(request, "dostawy/przyjecie.html", {
        "dostawa": dostawa, "pozycje": pozycje, "blad_ogolny": blad_ogolny,
    })
