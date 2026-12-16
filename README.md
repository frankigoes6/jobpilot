# JobPilot - assistant de candidature mesuré

Projet **« IA générative · DATA&IA App »**, parcours **Texte** (LLM, RAG, agent).

Dépôt : <https://github.com/frankigoes6/jobpilot> (branche `main`).  
Démo Render : <https://jobpilot-m0h0.onrender.com> (identifiants fournis séparément, hors dépôt).

À partir d'un CV, le système :

1. recherche des offres de stage et d'alternance dans le snapshot versionné ou en live via **La bonne alternance** et **Jooble** (repli automatique sur le snapshot) ;
2. classe les offres par pertinence **sans LLM** (BM25 + embeddings + score métier) ;
3. rédige une lettre de motivation **sourcée** pour les 15 meilleures offres ;
4. propose une version **ATS** du CV, sans jamais inventer d'expérience ;
5. tient à jour un **Excel de suivi** des candidatures dans un espace sandboxé, avec confirmation explicite.

Le produit n'est que le prétexte : l'objet du projet est la **mesure**. Le même jeu de
40 cas (v7) est passé aux quatre niveaux, et `eval/eval.py` recalcule tous les chiffres
du rapport.

- **N0 - LLM seul** : référence, sans document ni outil.
- **N1 - RAG** : BM25 + embeddings + RRF maison, passages numérotés, citations, abstention.
- **N2 - agent outillé** : boucle maison, 9 outils, confirmation avant action irréversible.
- **N3 - critique + autocorrection** : vérifie puis corrige les lettres (anti-hallucination).

Corpus : **604 passages** (268 offres Jooble du snapshot 03/12 + 12 fiches métiers + CV).

Documents utiles : [`docs/PASSATION.md`](docs/PASSATION.md) (état détaillé et limites),
[`docs/RENDER.md`](docs/RENDER.md), [`docs/PERSISTANCE.md`](docs/PERSISTANCE.md),
[`docs/GITHUB.md`](docs/GITHUB.md).

## Fonctionnalités de l'application

L'interface web est en français et se connecte par cookie de session (auth HTTP simple
`JOBPILOT_UI_USER` / `JOBPILOT_UI_PASSWORD`, activée dès que les deux variables sont
définies).

- **Chat en streaming SSE token par token** pour N0 à N3, avec les **étapes d'outils en
  direct** (statut, outil en cours, succès ou refus).
- **Pied de réponse** : sources et citations, outils appelés, artefacts produits, offres
  citées, coût (tokens entrée/sortie, USD, latence, modèle, niveau).
- **Sidebar conversations** : liste, « Nouvelle conversation », suppression, repli
  mémorisé dans le navigateur.
- **Persistance partagée optionnelle** : les conversations sont stockées côté serveur
  dans Turso (si `TURSO_DATABASE_URL` et `TURSO_AUTH_TOKEN` sont définis), sinon dans
  SQLite local `out/ui_state/jobpilot.db`. Le footer indique si l'espace est partagé
  ou stocké dans le navigateur. Détails : [`docs/PERSISTANCE.md`](docs/PERSISTANCE.md).
- **Mémoire conversationnelle** : les 10 derniers messages sont gardés exacts ; les plus
  anciens sont fusionnés par le LLM dans un résumé glissant.
- **CV glissé-déposé** (PDF, DOCX, TXT, MD) attaché à la conversation, avec retour au CV
  du projet (`data/cv/cv.md`). Aucun fichier du dépôt n'est écrasé.
- **Pastilles d'offres cliquables `Oxxx`** : les identifiants renvoient vers l'offre
  correspondante.
- **Suivi Excel sandboxé** dans `out/ui/suivi.xlsx`, recréé depuis
  `data/suivi/suivi_demo.xlsx` (bouton « Réinitialiser le suivi »). La case
  « Autoriser l'écriture Excel (suivi) pour ce message » est **décochée par défaut** et
  l'écriture exige une confirmation par message ; le fichier versionné
  `data/suivi/suivi_demo.xlsx` n'est jamais modifié.
- **Recherche live d'offres** : La bonne alternance (API publique) et Jooble, cache
  mémoire 10 min, filtres contrat, ville et mots-clés. Sans clé, en cas de quota épuisé
  ou d'erreur, l'application se replie sur le snapshot `data/snapshot/offers_2026-12-03.json`.
  L'évaluation officielle reste hors live et inchangée.

## Architecture

