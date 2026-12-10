# adapte de tp-mlops/tp11-projet/web_django/fraude/views.py (TP11)
# Le site appelle l'API cote serveur : la cle d'API ne quitte jamais le serveur Django.
import requests
from django.conf import settings
from django.shortcuts import render

from .forms import CommandeForm
from .models import CommandeConseillee


def appeler_api(donnees: dict) -> dict:
    """Un rayon -> /v1/predict ; tous les rayons -> /v1/predict_magasin. Renvoie une reponse commune."""
    corps = {"magasin": donnees["magasin"], "semaine": donnees["semaine"].isoformat(),
             "jours_ouverts": donnees["jours_ouverts"]}
    if donnees["rayon"]:
        route = "/v1/predict"
        corps["rayon"] = donnees["rayon"]
        if donnees["promo"] is not None:               # vide : l'API reprend la promo de la semaine derniere
            corps["promo"] = donnees["promo"]
    else:
        route = "/v1/predict_magasin"
    r = requests.post(settings.API_URL + route, json=corps, timeout=settings.API_TIMEOUT,
                      headers={"X-API-Key": settings.API_KEY}, verify=settings.API_CA)
    r.raise_for_status()                               # 401, 404, 422, 429, 500... -> exception
    d = r.json()
    if donnees["rayon"]:                               # meme forme dans les deux cas : une liste de lignes
        d = {"lignes": [d], "version_modele": d["version_modele"], "id_requete": d["id_requete"],
             "total_commande_conseillee": d["commande_conseillee"],
             "total_regle_4_semaines": d["regle_4_semaines"]}
    for ligne in d["lignes"]:                          # ecart avec la regle actuelle, pour le chef de rayon
        ligne["ecart"] = ligne["commande_conseillee"] - ligne["regle_4_semaines"]
    d["total_ecart"] = d["total_commande_conseillee"] - d["total_regle_4_semaines"]
    return d


def message_erreur(e: requests.HTTPError) -> str:
    """Une reponse de l'API qui refuse la demande : on dit pourquoi, sans detail technique."""
    code = e.response.status_code
    if code == 404:
        return "Ce magasin ne tient pas ce rayon (aucun historique de ventes)."
    if code == 422:
        return "Demande refusee par le service de prevision (seule la semaine qui suit les dernieres " \
               "ventes connues est previsible)."
    if code == 429:
        return "Trop de demandes en une minute : reessayez dans un instant."
    return ""                                          # 401, 500... : traite comme une panne


def commander(request):
    form = CommandeForm(request.POST or None)
    resultat = erreur = derniere = None
    hors_ligne = False
    if form.is_valid():                                # champs presents et dans les bornes, sinon pas d'appel
        d = form.cleaned_data
        try:
            resultat = appeler_api(d)
            CommandeConseillee.objects.bulk_create([CommandeConseillee(
                magasin=d["magasin"], semaine=ligne["semaine"], rayon=ligne["rayon"], promo=ligne["promo"],
                jours_ouverts=d["jours_ouverts"], prevision=ligne["prevision"],
                commande_conseillee=ligne["commande_conseillee"], regle_4_semaines=ligne["regle_4_semaines"],
                version_modele=resultat["version_modele"], id_requete=resultat["id_requete"])
                for ligne in resultat["lignes"]])
        except requests.HTTPError as e:
            erreur = message_erreur(e)
            if not erreur:
                erreur, hors_ligne = "Service de prevision indisponible.", True
        except requests.RequestException:              # API arretee, delai de 5 s depasse, certificat...
            erreur, hors_ligne = "Service de prevision indisponible.", True
        if hors_ligne:
            derniere = derniere_commande(d)            # mode hors ligne : la derniere commande, avec sa date
    return render(request, "commandes/commander.html",
                  {"form": form, "resultat": resultat, "erreur": erreur, "derniere": derniere,
                   "hors_ligne": hors_ligne})


def derniere_commande(d: dict):
    """Mode hors ligne : la derniere commande conseillee pour ce magasin (et ce rayon), avec sa date."""
    q = CommandeConseillee.objects.filter(magasin=d["magasin"])
    if d["rayon"]:
        q = q.filter(rayon=d["rayon"])
    premiere = q.order_by("-date").first()
    if premiere is None:
        return None
    lignes = q.filter(id_requete=premiere.id_requete).order_by("rayon")   # toute la demande d'alors
    return {"date": premiere.date, "semaine": premiere.semaine, "version_modele": premiere.version_modele,
            "id_requete": premiere.id_requete, "lignes": list(lignes),
            "total": sum(x.commande_conseillee for x in lignes)}


def historique(request):
    """Les 200 dernieres commandes conseillees (le detail complet est dans l'administration)."""
    return render(request, "commandes/historique.html",
                  {"commandes": CommandeConseillee.objects.all()[:200]})
