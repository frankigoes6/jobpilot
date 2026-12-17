# JobPilot : assistant de candidature sourcé et mesuré

**Équipe** : Denis Vautrin, Mathis Bretonne, Frank Braud, Ing5, ECE Paris, parcours Texte · **Projet** : « IA générative · DATA&IA App », 17 décembre 2026
**Dépôt** : https://github.com/frankigoes6/jobpilot
**Démo** : https://jobpilot-m0h0.onrender.com · identifiant `jury` · mot de passe `5WT_g7a_FzMkyzui3BXcc2NS` · cold start ~1 min (Render Free)

> **Définitions**
> - **LLM** : modèle de langue génératif ; ici `deepseek-v4.1-flash` seul.
> - **RAG** : répond à partir de passages retrouvés et cités.
> - **BM25** : score lexical requête / passage.
> - **Embeddings** : vecteurs denses, proximité sémantique.
> - **RRF** : fusion des classements par rang.
> - **Agent outillé** : LLM qui appelle des outils en boucle.
> - **Critique** : second passage LLM qui vérifie (2 max).
> - **Hallucination** : affirmation non soutenue par les sources.
> - **Abstention** : « je ne sais pas » sans source pertinente.
> - **pass^3** : cas réussi aux 3 essais.
> - **Recall@5** : passages annotés retrouvés dans le top 5.
> - **Snapshot** : copie figée des 268 offres (03/12/2026).
> - **ATS** : logiciel de tri de CV.

## 1. Problème et utilisateur

Étudiant (data & IA) en recherche de stage/alternance : offres adaptées, lettre **sourcée**, CV **ATS**, suivi sans tableur. Objet : la **mesure** — 4 niveaux, 40 cas gelés, un changement à la fois.

- **N0 (LLM seul)** : référence, sans documents ni outils.
- **N1 (RAG)** : BM25 + embeddings + RRF maison, 604 passages, citations `[O###§n]` / `[F##§n]` / `[CV§n]`, abstention.
- **N2 (agent outillé)** : boucle maison sans LangChain/LangGraph, 9 outils (`rechercher_offres`, `rechercher_corpus`, `consulter_offre`, `scorer_matching`, `rediger_lettre`, `verifier_lettre`, `adapter_cv`, `lire_suivi`, `mettre_a_jour_suivi`), confirmation obligatoire avant écriture Excel.
- **N3 (agent critique)** : critique + autocorrection anti-hallucination (2 itérations max).

