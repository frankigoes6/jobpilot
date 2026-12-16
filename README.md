# JobPilot — assistant de candidature mesuré

Projet **« IA générative · DATA&IA App »**, parcours **Texte** (LLM, RAG, agent).

Dépôt : <https://github.com/frankigoes6/jobpilot> (branche `main`).

À partir d'un CV, le système :

1. récupère des offres de stage/alternance via l'API **Jooble** ;
2. classe les offres par pertinence **sans LLM** (BM25 + embeddings + score métier) ;
3. rédige une lettre de motivation **sourcée** pour les 15 meilleures offres ;
4. propose une version **ATS** du CV, sans jamais inventer d'expérience ;
5. tient à jour un **Excel de suivi** des candidatures.

Le produit n'est que le prétexte : l'objet du projet est la **mesure**. Le même jeu de
40 cas (v7) est passé aux quatre niveaux, et `eval/eval.py` recalcule tous les chiffres
du rapport.

- **N0 — LLM seul** : référence, sans document ni outil.
- **N1 — RAG** : BM25 + embeddings + RRF maison, passages numérotés, citations, abstention.
- **N2 — agent outillé** : boucle maison, 9 outils, confirmation avant action irréversible.
- **N3 — critique + autocorrection** : vérifie puis corrige les lettres (anti-hallucination).

Corpus : **604 passages** (268 offres Jooble du snapshot 03/12 + 12 fiches métiers + CV).

> 📘 **Reprise du projet** : lire [`docs/PASSATION.md`](docs/PASSATION.md) — état exact,
> décisions, limites et checklist. Publication : [`docs/GITHUB.md`](docs/GITHUB.md).

## Installation

```bash
uv sync
cp .env.example .env      # puis renseigner OPENCODE_API_KEY (ne jamais committer .env)
uv run python scripts/ping_go.py
```

- `OPENCODE_API_KEY` est la seule clé indispensable au LLM et aux embeddings ; ne pas
  afficher sa valeur dans un terminal partagé ni dans un fichier versionné.
- `scripts/ping_go.py` doit être vérifié en **live** (`use_cache=False`, cache
  désactivé) : une réponse servie depuis le cache disque peut afficher « OK » alors que
  la clé est expirée (401).
- L'index dense est **versionné** dans `data/index/` (`embeddings_*.npy`,
  `embeddings_meta.json`, `passage_ids.json`) : aucun rebuild n'est nécessaire pour
  lancer l'évaluation ou l'interface. `JOBPILOT_INDEX_DIR` reste disponible pour
  surcharger ce chemin si besoin.
- `scripts/setup_env.py` peut générer `.env` à partir de fichiers de clés locaux.

## Interface Gradio

Lancement local :

```bash
uv run python app.py
```

Ouvrir <http://127.0.0.1:7860> (mode local sur `127.0.0.1` ; voir la section PaaS pour
`0.0.0.0`/`PORT`). L'interface est **en français**.

Fonctionnalités :

- **Chat en streaming token par token**, niveaux N0 à N3 sélectionnables, avec les
  **étapes d'outils en direct** (statut, outil en cours, succès/refus).
- **Pied de réponse** : sources/citations, outils appelés, artefacts/fichiers produits,
  coût (tokens entrée/sortie, USD, latence, modèle, niveau).
- **Sidebar conversations** : liste des conversations, bouton « Nouvelle conversation »,
  suppression. La persistance est assurée côté navigateur par `gr.BrowserState`
  (localStorage) : **aucun stockage serveur** des conversations.
- **Mémoire conversationnelle** : les 10 derniers messages sont gardés exacts ; les plus
  anciens sont fusionnés par le LLM dans un résumé glissant.
- **CV glissé-déposé** (PDF, DOCX, TXT, MD) attaché à la conversation, avec bouton
  « Revenir au CV du projet » (`data/cv/cv.md`). Aucun fichier du dépôt n'est écrasé :
  le CV importé reste en mémoire de la conversation.
