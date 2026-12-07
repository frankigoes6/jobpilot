# JobPilot — assistant de candidature mesuré

Projet **« IA générative · DATA&IA App »**, parcours **Texte** (LLM, RAG, agent).

À partir d'un CV, le système :

1. récupère des offres de stage/alternance via l'API **Jooble** ;
2. classe les offres par pertinence **sans LLM** (BM25 + embeddings + score métier) ;
3. rédige une lettre de motivation **sourcée** pour les 15 meilleures offres ;
4. propose une version **ATS** du CV, sans jamais inventer d'expérience ;
5. tient à jour un **Excel de suivi** des candidatures.

Le produit n'est que le prétexte : l'objet du projet est la **mesure**. Le même jeu de
40 cas est passé aux quatre niveaux, et `eval/eval.py` recalcule tous les chiffres du rapport.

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
uv run python scripts/rescorer_results.py --source results/archive/<run>.csv
```

`--no-cache` force les appels API pour mesurer la latence réelle. Sans lui, un run
rejoue les réponses en cache et ne coûte rien.

## État d'avancement (7 décembre)

Niveaux 0 et 1 opérationnels sur 40 cas (`eval/cases.jsonl`, v4), 604 passages.

| Mesure | N0 | N1 |
| --- | ---: | ---: |
| Succès global | 11/40 | **25/40** |
| Exactitude (20 cas documents) | 0,15 | **1,00** |
| Recall@5 | 0,00 | **0,93** |
| Abstention (5 cas) | 5/5 | **5/5** |
| Clarification (5 cas ambigus) | 3/5 | 0/5 |
| Multi-étapes (10 cas) | 0/10 | **0/10** |
| Coût liste | 0,0044 $ | 0,0106 $ |

Détail et analyse d'erreurs : `results/premiers_resultats.md`.
Le RAG gagne sur les faits mais perd la clarification : c'est ce que le niveau 2
(agent) doit corriger.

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
src/levels/               N0 (LLM seul) et N1 (RAG)
src/sources/              Jooble (implémenté), Adzuna (stub)
src/schemas.py            contrats partagés du trinôme
eval/cases.jsonl          jeu de test gelé avant le niveau 1
eval/eval.py              recalcule chaque chiffre du rapport
results/results.csv       une ligne par essai
results/premiers_resultats.md  tableau N0 vs N1 et analyse d'erreurs
fiche_theme.md            fiche de thème (6 décembre)
```

## Politique de tokens

- Le classement des ~250 offres est **déterministe et gratuit**.
- Seul le **top 15** déclenche des appels LLM (`llm.top_k_llm`).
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
- Objectif interne : niveaux 0 et 1 opérationnels avant le 11 décembre.
