# Fiche de thème — Parcours Texte

**Titre** : JobPilot — assistant de candidature mesuré pour stage/alternance data & IA
**Équipe (trinôme)** : BRAUD, VAUTRIN, BRETONNE — Ing5, ECE Paris
**Rôles** : BRAUD (données & RAG), VAUTRIN (agent & produit), BRETONNE (évaluation & rapport)
**Date** : 5 décembre 2026

## Thème et utilisateur visé

Un étudiant en école d'ingénieur (profil data & IA) cherche un stage ou une alternance.
Il veut savoir **quelles offres correspondent réellement à son CV**, obtenir une lettre
de motivation **sourcée** (aucune compétence inventée), une version ATS de son CV, et
suivre ses candidatures sans tableur manuel. L'utilisateur de démonstration est l'un des
membres du trinôme ; le système accepte n'importe quel CV déposé dans `data/cv/`.

## Données

| Donnée | Source | Licence / conditions | Taille |
| --- | --- | --- | --- |
| Offres d'emploi | API **Jooble** (`jooble.org/api`), clé gratuite | CGU Jooble : usage personnel/académique, pas de redistribution ; limite annoncée 100 req/j | snapshot figé de ~250 offres (6 requêtes, 04/12/2026) |
| CV | document personnel de l'utilisateur (DOCX) | consentement écrit de l'intéressé | 1 CV, ~2 500 caractères |
| Fiches métiers / référentiel de compétences | rédigées par l'équipe | CC BY 4.0 | 12 fiches, ~8 000 caractères |

Le snapshot est versionné pour rendre l'évaluation reproductible ; l'API live n'est
utilisée qu'au niveau 2 (outil `consulter_offre`) et dans la vidéo. Aucune donnée
personnelle de recruteur n'est stockée.

## Trois demandes typiques

1. **Recherche documentaire** — « Quelles offres d'alternance data à Paris demandent
   Python et SQL ? » → liste d'offres **citées** (`O12`, `O45`, `O77`).
2. **Multi-étapes** — « Trouve les 3 offres les plus proches de mon CV, calcule leur
   score, rédige la lettre pour la meilleure et ajoute-la au suivi. » → 4 outils,
   confirmation avant écriture dans l'Excel.
3. **Sans réponse** — « L'offre O42 propose-t-elle du télétravail total ? » → le corpus
   ne le dit pas : « je ne sais pas » (abstention).

## Critère de réussite chiffré

- Exactitude ≥ **80 %** sur les 20 cas « réponse dans les documents ».
- **Recall@5 ≥ 0,75** sur les passages annotés.
- **0 affirmation non sourcée** sur un échantillon de 20 lettres (niveau 3).
- **pass^3 ≥ 70 %** sur les 10 cas multi-étapes.
- Abstention correcte sur **5/5** cas sans réponse, sans sur-abstention.

Ces seuils sont fixés avant les mesures et ne seront pas modifiés après.

## Extension envisagée (niveau 3)

**Agent critique + autocorrection anti-hallucination** : chaque affirmation de la lettre
est décomposée, vérifiée contre les passages du CV et de l'offre, puis supprimée ou
réécrite si elle n'est pas soutenue (maximum 2 itérations). On mesure le gain de fidélité
et de citations correctes, ainsi que le surcoût en tokens et en latence.

## Protocole (résumé)

Quatre niveaux (LLM seul, RAG, agent outillé, critique), **un seul changement à la fois**,
même jeu de 40 cas gelé avant le niveau 1 (20 documents / 10 multi-étapes / 5 sans
réponse / 5 ambigus), `results.csv` avec une ligne par essai, `eval.py` qui recalcule
tous les chiffres. Seules les **15 meilleures offres** passent au LLM ; le classement est
déterministe (BM25 + embeddings), ce qui limite le coût et rend la mesure reproductible.
