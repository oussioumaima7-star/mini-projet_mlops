// adapte de tp-mlops/tp11-projet/app_mobile/src/service.js (TP11, partie C)
// Couche service : toute la communication avec l'API est ici, et nulle part ailleurs.
// Fraude -> ventes : on envoie (magasin, rayon, semaine, promo, jours d'ouverture) a /v1/predict
// et on recoit la prevision, la commande conseillee et la regle des 4 semaines.
import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'config.dart';

class ErreurService implements Exception {
  ErreurService(this.message);
  final String message;
  @override
  String toString() => message;
}

const _messages = {
  401: 'Application non autorisee.',
  404: 'Ce rayon n\'est pas tenu dans ce magasin.',
  422: 'Donnees saisies invalides.',
  429: 'Trop de demandes, patientez une minute.',
};

class Prevision {
  Prevision.depuisJson(Map<String, dynamic> j)
      : magasin = j['magasin'] as int,
        rayon = j['rayon'] as String,
        semaine = j['semaine'] as String,
        promo = j['promo'] as int,
        prevision = (j['prevision'] as num).toDouble(),
        commande = (j['commande_conseillee'] as num).toDouble(),
        regle = (j['regle_4_semaines'] as num).toDouble(),
        ferme = j['magasin_ferme'] as bool,
        version = j['version_modele'] as String,
        idRequete = j['id_requete'] as String;

  final int magasin, promo;
  final String rayon, semaine, version, idRequete;
  final double prevision, commande, regle;
  final bool ferme;
}

class Service {
  Service(this.api, {http.Client? client, this.delai = const Duration(seconds: 10)})
      : _client = client ?? http.Client();

  final Api api;
  final http.Client _client;   // injectable : les tests passent un MockClient, sans reseau
  final Duration delai;        // delai d'attente (TP11) ; 10 s : le reveil d'une offre gratuite est lent

  Future<Prevision> predire({
    required int magasin,
    required String rayon,
    int? promo,                // null : l'API reprend la promotion de la semaine derniere
    int joursOuverts = 7,
  }) async {
    final http.Response r;
    try {
      r = await _client
          .post(Uri.parse('${api.url}/v1/predict'),
              headers: {'Content-Type': 'application/json', 'X-API-Key': api.cle},
              body: jsonEncode({
                'magasin': magasin,
                'rayon': rayon,
                'semaine': api.semaine,
                'promo': ?promo,       // absente si null (element de map conditionnel)
                'jours_ouverts': joursOuverts,
              }))
          .timeout(delai);
    } on TimeoutException {
      throw ErreurService('Le service ne repond pas, reessayez.');
    } catch (_) {
      throw ErreurService('Pas de connexion au service.');
    }
    if (r.statusCode == 200) {
      return Prevision.depuisJson(jsonDecode(utf8.decode(r.bodyBytes)) as Map<String, dynamic>);
    }
    throw ErreurService(_messages[r.statusCode] ?? 'Erreur du service (${r.statusCode}).');
  }
}
