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
40 cas est passé aux quatre niveaux, et `eval/eval.py` recalcule tous les chiffres du rapport.

> 📘 **Reprise du projet** : lire [`docs/PASSATION.md`](docs/PASSATION.md) — état exact,
> blocages (clé Go, dépôt GitHub), commandes et checklist des tâches restantes.
> Publication : [`docs/GITHUB.md`](docs/GITHUB.md).

## Les quatre niveaux

| Niveau | Système | Ce qu'on mesure |
| --- | --- | --- |
| 0 | LLM seul | référence |
| 1 | RAG (BM25 + embeddings + RRF maison, passages numérotés, citations, abstention) | exactitude, Recall@k, fidélité, abstention |
| 2 | Agent outillé (≥ 3 outils, confirmation avant action irréversible) | succès de tâche, pass^3 |
| 3 | Agent critique + autocorrection anti-hallucination | fidélité, citations, coût |

## Installation

```bash
uv sync
cp .env.example .env      # puis renseigner les clés
uv run python scripts/ping_go.py
```

`scripts/setup_env.py` peut générer `.env` à partir des fichiers de clés locaux.

## Commandes

```bash
uv run python scripts/ping_go.py              # test de connexion + quotas Go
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

`--essais 3` mesure le `pass^3` (un cas n'est réussi que si les 3 tentatives le sont) et
force `--no-cache` : sans cela, les tentatives rejoueraient la même réponse cachée.

## État d'avancement (15 décembre)

Les quatre niveaux sont opérationnels sur 40 cas (`eval/cases.jsonl`, v7), 604 passages.
`results/results.csv` contient **160 lignes** (4 niveaux × 40 cas), recalculées par `eval.py`.
Le `pass^3` est implémenté (`--essais`) et testé, mais **pas encore mesuré en live** :
la clé OpenCode Go a expiré (401). Un jeu durci de 9 cas (`eval/cases_durs.jsonl`) et un
outil de revue des 20 lettres (`scripts/revue_lettres.py`) sont prêts.

| Mesure | N0 | N1 | N2 | N3 |
| --- | ---: | ---: | ---: | ---: |
| Succès global | 12/40 | 26/40 | **40/40** | **40/40** |
| Exactitude (20 documents) | 0,15 | **1,00** | **1,00** | **1,00** |
| Recall@5 | 0,00 | **0,93** | 0,72 | 0,72 |
| Abstention (5 cas) | 5/5 | 5/5 | **5/5** | **5/5** |
| Clarification (5 cas) | 4/5 | 1/5 | **5/5** | **5/5** |
| Multi-étapes (10 cas) | 0/10 | 0/10 | **10/10** | **10/10** |
| Lettres corrigées | — | — | 0 | **2** |
| Coût liste | 0,0041 $ | 0,0100 $ | 0,0275 $ | 0,0243 $ |

Le RAG gagne les faits, l'agent gagne l'action, le critique gagne la fidélité.
N2 coûte **2,75×** N1 pour +14 cas ; N3 corrige deux lettres mais ne change pas le
succès automatique. Le jeu est **saturé** à 40/40 en N2/N3 : il a été conçu avant
l'agent. La prochaine mesure est le `pass^3` et le jeu durci ; voir `docs/PASSATION.md`.

Détail, erreurs et limites : `results/premiers_resultats.md`.

### Outils de l'agent (N2/N3)

`rechercher_offres`, `rechercher_corpus`, `consulter_offre`, `scorer_matching`,
`rediger_lettre`, `verifier_lettre`, `adapter_cv`, `lire_suivi`,
`mettre_a_jour_suivi`. La boucle est écrite à la main (`src/agent/loop.py`), sans
LangChain ni LangGraph. `mettre_a_jour_suivi` est **irréversible** : la boucle demande
confirmation avant d'écrire, et le niveau 3 vérifie puis corrige les lettres.

> ⚠️ **iCloud** : le dossier est sur le Bureau, donc synchronisé. iCloud a déjà
> renommé puis évincé des index (`embeddings 2.npy`, fichier `.icloud`). Les index
> sont nommés par empreinte du corpus, et le vrai dossier d'index est déplacé
> hors iCloud via `JOBPILOT_INDEX_DIR` (voir `.env`). Le venv `.venv` pointe aussi
> vers `~/.venvs/jobpilot` pour la même raison. Sans cette variable, le code
> retombe sur `data/index/`.


## Structure

```text
configs/pipeline.yaml     paramètres (top 15 LLM, poids, k)
data/cv/                  CV source + cv.md
data/snapshot/            offres figées (évaluation reproductible)
data/corpus/              passages numérotés + fiches métiers
data/suivi/               Excel de démonstration (dates gelées, cas M09)
data/index/               embeddings (surchargeable par JOBPILOT_INDEX_DIR)
src/llm/                  adaptateur OpenCode Go, cache disque, journal des coûts
src/rag/                  tokenisation, BM25, RRF, index dense, retriever hybride
src/matching.py           extraction des compétences du CV, scoring déterministe
src/agent/                boucle maison + outils (recherche, scoring, lettres, CV, Excel)
src/levels/               N0 (LLM seul), N1 (RAG), N2 (agent), N3 (critique)
src/sources/              Jooble (implémenté), Adzuna (stub)
src/schemas.py            contrats partagés du trinôme
eval/cases.jsonl          jeu de test gelé avant le niveau 1
eval/eval.py              recalcule chaque chiffre du rapport
results/results.csv       160 lignes : 4 niveaux × 40 cas
results/premiers_resultats.md  tableau 4 niveaux et analyse d'erreurs
out/                      lettres, CV adaptés, rapports ATS et suivi générés
fiche_theme.md            fiche de thème (6 décembre)
```

## Politique de tokens

- Le classement des **268 offres** est **déterministe et gratuit** (BM25 + embeddings + score métier).
- L'agent ne passe au LLM que les offres qu'il décide de traiter ; le produit limite la campagne au top 15 (`llm.top_k_llm`).
- Cache disque : un prompt identique n'est jamais repayé.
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
- Objectif interne : niveaux 0 à 3 opérationnels (fait le 7 décembre) ; `pass^3` et cas plus durs à mesurer avant le 20 décembre.
