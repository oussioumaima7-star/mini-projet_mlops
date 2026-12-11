// adapte de tp-mlops/tp11-projet/app_mobile/src/config.js (TP11, partie C)
// Adresse et cle de l'API : rien n'est ecrit dans le code ni dans Git. Les valeurs sont donnees a la
// compilation, et la cle est lue dans api/.env par lancer_web.ps1 :
//   flutter run -d chrome --web-port 8082 --dart-define=API_URL=... --dart-define=API_KEY=...
// Limite (a dire au jury) : une cle compilee dans une application se retrouve dans le binaire (ou le
// JavaScript web). Pour une vraie diffusion, l'application passerait par un serveur (le site Django),
// qui garde la cle, comme le fait deja le site.
class Api {
  const Api({required this.url, required this.cle, required this.semaine});
  final String url, cle, semaine;
}

const api = Api(
  url: String.fromEnvironment('API_URL', defaultValue: 'http://127.0.0.1:8002'),
  cle: String.fromEnvironment('API_KEY'),
  // l'horizon est d'une semaine : la seule semaine previsible (GET /v1/model-info, semaine_a_prevoir)
  semaine: String.fromEnvironment('SEMAINE', defaultValue: '2017-08-14'),
);

// Les 33 rayons de Favorita, dans le meme ordre que le formulaire Django (web/commandes/forms.py)
const rayons = [
  'AUTOMOTIVE', 'BABY CARE', 'BEAUTY', 'BEVERAGES', 'BOOKS', 'BREAD/BAKERY', 'CELEBRATION',
  'CLEANING', 'DAIRY', 'DELI', 'EGGS', 'FROZEN FOODS', 'GROCERY I', 'GROCERY II', 'HARDWARE',
  'HOME AND KITCHEN I', 'HOME AND KITCHEN II', 'HOME APPLIANCES', 'HOME CARE', 'LADIESWEAR',
  'LAWN AND GARDEN', 'LINGERIE', 'LIQUOR,WINE,BEER', 'MAGAZINES', 'MEATS', 'PERSONAL CARE',
  'PET SUPPLIES', 'PLAYERS AND ELECTRONICS', 'POULTRY', 'PREPARED FOODS', 'PRODUCE',
  'SCHOOL AND OFFICE SUPPLIES', 'SEAFOOD',
];
