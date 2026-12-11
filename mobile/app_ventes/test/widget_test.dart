// adapte de tp-mlops/tp11-projet/app_mobile/essai.mjs (TP11, partie C) : les memes cas, en tests Flutter.
// Un faux client HTTP (MockClient) remplace l'API : les tests ne dependent ni du reseau ni du modele.
// Lancer : flutter test
import 'dart:convert';

import 'package:app_ventes/config.dart';
import 'package:app_ventes/main.dart';
import 'package:app_ventes/service.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

const _api = Api(url: 'http://api', cle: 'cle-de-test', semaine: '2017-08-14');

Map<String, dynamic> _reponse({bool ferme = false}) => {
      'magasin': 44, 'rayon': 'DAIRY', 'semaine': '2017-08-14', 'promo': 180,
      'prevision': ferme ? 0.0 : 18600.4, 'commande_conseillee': ferme ? 0.0 : 18600.4,
      'regle_4_semaines': 17623.2, 'magasin_ferme': ferme,
      'version_modele': '18', 'id_requete': '91b74c6d',
    };

Future<List<http.Request>> _ouvrir(WidgetTester t, MockClientHandler repondre,
    {Duration delai = const Duration(seconds: 10)}) async {
  final requetes = <http.Request>[];
  final client = MockClient((r) {
    requetes.add(r);
    return repondre(r);
  });
  await t.pumpWidget(AppVentes(service: Service(_api, client: client, delai: delai)));
  return requetes;
}

void main() {
  testWidgets('etat 1 -> 3 : saisie puis resultat, cle envoyee, promo absente', (t) async {
    final req = await _ouvrir(t, (_) async => http.Response(jsonEncode(_reponse()), 200));
    await t.tap(find.byKey(const Key('prevoir')));
    await t.pumpAndSettle();
    expect(find.text('Commander 18600 unites'), findsOneWidget);
    expect(find.textContaining('17623 unites (+5.5 %)'), findsOneWidget);
    expect(find.text('modele v18 - ref. 91b74c6d'), findsOneWidget);    // id_requete du journal de l'API
    expect(req.single.headers['X-API-Key'], 'cle-de-test');
    final corps = jsonDecode(req.single.body) as Map<String, dynamic>;
    expect(corps, {'magasin': 44, 'rayon': 'DAIRY', 'semaine': '2017-08-14', 'jours_ouverts': 7});
  });

  testWidgets('etat 2 : chargement, bouton desactive pendant l\'appel', (t) async {
    await _ouvrir(t, (_) => Future.delayed(const Duration(seconds: 1),
        () => http.Response(jsonEncode(_reponse()), 200)));
    await t.tap(find.byKey(const Key('prevoir')));
    await t.pump();
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    expect(t.widget<FilledButton>(find.byKey(const Key('prevoir'))).onPressed, isNull);
    await t.pumpAndSettle(const Duration(seconds: 1));
    expect(find.byKey(const Key('resultat')), findsOneWidget);
  });

  testWidgets('saisie invalide : refusee par le formulaire, aucun appel', (t) async {
    final req = await _ouvrir(t, (_) async => http.Response('{}', 200));
    await t.enterText(find.byKey(const Key('magasin')), '99');
    await t.enterText(find.byKey(const Key('promo')), '-5');
    await t.tap(find.byKey(const Key('prevoir')));
    await t.pumpAndSettle();
    expect(find.text('Entre 1 et 54'), findsOneWidget);
    expect(find.text('Entre 0 et 100000'), findsOneWidget);
    expect(req, isEmpty);
  });

  for (final (code, message) in [
    (401, 'Application non autorisee.'),
    (404, 'Ce rayon n\'est pas tenu dans ce magasin.'),
    (429, 'Trop de demandes, patientez une minute.'),
    (500, 'Erreur du service (500).'),
  ]) {
    testWidgets('etat 4 : erreur $code -> message clair', (t) async {
      await _ouvrir(t, (_) async => http.Response('{"detail":"x"}', code));
      await t.tap(find.byKey(const Key('prevoir')));
      await t.pumpAndSettle();
      expect(find.text(message), findsOneWidget);
    });
  }

  testWidgets('etat 4 : API muette -> delai d\'attente depasse', (t) async {
    await _ouvrir(t, (_) => Future.delayed(const Duration(seconds: 30), () => http.Response('{}', 200)),
        delai: const Duration(seconds: 2));
    await t.tap(find.byKey(const Key('prevoir')));
    await t.pump(const Duration(seconds: 3));
    expect(find.text('Le service ne repond pas, reessayez.'), findsOneWidget);
    await t.pump(const Duration(seconds: 30));                 // laisse finir la fausse reponse
  });

  testWidgets('etat 4 : API arretee -> pas de connexion', (t) async {
    await _ouvrir(t, (_) async => throw http.ClientException('refus de connexion'));
    await t.tap(find.byKey(const Key('prevoir')));
    await t.pumpAndSettle();
    expect(find.text('Pas de connexion au service.'), findsOneWidget);
  });

  testWidgets('magasin ferme : ne rien commander', (t) async {
    final req = await _ouvrir(t, (_) async => http.Response(jsonEncode(_reponse(ferme: true)), 200));
    await t.enterText(find.byKey(const Key('jours')), '0');
    await t.tap(find.byKey(const Key('prevoir')));
    await t.pumpAndSettle();
    expect(find.text('Magasin ferme : ne rien commander'), findsOneWidget);
    expect((jsonDecode(req.single.body) as Map)['jours_ouverts'], 0);
  });
}