| Interface | Faits |
|---|---|
| Frontend / Backend | FastAPI + React 19 / TS / Vite / assistant-ui, sur Render. |
| Streaming | SSE token par token N0–N3, étapes d'outils, sources, artefacts, coût/tokens ; pastilles `Oxxx` ; cookie de session. |
| Conversations / CV | sidebar multi-conversations ; CV glissé-déposé (PDF, DOCX, TXT, MD), sans écraser `data/cv/cv.md` ; Turso sinon SQLite `out/ui_state/jobpilot.db` + repli navigateur. |
| Live strict | Jooble + La bonne alternance ; cache +10 min / -30 s (type d'erreur réel) ; isolation fournisseur ; codes > O268 (O269+) ; erreurs FR sans clé ; aucun repli/fusion snapshot ; éval/CLI `repli_snapshot=True`. |
| Excel | backend/CLI seul (M01, M04, M09, M10, MD01, MD02) ; l'UI ne l'expose plus. |
| Qualité | 174 tests backend, 50 frontend (8 fichiers), `ruff`, build Vite ; retirés `adzuna`, `typer`/`shellingham`, helpers, health checks. |

## 2. Données et licences

| Donnée | Source | Licence / conditions | Taille |
|---|---|---|---|
| Offres | Jooble (clé gratuite) | CGU : perso./académique, pas de redistribution | snapshot 268 offres (16 requêtes, 03/12/2026) |
| CV | personnel | consentement écrit | 1 CV, 3 420 caractères |
| Fiches métiers | équipe | CC BY 4.0 | 12 fiches (~8 000 caractères) |

Snapshot pour l'éval ; live seul en app. 0 donnée recruteur. Corpus : **604 passages**.

## 3. Protocole d'évaluation et métriques

- **Jeu gelé** `eval/cases.jsonl` v7 : **40 cas** = 20 documents, 10 multi-étapes, 5 abstention, 5 clarification ; gelé avant N1, corrections v4 à v7.
- **Modèle unique** : `deepseek-v4.1-flash` via OpenCode Go, température 0, `reasoning_effort=low`, k = 8 ; **15 meilleures offres** (BM25 + embeddings + score métier sur 268) envoyées au LLM.
- **Mesures live sans cache**, 15–16 déc. 2026 : `results.csv` 160 lignes, `results_pass3.csv` 240, `results_durs.csv` 54, tous 0 `cache_hit` ; revue 20 lettres : 2 lecteurs IA indépendants non humains + arbitre IA (3 désaccords).
- **Recalcul** : `eval/eval.py` produit chaque chiffre ; commandes README : `--run --niveaux 0 1 2 3 --no-cache`, `--essais 3`, `--cases eval/cases_durs.jsonl`, `scripts/revue_lettres.py --generer --verifier`.
- **Critères chiffrés** (`fiche_theme.md`) : exactitude ≥ 80 % (20 docs), Recall@5 ≥ 0,75, 0 affirmation non sourcée sur 20 lettres N3, `pass^3` ≥ 70 % (10 multi-étapes), abstention 5/5 sans sur-abstention.

## 4. Résultats

**Chiffres clés** : succès global 10 → 26 → 40 → 40 /40 · exactitude 1,00 en N1/N2/N3 (0,15 N0) · pass^3 38/40 N2 et 38/40 N3 (95 %) · succès par essai 117/120 (97,5 %) et 118/120 (98,3 %) · 0,2435 $ sur 3 CSV live, 454 lignes, ≈ 2 h 30.

| Mesure | N0 (LLM seul) | N1 (RAG) | N2 (agent) | N3 (critique) |
|---|---:|---:|---:|---:|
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
| Latence moyenne / médiane | 2,65 / 2,12 s | 2,79 / 2,28 s | 7,09 / 4,65 s | 6,91 / 4,47 s |

*Référence 7 déc. : N0 12/40 (vs 10/40) sur A01/A04 — dérive du modèle, code inchangé.*

**Cas par cas.** N0→N1 : **+17 / -1** (A05, clarification). N1→N2 : **+14 / -0** (A01, A03, A04, A05, M01–M10). N2→N3 : **0 / 0** au succès auto, 3 corrections de lettres (gain qualitatif).

| Série (répétitions) | Niveau | pass^3 | Succès bruts | Corrections | Coût liste | Latence moy. | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| `pass^3` officiel (40 × 3) | N2 | **38/40** (95 %) | 117/120 | 0 | 0,065914 $ | 7,67 s | 990 227 |
| `pass^3` officiel (40 × 3) | N3 | **38/40** (95 %) | 118/120 | 11 | 0,064033 $ | 7,65 s | 953 711 |
| Jeu durci (9 × 3) | N2 | **7/9** | 23/27 | 0 | 0,026358 $ | - | - |
| Jeu durci (9 × 3) | N3 | **8/9** | 24/27 | 2 | 0,028021 $ | - | - |

- **Multi-étapes pass^3** : 10/10 aux 2 niveaux (100 %, ≥ 70 %).
- **Instables** : N2 D13 [✓,·,·], S05 [✓,✓,·] ; N3 D13 [·,✓,✓], S05 [·,✓,✓] — faux négatifs heuristique ; troncature N3 M03 e3 (`finish_reason=length`), succès = 1.
- **Durci** : SD03 0/3 aux 2 niveaux, réponse correcte (« aucune mention de Spark », « Spark n'y figure pas ») ; MD01 N2 2/3 (e3 sans lettre O010), N3 3/3.
- **Revue 20 lettres** : 17 accords ; 3 arbitrages : O199 2/0→0, O009 1/2→1, O039 2/1→0. Score 2 (13) : O207, O192, O190, O178, O101, O015, O154, O182, O145, O126, O113, O213, O046. Score 1 : O009, O031. Score 0 : O001, O199, O230, O220, O039. **Critère non atteint.**
- **Auto** : 0 citation inconnue, 0 hors offre, 0 compétence non sourcée ; 10 `ok` / 10 `corriger` : 4 critiques tronqués (O207, O192, O126, O001 ; réponse vide / `finish_reason=length`, `max_tokens` 4000/2500) + 6 alertes (O190, O178, O009, O230, O220, O031).
- **Cause racine** : `inferer_contrat` (`docs.json`) lit « hors stage / alternance » comme contrat : O001 Temps plein 47 k€ (« Data Engineering hors stage et alternance »), O220 CDI (« hors stage(s) ou alternance »), O230 Intérimaire (« CDI Intérimaire, CDI Apprenant ou alternance »), O199/O039 contrat vide (« stages ou projets académiques » attendu). O220 ajoute « écouter, partager » hors CV§5 ; O009 « en traitement de données » (Thales = images) et qualités « mobilisées en projets » (CV§5 les liste) ; O031 Java/SQL (CV§3 : C/Python).
- **Coûts** : 3 CSV ≈ **0,2435 $** (hors lettres/critique revue), ≈ 2 h 30 ; coûts liste indicatifs allowance OpenCode Go ; tokens/latences mesurés.

### Synthèse des critères chiffrés (fiche de thème)

| Critère | Seuil | Résultat | Statut |
|---|---|---|---|
| Exactitude (20 docs) | ≥ 80 % | 1,00 en N1, N2, N3 (0,15 N0) | **Atteint** |
| Recall@5 | ≥ 0,75 | 0,933 (N1), 0,767 (N2), 0,850 (N3) | **Atteint** |
| `pass^3` multi-étapes (10 cas) | ≥ 70 % | 10/10 = 100 % en N2 et N3 | **Atteint** |
| Abstention (5 cas) | 5/5 sans sur-abstention | 5/5 à tous les niveaux | **Atteint** |
| 0 affirmation non sourcée (20 lettres N3) | 0 sur 20 | 13 score 2, 2 score 1, 5 score 0 ; 17 accords / 3 arbitrages ; lecteurs IA non humains | **Non atteint** |

### Détail des coûts mesurés (coût liste, hors lettres et critique revue)

| Run | Lignes | Niveaux | Coût liste |
|---|---:|---:|---:|
| `results/results.csv` — officiel, 1 essai | 160 | N0 à N3 | 0,059129 $ |
| `results/results_pass3.csv` — pass^3, 3 essais | 240 | N2, N3 | 0,129947 $ |
| `results/results_durs.csv` — durci, 3 essais | 54 | N2, N3 | 0,054379 $ |
| **Total live (15–16 déc., ≈ 2 h 30)** | 454 | - | **0,243455 $** |

## 5. Analyse d'erreurs (au moins 5 par niveau)

**Niveau 0 — LLM seul, 10/40**

1. D01 (AWS) : « Je ne sais pas. » (pas de corpus).
2. D05 (O084), D19 (O268) : abstention salaire.
3. D14 (CV) : CV non fourni.
4. A03 : abstention, pas de question critères.
5. A01/A04, M01–M10 : 0/10 ; 10/40 vs 12/40 (7 déc.) = dérive.

**Niveau 1 — RAG, 26/40**

1. A01 : « Je ne sais pas. » (domaine non demandé).
2. A03 : répond (O054/O072) sans demander de critères.
3. A04 : « Je ne sais pas. » (pas d'offre de référence).
4. A05 : abstention au lieu de limite + alternative ; seule perte N0→N1.
5. M01–M10 : 0/10 (aucun outil).
6. Recall@5 0,933 < 1,00 ; exactitude 1,00.

**Niveau 2 — agent, 40/40, mais**

1. D13 [✓,·,·], S05 [✓,✓,·] : faux négatifs heuristique / `constat_absence`.
2. SD03 0/3 (réponse correcte).
3. MD01 e3 : lettre O010 omise → 2/3.
4. Recall@5 0,767 < N1 0,933 (sans passages) ; exactitude 1,00.
5. Coût ×~2,7, tokens ×~8 vs N1 (0,024251 $ / 398 434 vs 0,009114 $ / 39 905) ; latence 7,09 s, max ~51 s.

**Niveau 3 — critique, 40/40, gain qualitatif**

1. Gain fidélité, 0/0 auto (0 gain auto) ; 3 corrections/40 (M01, M03, M05) ; pass^3 : 11 (M01×3, M03×2, M05, M08, M10×4).
2. 4 critiques tronqués (O207, O192, O126, O001 ; `max_tokens` 4000/2500, réponse vide / `finish_reason=length`) → « corriger ».
3. 6 alertes auto (O190, O178, O009, O230, O220, O031), ≠ revue.
4. SD03 0/3 (comme N2).
5. Troncature M03 e3 (`finish_reason=length`) notée réussie ; latence max ~41 s.
6. Revue : 13 score 2, 2 score 1, 5 score 0 ; critère non atteint (cause `inferer_contrat`).

## 6. Limites et écarts

- **Données** : snapshot Jooble 03/12/2026 ; éval mono-CV ; UI : autres CV (hors éval).
- **Heuristiques** : faux négatifs D13, S05, SD03.
- **Dérive N0** : 10/40 vs 12/40 (7 déc., A01/A04), code inchangé.
- **Critique** : 4 troncatures ; revue IA non humaine + arbitre → critère non atteint.
- **Modèle / coûts** : 1 fournisseur (OpenCode Go) ; coûts liste indicatifs, pas des factures.
- **Récupération / livrable** : pas de reranking ; éval snapshot sans live ; app live only (Jooble + LBA, caches 10 min / 30 s, isolation, sans repli ni fusion ; quota ~100 req/jour) ; 0 `cache_hit`.
- **Déploiement** : Render Free (cold start ~1 min, disque éphémère) ; Turso si configuré ; 1 seul couple identifiant / mot de passe.

## 7. Usage des assistants IA

- **Périmètre** : codage (backend, frontend, scripts, tests) et rédaction (README, rapport, script vidéo).
- **Traçabilité** : chiffres via `eval/eval.py` + CSV ; 0 copier-coller de conversation ; appels via `src/llm/client.py` (modèle/version journalisés).
- **Revue 20 lettres** : 2 lecteurs IA indépendants non humains + arbitre IA, pas de double lecture humaine.

## 8. Conclusion et reproductibilité

- **Commandes** : `uv sync` ; `uv run pytest -q` (174 backend) ; `uv run ruff check src eval scripts tests` ; `cd frontend; npm test -- --run` (50 frontend, 8 fichiers) ; `npm run build` (README : eval, revue).
- **Atteints** : exactitude 1,00 N1–N3 ; Recall@5 0,933/0,767/0,850 ; abstention 5/5 ; pass^3 10/10.
- **Non atteint** : 0 affirmation non sourcée (13 fidèles, 2 mineurs, 5 non fidèles ; revue IA + arbitre) ; cause `inferer_contrat` ; 0 alerte pré-contrôle ; 4 critiques tronqués.
- **Synthèse** : le RAG gagne les faits, l'agent l'action, le critique la fidélité — à un coût à arbitrer.
