// adapte de tp-mlops/tp11-projet/app_mobile/essai.mjs (TP11, partie C)
// Essai de la couche service contre la VRAIE API, sans ecran (les tests de test/ utilisent un faux client).
// Depuis mobile/app_ventes, API locale lancee par lancer_web.ps1 (HTTP, 127.0.0.1:8002) :
//   dart run -DAPI_KEY=<cle de api/.env> tool/essai.dart
import 'package:app_ventes/config.dart';
import 'package:app_ventes/service.dart';

Future<void> essayer(String cas, Api a, {int magasin = 44, String rayon = 'DAIRY', int? promo,
    int jours = 7, Duration delai = const Duration(seconds: 10)}) async {
  final debut = DateTime.now();
  try {
    final p = await Service(a, delai: delai)
        .predire(magasin: magasin, rayon: rayon, promo: promo, joursOuverts: jours);
    print('$cas -> commande=${p.commande} prevision=${p.prevision} regle=${p.regle} '
        'promo=${p.promo} ferme=${p.ferme} version=${p.version} ref=${p.idRequete}');
  } on ErreurService catch (e) {
    print('$cas -> message affiche : "${e.message}"');
  }
  print('      (${DateTime.now().difference(debut).inMilliseconds} ms)');
}

Future<void> main() async {
  await essayer('1. DAIRY magasin 44  ', api);
  await essayer('2. promo = 400       ', api, promo: 400);
  await essayer('3. magasin ferme     ', api, jours: 0);
  await essayer('4. rayon non tenu    ', api, magasin: 1, rayon: 'BABY CARE');
  await essayer('5. mauvaise cle      ', Api(url: api.url, cle: 'cle-perdue', semaine: api.semaine));
  await essayer('6. API arretee       ', Api(url: 'http://127.0.0.1:8999', cle: api.cle, semaine: api.semaine));
}
