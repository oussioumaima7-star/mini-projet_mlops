// adapte de tp-mlops/tp11-projet/app_mobile/App.js (TP11, partie C), porte en Flutter
// (projet de depart : tp-mlops/tp11-projet/app_fraude, reste au gabarit du compteur).
// Un ecran a quatre etats : saisie, chargement, resultat, erreur. Fraude -> ventes : le chef de rayon
// saisit un magasin et un rayon, l'application affiche la commande conseillee pour la semaine.
// Les donnees invalides sont refusees par le formulaire, sans appeler l'API (comme le site Django).
import 'package:material_ui/material_ui.dart';

import 'config.dart';
import 'service.dart';

void main() => runApp(AppVentes(service: Service(api)));

class AppVentes extends StatelessWidget {
  const AppVentes({super.key, required this.service});
  final Service service;

  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'Commande conseillee',
        debugShowCheckedModeBanner: false,
        theme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF1B2A5B))),
        home: EcranCommande(service: service),
      );
}

enum Etat { saisie, chargement, resultat, erreur }

class EcranCommande extends StatefulWidget {
  const EcranCommande({super.key, required this.service});
  final Service service;

  @override
  State<EcranCommande> createState() => _EcranCommandeState();
}

class _EcranCommandeState extends State<EcranCommande> {
  final _formulaire = GlobalKey<FormState>();
  final _magasin = TextEditingController(text: '44');
  final _promo = TextEditingController();
  final _jours = TextEditingController(text: '7');
  String _rayon = 'DAIRY';

  Etat _etat = Etat.saisie;
  Prevision? _resultat;
  String? _erreur;

  String? Function(String?) _entier(int min, int max, {bool facultatif = false}) => (v) {
        if ((v ?? '').trim().isEmpty) return facultatif ? null : 'Obligatoire';
        final n = int.tryParse(v!.trim());
        if (n == null || n < min || n > max) return 'Entre $min et $max';
        return null;
      };

  Future<void> _prevoir() async {
    if (!_formulaire.currentState!.validate()) return;       // invalide : aucun appel a l'API
    setState(() => _etat = Etat.chargement);                  // etat 2 : chargement
    try {
      final p = await widget.service.predire(
        magasin: int.parse(_magasin.text.trim()),
        rayon: _rayon,
        promo: _promo.text.trim().isEmpty ? null : int.parse(_promo.text.trim()),
        joursOuverts: int.parse(_jours.text.trim()),
      );
      setState(() {                                                  // etat 3 : resultat
        _etat = Etat.resultat;
        _resultat = p;
      });
    } on ErreurService catch (e) {
      setState(() {                                                  // etat 4 : erreur
        _etat = Etat.erreur;
        _erreur = e.message;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final enCours = _etat == Etat.chargement;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Commande conseillee'),
        backgroundColor: const Color(0xFF1B2A5B),
        foregroundColor: Colors.white,
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(20),
        child: Form(
          key: _formulaire,
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Text('Semaine du ${api.semaine}', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 12),
            TextFormField(
              key: const Key('magasin'),
              controller: _magasin,
              decoration: const InputDecoration(labelText: 'Magasin (1 a 54)'),
              keyboardType: TextInputType.number,
              validator: _entier(1, 54),
            ),
            DropdownButtonFormField<String>(
              key: const Key('rayon'),
              initialValue: _rayon,
              decoration: const InputDecoration(labelText: 'Rayon'),
              isExpanded: true,
              items: [for (final r in rayons) DropdownMenuItem(value: r, child: Text(r))],
              onChanged: (r) => setState(() => _rayon = r!),
            ),
            TextFormField(
              key: const Key('promo'),
              controller: _promo,
              decoration: const InputDecoration(
                  labelText: 'Articles en promotion',
                  helperText: 'Vide : la meme promotion que la semaine derniere'),
              keyboardType: TextInputType.number,
              validator: _entier(0, 100000, facultatif: true),
            ),
            TextFormField(
              key: const Key('jours'),
              controller: _jours,
              decoration: const InputDecoration(labelText: 'Jours d\'ouverture prevus (0 a 7)'),
              keyboardType: TextInputType.number,
              validator: _entier(0, 7),
            ),
            const SizedBox(height: 22),
            FilledButton(
              key: const Key('prevoir'),
              onPressed: enCours ? null : _prevoir,
              style: FilledButton.styleFrom(
                  backgroundColor: const Color(0xFF00B396), padding: const EdgeInsets.all(14)),
              child: enCours
                  ? const SizedBox(
                      width: 22, height: 22,
                      child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2.5))
                  : const Text('Prevoir', style: TextStyle(fontSize: 17)),
            ),
            if (_etat == Etat.resultat) _CarteResultat(_resultat!),
            if (_etat == Etat.erreur)
              _Carte(couleur: const Color(0xFFFDF1F0), enfants: [
                Text(_erreur!, key: const Key('erreur'), style: _gras),
              ]),
          ]),
        ),
      ),
    );
  }
}

const _gras = TextStyle(fontWeight: FontWeight.bold, fontSize: 17, color: Color(0xFF22304F));

class _Carte extends StatelessWidget {
  const _Carte({required this.couleur, required this.enfants});
  final Color couleur;
  final List<Widget> enfants;

  @override
  Widget build(BuildContext context) => Container(
        margin: const EdgeInsets.only(top: 20),
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(color: couleur, borderRadius: BorderRadius.circular(8)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: enfants),
      );
}

class _CarteResultat extends StatelessWidget {
  const _CarteResultat(this.p);
  final Prevision p;

  String _u(double x) => '${x.round()} unites';

  @override
  Widget build(BuildContext context) {
    if (p.ferme) {
      return _Carte(couleur: const Color(0xFFD6F1EA), enfants: [
        const Text('Magasin ferme : ne rien commander', key: Key('resultat'), style: _gras),
        _ref(),
      ]);
    }
    final ecart = p.regle > 0 ? (p.commande - p.regle) / p.regle * 100 : 0.0;
    return _Carte(couleur: const Color(0xFFD6F1EA), enfants: [
      Text('Commander ${_u(p.commande)}', key: const Key('resultat'), style: _gras),
      Text('${p.rayon}, magasin ${p.magasin}, ${p.promo} articles en promotion'),
      const SizedBox(height: 6),
      Text('Prevision des ventes : ${_u(p.prevision)}'),
      Text('Regle actuelle (moyenne des 4 dernieres semaines) : ${_u(p.regle)} '
          '(${ecart >= 0 ? '+' : ''}${ecart.toStringAsFixed(1)} %)'),
      _ref(),
    ]);
  }

  Widget _ref() => Padding(
        padding: const EdgeInsets.only(top: 4),
        child: Text('modele v${p.version} - ref. ${p.idRequete}',
            style: const TextStyle(color: Color(0xFF6B7791), fontSize: 13)),
      );
}
