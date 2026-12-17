# JobPilot : assistant de candidature sourcé et mesuré pour stage et alternance data & IA

**Équipe** : Denis Vautrin, Mathis Bretonne, Frank Braud, Ing5, ECE Paris, parcours Texte  
**Projet** : « IA générative · DATA&IA App », 17 décembre 2026
**Dépôt** : <https://github.com/frankigoes6/jobpilot> · **Démo** : <https://jobpilot-m0h0.onrender.com> (identifiants transmis séparément, hors dépôt)

## 1. Problème et utilisateur

Un étudiant en école d'ingénieur (profil data & IA) cherche un stage ou une alternance. Il veut savoir **quelles offres correspondent réellement à son CV**, obtenir une lettre de motivation **sourcée** (aucune compétence inventée), une version **ATS** de son CV et suivre ses candidatures sans tableur manuel. L'utilisateur de référence est l'un des membres du trinôme ; le système accepte tout CV déposé.

Le produit n'est que le prétexte : l'objet du projet est la **mesure**. Quatre niveaux du même assistant sont comparés sur un jeu gelé de 40 cas, avec **un seul changement à la fois** :

- **N0 (LLM seul)** : référence sans documents ni outils.
- **N1 (RAG)** : BM25 + embeddings + RRF maison, 604 passages numérotés, citations `[O###§n]` / `[F##§n]` / `[CV§n]`, abstention.
- **N2 (agent outillé)** : boucle maison (sans LangChain ni LangGraph), 9 outils (`rechercher_offres`, `rechercher_corpus`, `consulter_offre`, `scorer_matching`, `rediger_lettre`, `verifier_lettre`, `adapter_cv`, `lire_suivi`, `mettre_a_jour_suivi`), confirmation obligatoire avant toute écriture Excel.
- **N3 (agent critique)** : critique + autocorrection anti-hallucination des lettres (maximum 2 itérations).