- **Backend** : FastAPI (`src/api/server.py`), servie par `uvicorn`. Routes `/api/health`,
  `/api/me`, `/api/login`, `/api/logout`, `/api/chat` (SSE), `/api/cv/extract`,
  `/api/suivi/reset`, `/api/artefacts/{conv_id}/{path}`, `/api/conversations`.
  Persistance dans `src/api/persistance.py` (Turso via API Hrana HTTP ou SQLite local).
- **Frontend** : React 19 + TypeScript + Vite + `@assistant-ui/react`, dans `frontend/`.
  Le build produit `frontend/dist`, servi par FastAPI (surchargeable par
  `JOBPILOT_FRONTEND_DIST`).
- **Moteur** : `src/llm/` (adaptateur OpenCode Go, cache disque, journal des coûts),
  `src/rag/` (BM25, RRF, embeddings, retriever hybride), `src/matching.py`,
  `src/agent/` (boucle maison et 9 outils), `src/levels/` (N0 à N3 et streaming),
  `src/sources/live.py` (La bonne alternance et Jooble).

## Installation locale

Prérequis : Python 3.12 avec `uv`, Node.js 22 et npm.

```bash
uv sync
cp .env.example .env      # puis renseigner OPENCODE_API_KEY (ne jamais committer .env)
cd frontend
npm ci
npm run build
cd ..
uv run uvicorn src.api.server:app --port 8000
```

Ouvrir <http://127.0.0.1:8000>. Sans `JOBPILOT_UI_USER` et `JOBPILOT_UI_PASSWORD`,
l'API locale est ouverte. L'index dense est **versionné** dans `data/index/` : aucun
rebuild n'est nécessaire pour lancer l'évaluation ou l'application.

Développement frontend : lancer le backend sur le port 8000, puis `npm run dev` dans
`frontend/` (Vite proxifie `/api` vers `http://127.0.0.1:8000`).

Vérifier la connexion LLM en live (cache désactivé) : `uv run python scripts/ping_go.py`.
`scripts/setup_env.py` peut générer `.env` à partir de fichiers de clés locaux.

## Déploiement Render

Le dépôt contient `render.yaml` (Blueprint Render, service `jobpilot`, plan Free, health
check `/api/health`). Build :

```bash
pip install -r requirements-api.txt && cd frontend && npm ci && npm run build
```

Start : `uvicorn src.api.server:app --host 0.0.0.0 --port $PORT`.

Variables à saisir dans le dashboard Render (jamais dans un fichier versionné) et
procédure détaillée : [`docs/RENDER.md`](docs/RENDER.md).

## Variables d'environnement

Le modèle complet, sans valeurs, est dans [`.env.example`](.env.example).

| Variable | Rôle |
| --- | --- |
| `OPENCODE_API_KEY` | Clé du LLM et des embeddings (indispensable). |
| `OPENCODE_BASE_URL`, `OPENCODE_USAGE_URL`, `OPENCODE_MODEL`, `OPENCODE_EMBED_MODEL`, `OPENCODE_REASONING_EFFORT` | Configuration OpenCode Go. |
| `JOBPILOT_UI_USER`, `JOBPILOT_UI_PASSWORD` | Identifiants de l'UI (auth cookie active si les deux sont définis). |
| `JOBPILOT_SESSION_SECRET`, `JOBPILOT_COOKIE_SECURE` | Signature du cookie de session et drapeau Secure (1 sur Render). |
| `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN` | Persistance partagée Turso (optionnelle). |
| `JOBPILOT_DB_PATH` | Chemin SQLite local si Turso n'est pas configuré (`out/ui_state/jobpilot.db` par défaut). |
| `JOBPILOT_LIVE_JOBS`, `LA_BONNE_ALTERNANCE_API_KEY`, `JOOBLE_API_KEY`, `JOOBLE_BASE_URL` | Recherche live d'offres (`JOBPILOT_LIVE_JOBS=0` désactive le live) ; sans clé, repli sur le snapshot. |
| `LLM_TOP_K`, `LLM_TEMPERATURE` | Paramètres d'évaluation et d'appel LLM. |

## Tests et vérifications

```bash
uv run pytest -q                              # 175 tests backend
uv run ruff check src eval scripts tests      # lint
cd frontend
npm test                                      # 8 fichiers, 50 tests Vitest
npm run build                                 # typecheck TypeScript + build Vite
```

Vérifié le 16/12/2026 : **175 passed**, `ruff` propre, **50 tests frontend** (8 fichiers)
et build Vite OK.

