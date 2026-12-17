# Résultats : quatre niveaux

**Date des mesures live** : 15–16 décembre 2026 · **Modèle** : `deepseek-v4.1-flash` (OpenCode Go)
**Corpus** : snapshot Jooble du 03/12 (268 offres) + 12 fiches métiers + CV = **604 passages**
**Jeu de test** : 40 cas, **v7** (`eval/cases.jsonl`) · **k = 8** · température 0 · `reasoning_effort=low`
**Exécution (live, sans cache)** :
`uv run python eval/eval.py --run --niveaux 0 1 --no-cache` puis
`uv run python eval/eval.py --run --niveaux 2 3 --no-cache`
(0 `cache_hit=True` sur les 160 lignes de `results/results.csv`).
**Sorties** : `results/results.csv` (160 lignes), `results/results_pass3.csv` (240 lignes),
`results/results_durs.csv` (54 lignes), `results/revue_lettres.csv` (20 lignes).

## Tableau comparatif : jeu officiel v7 (1 essai, live, sans cache)

| Mesure | N0 (LLM seul) | N1 (RAG) | N2 (agent) | N3 (critique) |
| --- | ---: | ---: | ---: | ---: |
| Succès global (40 cas) | 10/40 | 26/40 | **40/40** | **40/40** |
| Documents (20 cas) | 3/20 | 20/20 | **20/20** | **20/20** |
| Exactitude stricte (docs) | 0,15 | **1,00** | **1,00** | **1,00** |
| Recall@5 | 0,000 | **0,933** | 0,767 | 0,850 |
| Abstention (5 cas) | 5/5 | 5/5 | 5/5 | 5/5 |
| Clarification (5 cas ambigus) | 2/5 | 1/5 | **5/5** | **5/5** |
| Multi-étapes (10 cas) | 0/10 | 0/10 | **10/10** | **10/10** |
| Corrections appliquées | 0 | 0 | 0 | **3** |
| Tokens (entrée + sortie) | 10 413 | 39 905 | 398 434 | 333 152 |
| Coût liste total | 0,004187 $ | 0,009114 $ | 0,024251 $ | 0,021577 $ |
| Latence moyenne / médiane | 2,65 s / 2,12 s | 2,79 s / 2,28 s | 7,09 s / 4,65 s | 6,91 s / 4,47 s |

Les latences sont mesurées sur les appels live sans cache (moyenne et médiane par cas).

## Lecture niveau par niveau

### N1 vs N0 : le RAG apporte les faits

- **+17 cas documentaires** (3/20 → 20/20) et exactitude **0,15 → 1,00**.
- Recall@5 **0,933** : les passages annotés sont presque toujours retrouvés.
- Abstention préservée (5/5) : le modèle ne répond pas quand le corpus est muet.
- **Régression** : clarification 2/5 → 1/5. Dès qu'on lui donne des documents, le RAG
  répond au lieu de demander une précision. C'est exactement le problème que N2 corrige.

### N2 vs N1 : l'agent ajoute l'action

- **+14 cas** (26/40 → 40/40), dont **multi-étapes 0/10 → 10/10** et
  **clarification 1/5 → 5/5**.
- Les documents restent à 20/20 : l'agent utilise `rechercher_corpus` pour les fiches,
  le CV et les questions factuelles, et `rechercher_offres` pour les annonces.
- Coût : **×2,66** (0,009114 → 0,024251 $) et **×10,0** en tokens (39 905 → 398 434).
  C'est le prix des boucles d'outils, des lettres et des vérifications.
- **Recall@5 = 0,767**, plus bas que N1 (0,933), mais ce n'est pas comparable : l'agent
  répond parfois depuis `rechercher_offres` sans collecter de passages de corpus.
  L'exactitude reste 1,00 ; le recall mesure le chemin, pas la réponse.

### N3 vs N2 : le critique corrige

- Même succès automatique (40/40), mais **3 lettres corrigées** (M01, M03, M05) après
  un verdict « corriger » : citation trop large ou compétence non soutenue.
- Le critique vérifie d'abord les citations (existence), puis un LLM compact contrôle
  que chaque citation soutient la phrase et que chaque compétence est dans le CV.