- **Suivi Excel sandboxé** dans `out/ui/suivi.xlsx`, recréé depuis
  `data/suivi/suivi_demo.xlsx` (bouton « Réinitialiser le suivi »). La case
  « Autoriser l'écriture Excel (suivi) pour ce message » est **décochée par défaut** et
  l'écriture exige une confirmation par message ; le fichier versionné
  `data/suivi/suivi_demo.xlsx` n'est jamais modifié.
- L'évaluation officielle reste le chemin **non-streaming** `eval/eval.py` (l'interface
  sert la démonstration et l'usage interactif).

## Déploiement Hugging Face Space

- Space public : **<https://twonests-jobpilot.hf.space>** (Space `TwoNests/jobpilot`,
  **ZeroGPU**, SDK **Gradio 6.33.1**, Python **3.12**).
- Accès protégé par le login Gradio (identifiant/mot de passe fournis au jury, **hors
  dépôt** — ne pas écrire le mot de passe dans un fichier versionné).
- Le Space lit trois Secrets : `OPENCODE_API_KEY`, `JOBPILOT_UI_USER`,
  `JOBPILOT_UI_PASSWORD`. Le login Gradio n'est activé que si les deux variables UI
  sont définies.
- Adaptation PaaS : `app.py` écoute sur `0.0.0.0` si `SPACE_ID` ou `PORT` est défini
  (ou `GRADIO_SERVER_NAME`), avec le port `GRADIO_SERVER_PORT` sinon `PORT` sinon
  `7860`. En local, sans ces variables, il écoute sur `127.0.0.1:7860`.
- Script de staging/déploiement : `scripts/deploy_space.py` (args : `--staging`
  défaut `out/space`, `--repo-id` défaut `TwoNests/jobpilot`, `--deploy`,
  `--push-secrets`, `--help`). Le jeton HF passe **par la variable d'environnement
  `HF_TOKEN`** ; l'option `--token` est explicitement refusée. Commande générique
  (remplacer les valeurs, ne rien committer) :

```powershell
$env:HF_TOKEN = "<token_hf>"
$env:JOBPILOT_UI_USER = "<utilisateur>"
$env:JOBPILOT_UI_PASSWORD = "<mot_de_passe>"
uv run python scripts/deploy_space.py                 # construit le staging out/space
uv run --with huggingface_hub python scripts/deploy_space.py --deploy --push-secrets
```

`--push-secrets` pousse `OPENCODE_API_KEY` (lu depuis `.env` via `src.config`),
`JOBPILOT_UI_USER` et `JOBPILOT_UI_PASSWORD` dans les Secrets du Space, puis
`--deploy` téléverse le staging. Le script refuse tout staging contenant un `.env` ou
dépassant 50 Mo, et masque les secrets dans ses messages d'erreur.

## Commandes

```bash
uv run pytest -q                              # suite de tests
uv run ruff check src eval scripts tests      # lint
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
uv run python scripts/deploy_space.py --help  # usage du déploiement HF Space
```

- Pour des mesures **live**, ajouter `--no-cache` (sans quoi un prompt déjà vu est
  resservi depuis le cache disque). `--essais 3` mesure le `pass^3` (un cas n'est réussi
  que si les 3 tentatives le sont) et force automatiquement `--no-cache`.
- **Windows PowerShell 5.1** : chaîner avec `;` (pas `&&`). Si la console plante sur
  des glyphes Unicode (accents, emojis), lancer avec :

```powershell
$env:PYTHONUTF8 = "1"; $env:PYTHONIOENCODING = "utf-8"
```

## Résultats live (15–16 décembre 2026)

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
  critique — réponses tronquées — et 6 problèmes réels). La **double lecture humaine**
  reste à faire.
- **Coût cumulé** des 3 CSV (`results.csv`, `results_pass3.csv`, `results_durs.csv`) :
  **≈ 0,2435 $**.

