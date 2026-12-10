# Tests du site (le TP11 n'en avait pas : fraude/tests.py etait vide).
# L'API est simulee (unittest.mock) : les tests ne dependent ni du modele ni du serveur.
# Usage (depuis web/) : python manage.py test
from unittest import mock

import requests
from django.conf import settings
from django.test import TestCase

from .models import CommandeConseillee

SEMAINE = "2017-08-14"
FORM = {"magasin": 44, "rayon": "DAIRY", "semaine": SEMAINE, "promo": "", "jours_ouverts": 7}


def ligne(rayon="DAIRY", prevision=18600.4, regle=17623.2, promo=180):
    return {"magasin": 44, "rayon": rayon, "semaine": SEMAINE, "promo": promo, "prevision": prevision,
            "commande_conseillee": prevision, "regle_4_semaines": regle, "magasin_ferme": False}


def reponse(json_, code=200):
    r = mock.Mock(status_code=code)
    r.json.return_value = json_
    if code >= 400:
        r.raise_for_status.side_effect = requests.HTTPError(response=r)
    return r


class CommanderTests(TestCase):
    @mock.patch("commandes.views.requests.post")
    def test_formulaire_invalide_sans_appel_api(self, post):
        for champ, valeur in [("magasin", 99), ("magasin", 0), ("rayon", "TELEPHONES"), ("promo", -1),
                              ("jours_ouverts", 8), ("semaine", "2017-08-15")]:   # 15/08 : un mardi
            r = self.client.post("/", dict(FORM, **{champ: valeur}))
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.context["form"].errors, champ)
        post.assert_not_called()                       # refuse par Django, l'API n'est jamais appelee
        self.assertEqual(CommandeConseillee.objects.count(), 0)

    @mock.patch("commandes.views.requests.post")
    def test_un_rayon_historique_et_tracabilite(self, post):
        post.return_value = reponse(dict(ligne(), version_modele="7", id_requete="ab12cd34"))
        r = self.client.post("/", FORM)
        self.assertContains(r, "ab12cd34")             # la reference affichee = celle du journal de l'API
        self.assertContains(r, "Modele 7")
        self.assertContains(r, "17 623")               # la regle des 4 semaines a cote de la prevision
        url, = post.call_args.args
        kw = post.call_args.kwargs
        self.assertTrue(url.endswith("/v1/predict"))
        self.assertEqual(kw["timeout"], 5)
        self.assertEqual(kw["headers"]["X-API-Key"], settings.API_KEY)   # la cle part du serveur
        self.assertNotIn("promo", kw["json"])         # vide : l'API reprend la promo de la semaine derniere
        c = CommandeConseillee.objects.get()
        self.assertEqual((c.magasin, c.rayon, str(c.semaine), c.promo, c.version_modele, c.id_requete),
                         (44, "DAIRY", SEMAINE, 180, "7", "ab12cd34"))
        self.assertNotContains(r, settings.API_KEY)   # la cle n'est jamais envoyee au navigateur

    @mock.patch("commandes.views.requests.post")
    def test_tout_le_magasin(self, post):
        lignes = [ligne("DAIRY"), ligne("GROCERY I", 67290.4, 70370.0, 50)]
        post.return_value = reponse({"magasin": 44, "semaine": SEMAINE, "lignes": lignes,
                                     "total_commande_conseillee": 85890.8, "total_regle_4_semaines": 87993.2,
                                     "version_modele": "7", "id_requete": "ef56ab78"})
        r = self.client.post("/", dict(FORM, rayon=""))
        self.assertTrue(post.call_args.args[0].endswith("/v1/predict_magasin"))
        self.assertContains(r, "85 891")
        self.assertEqual(CommandeConseillee.objects.filter(id_requete="ef56ab78").count(), 2)

    def test_promo_sans_rayon_refusee(self):
        r = self.client.post("/", dict(FORM, rayon="", promo=10))
        self.assertIn("promo", r.context["form"].errors)

    @mock.patch("commandes.views.requests.post")
    def test_mode_hors_ligne(self, post):
        post.return_value = reponse(dict(ligne(), version_modele="7", id_requete="11112222"))
        self.client.post("/", FORM)                    # une premiere commande, enregistree
        post.side_effect = requests.ConnectionError()  # puis l'API s'arrete
        r = self.client.post("/", FORM)
        self.assertContains(r, "Service de prevision indisponible")
        self.assertContains(r, "Mode hors ligne")
        self.assertContains(r, "11112222")             # la derniere commande conseillee...
        date = CommandeConseillee.objects.get().date
        from django.utils.timezone import localtime
        self.assertContains(r, localtime(date).strftime("%d/%m/%Y"))   # ... avec sa date

    @mock.patch("commandes.views.requests.post", side_effect=requests.Timeout())
    def test_delai_depasse_sans_historique(self, post):
        r = self.client.post("/", FORM)
        self.assertContains(r, "aucune commande conseillee enregistree")

    @mock.patch("commandes.views.requests.post")
    def test_rayon_non_tenu_et_semaine_refusee(self, post):
        post.return_value = reponse({"detail": "rayon non tenu"}, 404)
        self.assertContains(self.client.post("/", FORM), "ne tient pas ce rayon")
        post.return_value = reponse({"detail": "..."}, 422)
        self.assertContains(self.client.post("/", dict(FORM, semaine="2017-08-21")), "Demande refusee")
        self.assertEqual(CommandeConseillee.objects.count(), 0)

    def test_historique(self):
        CommandeConseillee.objects.create(magasin=3, semaine=SEMAINE, rayon="EGGS", promo=0, prevision=10,
                                          commande_conseillee=10, regle_4_semaines=12, version_modele="7",
                                          id_requete="99990000")
        self.assertContains(self.client.get("/historique/"), "99990000")
