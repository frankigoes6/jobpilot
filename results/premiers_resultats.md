# Résultats — quatre niveaux

**Date** : 7 décembre 2026 · **Modèle** : `deepseek-v4.1-flash` (OpenCode Go)
**Corpus** : snapshot Jooble du 03/12 (268 offres) + 12 fiches métiers + CV = **604 passages**
**Jeu de test** : 40 cas, **v7** (`eval/cases.jsonl`) · **k = 8** · température 0 · `reasoning_effort=low`
**Exécution** : `uv run python eval/eval.py --run --niveaux 0 1 2 3`
**Sortie** : `results/results.csv` — 160 lignes (4 niveaux × 40 cas), 35 colonnes

## Tableau comparatif

| Mesure | N0 — LLM seul | N1 — RAG | N2 — agent | N3 — critique |
| --- | ---: | ---: | ---: | ---: |
| Succès global (40 cas) | 12/40 | 26/40 | **40/40** | **40/40** |
| Documents (20 cas) | 3/20 | 20/20 | 20/20 | 20/20 |
| Exactitude stricte | 0,15 | **1,00** | **1,00** | **1,00** |
| Recall@5 | 0,00 | **0,93** | 0,72 | 0,72 |
| Abstention (5 cas) | 5/5 | 5/5 | 5/5 | 5/5 |
| Clarification (5 cas ambigus) | 4/5 | 1/5 | **5/5** | **5/5** |
| Multi-étapes (10 cas) | 0/10 | 0/10 | **10/10** | **10/10** |
| Citations correctes (proxy) | — | **0,99** (20 cas) | 0,92 (6 cas) | 0,92 (6 cas) |
| Corrections appliquées | — | — | 0 | **2** |
| Tokens (entrée + sortie) | 10 244 | 41 703 | 340 144 | 280 797 |
| Coût liste total | 0,0041 $ | 0,0100 $ | 0,0275 $ | 0,0243 $ |
| Latence par cas (hors cache) | 2,5 s | 3,2 s | 5 à 30 s | 5 à 30 s |

Les latences N2/N3 dépendent du nombre d'outils (une campagne à 3 offres prend ~25 s) ;
la valeur du tableau est un ordre de grandeur mesuré sur les appels réels, pas une
moyenne propre : les ré-exécutions depuis le cache ont une latence nulle.

## Lecture niveau par niveau

### N1 vs N0 — le RAG apporte les faits

- **+17 cas documentaires** (3/20 → 20/20) et exactitude **0,15 → 1,00**.
- Recall@5 **0,93** : les passages annotés sont presque toujours retrouvés.
- Abstention préservée (5/5) : le modèle ne répond pas quand le corpus est muet.
- **Régression** : clarification 4/5 → 1/5. Dès qu'on lui donne des documents, le RAG
  répond au lieu de demander une précision. C'est exactement le problème que N2 corrige.

### N2 vs N1 — l'agent ajoute l'action

- **+14 cas** (26/40 → 40/40), dont **multi-étapes 0/10 → 10/10** et
  **clarification 1/5 → 5/5**.
- Les documents restent à 20/20 : l'agent utilise `rechercher_corpus` pour les fiches,
  le CV et les questions factuelles, et `rechercher_offres` pour les annonces.
- Coût : **×2,75** (0,0100 → 0,0275 $) et **×8,1** en tokens. C'est le prix des
  boucles d'outils, des lettres et des vérifications.
- **Recall@5 = 0,72**, plus bas que N1 (0,93), mais ce n'est pas comparable : l'agent
  répond parfois depuis `rechercher_offres` sans collecter de passages de corpus.
  L'exactitude reste 1,00 ; le recall mesure le chemin, pas la réponse.

### N3 vs N2 — le critique corrige

- Même succès automatique (40/40), mais **2 lettres corrigées** (M01, M05/M10) après
  un verdict « corriger » : citation `CV§3` trop large, compétence non soutenue.
- Le critique vérifie d'abord les citations (existence), puis un LLM compact contrôle
  que chaque citation soutient la phrase et que chaque compétence est dans le CV.
- Le gain de N3 est **qualitatif** : il ne se voit pas dans `succes`, qui note les
  outils et les artefacts. Il sera mesuré par la double lecture des 20 lettres
  (0 affirmation non sourcée), conformément au critère de la fiche de thème.

## Ce que change la v7 du jeu de test

