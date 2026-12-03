# Snapshot d'offres

Le fichier `offers_YYYY-MM-DD.json` est la **source de vérité de l'évaluation**.
Il est produit par `scripts/snapshot.py` (API Jooble) et ne doit plus changer
après le gel du jeu de test.

## Pourquoi un snapshot

- reproductibilité : `eval.py` rejoue les mêmes offres des mois plus tard ;
- équité : tous les niveaux voient exactement le même corpus ;
- coût : pas d'appel API pendant les mesures.

## Licence

Données issues de l'API Jooble, utilisées dans un cadre académique.
Pas de redistribution publique ; attribution à Jooble dans le rapport.
Le champ `meta` de chaque fichier rappelle la date, les requêtes et la licence.