La reprise a ajouté une **application web FastAPI + React 19 / TypeScript / Vite / assistant-ui**, déployée sur Render (<https://jobpilot-m0h0.onrender.com>, identifiants transmis séparément, hors dépôt) : chat en streaming SSE token par token pour N0 à N3 avec étapes d'outils, sources, artefacts et coût/tokens ; sidebar de conversations multiples et CV glissé-déposé (PDF, DOCX, TXT, MD) attaché à la conversation sans écraser `data/cv/cv.md` ; pastilles d'offres cliquables `Oxxx` ; authentification HTTP simple par cookie de session. Les outils Excel de suivi restent dans le backend/CLI pour les seuls cas d'évaluation gelés (M01/M04/M09/M10, MD01/MD02) ; l'interface ne les expose plus (ni case de confirmation, ni réinitialisation). La **persistance partagée est optionnelle** : Turso (API Hrana HTTP) si `TURSO_DATABASE_URL` et `TURSO_AUTH_TOKEN` sont définis, sinon SQLite local `out/ui_state/jobpilot.db` (non persistant sur Render) avec repli navigateur. La **recherche live** d'offres (Jooble et La bonne alternance, cache positif 10 min, cache négatif 30 s conservant le type d'erreur réel, filtres) fonctionne **strictement en live dans l'application** : aucun repli ni fusion avec le snapshot, codes d'offres live au-delà de O268 (base calculée depuis le corpus, O269+), isolation par fournisseur (si l'un échoue ou renvoie une réponse malformée, l'autre peut livrer une recherche partielle live), erreurs françaises explicites sans fuite de clé et description d'outil adaptée au mode strict ; si aucune offre live n'aboutit ou en cas d'erreur, un message explicite est affiché. Le mode évaluation/CLI conserve `repli_snapshot=True` pour que les 40 cas gelés restent reproductibles. Le dépôt compte **174 tests backend** et **50 tests frontend** (8 fichiers), `ruff` est propre et le build Vite passe ; le nettoyage a retiré le code legacy et les dépendances inutilisées (source `adzuna`, `typer`/`shellingham`, helpers d'anciennes interfaces, health checks inutilisés).

## 2. Données et licences

| Donnée | Source | Licence / conditions | Taille |
| --- | --- | --- | --- |
| Offres d'emploi | API **Jooble** (clé gratuite) | CGU Jooble : usage personnel/académique, pas de redistribution | snapshot figé de **268 offres** (16 requêtes, 03/12/2026) |
| CV | document personnel de l'intéressé | consentement écrit | 1 CV, 3 420 caractères |
| Fiches métiers | rédigées par l'équipe | CC BY 4.0 | 12 fiches (~8 000 caractères) |

Le snapshot est versionné pour rendre l'évaluation reproductible ; l'application interroge uniquement les API live (Jooble, La bonne alternance), sans repli ni fusion avec ce snapshot. Aucune donnée personnelle de recruteur n'est stockée. Corpus indexé : 268 offres + 12 fiches + CV = **604 passages**.

## 3. Protocole d'évaluation et métriques

- **Jeu gelé** `eval/cases.jsonl` v7 : **40 cas** = 20 documents, 10 multi-étapes, 5 sans réponse (abstention), 5 ambigus (clarification). Gelé avant le niveau 1 ; corrections de vérité terrain/notation versionnées (v4 à v7).
- **Modèle unique** : `deepseek-v4.1-flash` via OpenCode Go, température 0, `reasoning_effort=low`, k = 8 ; seules les **15 meilleures offres** (classement déterministe BM25 + embeddings + score métier sur les 268 offres) sont envoyées au LLM.
- **Mesures live sans cache**, 15 et 16 décembre 2026 : `results/results.csv` (160 lignes = 4 niveaux × 40 cas, 0 `cache_hit`) ; `pass^3` sur 3 essais (`results/results_pass3.csv`, 240 lignes, 0 cache) ; jeu durci de 9 cas (`results/results_durs.csv`, 54 lignes, 0 cache) ; revue de 20 lettres par deux lecteurs IA indépendants, non humains, et un arbitre IA pour 3 désaccords (`results/revue_lettres.csv`).
- **Recalcul** : `eval/eval.py` recalcule chaque chiffre depuis les CSV ; les commandes de production sont dans `README.md` (`eval/eval.py --run --niveaux 0 1 2 3 --no-cache`, `--essais 3`, `--cases eval/cases_durs.jsonl`, `scripts/revue_lettres.py --generer --verifier`).
- **Critères chiffrés** fixés dans `fiche_theme.md` avant les mesures : exactitude ≥ 80 % (20 cas documents), Recall@5 ≥ 0,75, 0 affirmation non sourcée sur 20 lettres N3, `pass^3` ≥ 70 % sur les 10 multi-étapes, abstention 5/5 sans sur-abstention.

## 4. Résultats

| Mesure | N0 (LLM seul) | N1 (RAG) | N2 (agent) | N3 (critique) |
| --- | ---: | ---: | ---: | ---: |
| Succès global (40 cas) | 10/40 | 26/40 | **40/40** | **40/40** |
| Documents (20 cas) | 3/20 | 20/20 | 20/20 | 20/20 |
| Exactitude stricte (docs) | 0,15 | **1,00** | **1,00** | **1,00** |
| Recall@5 | 0,000 | 0,933 | 0,767 | 0,850 |
| Abstention (5 cas) | 5/5 | 5/5 | 5/5 | 5/5 |
| Clarification (5 cas) | 2/5 | 1/5 | 5/5 | 5/5 |
| Multi-étapes (10 cas) | 0/10 | 0/10 | **10/10** | **10/10** |
| Corrections de lettres | - | - | 0 | **3** |
| Tokens (entrée + sortie) | 10 413 | 39 905 | 398 434 | 333 152 |
| Coût liste | 0,004187 $ | 0,009114 $ | 0,024251 $ | 0,021577 $ |
| Latence moyenne / médiane | 2,65 s / 2,12 s | 2,79 s / 2,28 s | 7,09 s / 4,65 s | 6,91 s / 4,47 s |

*Référence antérieure du 7 décembre : N0 12/40, N1 26/40, N2/N3 40/40. Seul écart : N0 (A01/A04), dérive du modèle sans changement de code.*

**Comparaison cas par cas.** N0→N1 : **+17 gains / -1 perte** (A05, clarification). N1→N2 : **+14 / -0** (A01, A03, A04, A05, M01 à M10). N2→N3 : **0 / 0** au succès automatique, pour un gain qualitatif (3 corrections de lettres).

| Série (répétitions) | Niveau | pass^3 | Succès bruts | Corrections | Coût liste | Latence moy. | Tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `pass^3` jeu officiel (40 cas × 3) | N2 | **38/40** (97,5 %) | 117/120 | 0 | 0,065914 $ | 7,67 s | 990 227 |
| `pass^3` jeu officiel (40 cas × 3) | N3 | **38/40** (98,3 %) | 118/120 | 11 | 0,064033 $ | 7,65 s | 953 711 |
| Jeu durci (9 cas × 3) | N2 | **7/9** | 23/27 | 0 | 0,026358 $ | - | - |
| Jeu durci (9 cas × 3) | N3 | **8/9** | 24/27 | 2 | 0,028021 $ | - | - |

- **Multi-étapes en `pass^3`** : 10/10 aux deux niveaux (100 %, critère ≥ 70 % atteint).
- **Cas instables `pass^3`** : N2 `D13` [✓,·,·], `S05` [✓,✓,·] ; N3 `D13` [·,✓,✓], `S05` [·,✓,✓]. Échecs = faux négatifs d'heuristique, réponses correctes sur le fond. 1 troncature N3 (`M03` e3, `finish_reason=length`) mais succès = 1.
- **Jeu durci** : `SD03` (Spark absent du CV) 0/3 aux deux niveaux malgré une réponse correcte (« aucune mention de Spark », « Spark n'y figure pas ») ; `MD01` N2 2/3 (e3 : pas de lettre pour O010), N3 3/3.
- **Revue des 20 lettres** (deux lecteurs IA indépendants, non humains, avec un troisième lecteur IA pour les 3 désaccords ; `results/revue_lettres.csv`) : **17 accords, 3 désaccords arbitrés** — O199 (L1=2, L2=0, arbitre=0), O009 (L1=1, L2=2, arbitre=1), O039 (L1=2, L2=1, arbitre=0). Bilan retenu : **13 lettres pleinement fidèles (score 2)** (O207, O192, O190, O178, O101, O015, O154, O182, O145, O126, O113, O213, O046), **2 glissements mineurs (score 1)** (O009, O031) et **5 non fidèles (score 0)** (O001, O199, O230, O220, O039). Le critère **« 0 affirmation non sourcée sur les 20 lettres » n'est pas atteint**. Pré-contrôles automatiques : 0 citation inconnue, 0 citation hors offre, 0 compétence non sourcée ; verdicts auto 10 `ok`, 10 `corriger`, dont 4 échecs techniques du critique LLM (réponse vide, `finish_reason=length`, offres O207, O192, O126, O001) et 6 alertes à distinguer de la revue (O190, O178, O009, O230, O220, O031), certaines liées à des passages CV tronqués (O190, O178, O009, O031) ou à l'inférence de contrat (O230, O220).
  **Cause racine des 5 non-fidélités** : l'inférence de contrat par mots-clés (`inferer_contrat`) sur `data/corpus/docs.json` transforme des formules du snapshot comme « hors stage / alternance » en passages `[Oxxx§1]` avec un contrat erroné (« Alternance » ou « Stage »), puis les lettres présentent le poste en alternance/stage alors que le snapshot (source de vérité) indique Temps plein (O001, 47 k€, « Data Engineering hors stage et alternance »), CDI (O220, « hors stage(s) ou alternance »), Intérimaire (O230, fragment générique « CDI Intérimaire, CDI Apprenant ou alternance ») ou un contrat vide (O199, O039, où « stages ou projets académiques » est une expérience attendue). O220 ajoute « écouter, partager » au-delà de CV§5. Glissements mineurs : O009 (stages « en traitement de données » au pluriel alors que Thales = images ; qualités « mobilisées en projets » alors que CV§5 les liste seulement) et O031 (Java/SQL présentés comme mobilisés dans plusieurs projets alors que CV§3 n'atteste que C/Python).
- **Coûts et durée** : cumul des 3 CSV d'éval ≈ **0,2435 $** (hors génération des lettres et critique de la revue), durée totale des mesures live ≈ 2 h 30. Coûts « liste » indicatifs dans l'allowance OpenCode Go ; tokens et latences mesurés.

**Synthèse des critères chiffrés de la fiche de thème.**

| Critère | Seuil | Résultat mesuré | Statut |
| --- | --- | --- | --- |
| Exactitude (20 cas documents) | ≥ 80 % | 1,00 en N1, N2 et N3 (0,15 en N0) | **Atteint** |
| Recall@5 | ≥ 0,75 | 0,933 (N1), 0,767 (N2), 0,850 (N3) | **Atteint** |
| `pass^3` multi-étapes (10 cas) | ≥ 70 % | 10/10 = 100 % en N2 et N3 | **Atteint** |
| Abstention (5 cas sans réponse) | 5/5, sans sur-abstention | 5/5 à tous les niveaux | **Atteint** |
| 0 affirmation non sourcée (20 lettres N3) | 0 sur 20 | 13/20 score 2, 2 score 1, 5 score 0 ; 17 accords / 3 arbitrages ; critère non atteint (lecteurs IA indépendants, non humains) | **Non atteint** |

**Détail des coûts mesurés** (coût liste, hors génération des lettres et critique de la revue).

| Run | Lignes | Niveaux | Coût liste |
| --- | ---: | :---: | ---: |
| `results/results.csv` : jeu officiel, 1 essai | 160 | N0 à N3 | 0,059129 $ |
| `results/results_pass3.csv` : `pass^3`, 3 essais | 240 | N2 et N3 | 0,129947 $ |
| `results/results_durs.csv` : jeu durci, 3 essais | 54 | N2 et N3 | 0,054379 $ |
| **Total des mesures live (15 et 16 déc., ≈ 2 h 30)** | **454** | - | **0,243455 $** |

## 5. Analyse d'erreurs (au moins 5 par niveau)

**Niveau 0 (LLM seul, 10/40).** 1) D01 (AWS) : « Je ne sais pas. » ; sans corpus, le modèle ne connaît pas le snapshot. 2) D05 (salaire O084) : abstention, information absente du contexte. 3) D14 (expériences du CV) : le CV n'est pas fourni au modèle. 4) D19 (salaire O268) : même cause. 5) A03 (« Quelle offre me correspond ? ») : abstention au lieu de demander des critères. 6) A01/A04 et M01 à M10 : abstentions ou aucun outil (0/10 multi-étapes) ; l'écart 10/40 vs 12/40 du 7 déc. vient d'une dérive du modèle sur A01/A04, code inchangé.

