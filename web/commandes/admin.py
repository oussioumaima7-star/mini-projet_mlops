# adapte de tp-mlops/tp11-projet/web_django/fraude/admin.py (TP11)
from django.contrib import admin

from .models import CommandeConseillee


@admin.register(CommandeConseillee)
class CommandeConseilleeAdmin(admin.ModelAdmin):
    list_display = ["date", "magasin", "semaine", "rayon", "promo", "prevision",
                    "commande_conseillee", "regle_4_semaines", "version_modele", "id_requete"]
    list_filter = ["semaine", "version_modele", "magasin"]
    search_fields = ["id_requete", "rayon"]          # retrouver une ligne a partir de la reference du journal