- N3 coûte un peu moins que N2 sur ce run (0,021577 $ contre 0,024251 $) et corriger
  les lettres n'ajoute pas de succès automatique : le gain de N3 est **qualitatif**.
  Il ne se voit pas dans `succes`, qui note les outils et les artefacts. La revue des
  20 lettres (ci-dessous), réalisée par deux lecteurs IA indépendants (non humains) et
  un arbitre, le documente sans valider le critère de fidélité.

## Erreurs typiques des niveaux 0 et 1

**Niveau 0 (extrait)** : 30 échecs sur 40 : D01, D05, D14, D19 (le modèle ne peut pas
connaître le snapshot ou le CV sans document dans le contexte) ; A03 (abstention au lieu
d'une clarification) ; A01 et A04 (dans le run live, « Je ne sais pas. » au lieu de
demander une précision).

**Niveau 1** : 14 échecs : A01, A03, A04, A05 (clarification manquée : le RAG répond ou
s'abstient au lieu de demander une précision ou d'expliquer la limite) et M01–M10
(aucun outil, donc aucune action possible).

## Ce que change la v7 du jeu de test

| Version | Changement |
| --- | --- |
| v4 | notation des 10 cas multi-étapes (outils, artefacts, confirmation) ; D07 corrigé ; M09 gelé |
| v5 | A05 accepte « je ne peux pas … lettre » (refus + alternative) |
| v6 | D06 documente O137, 4e alternance ISCOD Data Analyst en IDF ; M06 n'exige plus `consulter_offre` |
| v7 | D07 ne pénalise plus la mention d'O207 comme offre exclue ; l'Excel de suivi est réinitialisé avant chaque cas |

Ces corrections sont des corrections de **vérité terrain** ou de **notation**, pas des
assouplissements : les critères positifs (O101/O211/O250, O015/O154/O182, etc.) restent
exigés.

## Historique : run du 7 décembre (v7) et écart N0

Le run de référence du 7 décembre 2026 donnait : N0 12/40,
N1 26/40, N2 40/40, N3 40/40 (Recall@5 N2/N3 0,72 ; 2 corrections N3). Le run live du
15 décembre retrouve exactement N1/N2/N3, à une exception près : N3 applique
**3 corrections** au lieu de 2. Seul écart notable : **N0 passe de 12/40 à 10/40** :
A01 et A04 répondent « Je ne sais pas. » au lieu de demander une précision, à code
inchangé : c'est une **dérive du modèle**, pas une régression du harnais. Les chiffres
live ci-dessus font foi ; l'ancien tableau du 7 décembre n'est plus reproduit ici.

## `pass^3` N2/N3 (jeu officiel, 3 essais, 240 lignes, 0 cache)

`uv run python eval/eval.py --run --niveaux 2 3 --essais 3 --sortie results/results_pass3.csv`
(240 lignes, `essai` ∈ {1,2,3}, `cache_hit=False` partout, exécuté le 15/12/2026, ~80 min).

| Niveau | Pass^3 | Taux moyen par essai | Succès bruts | Cas instables | Corrections | Coût liste | Latence moy. / méd. | Tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| N2 | **38/40** | 0,975 | 117/120 | 2 | 0 | 0,065914 $ | 7,67 s / 5,39 s | 990 227 |
| N3 | **38/40** | 0,983 | 118/120 | 2 | 11 | 0,064033 $ | 7,65 s / 5,22 s | 953 711 |

- **Cas instables N2** : `D13` [✓, ·, ·], `S05` [✓, ✓, ·].
- **Cas instables N3** : `D13` [·, ✓, ✓], `S05` [·, ✓, ✓].
- Les échecs sont des **faux négatifs d'heuristique** : D13 omet le critère littéral
  « suivi de candidatures » (limite documentée), S05 ne contient aucun motif de
  `constat_absence` (« comporte uniquement les sections… »).
- N3 : 1 réponse tronquée (`M03` e3, `finish_reason=length`) mais notée réussie.

## Jeu durci (9 cas × 2 niveaux × 3 essais = 54 lignes, 0 cache)