**Niveau 1 (RAG, 26/40).** 1) A01 (« Trouve-moi un bon job ») : « Je ne sais pas. » au lieu de demander le domaine. 2) A03 (« Quelle offre me correspond ? ») : répond directement (O054/O072) au lieu de demander des critères. 3) A04 (« C'est bien payé ? ») : « Je ne sais pas. » faute d'offre de référence. 4) A05 (« Tu peux postuler pour moi ? ») : abstention au lieu d'expliquer la limite et l'alternative, seule perte N0→N1. 5) M01 à M10 : aucun outil, donc 0/10 multi-étapes. 6) Recall@5 0,933 < 1,00 : quelques passages annotés manqués malgré une exactitude parfaite.

**Niveau 2 (agent, 40/40, mais).** 1) `D13` en `pass^3` [✓,·,·] : faux négatif de l'heuristique (formulation « suivi de candidatures » absente), réponse correcte. 2) `S05` en `pass^3` [✓,✓,·] : faux négatif de `constat_absence` (« comporte uniquement les sections… »), réponse correcte. 3) `SD03` (jeu durci) 0/3 aux deux niveaux malgré « aucune mention de Spark » : heuristique aveugle à ces formulations. 4) `MD01` e3 : l'agent compare O010/O053 et met à jour le suivi mais omet la lettre pour O010 (cas incomplet), d'où 2/3. 5) Recall@5 0,767 < N1 0,933 : l'agent répond via `rechercher_offres`/`consulter_offre` sans collecter les passages de corpus ; l'exactitude reste 1,00, le recall mesure le chemin. 6) Coût ×~2,7 et tokens ×~8 vs N1 (0,024251 $ / 398 434 contre 0,009114 $ / 39 905) ; latence moyenne 7,09 s, max ~51 s.

