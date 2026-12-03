# Jeu de test — protocole

## Règle

Le jeu de **40 cas** est écrit et **gelé avant** l'implémentation du niveau 1
(date cible : 5 décembre 2026). Tout ajout ultérieur est daté et justifié dans
le rapport (`"ajout_apres_gel": "2026-12-XX — raison"`).

## Répartition imposée

| Type | Nombre | Ce qu'il vérifie |
| --- | --- | --- |
| `documents` | 20 | recherche et réponse à partir du corpus |
| `multi_etapes` | 10 | plusieurs recherches ou outils |
| `sans_reponse` | 5 | abstention au bon moment |
| `ambigus` | 5 | demande de précision |

## Schéma d'un cas

```json
{
  "id": "D-01",
  "type": "documents",
  "demande": "Quelles offres d'alternance data à Paris demandent Python et SQL ?",
  "reponse_attendue": "O12, O45, O77",
  "passages_attendus": ["O12#competences", "O45#competences", "O77#competences"],
  "notes": "annotation faite sur le snapshot offers_2026-12-04.json"
}
```

## Règles d'annotation

1. La réponse attendue est **vérifiable dans le snapshot**, pas dans le live.
2. Les `passages_attendus` sont les unités qui contiennent la réponse.
3. Pour `sans_reponse`, `reponse_attendue` vaut `"je ne sais pas"` et
   `passages_attendus` est vide.
4. Pour `ambigus`, la réponse attendue décrit la **question de clarification**
   minimale (domaine, ville, type de contrat, niveau).
5. Ne jamais réécrire un cas après avoir vu la réponse du système : on ajoute,
   on ne modifie pas.