`uv run python eval/eval.py --cases eval/cases_durs.jsonl --run --niveaux 2 3 --essais 3 --sortie results/results_durs.csv`
(54 lignes, 0 `cache_hit=True`, exécuté le 16/12/2026, ~20 min).

| Niveau | Pass^3 | Taux moyen par essai | Succès bruts | Cas instables | Corrections | Coût liste | Latence moy. / méd. | Tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| N2 | **7/9** | 0,852 | 23/27 | 1 | 0 | 0,026358 $ | 7,96 s / 3,85 s | 294 621 |
| N3 | **8/9** | 0,889 | 24/27 | 0 | 2 | 0,028021 $ | 6,58 s / 3,12 s | 287 233 |

| Cas | N2 (3 essais) | N3 (3 essais) |
| --- | --- | --- |
| DD01 (contradiction O010) | 3/3 | 3/3 |
| DD02 (Spark dans le titre O053) | 3/3 | 3/3 |
| SD01 (salaire absent O015) | 3/3 | 3/3 |
| SD02 (quota Jooble absent) | 3/3 | 3/3 |
| SD03 (Spark absent du CV) | **0/3** | **0/3** |
| AD01 (critères manquants) | 3/3 | 3/3 |
| AD02 (aucune offre de référence) | 3/3 | 3/3 |
| MD01 (O053 écartée, lettre O010) | **2/3** ([✓, ✓, ·]) | 3/3 |
| MD02 (suivi daté → Relance) | 3/3 | 3/3 |

- **SD03** échoue aux deux niveaux alors que la réponse est correcte (« Spark n'y figure
  pas », « aucune mention de Spark ») : l'heuristique `constat_absence` ne reconnaît pas
  ces formulations (`n'y figure pas`, `aucune mention`).
- **MD01 N2 e3** : l'agent compare O010/O053 et met à jour le suivi, mais ne rédige pas
  la lettre pour O010 (cas multi-étapes incomplet). En N3, MD01 passe 3/3 avec
  2 corrections (essais 2 et 3).

## Revue des 20 lettres

`uv run python scripts/revue_lettres.py --generer --verifier` (sortie : `results/revue_lettres.csv`,
20 lignes).

- Pré-contrôles : **0 citation inconnue, 0 citation hors offre, 0 compétence non sourcée**.
- Verdicts automatiques : **10 `ok`, 10 `corriger`**, dont :
  - **4 échecs techniques du critique** : réponses tronquées (`finish_reason=length`) :
    offres **O207, O192, O126, O001** ;
  - **6 lettres avec des problèmes réels** : O190 (stage PSA [CV§8]), O178
    (projet/images [CV§3], engagement Cop'1 [CV§8], [O178§2]), O009 (qualités [CV§5],
    « stages en traitement de données » [CV§8]), O230 ([O230§2], algorithmes
    images/Python [CV§3]), O220 (projet/images/Python, « écouter/partager », [O220§2]),
    O031 ([CV§3] tronqué, Java/SQL, [O031§2]).
- **Revue indépendante** (deux lecteurs IA indépendants, non humains, + arbitre IA pour
  3 désaccords) : **17 accords, 3 désaccords arbitrés** — O199 (L1=2, L2=0, arbitre=0),
  O009 (L1=1, L2=2, arbitre=1), O039 (L1=2, L2=1, arbitre=0). Bilan retenu :
  **13 lettres pleinement fidèles (score 2)** (O207, O192, O190, O178, O101, O015,
  O154, O182, O145, O126, O113, O213, O046), **2 glissements mineurs (score 1)**
  (O009, O031), **5 non fidèles (score 0)** (O001, O199, O230, O220, O039). Le critère
  « 0 affirmation non sourcée sur les 20 lettres » n'est **pas atteint**.
- **Critiques automatiques à distinguer** : les 4 échecs techniques du critique
  (réponse vide/`finish_reason=length`, O207, O192, O126, O001) et les alertes liées à
  des passages CV tronqués (O190, O178, O009, O031) ou à l'inférence de contrat (O230,
  O220) ne sont pas équivalents aux verdicts de la revue indépendante.
