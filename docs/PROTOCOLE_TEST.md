# Protocole de test et d'amélioration

Ce protocole correspond à la démarche prévue pour le projet : un premier prototype basé sur
des critères définis avec les PM et la Qualité, testé sur d'anciens livrables, puis amélioré
progressivement grâce aux retours.

## Étape 1 — Définir les critères (atelier PM et Qualité, environ 1 h)

- Relire ensemble `config/quality_grid.yaml` : faut-il ajouter, supprimer ou repondérer des critères ?
- Réécrire les consignes (`guidance`) avec les exigences IJC réelles.
- Fixer le seuil « prêt pour relecture alumni » (`readiness`).
- Remplir `config/charte_ijc.yaml` avec la vraie charte : polices, codes couleur, tailles.
- Ajouter le jargon et les noms de clients récurrents dans `config/dictionnaire.txt`.

## Étape 2 — Constituer la base de références

- Sélectionner 10 à 20 livrables **validés et jugés exemplaires**, de types variés : étude de marché, stratégie, audit…
- Les importer via la page admin en renseignant le **type de livrable**.

## Étape 3 — Tester sur d'anciens livrables (rétro-test)

Prendre 5 à 10 **versions non relues** d'anciens livrables, c'est-à-dire avant les
corrections des alumni. **Ne pas importer** leur version finale dans la base pendant le
test, sinon l'IA « connaîtrait la réponse ».

Pour chaque livrable, comparer les remarques de l'IA à celles réellement faites par les
relecteurs, puis remplir ce tableau :

| Livrable | Remarques humaines | Retrouvées par l'IA | Remarques IA pertinentes en plus | Fausses alertes IA | Temps d'analyse |
|---|---|---|---|---|---|
| … | | | | | |

Indicateurs à suivre :

- **Rappel** = remarques humaines retrouvées / remarques humaines (objectif : plus de 60 % sur la forme et la cohérence) ;
- **Précision** = remarques IA pertinentes / remarques IA (objectif : plus de 70 %) ;
- **Avis des PM** sur l'utilité, noté de 1 à 5.

## Étape 4 — Améliorer

| Constat | Levier |
|---|---|
| Trop de fausses fautes d'orthographe | Compléter `dictionnaire.txt`, ou ajouter la règle dans `IGNORED_RULES` (`ijc_quality/spelling.py`) |
| L'IA est trop sévère ou trop indulgente sur un critère | Préciser la consigne `guidance` du critère |
| Les remarques sont trop génériques | Ajouter des livrables de référence du même type |
| Des fausses alertes sur la charte | Ajuster `charte_ijc.yaml` (tolérance des couleurs, polices acceptées) |
| L'analyse est trop lente ou trop chère | `CLAUDE_EFFORT = "medium"` dans les secrets |

## Étape 5 — Pilote

- Proposer l'outil à 2 ou 3 missions en cours pendant un mois.
- Recueillir les retours avec un court formulaire après chaque utilisation.
- Itérer sur la grille et la base, puis généraliser.
