# JobPilot : assistant de candidature sourcé et mesuré

**Équipe** : Denis Vautrin, Mathis Bretonne, Frank Braud, Ing5, ECE Paris, parcours Texte. **Projet** : « IA générative · DATA&IA App », 17 décembre 2026.

**Dépôt** : https://github.com/frankigoes6/jobpilot

**Démo** : https://jobpilot-m0h0.onrender.com (identifiant `jury`, mot de passe `5WT_g7a_FzMkyzui3BXcc2NS`). Le service est hébergé sur Render Free, avec un démarrage à froid (cold start) d'environ 1 min.

> **Définitions**
>
> - **LLM** : modèle de langue génératif ; dans ce projet, seul `deepseek-v4.1-flash` est utilisé.
> - **RAG** : approche qui répond à partir de passages retrouvés et cités.
> - **BM25** : score lexical entre une requête et un passage.
> - **Embeddings** : vecteurs denses utilisés pour mesurer la proximité sémantique.
> - **RRF** : méthode de fusion des classements fondée sur le rang.
> - **Agent outillé** : LLM qui appelle des outils en boucle.
> - **Critique** : second passage du LLM qui vérifie la réponse, deux fois au maximum.
> - **Hallucination** : affirmation qui n'est pas soutenue par les sources.
> - **Abstention** : réponse « je ne sais pas » lorsqu'aucune source pertinente n'est disponible.
> - **pass^3** : cas réussi aux 3 essais indépendants.
> - **Recall@5** : part des passages annotés retrouvés dans le top 5.
> - **Snapshot** : copie figée des 268 offres (03/12/2026).
> - **ATS** : logiciel de tri de CV ; ici, la version du CV adaptée à l'offre.

## 1. Problème et utilisateur

Le projet s'adresse à un étudiant en data & IA en recherche de stage ou d'alternance. Il vise à lui fournir des offres adaptées, une lettre **sourcée**, un CV **ATS** et un suivi sans tableur. L'objet du rapport est la **mesure** : quatre niveaux sont comparés sur 40 cas gelés, avec un seul changement à la fois entre chaque niveau.

- **N0 (LLM seul)** : niveau de référence, sans documents ni outils.
- **N1 (RAG)** : combine BM25, les embeddings et une fusion RRF maison sur 604 passages ; les réponses citent leurs sources avec les formats `[O###§n]`, `[F##§n]` et `[CV§n]`, et le système peut s'abstenir.
- **N2 (agent outillé)** : boucle d'agent maison, sans LangChain ni LangGraph, équipée de 9 outils (`rechercher_offres`, `rechercher_corpus`, `consulter_offre`, `scorer_matching`, `rediger_lettre`, `verifier_lettre`, `adapter_cv`, `lire_suivi`, `mettre_a_jour_suivi`). Une confirmation est obligatoire avant toute écriture Excel.
- **N3 (agent critique)** : ajoute une critique et une autocorrection anti-hallucination, avec 2 itérations maximum.