- **Cause racine des 5 non-fidélités** : l'inférence de contrat par mots-clés
  (`inferer_contrat` sur `data/corpus/docs.json`) transforme des formules du snapshot
  comme « hors stage / alternance » en passages `[Oxxx§1]` au contrat erroné
  (« Alternance » ou « Stage »), puis les lettres présentent le poste en
  alternance/stage alors que le snapshot (source de vérité) indique Temps plein (O001,
  47 k€, « Data Engineering hors stage et alternance »), CDI (O220, « hors stage(s) ou
  alternance »), Intérimaire (O230, fragment générique « CDI Intérimaire, CDI Apprenant
  ou alternance ») ou un contrat vide (O199, O039, où « stages ou projets académiques »
  est une expérience attendue). O220 ajoute « écouter, partager » au-delà de CV§5.
  Glissements mineurs : O009 (stages « en traitement de données » au pluriel alors que
  Thales = images ; qualités « mobilisées en projets » alors que CV§5 les liste
  seulement) et O031 (Java/SQL présentés comme mobilisés dans plusieurs projets alors
  que CV§3 n'atteste que C/Python).
- Les colonnes `lecteur_1/fidelite_1`, `lecteur_2/fidelite_2`,
  `arbitre/fidelite_arbitre`, `accord`, `fidelite_retenue` de
  `results/revue_lettres.csv` sont remplies ; les lecteurs sont explicitement signalés
  comme IA (non humains).

## Coûts cumulés

| Fichier | Lignes | Coût liste |
| --- | ---: | ---: |
| `results/results.csv` | 160 | 0,059128 $ |
| `results/results_pass3.csv` | 240 | 0,129948 $ |
| `results/results_durs.csv` | 54 | 0,054379 $ |
| **Total** | **454** | **0,243455 $** (≈ 0,2435 $) |

## Limites de la mesure

1. **Saturation du jeu officiel à 40/40 en N2/N3.** Le jeu a été conçu avant l'agent :
   il récompense les outils et artefacts implémentés. Le `pass^3` (38/40 aux deux
   niveaux) et le jeu durci (7/9 en N2, 8/9 en N3) montrent que la réussite n'est ni
   parfaite ni parfaitement stable.
2. **Heuristiques de notation.** Les cas instables D13/S05 (pass^3) et SD03 (jeu durci)
   sont des faux négatifs d'heuristique, pas des échecs du système.
3. **Revue des lettres non pleinement satisfaite.** 20 lettres générées, pré-contrôlées
   et revues par deux lecteurs IA indépendants (non humains) + arbitre : 13 fidèles,
   2 glissements mineurs, 5 non fidèles ; 4 critiques automatiques tronquées ; le
   critère « 0 affirmation non sourcée » n'est pas atteint, avec une cause racine
   identifiée dans l'inférence de contrat par mots-clés.
4. **Un seul CV dans l'éval.** Le produit accepte plusieurs CV (interface), mais la
   mesure officielle porte sur le CV de Bretonne, comme prévu par le protocole.
5. **Dérive du modèle.** N0 passe de 12/40 (7/12) à 10/40 (15/12) à code inchangé :
   les chiffres sont datés et le run précédent n'est plus conservé dans le dépôt.
6. **Critères littéraux.** D13/D17 restent sensibles à la paraphrase (« ATS », « IA »).
7. **Recherche live hors évaluation.** L'application interroge uniquement le live
   (Jooble et La bonne alternance, sans repli ni fusion snapshot) ; les mesures
   ci-dessus restent sur le snapshot gelé, comme prévu par le protocole.

## Interprétation

Le RAG fait gagner les faits, l'agent fait gagner l'action, le critique fait gagner la
fidélité. Les trois gains ne se paient pas au même prix : N2 coûte environ 2,66 fois N1
pour +14 cas, et N3 ajoute des appels de vérification pour un gain qui n'apparaît pas dans
le succès automatique. C'est précisément l'arbitrage que le rapport doit discuter :
**quand est-il raisonnable de payer un agent et un critique ?**