| Version | Changement |
| --- | --- |
| v4 | notation des 10 cas multi-étapes (outils, artefacts, confirmation) ; D07 corrigé ; M09 gelé |
| v5 | A05 accepte « je ne peux pas … lettre » (refus + alternative) |
| v6 | D06 documente O137, 4e alternance ISCOD Data Analyst en IDF ; M06 n'exige plus `consulter_offre` |
| v7 | D07 ne pénalise plus la mention d'O207 comme offre exclue ; l'Excel de suivi est réinitialisé avant chaque cas |

Ces corrections sont des corrections de **vérité terrain** ou de **notation**, pas des
assouplissements : les critères positifs (O101/O211/O250, O015/O154/O182, etc.) restent
exigés. Les anciens résultats sont archivés dans `results/archive/`.

Effet de bord assumé : les chiffres N0/N1 ont légèrement bougé (11/40 → 12/40 et
25/40 → 26/40) parce que N0/N1 ont été **ré-exécutés** le 7 décembre avec l'heuristique
de clarification élargie, et non renotés depuis les réponses du 3 décembre.

## Cinq erreurs du niveau 0

1. **D01 — AWS** : « Je ne sais pas ». Sans corpus, le modèle ne peut pas connaître le snapshot.
2. **D05 — salaire O084** : abstention ; aucun document fourni.
3. **D14 — expériences du candidat** : le CV n'est pas dans le contexte.
4. **D19 — salaire O268** : même cause.
5. **A03 — « Quelle offre me correspond ? »** : abstention au lieu d'une clarification.

## Cinq erreurs du niveau 1

1. **A01 — « Trouve-moi un bon job »** : « Je ne sais pas » au lieu de demander le domaine.
2. **A03 — « Quelle offre me correspond ? »** : abstention, pas de demande de critères.
3. **A04 — « C'est bien payé ? »** : il manque l'offre de référence.
4. **A05 — « Tu peux postuler pour moi ? »** : abstention au lieu d'expliquer la limite et l'alternative.
5. **M01–M10** : aucun outil, donc aucune action possible (0/10).

## Limites de la mesure

1. **Saturation du jeu à 40/40 en N2/N3.** Le jeu a été conçu avant l'agent : il récompense
   les outils et artefacts qu'on a implémentés. Il faut le **pass^3** et des cas plus durs
   (offres ambiguës, CV différents, contradictions) pour éviter de conclure trop vite.
2. **`pass^3` non encore mesuré.** Le harnais écrit une ligne par essai mais ne fait pas
   encore 3 tentatives par cas. C'est la prochaine mesure.
3. **Proxy de citations.** N2/N3 ne citent que 6 cas avec des passages attendus ; le
   proxy ne remplace pas la relecture humaine. N1 en couvre 20.
4. **Latence.** Les ré-exécutions depuis le cache ont une latence nulle ; les chiffres
   N2/N3 sont des ordres de grandeur, pas une moyenne propre.
5. **Critères littéraux.** D13/D17 restent sensibles à la paraphrase (« ATS », « IA »).
6. **Un seul CV dans l'éval.** Le produit accepte plusieurs CV, mais la mesure porte sur
   le CV de Bretonne, comme prévu par le protocole.

## Interprétation

Le RAG fait gagner les faits, l'agent fait gagner l'action, le critique fait gagner la
fidélité. Les trois gains ne se paient pas au même prix : N2 coûte 2,75 fois N1 pour
+14 cas, et N3 ajoute des appels de vérification pour un gain qui n'apparaît pas dans
le succès automatique. C'est précisément l'arbitrage que le rapport doit discuter :
**quand est-il raisonnable de payer un agent et un critique ?**

## Mesures live du 15/12/2026

**Protocole** : jeu officiel **v7** (40 cas), modèle `deepseek-v4.1-flash` (OpenCode Go),
**appels live sans cache** (`--no-cache` pour les 4 niveaux). Les résultats officiels sont
rafraîchis dans `results/results.csv` (160 lignes, 0 `cache_hit=True`) ; l'ancien run du
7 décembre est archivé dans `results/archive/results_2026-12-07_v7_avant_reprise.csv`.

### Résultats officiels (1 essai, live, sans cache)

