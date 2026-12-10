# adapte de tp-mlops/tp11-projet/web_django/fraude/models.py (TP11)
from django.db import models


class CommandeConseillee(models.Model):
    """Une ligne par rayon et par demande : l'historique des commandes conseillees.
    Il sera compare aux ventes reelles pour surveiller la performance du modele (J4)."""
    date = models.DateTimeField(auto_now_add=True)     # quand la commande a ete conseillee
    magasin = models.PositiveSmallIntegerField()
    semaine = models.DateField()                       # lundi de la semaine commandee
    rayon = models.CharField(max_length=40)
    promo = models.PositiveIntegerField()              # promo utilisee (saisie, ou celle de la semaine derniere)
    jours_ouverts = models.PositiveSmallIntegerField(default=7)
    prevision = models.FloatField()
    commande_conseillee = models.FloatField()
    regle_4_semaines = models.FloatField()             # ce que la regle actuelle aurait commande
    version_modele = models.CharField(max_length=20)
    id_requete = models.CharField(max_length=16, db_index=True)   # le meme identifiant que dans le journal de l'API

    class Meta:
        ordering = ["-date", "rayon"]
        verbose_name = "commande conseillee"
        verbose_name_plural = "commandes conseillees"

    def __str__(self):
        return f"magasin {self.magasin} {self.rayon} semaine {self.semaine} : {self.commande_conseillee:.0f}"
