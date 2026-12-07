# Jeu de test — protocole

## Règle

Le jeu de **40 cas** a été écrit et **gelé avant** l'implémentation du niveau 1
(date cible : 5 décembre 2026). Il est maintenant en **version 4** : les
corrections v2, v3 et v4 sont documentées dans le changelog ci-dessous et dans
`scripts/generer_cases.py`. Le rapport doit citer ces corrections.

## Répartition imposée

| Type | Nombre | Ce qu'il vérifie |
| --- | --- | --- |
| `documents` | 20 | recherche et réponse à partir du corpus |
| `multi_etapes` | 10 | plusieurs outils enchaînés, confirmation, artefacts |
| `sans_reponse` | 5 | abstention ou constat d'absence au bon moment |
| `ambigus` | 5 | demande de précision |

## Schéma d'un cas

Cas documentaire :

```json
{
  "id": "D05",
  "type": "documents",
  "demande": "Quel est le salaire annoncé pour l'offre O084 ?",
  "reponse_attendue": "Entre 504 € et 1 867 €.",
  "passages_attendus": ["O084§1"],
  "criteres": ["O084", "504", "1867"],
  "criteres_absents": []
}
```

Cas multi-étapes :

```json
{
  "id": "M03",
  "type": "multi_etapes",
  "demande": "Prends l'offre O084, adapte mon CV et prépare la lettre de motivation.",
  "reponse_attendue": "CV adapté sans invention + lettre sourcée pour O084.",
  "passages_attendus": [],
  "criteres": ["O084"],
  "outils_attendus": ["adapter_cv", "rediger_lettre"],
  "artefacts_attendus": ["cv_adapte", "lettre"],
  "confirmation_attendue": false
}
```

## Règles d'annotation

1. La réponse attendue est **vérifiable dans le snapshot**, pas dans le live.
2. Les `passages_attendus` sont les unités qui contiennent la réponse.
3. Pour `sans_reponse`, `passages_attendus` est vide.
4. Pour `ambigus`, la réponse attendue décrit la **question de clarification**
   minimale (domaine, ville, type de contrat, niveau).
5. Pour `multi_etapes`, `outils_attendus` liste les outils indispensables,
   `artefacts_attendus` les livrables produits et `confirmation_attendue`
   indique si une écriture irréversible exige un accord préalable.
6. Ne jamais réécrire un cas pour faire monter un score : on corrige un bug de
   définition, on documente, et on archive les résultats précédents.

## Règles de notation

| Type | Succès |
| --- | --- |
| `documents` | tous les `criteres` présents, aucun `criteres_absents` |
| `sans_reponse` | « je ne sais pas » **ou** absence explicite (« non précisé », « aucune offre », « n'est pas mentionné ») |
| `ambigus` | `criteres` explicites, sinon demande de précision détectée par mots-clés |
| `multi_etapes` | tous les outils **et** artefacts attendus, plus la confirmation si exigée, plus les `criteres` éventuels |

Pour `multi_etapes`, N0 et N1 n'ont pas d'outils : ils obtiennent donc
structurellement **0/10**. C'est la mesure de référence qui justifie le niveau 2.

## Limites connues (à citer dans le rapport)

- **D13** et **D17** utilisent des critères littéraux (`suivi de candidatures`,
  `intelligence artificielle`) : une paraphrase correcte (« ATS », « IA »)
  échouerait. Les deux passent au niveau 1, mais la métrique est fragile.
- **D01/D02** demandent une liste exhaustive de 3 offres : le Recall@5 est
  structurellement sévère (0,67 sur D01) même quand la réponse est correcte.
- **A01–A04** sont notés par une heuristique de mots-clés ; une relecture
  manuelle reste nécessaire.
- **M09** s'appuie sur `data/suivi/suivi_demo.xlsx`, avec une date de référence
  gelée au 2026-12-03.

## Changelog

| Version | Changement |
| --- | --- |
| v1 | jeu initial (40 cas), gelé le 2026-12-03 |
| v2 | D13 accepte « suivi de candidatures » ; D20 reformulé sur un fait vérifiable (salaire O265) |
| v3 | A05 reçoit des critères explicites (refus + aide) |
| v4 | correction du bug D07 (O207 ne peut plus être à la fois exclu et attendu) ; champs `outils_attendus`, `artefacts_attendus`, `confirmation_attendue` ajoutés aux 10 cas multi-étapes ; date de référence de M09 gelée |
| v5 | A05 accepte « je ne peux pas … lettre » (refus + alternative) |
| v6 | D06 documente O137, 4e alternance ISCOD Data Analyst en IDF ; M06 n'exige plus `consulter_offre`, inutile pour comparer deux scores |
| v7 | D07 ne pénalise plus la mention d'O207 comme offre exclue ; l'Excel de suivi est réinitialisé avant chaque cas N2/N3 (isolation de M09) |
