# Mettre l'outil en ligne gratuitement, sans passer par Claude

L'outil existe en deux versions. Elles partagent le même fichier, [`web/index.html`](../web/index.html).

| | Sur claude.ai | Site public (GitHub Pages) |
|---|---|---|
| Adresse | lien de l'artefact Claude | `https://mmalaisse.github.io/ProjetIAlivrableassistant/` |
| IA | Claude, via le compte de l'utilisateur | Gemini (gratuit), « serveur IJC » ou autre API |
| Orthographe | Claude | LanguageTool (gratuit, sans clé) |
| Base de référence | partagée par la page | enregistrée dans le navigateur, partage par export / import |
| Coût | 0 € | 0 € |

## 1. Activer le site (une seule fois, 1 minute)

1. Sur GitHub, ouvrir le dépôt, puis **Settings → Pages**.
2. Sous *Build and deployment*, choisir **Source : Deploy from a branch**, branche **main**, dossier **/ (root)**, puis **Save**.
3. Le site est en ligne après 1 à 2 minutes : `https://mmalaisse.github.io/ProjetIAlivrableassistant/`. Le fichier `index.html` à la racine ouvre directement l'assistant (`web/`).

Ensuite, chaque modification poussée sur `main` met le site à jour automatiquement.

Sans moteur IA, le site contrôle déjà la **charte IJC** et l'**orthographe** (via LanguageTool). L'**analyse de fond** demande l'un des moteurs ci-dessous.

## 2. Accès par code (configuration actuelle)

Le site est **verrouillé par un code d'accès**. La clé Gemini est enregistrée **chiffrée** dans [`web/site-config.json`](../web/site-config.json) : sans le code, elle est illisible, même si le dépôt est public. Quand quelqu'un saisit le bon code, son navigateur déchiffre la clé, et l'outil fonctionne sans autre réglage. Le code est mémorisé sur l'appareil, et le bouton « Verrouiller cet appareil » l'efface.

Pour **changer la clé ou le code**, avec Node.js installé :

```bash
GEMINI_API_KEY="la-clé" node scripts/lock_key.mjs                          # génère un nouveau code
GEMINI_API_KEY="la-clé" ACCESS_CODE="IJC-XXXX-XXXX-XXXX" node scripts/lock_key.mjs   # ou impose un code
```

Il faut ensuite faire un commit de `web/site-config.json` : le nouveau code remplace l'ancien sur tous les appareils.

Toute personne qui a le code peut retrouver la clé. Il ne faut donc le donner qu'aux membres d'IJC, et le changer si quelqu'un quitte l'équipe ou s'il a circulé. Pour aller plus loin (une clé jamais présente dans le navigateur), voir l'option B ci-dessous.

Pour revenir à un site sans code, il suffit de supprimer le bloc `"locked"` de `web/site-config.json` : chacun configure alors son moteur (options ci-dessous).

## 3. Autres moteurs IA possibles

### Option A : chacun utilise sa clé Gemini gratuite (aucune installation)

1. Créer une clé sur <https://aistudio.google.com/apikey>, avec un compte Google. Elle est gratuite et aucune carte n'est demandée.
2. Sur le site, ouvrir **Moteur IA → Google Gemini**, coller la clé, puis cliquer sur **Tester** et **Enregistrer sur cet appareil**.

Par défaut, l'outil utilise **Gemini 3.6 Flash**, qui répond en quelques secondes. S'il est surchargé, trop lent ou si son quota gratuit est atteint, l'outil bascule automatiquement sur **Gemini Flash Lite**. En décembre 2026, une relecture complète prenait environ 40 secondes.

La clé reste dans le navigateur de la personne. Elle n'est jamais envoyée ailleurs qu'à Google.

### Option B : un « serveur IJC » pour toute l'équipe (recommandé, 10 minutes)

Une seule clé Gemini, cachée sur un petit serveur gratuit (Cloudflare Workers). Les membres n'ont qu'à saisir un **code équipe**.

1. Créer un compte gratuit sur <https://dash.cloudflare.com/sign-up>.
2. Ouvrir **Workers & Pages → Create → Create Worker**, le nommer par exemple `ijc-ia`, puis cliquer sur **Deploy**.
3. Cliquer sur **Edit code**, remplacer tout le code par le contenu de [`worker/ijc-ai-proxy.js`](../worker/ijc-ai-proxy.js), puis cliquer sur **Deploy**.
4. Dans **Settings → Variables and Secrets**, ajouter :
   - `GEMINI_API_KEY` (type *Secret*) : la clé Gemini de l'association ;
   - `TEAM_CODE` (type *Secret*) : un code à communiquer aux membres, par exemple dans Teams ;
   - `ALLOWED_ORIGINS` (type *Text*, facultatif) : `https://mmalaisse.github.io`.
5. Copier l'adresse du Worker, par exemple `https://ijc-ia.<votre-compte>.workers.dev`.
6. Sur GitHub, modifier [`web/site-config.json`](../web/site-config.json) et y coller cette adresse dans `proxyUrl`, puis faire un commit. Le site propose alors le serveur IJC par défaut.

Pour changer le code équipe, il suffit de modifier le secret `TEAM_CODE` dans Cloudflare.

### Option C : une autre API compatible OpenAI

Groq, Mistral, OpenRouter et d'autres proposent des offres gratuites. Choisir **Autre API compatible OpenAI**, puis indiquer l'adresse (par exemple `https://api.groq.com/openai/v1`), la clé et le modèle.

## 4. Base des livrables de référence

Sur le site public, la base est enregistrée **dans le navigateur** de chaque personne. Pour la partager :

1. La personne qui gère la base ajoute les livrables validés depuis l'onglet « Base de référence », sur claude.ai ou sur le site.
2. Elle clique sur **Exporter la base (.json)** et envoie le fichier à l'équipe via Teams ou Drive, **jamais sur GitHub** : il contient le texte des livrables.
3. Chaque membre clique sur **Importer une base (.json)**.

Le même fichier permet de passer d'une version à l'autre (claude.ai ↔ site public).

## Limites des offres gratuites et confidentialité

- **Quotas** : les offres gratuites de Gemini et de LanguageTool limitent le nombre de requêtes par minute et par jour. Un livrable représente 2 à 5 requêtes. En cas de limite atteinte, l'outil attend puis réessaie automatiquement.
- **Gemini gratuit** : Google peut utiliser les textes envoyés via l'offre gratuite pour améliorer ses services. Pour des données client sensibles, il faut retirer les noms avant l'analyse, utiliser la version claude.ai ou activer la facturation Gemini sur la clé du serveur IJC.
- **LanguageTool** : le texte est envoyé à l'API publique de LanguageTool (serveurs en Allemagne) pour la vérification.
- Le livrable n'est jamais stocké : il est lu dans le navigateur, puis oublié.