Détail, erreurs et limites : [`results/premiers_resultats.md`](results/premiers_resultats.md).
Rapport 4 pages : `rapport/RAPPORT.pdf` (source `rapport/RAPPORT.md`, script vidéo
`rapport/SCRIPT_VIDEO.md`). Données brutes : `results/results.csv`,
`results/results_pass3.csv`, `results/results_durs.csv`,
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
app.py                    interface Gradio (streaming, sidebar, BrowserState, CV, suivi)
configs/pipeline.yaml     paramètres (top 15 LLM, poids, k)
data/cv/                  CV source + cv.md
data/snapshot/            offres figées (évaluation reproductible)
data/corpus/              passages numérotés + fiches métiers
data/suivi/               Excel de démonstration (dates gelées, cas M09)
data/index/               index dense versionné
src/llm/                  adaptateur OpenCode Go, cache disque, journal des coûts
src/rag/                  tokenisation, BM25, RRF, index dense, retriever hybride
src/matching.py           extraction des compétences du CV, scoring déterministe
src/memoire.py            fenêtre récente + résumé glissant (mémoire conversationnelle)
src/agent/                boucle maison + outils (recherche, scoring, lettres, CV, Excel)
src/levels/               N0 (LLM seul), N1 (RAG), N2 (agent), N3 (critique), streaming
src/ui/                   état conversations, orchestration du chat, upload CV
src/sources/              Jooble (implémenté), Adzuna (stub)
src/schemas.py            contrats partagés du trinôme
eval/cases.jsonl          jeu de test gelé (40 cas, v7)
eval/cases_durs.jsonl     jeu durci (9 cas)
eval/eval.py              recalcule chaque chiffre du rapport (harnais non-streaming)
results/results.csv       160 lignes : 4 niveaux × 40 cas (live 15/12, sans cache)
results/results_pass3.csv 240 lignes : pass^3 N2/N3 (40 cas × 3 essais)
results/results_durs.csv  54 lignes : jeu durci N2/N3 (9 cas × 3 essais)
results/revue_lettres.csv grille de revue des 20 lettres (double lecture à remplir)
results/premiers_resultats.md  tableau 4 niveaux, pass^3, jeu durci, limites
scripts/deploy_space.py   staging + déploiement du Space Hugging Face
tests/                    tests pytest (dont tests/test_ui_*, test_streaming*, test_memoire*)
rapport/                  RAPPORT.pdf (4 pages), RAPPORT.md, SCRIPT_VIDEO.md
out/                      lettres, CV adaptés, rapports ATS et suivi générés (non versionné)
fiche_theme.md            fiche de thème (6 décembre)
```

## Politique de tokens

- Le classement des **268 offres** est **déterministe et gratuit** (BM25 + embeddings + score métier).
- L'agent ne passe au LLM que les offres qu'il décide de traiter ; le produit limite la campagne au top 15 (`llm.top_k_llm`).
- Cache disque : un prompt identique n'est jamais repayé (sauf `--no-cache` explicite pour les mesures).
- Chaque appel est journalisé dans `logs/llm_calls.jsonl` (tokens, coût liste, part
  d'allowance Go, latence, cache).

## Données et licences

- **Jooble** : API gratuite, clé personnelle, limite annoncée 100 requêtes/jour.
  Le snapshot est figé pour l'évaluation ; usage académique, pas de redistribution.
- **CV** : document personnel de l'utilisateur, utilisé avec son consentement.
- **Fiches métiers** : rédigées par l'équipe (CC BY 4.0).

## Assistants IA utilisés

- OpenCode (agent de codage) + **DeepSeek V4.1 Flash** via OpenCode Go, pour
  l'implémentation et la rédaction. Déclaration détaillée dans le rapport.
- Aucune réponse d'évaluation n'est copiée depuis une conversation : tous les appels
  passent par `src/llm/client.py`, avec modèle et version journalisés.

## Échéances

- **6 décembre 2026** : fiche de thème (1 page).
- **20 décembre 2026, 23 h 59** : dépôt Git, rapport 4 pages, vidéo 3-5 min.
- Objectif interne : niveaux 0 à 3 opérationnels (fait le 7 décembre) ; mesures live,
  `pass^3`, jeu durci et revue des lettres faits les 15–16 décembre ; double lecture
  humaine, rapport et vidéo à finaliser avant le 20 décembre.