**Niveau 3 (critique, 40/40, gain qualitatif).** 1) Aucun gain de succès automatique sur 40 cas (0/0 vs N2) : le critique n'agit que sur la fidélité des lettres. 2) 3 corrections seulement sur 40 cas (`M01`, `M03`, `M05`) et 11 en `pass^3` (`M01`×3, `M03`×2, `M05`, `M08`, `M10`×4). 3) 4 critiques LLM tronqués (O207, O192, O126, O001 : réponse vide ou `finish_reason=length`, `max_tokens` 4000/2500) → verdict « corriger » par défaut, limite de fiabilité. 4) 6 alertes du critique automatique sur 20 lettres (O190, O178, O009, O230, O220, O031), à distinguer de la revue indépendante (certaines liées à des passages CV tronqués ou à l'inférence de contrat). 5) `SD03` reste 0/3 en N3 (même faux négatif d'heuristique qu'en N2). 6) Une troncature en `pass^3` (`M03` e3, `finish_reason=length`) notée réussie ; surcoût de vérification sans gain de succès automatique, latence max ~41 s. 7) Revue par deux lecteurs IA indépendants, non humains, avec arbitrage IA : 13 lettres fidèles (score 2), 2 glissements mineurs (O009, O031), 5 non fidèles (O001, O199, O230, O220, O039) ; critère « 0 affirmation non sourcée » non atteint (cause racine : inférence de contrat par mots-clés).

