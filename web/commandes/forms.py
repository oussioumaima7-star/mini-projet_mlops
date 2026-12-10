# adapte de tp-mlops/tp11-projet/web_django/fraude/forms.py (TP11)
# Les memes bornes que l'API : une saisie invalide est refusee ici, sans appeler l'API.
from django import forms
from django.conf import settings

RAYONS = ["AUTOMOTIVE", "BABY CARE", "BEAUTY", "BEVERAGES", "BOOKS", "BREAD/BAKERY", "CELEBRATION",
          "CLEANING", "DAIRY", "DELI", "EGGS", "FROZEN FOODS", "GROCERY I", "GROCERY II", "HARDWARE",
          "HOME AND KITCHEN I", "HOME AND KITCHEN II", "HOME APPLIANCES", "HOME CARE", "LADIESWEAR",
          "LAWN AND GARDEN", "LINGERIE", "LIQUOR,WINE,BEER", "MAGAZINES", "MEATS", "PERSONAL CARE",
          "PET SUPPLIES", "PLAYERS AND ELECTRONICS", "POULTRY", "PREPARED FOODS", "PRODUCE",
          "SCHOOL AND OFFICE SUPPLIES", "SEAFOOD"]       # les 33 rayons de Favorita (reports/categories.json)


class CommandeForm(forms.Form):
    magasin = forms.IntegerField(label="Magasin", min_value=1, max_value=54)
    rayon = forms.ChoiceField(label="Rayon", required=False,
                              choices=[("", "Tous les rayons du magasin")] + [(r, r) for r in RAYONS])
    semaine = forms.DateField(label="Semaine (lundi)", initial=lambda: settings.SEMAINE_A_PREVOIR,
                              widget=forms.DateInput(attrs={"type": "date"}))
    promo = forms.IntegerField(label="Articles en promotion", required=False, min_value=0, max_value=100_000,
                               help_text="Vide : la meme promotion que la semaine derniere.")
    jours_ouverts = forms.IntegerField(label="Jours d'ouverture prevus", min_value=0, max_value=7, initial=7)

    def clean_semaine(self):
        s = self.cleaned_data["semaine"]
        if s.weekday() != 0:                           # maille : semaine du lundi au dimanche
            raise forms.ValidationError("Choisissez un lundi.")
        return s

    def clean(self):
        d = super().clean()
        if d.get("promo") is not None and not d.get("rayon"):
            self.add_error("promo", "La promotion se saisit pour un rayon ; pour tout le magasin, "
                                    "laissez vide (promotion de la semaine derniere).")
        return d
