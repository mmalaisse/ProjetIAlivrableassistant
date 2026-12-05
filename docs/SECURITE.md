# Sécurité du site — AI Quality Assistant IJC

Ce document résume les tests d'attaque menés sur le site public
(https://mmalaisse.github.io/ProjetIAlivrableassistant/), les protections en
place et les risques qui restent. À relire à chaque changement de code d'accès
ou de clé.

## Les trois codes

| Code | Pour qui | Ce qu'il permet | Où il est stocké |
|---|---|---|---|
| **Code membres** | tous les membres IJC | relire un livrable | nulle part en clair : il sert à déchiffrer la clé Gemini (AES-GCM, PBKDF2 600 000 itérations) |
| **Code PM** | les PM | relire un livrable **et** ouvrir l'Espace PM (chiffre d'affaires, rémunérations, notes internes) | nulle part en clair : il déchiffre la clé Gemini et la clé du contenu de l'Espace PM |
| **Code admin** | responsables Qualité / bureau | gérer la base de référence et les réglages ; avec le code PM, modifier l'Espace PM | seule une empreinte PBKDF2 est publiée dans `web/site-config.json` |

Les codes ne sont jamais dans le dépôt. Pour en changer :

```bash
# nouveaux codes membres, PM et admin
GEMINI_API_KEY=... node scripts/lock_key.mjs
# seulement un nouveau code PM, en gardant le contenu de l'Espace PM
GEMINI_API_KEY=... CODES=pm OLD_PM_CODE=<ancien code PM> node scripts/lock_key.mjs
# seulement un nouveau code admin
CODES=admin node scripts/lock_key.mjs
# choisir les codes soi-même
GEMINI_API_KEY=... ACCESS_CODE=... PM_CODE=... ADMIN_CODE=... node scripts/lock_key.mjs
```

Puis committer `web/site-config.json` (et `web/pm-data.json` si le code PM a
changé). Changez le code membres quand un membre quitte l'association, le code
PM quand un PM quitte son rôle, le code admin quand un responsable change.

Le code PM se tape directement à l'écran d'accès, ou dans « Espace PM » en bas
de page. Le mode admin et l'Espace PM restent ouverts jusqu'à la fermeture de
l'onglet.

## Espace PM

- Le contenu est dans `web/pm-data.json`, **chiffré** (AES-GCM). Sans le code
  PM, le fichier est illisible, même s'il est public sur GitHub.
- Pour le modifier : code PM + mode admin, bouton « Modifier », puis
  « Enregistrer ». Le site télécharge un nouveau `pm-data.json` chiffré, à
  déposer dans le dossier `web/` du dépôt (GitHub > « Add file » > « Upload
  files » > « Commit changes »).
- Ces informations ne sont jamais envoyées à l'IA.
- Limite : un PM qui a le code peut évidemment recopier ce qu'il lit. Ne mettez
  dans l'Espace PM que ce que tous les PM peuvent voir.

## Tests d'attaque (avant → après)

| Test | Avant | Après |
|---|---|---|
| A. Accéder à l'outil, à la base ou aux réglages sans code | bloqué | bloqué |
| A'. Lire l'Espace PM avec le code membres ou admin, ou en téléchargeant `pm-data.json` | — | bloqué (contenu chiffré) |
| B. Un membre (sans code admin) ajoute, exporte ou supprime des livrables, ou modifie les réglages | **possible** | bloqué (fonctions masquées et refusées dans le code) |
| C. Fichier piégé (nom HTML, injection dans le texte) et réponse IA piégée (XSS) | bloqué | bloqué |
| D. Import d'une base piégée qui écrase la grille de notation | **réglages écrasés** | livrables importés, réglages ignorés (sauf admin, et toujours validés) |
| D'. Réglages absurdes ou piégés saisis par un admin (score 10⁹, couleurs invalides, champs en trop) | acceptés | corrigés (bornes, formats, champs inconnus retirés) |
| E. Code injecté qui envoie des données vers un serveur tiers | **possible** | bloqué (politique de sécurité du contenu, CSP) |
| F. Bibliothèques chargées depuis un CDN externe | CDN sans contrôle d'intégrité | hébergées dans le dépôt (`web/vendor/`, empreintes dans son README) |
| G. Site intégré dans une page piège (clickjacking) | possible | refusé |
| H. Essais de codes en rafale | ~11 essais/s | délai croissant après 3 échecs (jusqu'à 30 s) |
| I. Fichiers énormes (déni de service du navigateur) | aucune limite | 80 Mo par livrable, 30 Mo par base, 500 livrables par import |
| Force brute hors ligne du code (≈ 60 bits, PBKDF2 600 000) | — | ≈ 13 000 ans à 1 million d'essais/s |

Les tests sont des scripts Playwright (navigateur réel) qui attaquent une copie
locale du site avec une IA simulée.

## Risques qui restent

1. **La clé Gemini est lisible par toute personne qui a le code d'accès** (outils
   de développement du navigateur). Un site sans serveur ne peut pas faire
   mieux. Pour limiter les dégâts si elle fuit, dans Google Cloud Console
   (APIs & Services > Credentials > la clé) :
   - *API restrictions* : seulement « Generative Language API » ;
   - *Application restrictions* > *Websites* : `https://mmalaisse.github.io/*`.

   La clé ne servira alors à rien hors du site. Pour la cacher complètement,
   utiliser le Worker Cloudflare (`worker/ijc-ai-proxy.js`, voir
   `docs/MISE_EN_LIGNE_GRATUITE.md`) : la clé reste sur le serveur, les membres
   n'ont qu'un code équipe. Le Worker refuse les appels venant d'un autre site
   quand `ALLOWED_ORIGINS` est renseigné.
2. **Le mode admin est une protection côté navigateur.** Sur le site public, la
   base et les réglages sont stockés sur l'appareil de chacun : un membre qui
   contournerait le mode admin ne modifierait que sa propre copie. La base
   partagée se diffuse par fichier exporté par un admin.
3. **Le dépôt est public** : le code et le fichier chiffré sont visibles par
   tous (sans le code, ils sont inutiles). Ne jamais y mettre de livrable réel,
   de nom de membre ni de clé en clair.
4. **Ce qui part vers des services tiers** : le texte du livrable est envoyé à
   Google (Gemini) et, pour l'orthographe, à LanguageTool. Version gratuite de
   Gemini : Google peut utiliser les données pour améliorer ses modèles. Ne pas
   relire de livrable couvert par un accord de confidentialité strict.
5. **GitHub Pages publie tout le dépôt.** Option : *Settings > Pages > Source :
   GitHub Actions*, puis lancer le workflow « Site en ligne (GitHub Pages) » pour ne publier
   que `web/`.