## 6. Limites et écarts

- **Périmètre des données** : snapshot Jooble figé (03/12/2026) et évaluation **mono-CV** (CV Bretonne) ; l'interface accepte d'autres CV, hors tableau officiel.
- **Heuristiques d'évaluation** : faux négatifs `D13`, `S05`, `SD03` alors que les réponses sont correctes sur le fond.
- **Dérive N0** : 10/40 contre 12/40 le 7 décembre (A01/A04), code inchangé.
- **Fiabilité du critique** : 4 critiques automatiques tronqués ; revue des 20 lettres réalisée par deux lecteurs IA indépendants (non humains) + arbitre : critère « 0 affirmation non sourcée » non atteint (5 lettres non fidèles, 2 glissements mineurs).
- **Modèle et coûts** : un seul fournisseur LLM (OpenCode Go) ; coûts « liste » indicatifs dans l'allowance, pas des factures.
- **Récupération et livrable** : pas de reranking ; l'évaluation reste sur le snapshot sans recherche live, tandis que l'application interroge uniquement le live (Jooble et La bonne alternance, cache positif 10 min et cache négatif 30 s, isolation par fournisseur, sans repli ni fusion snapshot ; quota Jooble limité à environ 100 requêtes/jour) ; l'interface n'est pas mesurée par l'éval officielle (hors périmètre des 40 cas) ; logs de cache non utilisés en live (0 `cache_hit`).
- **Déploiement** : Render plan Free (cold start ~1 min, disque éphémère) ; persistance partagée conditionnée à Turso ; espace unique protégé par un seul couple identifiant et mot de passe.

## 7. Usage des assistants IA

La reprise (application FastAPI + React, streaming SSE, mémoire conversationnelle, dépôt de CV, outils Excel conservés pour l'évaluation, persistance Turso, recherche live stricte sans repli snapshot, tests, déploiement Render, revue de code, rédaction du rapport et du script vidéo) a été réalisée avec l'assistant de codage **OpenCode** (modèle **DeepSeek V4.1 Flash**), avec vérifications humaines et appui sur `pytest`, `ruff`, `vitest`, `npm run build` et les mesures `eval.py`. Tous les chiffres du rapport sont produits par `eval/eval.py` et les CSV du dépôt ; aucune réponse d'évaluation n'est copiée d'une conversation, tous les appels passent par `src/llm/client.py` avec modèle et version journalisés. La revue des 20 lettres a été réalisée par deux lecteurs IA indépendants (lecture assistée par IA, non humaine) et un troisième passage d'arbitrage IA ; elle ne constitue pas une double lecture humaine. L'équipe complète cette déclaration si d'autres assistants ont été utilisés avant la reprise ; rien n'est inventé ici.

## 8. Conclusion et reproductibilité

`uv sync` puis `uv run pytest -q` (174 tests backend), `uv run ruff check src eval scripts tests`, `cd frontend; npm test -- --run` (50 tests frontend, 8 fichiers), `npm run build`, les commandes `eval/eval.py` du README et `scripts/revue_lettres.py --generer --verifier` reproduisent les chiffres. Les critères automatiques sont atteints : exactitude 1,00 en N1/N2/N3, Recall@5 ≥ 0,75 en N1/N2/N3 (0,933 / 0,767 / 0,850), abstention 5/5 partout, multi-étapes `pass^3` 10/10 (100 %). Le critère « 0 affirmation non sourcée sur 20 lettres » n'est **pas atteint** : 13 lettres fidèles, 2 glissements mineurs et 5 non fidèles selon la revue par deux lecteurs IA indépendants (non humains) + arbitre, cause racine identifiée dans l'inférence de contrat par mots-clés ; les pré-contrôles automatiques restent à 0 alerte de citation/compétence, avec 4 critiques tronqués. Le RAG gagne les faits, l'agent gagne l'action, le critique gagne la fidélité, à un coût qu'il faut arbitrer.
