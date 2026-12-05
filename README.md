# 🔎 AI Quality Assistant — Amélioration de la qualité des livrables IJC

Assistant IA d'**ICHEC Junior Consult (IJC)** qui effectue une **première relecture** des livrables de mission (PowerPoint,
Word, PDF) avant leur validation par le PM, le département Qualité et les alumni.

> L'IA ne remplace ni le PM, ni la Qualité, ni les alumni : elle filtre les erreurs
> d'inattention et prépare la relecture humaine, qui peut alors se concentrer sur le fond.

## 🚀 Utiliser l'outil (gratuit, sans installation)

| Version | Lien | IA utilisée |
|---|---|---|
| **Sur claude.ai** | **[Ouvrir l'AI Quality Assistant](https://claude.ai/artifact/WPDchy8vxZn6LGvGaZRAp2)** | Claude, via le compte de la personne |
| **Site public** | **[mmalaisse.github.io/ProjetIAlivrableassistant](https://mmalaisse.github.io/ProjetIAlivrableassistant/)** | Gemini gratuit, un « serveur IJC » avec code équipe, ou une autre API |

Les deux versions sont la même page, [`web/index.html`](web/index.html). Elles sont **gratuites de A à Z** :

- il n'y a ni serveur ni abonnement à payer ;
- le livrable est lu **dans le navigateur**, puis oublié ;
- le **rapport** se télécharge en **Word** ou en **PDF**, lisibles sur téléphone et tablette, avec le **livrable annoté** (commentaires Word, post-its PowerPoint) ;
- sur le site public, l'orthographe est vérifiée par **LanguageTool**, gratuitement et sans clé ; l'analyse de fond passe par **Gemini** (clé gratuite) ou par le **serveur IJC** ([`worker/ijc-ai-proxy.js`](worker/ijc-ai-proxy.js), Cloudflare gratuit), qui cache la clé derrière un code équipe ;
- la base des livrables de référence s'**exporte et s'importe** dans un fichier, à partager en interne mais jamais sur GitHub.
- le site public est **protégé par deux codes** : un code d'accès pour les membres, un code admin pour gérer la base et les réglages (voir [docs/SECURITE.md](docs/SECURITE.md)).

Toutes les étapes de mise en ligne sont décrites dans [`docs/MISE_EN_LIGNE_GRATUITE.md`](docs/MISE_EN_LIGNE_GRATUITE.md). La version Python, décrite ci-dessous, reste disponible pour un usage auto-hébergé.

## Le problème

- Les PM essaient de terminer les livrables **une semaine à l'avance** pour solliciter les
  alumni, qui ne sont **pas toujours disponibles**.
- Les **délais sont parfois serrés** avant la validation finale.
- Les **erreurs de forme ou incohérences** repérées tard font perdre du temps à tout le monde.

## Ce que fait l'outil

| Contrôle | Comment | Exemples de remarques |
|---|---|---|
| **Orthographe & grammaire** | [LanguageTool](https://languagetool.org) (open source, FR/EN), dictionnaire IJC personnalisable | « lyonais » → « lyonnais » |
| **Structure** | Claude + grille Qualité | Pas de résumé exécutif, titres « thèmes » au lieu de titres « messages », pas de prochaines étapes |
| **Contradictions & cohérence** | Claude | « 120 M€ » slide 2 vs « 210 M€ » slide 5 ; 45 % + 70 % > 100 % |
| **Raisonnements fragiles** | Claude | Causalité non démontrée, recommandation qui ne découle pas de l'analyse |
| **Chiffres à vérifier** | Claude | Chiffre sans source ni année, total incohérent, valeur invraisemblable |
| **Charte visuelle IJC** | Règles configurables | Police hors Raleway, couleur hors palette IJC (#0800A9, #F82C3F…), texte < 12 pt, logo IJC absent, format autre que 16:9, graphique sans base de répondants, éléments qui débordent de la slide, slides vides |
| **Pistes d'amélioration** | Claude | Reformulations, visuels, éléments à ajouter |

**Comparaison aux anciens livrables (RAG).** Les livrables validés ajoutés à la base sont
retrouvés automatiquement (plan + passages les plus proches) et donnés à Claude comme
références de « ce qui est attendu chez IJC ».

### Résultats fournis au consultant

1. **Rapport dans l'app** : une synthèse, les points forts, des onglets par catégorie et des filtres par sévérité (🔴 critique, 🟠 majeur, 🟡 mineur).
2. **Score Qualité /100** calculé à partir de la grille, avec le statut **« Prêt pour relecture alumni »** ou **« À retravailler »**.
3. **Livrable annoté**, téléchargeable :
   - **Word** : de vrais commentaires dans la marge, ancrés sur le passage concerné ;
   - **PowerPoint** : une slide de synthèse en tête, des post-its jaunes à droite de chaque slide (hors zone visible, donc invisibles en mode présentation) et les remarques recopiées dans les notes ;
   - **PDF** : des surlignages avec commentaires, ou des notes.
4. **Export du rapport** en Markdown (à coller dans un mail, Notion ou Teams) et en JSON.

## Architecture

```
                 ┌────────────── app.py (Streamlit, mot de passe partagé) ──────────────┐
  Livrable  ───▶ │ parsers.py ─▶ spelling.py (LanguageTool)                             │
 .pptx/.docx/pdf │             ─▶ visual.py   (charte IJC, config/charte_ijc.yaml)       │
                 │             ─▶ rag.py      (Qdrant + embeddings multilingues) ──┐     │
                 │             ─▶ llm_review.py (Claude, grille config/quality_grid.yaml)│
                 │             ─▶ pipeline.py (score /100, statut) ─▶ annotate.py        │
                 └───────────────────────────────────────────────────────────────────────┘
  Page admin (PM / Qualité) : ajout / suppression des anciens livrables validés ─▶ Qdrant
```

| Dossier | Rôle |
|---|---|
| `app.py` | Interface web, avec 3 pages : relire un livrable, base de livrables (admin), méthode et limites |
| `ijc_quality/` | Moteur d'analyse, indépendant de l'interface |
| `config/quality_grid.yaml` | **Grille Qualité** : critères, poids, consignes données à l'IA, seuil « prêt pour relecture » |
| `config/charte_ijc.yaml` | **Charte visuelle** relevée sur un livrable IJC réel : Raleway, palette IJC, 16:9, logo, base de répondants… |
| `config/livrable_type_ijc.md` | **Livrable type IJC** : structure attendue, règles des analyses d'enquête et style d'insight. Transmis à l'IA à chaque relecture |
| `config/dictionnaire.txt` | Mots ignorés par le correcteur (jargon, noms de clients) |
| `scripts/ingest.py` | Import en masse d'anciens livrables dans la base |
| `scripts/generate_samples.py` | Génère des livrables **fictifs** de démonstration |
| `samples/` | Exemples fictifs : `references/` (livrables « validés ») et `a_relire/` (avec erreurs volontaires) |
| `tests/` | Tests automatisés (pytest), sans appel réseau |

**Choix techniques**

- **Claude** (`claude-opus-5-5`, réflexion adaptative, sortie JSON structurée) : il est très bon en français et sur les longs documents. Le modèle et le niveau d'effort se changent dans les secrets.
- **LanguageTool** : il est exhaustif et précis sur l'orthographe, et donne la position exacte de chaque faute pour l'annotation.
- **Qdrant Cloud** (offre gratuite) : la base persiste malgré les redémarrages de Streamlit Cloud. Sans `QDRANT_URL`, une base locale est utilisée (`data/qdrant`).
- **FastEmbed** (`paraphrase-multilingual-MiniLM-L12-v2`) : des embeddings FR/EN calculés localement, sans clé API supplémentaire.

## Démarrage rapide (en local)

```bash
git clone https://github.com/mmalaisse/ProjetIAlivrableassistant.git
cd ProjetIAlivrableassistant
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt

cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # puis remplir les clés
python -m scripts.generate_samples      # livrables fictifs de démo
python -m scripts.ingest samples/references --type "Exemple"   # alimente la base
streamlit run app.py
```

Sans clé Anthropic, l'app fonctionne en mode « forme seule » : orthographe et charte.

## Mise en ligne (démo sur Streamlit Community Cloud)

Le guide pas à pas est dans [`docs/DEPLOIEMENT.md`](docs/DEPLOIEMENT.md). Il faut prévoir environ 15 minutes et trois comptes gratuits : Streamlit Cloud, Qdrant Cloud et Anthropic Console.

## Adapter l'outil à IJC

- **Grille Qualité** : modifier `config/quality_grid.yaml` avec les PM et la Qualité. Les consignes (`guidance`) sont transmises telles quelles à l'IA, sans code à toucher.
- **Charte** : `config/charte_ijc.yaml` reprend la charte observée sur un livrable IJC réel (Raleway, bleu #0800A9, rose #F82C3F, 16:9). Elle est à faire valider par la Qualité.
- **Livrable type** : compléter `config/livrable_type_ijc.md`, qui décrit la structure et le style attendus.
- **Base de références** : ajouter les anciens livrables validés depuis la page « Base de livrables », avec le mot de passe admin, ou via `python -m scripts.ingest dossier/`.
- **Protocole de test** sur d'anciens livrables : voir [`docs/PROTOCOLE_TEST.md`](docs/PROTOCOLE_TEST.md).

## Confidentialité

- Le livrable soumis est analysé **en mémoire**, puis oublié. Il n'est ni stocké ni ajouté à la base.
- Son texte est envoyé à l'API Anthropic, qui n'utilise pas les données de l'API pour entraîner ses modèles, et à LanguageTool. Pour des données sensibles, il est possible d'[auto-héberger LanguageTool](https://dev.languagetool.org/http-server) (`LANGUAGETOOL_URL`).
- Seuls les livrables **volontairement ajoutés par un administrateur** sont conservés, dans la base Qdrant.
- **Ne jamais commiter de vrais livrables ni le fichier `secrets.toml`** : le `.gitignore` les exclut.
- L'accès à l'app est protégé par un mot de passe partagé, avec un mot de passe admin séparé pour la base.

## Limites

- L'IA peut se tromper ou manquer un problème, et ne vérifie pas les faits externes : les « chiffres à vérifier » doivent être contrôlés par un humain.
- La charte est contrôlée sur les métadonnées du fichier. Les polices héritées du thème PowerPoint ne sont pas toujours visibles, et un PDF scanné, sans texte, n'est pas analysable.
- L'API publique LanguageTool est limitée à 20 requêtes par minute : c'est suffisant pour un livrable, mais il faut un compte Premium ou un serveur dédié pour un usage intensif.

## Tests

```bash
pip install pytest && python -m pytest
```

## Licence et dépendances

Ce projet interne IJC utilise notamment PyMuPDF (licence AGPL), Streamlit, Qdrant, FastEmbed et LanguageTool (LGPL, via API).
