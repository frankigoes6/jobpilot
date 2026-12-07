# Suivi de démonstration (cas M09)

`suivi_demo.xlsx` est généré par `scripts/creer_suivi_demo.py`. Il sert au cas
**M09** : « quelles offres sont au statut À postuler depuis plus de 7 jours ? »

Les dates sont **gelées** au **3 décembre 2026**, pour que la réponse ne change
pas d'un jour à l'autre :

| Offre | Statut | Ancienneté | Attendu |
| --- | --- | ---: | --- |
| O015 | À postuler | 15 j | ✅ oui |
| O084 | À postuler | 9 j | ✅ oui |
| O053 | À postuler | 7 j | ❌ non (strictement > 7) |
| O101 | À postuler | 4 j | ❌ non |
| O248 | À postuler | 2 j | ❌ non |

Les autres lignes (Postulé, Refus, Entretien, Repéré) servent de bruit réaliste.

La feuille `_meta` contient `date_reference`. Le futur outil `lire_suivi` devra
lire cette date, ou accepter une date de référence passée par l'évaluation.

Régénérer :

```bash
uv run python scripts/creer_suivi_demo.py
```