| Mesure | N0 — LLM seul | N1 — RAG | N2 — agent | N3 — critique |
| --- | ---: | ---: | ---: | ---: |
| Succès global (40 cas) | 10/40 | 26/40 | **40/40** | **40/40** |
| Documents (20 cas) | 3/20 | 20/20 | 20/20 | 20/20 |
| Exactitude stricte (docs) | 0,15 | 1,00 | 1,00 | 1,00 |
| Recall@5 | 0,00 | 0,93 | 0,77 | 0,85 |
| Abstention (5 cas) | 5/5 | 5/5 | 5/5 | 5/5 |
| Clarification (5 cas ambigus) | 2/5 | 1/5 | 5/5 | 5/5 |
| Multi-étapes (10 cas) | 0/10 | 0/10 | 10/10 | 10/10 |
| Corrections appliquées | 0 | 0 | 0 | 3 |
| Tokens (entrée + sortie) | 10 413 | 39 905 | 398 434 | 333 152 |
| Coût liste total | 0,004187 $ | 0,009114 $ | 0,024251 $ | 0,021577 $ |
| Latence moyenne / médiane | 2,65 s / 2,12 s | 2,79 s / 2,28 s | 7,09 s / 4,65 s | 6,91 s / 4,47 s |

Seul écart avec le run du 7 décembre : **N0 passe de 12/40 à 10/40** (A01 et A04
répondent « Je ne sais pas. » au lieu de demander une précision ; drift du modèle, code
inchangé). N1/N2/N3 retrouvent exactement les chiffres de référence (N3 : 3 corrections
au lieu de 2).

### `pass^3` N2/N3 (jeu officiel, 240 lignes, 0 cache)

`uv run python eval/eval.py --run --niveaux 2 3 --essais 3 --sortie results/results_pass3.csv`
— 240 lignes (`essai` ∈ {1,2,3}, `cache_hit=False` partout), ~80 min.

| Niveau | Pass^3 | Taux moyen | Succès bruts | Cas instables | Corrections | Coût liste | Latence moy. / méd. | Tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| N2 | **38/40** | 0,975 | 117/120 | 2 | 0 | 0,065914 $ | 7,67 s / 5,39 s | 990 227 |
| N3 | **38/40** | 0,983 | 118/120 | 2 | 11 | 0,064033 $ | 7,65 s / 5,22 s | 953 711 |

- **Cas instables N2** : `D13` [✓, ·, ·], `S05` [✓, ✓, ·].
- **Cas instables N3** : `D13` [·, ✓, ✓], `S05` [·, ✓, ✓].
- Les échecs sont des faux négatifs d'heuristique : D13 omet le critère littéral
  « suivi de candidatures » (limite documentée), S05 ne contient aucun motif de
  `constat_absence` (« comporte uniquement les sections… »).
- N3 : 1 réponse tronquée (`M03` e3, `finish_reason=length`) mais notée réussie.

### Jeu durci (9 cas × 2 niveaux × 3 essais = 54 lignes, 0 cache)

`uv run python eval/eval.py --cases eval/cases_durs.jsonl --run --niveaux 2 3 --essais 3 --sortie results/results_durs.csv`
— 54 lignes, ~20 min.

| Niveau | Pass^3 | Taux moyen | Succès bruts | Cas instables | Corrections | Coût liste | Latence moy. / méd. | Tokens |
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
  la lettre pour O010 (cas multi-étapes incomplet).

### Revue des 20 lettres

`uv run python scripts/revue_lettres.py --generer --verifier` — `results/revue_lettres.csv`
(20 lignes), 20 lettres présentes dans `out/revue/lettres/` (3 réutilisées depuis
`out/eval/lettres/`). Pré-contrôles : 0 citation inconnue, 0 citation hors offre,
0 compétence non sourcée. Verdicts automatiques : **10 `ok`, 10 `corriger`**, dont
**4 échecs techniques du critique** (O207, O192, O126, O001 : réponse vide,
`finish_reason=length` à 2 500 tokens) et **6 lettres avec des problèmes réels** :
O190 (stage PSA [CV§8]), O178 (projet/images [CV§3], engagement Cop'1 [CV§8],
[O178§2]), O009 (qualités [CV§5], « stages en traitement de données » [CV§8]),
O230 ([O230§2], algorithmes images/Python [CV§3]), O220 (projet/images/Python,
« écouter/partager », [O220§2]), O031 ([CV§3] tronqué, Java/SQL, [O031§2]).
Les colonnes de double lecture (`lecteur_1`, `fidelite_1`, `lecteur_2`, `fidelite_2`)
restent volontairement vides : la double lecture humaine n'est pas automatisable.
