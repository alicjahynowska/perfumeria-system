from django import forms
from django.forms import formset_factory

from konta.models import Lokalizacja
from magazyn.models import Skladnik

from .models import Klient, PozycjaReceptury, sprawdz_ilosc


class KlientForm(forms.ModelForm):
    class Meta:
        model = Klient
        fields = ["imie", "nazwisko", "telefon", "zgoda_rodo", "data_zgody"]
        widgets = {"data_zgody": forms.DateInput(attrs={"type": "date"})}


def perfumerie_uzytkownika(uzytkownik):
    perfumerie = Lokalizacja.objects.filter(typ=Lokalizacja.Typ.PERFUMERIA)
    if uzytkownik.jest_administratorem:
        return perfumerie
    return perfumerie.filter(przypisania__uzytkownik=uzytkownik).order_by("-przypisania__glowna", "nazwa")


class RecepturaForm(forms.Form):
    nazwa_zapachu = forms.CharField(label="Nazwa zapachu", max_length=150, required=False)
    lokalizacja = forms.ModelChoiceField(label="Perfumeria", queryset=Lokalizacja.objects.none(), empty_label=None)

    def __init__(self, *args, uzytkownik, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["lokalizacja"].queryset = perfumerie_uzytkownika(uzytkownik)
        glowna = uzytkownik.glowna_perfumeria
        if glowna and not self.is_bound:
            self.initial.setdefault("lokalizacja", glowna.pk)


class PozycjaForm(forms.Form):
    skladnik = forms.ModelChoiceField(label="Składnik", queryset=Skladnik.objects.filter(aktywny=True), required=False)
    ilosc = forms.DecimalField(label="Ilość", max_digits=8, decimal_places=2, required=False, localize=True,
                               widget=forms.TextInput(attrs={"inputmode": "decimal", "size": 6}))
    jednostka = forms.ChoiceField(label="Jednostka", choices=PozycjaReceptury.Jednostka.choices, initial="ml")

    def clean(self):
        dane = super().clean()
        skladnik, ilosc = dane.get("skladnik"), dane.get("ilosc")
        if skladnik is None and ilosc is None:
            return dane  # pusty wiersz
        if skladnik is None:
            self.add_error("skladnik", "Wybierz składnik.")
        if ilosc is None:
            self.add_error("ilosc", "Podaj ilość.")
        else:
            try:
                sprawdz_ilosc(ilosc, dane.get("jednostka"))
            except forms.ValidationError as e:
                for pole, bledy in e.message_dict.items():
                    for b in bledy:
                        self.add_error(pole, b)
        return dane


class BazowyPozycjeFormSet(forms.BaseFormSet):
    def clean(self):
        if any(self.errors):
            return
        wypelnione = [f.cleaned_data for f in self.forms if f.cleaned_data.get("skladnik")]
        if not wypelnione:
            raise forms.ValidationError("Receptura musi mieć co najmniej jeden składnik.")
        skladniki = [d["skladnik"].pk for d in wypelnione]
        if len(skladniki) != len(set(skladniki)):
            raise forms.ValidationError("Każdy składnik może wystąpić w recepturze tylko raz.")


PozycjeFormSet = formset_factory(PozycjaForm, formset=BazowyPozycjeFormSet, extra=12)


class WyszukiwanieForm(forms.Form):
    """Pole szukania i filtry. Wszystkie wypełnione warunki muszą być spełnione jednocześnie (I)."""

    DATA_UTWORZENIA = "utworzenia"
    DATA_WYKONANIA = "wykonania"

    q = forms.CharField(label="Szukaj", required=False,
                        widget=forms.TextInput(attrs={"placeholder": "imię, nazwisko, telefon albo nazwa zapachu"}))
    perfumeria = forms.ModelChoiceField(label="Perfumeria", queryset=Lokalizacja.objects.none(), required=False,
                                        empty_label="wszystkie")
    skladniki = forms.ModelMultipleChoiceField(label="Składniki (receptura musi zawierać wszystkie zaznaczone)",
                                               queryset=Skladnik.objects.filter(aktywny=True), required=False,
                                               widget=forms.SelectMultiple(attrs={"size": 6}))
    data_dotyczy = forms.ChoiceField(label="Data dotyczy", required=False, initial=DATA_UTWORZENIA,
                                     choices=[(DATA_UTWORZENIA, "utworzenia receptury"), (DATA_WYKONANIA, "wykonania perfum")])
    od = forms.DateField(label="Od dnia", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    do = forms.DateField(label="Do dnia", required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Filtr perfumerii pokazuje wszystkie perfumerie sieci: receptury są wspólne dla całej sieci.
        self.fields["perfumeria"].queryset = Lokalizacja.objects.filter(typ=Lokalizacja.Typ.PERFUMERIA)

    def clean(self):
        dane = super().clean()
        if dane.get("od") and dane.get("do") and dane["od"] > dane["do"]:
            raise forms.ValidationError("Data „od” nie może być późniejsza niż „do”.")
        return dane


class WykonanieForm(forms.Form):
    lokalizacja = forms.ModelChoiceField(label="Perfumeria", queryset=Lokalizacja.objects.none(), empty_label=None)
    pojemnosc = forms.ModelChoiceField(label="Pojemność butelki", queryset=None, empty_label=None)
    liczba_sztuk = forms.IntegerField(label="Liczba butelek", min_value=1, max_value=1000, initial=1)
    pierwsze = forms.BooleanField(label="Skomponowanie zapachu (pierwsza wizyta)", required=False)

    def __init__(self, *args, uzytkownik, **kwargs):
        from magazyn.models import Pojemnosc
        super().__init__(*args, **kwargs)
        self.fields["lokalizacja"].queryset = perfumerie_uzytkownika(uzytkownik)
        self.fields["pojemnosc"].queryset = Pojemnosc.objects.filter(typ=Pojemnosc.Typ.BUTELKA).order_by("ml")
        glowna = uzytkownik.glowna_perfumeria
        if glowna and not self.is_bound:
            self.initial.setdefault("lokalizacja", glowna.pk)