| Interface | Description |
|---|---|
| Frontend / Backend | Le frontend et le backend reposent sur FastAPI et React 19 avec TypeScript, Vite et assistant-ui ; l'ensemble est déployé sur Render. |
| Streaming | Les réponses sont diffusées en SSE token par token pour N0 à N3, avec les étapes d'outils, les sources, les artefacts et le coût en tokens ; l'interface affiche des pastilles `Oxxx` et utilise un cookie de session. |
| Conversations / CV | La barre latérale gère plusieurs conversations. Un CV peut être glissé-déposé (PDF, DOCX, TXT ou MD) sans écraser `data/cv/cv.md`. La persistance utilise Turso s'il est disponible, sinon SQLite dans `out/ui_state/jobpilot.db`, avec un repli navigateur. |
| Live strict | Les offres proviennent de Jooble et de La bonne alternance. Le cache applique +10 min / -30 s (type d'erreur réel). Chaque fournisseur est isolé, les codes au-delà de O268 (O269+) sont gérés, les erreurs sont en français même sans clé, et aucun repli ni fusion avec le snapshot n'est autorisé. L'évaluation et la CLI utilisent `repli_snapshot=True`. |
| Excel | L'écriture Excel reste réservée au backend et à la CLI (M01, M04, M09, M10, MD01, MD02) ; l'interface ne l'expose plus. |
| Qualité | La suite compte 174 tests backend et 50 tests frontend répartis dans 8 fichiers, avec `ruff` et le build Vite. Les éléments retirés sont `adzuna`, `typer`/`shellingham`, les helpers et les health checks. |

## 2. Données et licences

| Donnée | Source | Licence / conditions | Taille |
|---|---|---|---|
| Offres | Jooble (clé gratuite) | CGU : usage personnel ou académique, pas de redistribution | snapshot 268 offres (16 requêtes, 03/12/2026) |
| CV | personnel | consentement écrit | 1 CV, 3 420 caractères |
| Fiches métiers | équipe | CC BY 4.0 | 12 fiches (~8 000 caractères) |

Le snapshot sert uniquement à l'évaluation, tandis que l'application fonctionne seulement en live. Le projet ne contient aucune donnée de recruteur. Le corpus compte **604 passages**.

## 3. Protocole d'évaluation et métriques

- **Jeu gelé.** Le fichier `eval/cases.jsonl` (version v7) contient **40 cas** : 20 documents, 10 multi-étapes, 5 abstentions et 5 clarifications. Il a été gelé avant N1, avec des corrections de la v4 à la v7.
- **Modèle unique.** Tous les niveaux utilisent `deepseek-v4.1-flash` via OpenCode Go, avec une température de 0, `reasoning_effort=low` et k = 8. Les **15 meilleures offres** (BM25, embeddings et score métier sur les 268 offres) sont envoyées au LLM.
- **Mesures live sans cache.** Les mesures ont été réalisées les 15 et 16 décembre 2026 : `results.csv` compte 160 lignes, `results_pass3.csv` 240 lignes et `results_durs.csv` 54 lignes, tous avec 0 `cache_hit`. La revue des 20 lettres a mobilisé 2 lecteurs IA indépendants non humains et un arbitre IA, avec 3 désaccords.
- **Recalcul.** `eval/eval.py` produit chaque chiffre. Les commandes du README sont `--run --niveaux 0 1 2 3 --no-cache`, `--essais 3`, `--cases eval/cases_durs.jsonl` et `scripts/revue_lettres.py --generer --verifier`.
- **Critères chiffrés** (`fiche_theme.md`). Le projet exige une exactitude ≥ 80 % sur 20 documents, un Recall@5 ≥ 0,75, 0 affirmation non sourcée sur 20 lettres N3, un `pass^3` ≥ 70 % sur 10 multi-étapes et une abstention de 5/5 sans sur-abstention.

## 4. Résultats

**Chiffres clés.** Le succès global progresse de 10 à 26, puis à 40 et 40 sur 40 cas. L'exactitude atteint 1,00 en N1, N2 et N3 (0,15 en N0). Le pass^3 vaut 38/40 en N2 et 38/40 en N3 (95 %), avec un succès par essai de 117/120 (97,5 %) et 118/120 (98,3 %). Le coût total des 3 CSV live est de 0,2435 $ pour 454 lignes, soit environ 2 h 30.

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

*Référence du 7 décembre : N0 obtient 12/40 (contre 10/40), sur A01 et A04 ; il s'agit d'une dérive du modèle, le code est inchangé.*

**Cas par cas.** De N0 à N1, le bilan est de **+17 / -1** (perte sur A05, clarification). De N1 à N2, il est de **+14 / -0** (A01, A03, A04, A05, M01 à M10). De N2 à N3, il est de **0 / 0** au succès automatique, avec 3 corrections de lettres qui constituent un gain qualitatif.

| Série (répétitions) | Niveau | pass^3 | Succès bruts | Corrections | Coût liste | Latence moy. | Tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| `pass^3` officiel (40 × 3) | N2 | **38/40** (95 %) | 117/120 | 0 | 0,065914 $ | 7,67 s | 990 227 |
| `pass^3` officiel (40 × 3) | N3 | **38/40** (95 %) | 118/120 | 11 | 0,064033 $ | 7,65 s | 953 711 |
| Jeu durci (9 × 3) | N2 | **7/9** | 23/27 | 0 | 0,026358 $ | - | - |
| Jeu durci (9 × 3) | N3 | **8/9** | 24/27 | 2 | 0,028021 $ | - | - |

- **Multi-étapes pass^3** : le score est de 10/10 aux 2 niveaux (100 %, au-dessus du seuil de 70 %).
- **Instabilité** : N2 échoue sur D13 [✓,·,·] et S05 [✓,✓,·], tandis que N3 échoue sur D13 [·,✓,✓] et S05 [·,✓,✓] ; ce sont des faux négatifs de l'heuristique. La troncature N3 sur M03 e3 (`finish_reason=length`) est comptée comme un succès = 1.
- **Jeu durci** : SD03 obtient 0/3 aux 2 niveaux alors que la réponse est correcte (« aucune mention de Spark », « Spark n'y figure pas »). MD01 obtient 2/3 en N2 (e3 sans lettre O010) et 3/3 en N3.
- **Revue des 20 lettres** : 17 accords et 3 arbitrages : O199 passe de 2/0 à 0, O009 de 1/2 à 1 et O039 de 2/1 à 0. Le score 2 concerne 13 lettres (O207, O192, O190, O178, O101, O015, O154, O182, O145, O126, O113, O213, O046), le score 1 en concerne 2 (O009, O031) et le score 0 en concerne 5 (O001, O199, O230, O220, O039). **Le critère n'est pas atteint.**
- **Auto** : le contrôle ne relève 0 citation inconnue, 0 hors offre et 0 compétence non sourcée. Les 20 lettres se répartissent en 10 `ok` et 10 `corriger` : 4 critiques tronqués (O207, O192, O126, O001 ; réponse vide / `finish_reason=length`, `max_tokens` 4000/2500) et 6 alertes (O190, O178, O009, O230, O220, O031).
- **Cause racine** : `inferer_contrat` (`docs.json`) lit « hors stage / alternance » comme un contrat. O001 est Temps plein 47 k€ (« Data Engineering hors stage et alternance »), O220 est CDI (« hors stage(s) ou alternance »), O230 est Intérimaire (« CDI Intérimaire, CDI Apprenant ou alternance »), et O199/O039 ont un contrat vide alors que « stages ou projets académiques » était attendu. O220 ajoute « écouter, partager » hors CV§5 ; O009 ajoute « en traitement de données » (Thales = images) et des qualités « mobilisées en projets » alors que CV§5 les liste ; O031 ajoute Java/SQL alors que CV§3 indique C/Python.
- **Coûts** : les 3 CSV coûtent environ **0,2435 $** (hors lettres et critique de revue), pour environ 2 h 30. Les coûts liste sont indicatifs (allowance OpenCode Go) ; les tokens et les latences sont mesurés.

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
| `results/results.csv` (officiel, 1 essai) | 160 | N0 à N3 | 0,059129 $ |
| `results/results_pass3.csv` (pass^3, 3 essais) | 240 | N2, N3 | 0,129947 $ |
| `results/results_durs.csv` (durci, 3 essais) | 54 | N2, N3 | 0,054379 $ |
| **Total live (15–16 déc., ≈ 2 h 30)** | 454 | - | **0,243455 $** |

## 5. Analyse d'erreurs (au moins 5 par niveau)

### Niveau 0 (LLM seul, 10/40)

1. D01 (AWS) répond « Je ne sais pas. » faute de corpus.
2. D05 (O084) et D19 (O268) s'abstiennent sur le salaire.
3. D14 (CV) échoue car le CV n'est pas fourni.
4. A03 s'abstient, faute de question sur les critères.
5. A01/A04 et M01 à M10 obtiennent 0/10 ; le score de 10/40 contre 12/40 le 7 décembre s'explique par une dérive du modèle.

### Niveau 1 (RAG, 26/40)

1. A01 répond « Je ne sais pas. » car le domaine n'est pas demandé.
2. A03 répond (O054/O072) sans demander les critères.
3. A04 répond « Je ne sais pas. » faute d'offre de référence.
4. A05 s'abstient au lieu de donner une limite et une alternative ; c'est la seule perte de N0 à N1.
5. M01 à M10 obtiennent 0/10, faute d'outil.
6. Le Recall@5 de 0,933 reste inférieur à 1,00, tandis que l'exactitude atteint 1,00.

### Niveau 2 (agent, 40/40, mais)

1. D13 [✓,·,·] et S05 [✓,✓,·] sont des faux négatifs de l'heuristique ou de `constat_absence`.
2. SD03 obtient 0/3 alors que la réponse est correcte.
3. MD01 e3 omet la lettre O010, ce qui donne 2/3.
4. Le Recall@5 de 0,767 est inférieur à celui de N1 (0,933), car aucun passage n'est fourni ; l'exactitude reste à 1,00.
5. Le coût est multiplié par environ 2,7 et les tokens par environ 8 par rapport à N1 (0,024251 $ / 398 434 contre 0,009114 $ / 39 905) ; la latence atteint 7,09 s en moyenne, avec un maximum d'environ 51 s.

### Niveau 3 (critique, 40/40, gain qualitatif)

1. Le gain porte sur la fidélité : 0/0 au contrôle automatique (0 gain automatique), 3 corrections sur 40 (M01, M03, M05), et le pass^3 enregistre 11 cas (M01×3, M03×2, M05, M08, M10×4).
2. 4 critiques sont tronqués (O207, O192, O126, O001 ; `max_tokens` 4000/2500, réponse vide / `finish_reason=length`), ce qui déclenche « corriger ».
3. 6 alertes automatiques sont émises (O190, O178, O009, O230, O220, O031), différentes de la revue.
4. SD03 obtient 0/3, comme en N2.
5. La troncature de M03 e3 (`finish_reason=length`) est notée comme réussie ; la latence maximale est d'environ 41 s.
6. La revue relève 13 scores 2, 2 scores 1 et 5 scores 0 ; le critère n'est pas atteint, à cause de `inferer_contrat`.

## 6. Limites et écarts

- **Données.** L'évaluation repose sur le snapshot Jooble du 03/12/2026 et sur un seul CV ; l'interface accepte d'autres CV, mais ils restent hors évaluation.
- **Heuristiques.** Les faux négatifs concernent D13, S05 et SD03.
- **Dérive de N0.** Le score est de 10/40 contre 12/40 le 7 décembre (A01/A04), à code inchangé.
- **Critique.** 4 troncatures ont été observées, et la revue, réalisée par une IA non humaine avec un arbitre, conduit à un critère non atteint.
- **Modèle et coûts.** Un seul fournisseur (OpenCode Go) est utilisé ; les coûts liste sont indicatifs et ne sont pas des factures.
- **Récupération et livrable.** Aucun reranking n'est appliqué, l'évaluation utilise le snapshot sans live et l'application fonctionne uniquement en live (Jooble et LBA, caches de 10 min et 30 s, isolation, sans repli ni fusion, quota d'environ 100 req/jour) ; aucun `cache_hit` n'a été relevé.
- **Déploiement.** Le service tourne sur Render Free (cold start d'environ 1 min, disque éphémère) ; Turso est utilisé s'il est configuré ; un seul couple identifiant / mot de passe existe.

## 7. Usage des assistants IA

- **Périmètre.** L'IA a servi au codage (backend, frontend, scripts et tests) ainsi qu'à la rédaction (README, rapport et script vidéo).
- **Traçabilité.** Les chiffres proviennent de `eval/eval.py` et des CSV ; aucun copier-coller de conversation n'a été utilisé, et les appels passent par `src/llm/client.py` avec le modèle et sa version journalisés.
- **Revue des 20 lettres.** La revue a mobilisé 2 lecteurs IA indépendants non humains et un arbitre IA, sans double lecture humaine.

## 8. Conclusion et reproductibilité

- **Commandes.** Exécuter `uv sync`, puis `uv run pytest -q` (174 tests backend), `uv run ruff check src eval scripts tests`, `cd frontend; npm test -- --run` (50 tests frontend dans 8 fichiers) et `npm run build` ; le README détaille l'évaluation et la revue.
- **Atteints.** L'exactitude est de 1,00 en N1, N2 et N3, le Recall@5 vaut 0,933/0,767/0,850, l'abstention est de 5/5 et le pass^3 de 10/10.
- **Non atteint.** Le critère de 0 affirmation non sourcée n'est pas satisfait (13 lettres fidèles, 2 mineures et 5 non fidèles, selon la revue IA avec arbitre) ; la cause est `inferer_contrat`, on note 0 alerte pré-contrôle et 4 critiques tronqués.
- **Synthèse.** Le RAG gagne sur les faits, l'agent sur l'action et le critique sur la fidélité, à un coût qu'il faut arbitrer.