## Évaluation et commandes

```bash
uv run python scripts/ping_go.py              # test de connexion + quotas Go (vérifier en live)
uv run python scripts/extract_cv.py           # DOCX -> data/cv/cv.md
uv run python scripts/snapshot.py             # Jooble -> data/snapshot/offers_*.json
uv run python scripts/build_corpus.py         # passages + index BM25/embeddings
uv run python scripts/generer_cases.py        # (re)génère le jeu de 40 cas gelé
uv run python scripts/creer_suivi_demo.py     # Excel de suivi à dates gelées (cas M09)
uv run python eval/eval.py --dry-run          # valide le jeu de cas
uv run python eval/eval.py --run --niveaux 0 1 --no-cache
uv run python eval/eval.py --run --niveaux 2 3
uv run python eval/eval.py --run --niveaux 2 3 --essais 3 --sortie results/results_pass3.csv
uv run python eval/eval.py --cases eval/cases_durs.jsonl --run --niveaux 2 3 --essais 3
uv run python scripts/revue_lettres.py --generer --verifier
uv run python scripts/rescorer_results.py --source results/archive/<run>.csv
```

- Pour des mesures **live**, ajouter `--no-cache`. `--essais 3` mesure le `pass^3` (un
  cas n'est réussi que si les 3 tentatives le sont) et force automatiquement `--no-cache`.
- **Windows PowerShell 5.1** : chaîner avec `;` (pas `&&`). Si la console plante sur
  des glyphes Unicode : `$env:PYTHONUTF8 = "1"; $env:PYTHONIOENCODING = "utf-8"`.

## Résultats live (15-16 décembre 2026)

Mesures **live sans cache** (0 `cache_hit=True`), modèle `deepseek-v4.1-flash`
(OpenCode Go), jeu officiel **v7** (40 cas).

| Mesure | N0 | N1 | N2 | N3 |
| --- | ---: | ---: | ---: | ---: |
| Succès global | 10/40 | 26/40 | **40/40** | **40/40** |
| Documents (20) | 3/20 | **20/20** | **20/20** | **20/20** |
| Recall@5 | 0,000 | 0,933 | 0,767 | 0,850 |
| Abstention (5) | 5/5 | 5/5 | 5/5 | 5/5 |
| Clarification (5) | 2/5 | 1/5 | **5/5** | **5/5** |
| Multi-étapes (10) | 0/10 | 0/10 | **10/10** | **10/10** |
| Corrections de lettres | 0 | 0 | 0 | 3 |
| Coût liste | 0,004187 $ | 0,009114 $ | 0,024251 $ | 0,021577 $ |

- **`pass^3`** (3 essais, 240 lignes, sans cache) : N2 **38/40**, N3 **38/40**
  (taux moyen par essai 97,5 % / 98,3 % ; cas instables D13 et S05, faux négatifs
  d'heuristique).
- **Jeu durci** (9 cas, 3 essais, 54 lignes, sans cache) : N2 **7/9**, N3 **8/9**
  (SD03 faux négatif d'heuristique ; MD01 instable en N2).
- **Revue des 20 lettres** : 0 citation inconnue, 0 citation hors offre, 0 compétence
  non sourcée ; verdicts auto **10 `ok` / 10 `corriger`** (dont 4 échecs techniques du
  critique et 6 problèmes réels). La **double lecture humaine** reste à faire.
- **Coût cumulé** des 3 CSV : **≈ 0,2435 $**.

Détail, erreurs et limites : [`results/premiers_resultats.md`](results/premiers_resultats.md).
Rapport 4 pages : `rapport/RAPPORT.pdf` (source `rapport/RAPPORT.md` et
`rapport/rapport.html`, script vidéo `rapport/SCRIPT_VIDEO.md`). Données brutes :
`results/results.csv`, `results/results_pass3.csv`, `results/results_durs.csv`,
`results/revue_lettres.csv`.

Ancien run du 7 décembre conservé dans `results/archive/` : seul écart notable, N0 passe
de 12/40 à 10/40 à code inchangé (dérive du modèle, A01 et A04 répondent « Je ne sais
pas. » au lieu de demander une précision).

### Outils de l'agent (N2/N3)

`rechercher_offres`, `rechercher_corpus`, `consulter_offre`, `scorer_matching`,
`rediger_lettre`, `verifier_lettre`, `adapter_cv`, `lire_suivi`,
`mettre_a_jour_suivi`. La boucle est écrite à la main (`src/agent/loop.py`), sans
LangChain ni LangGraph. `mettre_a_jour_suivi` est **irréversible** : la boucle demande
confirmation avant d'écrire, et le niveau 3 vérifie puis corrige les lettres.

## Structure

```text
render.yaml               Blueprint Render (build npm + pip, uvicorn, variables)
requirements-api.txt      dépendances Python du serveur déployé
configs/pipeline.yaml     paramètres (top 15 LLM, poids, k)
data/cv/                  CV source + cv.md
data/snapshot/            offres figées (évaluation reproductible)
data/corpus/              passages numérotés + fiches métiers
data/suivi/               Excel de démonstration (dates gelées, cas M09)
data/index/               index dense versionné
frontend/                 React 19 + TypeScript + Vite + assistant-ui
src/api/                  serveur FastAPI, persistance Turso / SQLite, artefacts
src/llm/                  adaptateur OpenCode Go, cache disque, journal des coûts
src/rag/                  tokenisation, BM25, RRF, index dense, retriever hybride
src/matching.py           extraction des compétences du CV, scoring déterministe
src/memoire.py            fenêtre récente + résumé glissant (mémoire conversationnelle)
src/agent/                boucle maison + outils (recherche, scoring, lettres, CV, Excel)
src/levels/               N0 (LLM seul), N1 (RAG), N2 (agent), N3 (critique), streaming
src/sources/live.py       recherche live La bonne alternance / Jooble + cache 10 min
src/schemas.py            contrats partagés du trinôme
eval/cases.jsonl          jeu de test gelé (40 cas, v7)
eval/cases_durs.jsonl     jeu durci (9 cas)
eval/eval.py              recalcule chaque chiffre du rapport (harnais non-streaming)
results/                  CSV d'évaluation, revue des lettres, synthèse
scripts/                  extraction CV, snapshot, corpus, cas, revue, utilitaires
tests/                    tests pytest (175 tests)
docs/                     PASSATION, RENDER, PERSISTANCE, GITHUB, captures
rapport/                  RAPPORT.pdf (4 pages), RAPPORT.md, rapport.html, SCRIPT_VIDEO.md
fiche_theme.md            fiche de thème (6 décembre)
out/                      lettres, CV adaptés, rapports ATS et suivi générés (non versionné)
```

Les anciennes sources d'interface de démonstration restent présentes dans le dépôt mais
ne sont pas utilisées par l'application FastAPI + React.

## Politique de tokens

- Le classement des **268 offres** est **déterministe et gratuit** (BM25 + embeddings + score métier).
- L'agent ne passe au LLM que les offres qu'il décide de traiter ; le produit limite la campagne au top 15 (`llm.top_k_llm`).
- Cache disque : un prompt identique n'est jamais repayé (sauf `--no-cache` explicite pour les mesures).
- Chaque appel est journalisé dans `logs/llm_calls.jsonl` (tokens, coût liste, part
  d'allowance Go, latence, cache).
- La recherche live est mise en cache 10 minutes en mémoire ; l'évaluation officielle
  reste sur le snapshot, sans live.

## Données et licences

- **Jooble** : API gratuite, clé personnelle, limite annoncée 100 requêtes/jour.
  Le snapshot est figé pour l'évaluation ; usage académique, pas de redistribution.
- **La bonne alternance** : API publique utilisée pour la recherche live de démonstration.
- **CV** : document personnel de l'utilisateur, utilisé avec son consentement.
- **Fiches métiers** : rédigées par l'équipe (CC BY 4.0).

## Assistants IA utilisés

- OpenCode (agent de codage) + **DeepSeek V4.1 Flash** via OpenCode Go, pour
  l'implémentation et la rédaction. Déclaration détaillée dans le rapport.
- Aucune réponse d'évaluation n'est copiée depuis une conversation : tous les appels
  passent par `src/llm/client.py`, avec modèle et version journalisés.

## Équipe et échéances

Équipe : Denis Vautrin, Mathis Bretonne, Frank Braud (Ing5, ECE Paris, parcours Texte).

- **6 décembre 2026** : fiche de thème (1 page).
- **20 décembre 2026, 23 h 59** : dépôt Git, rapport 4 pages, vidéo 3 à 5 min.
- Mesures live, `pass^3`, jeu durci et revue automatique des lettres faits les 15 et
  16 décembre ; double lecture humaine des lettres, rapport et vidéo à finaliser avant
  le 20 décembre.
