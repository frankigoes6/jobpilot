# JobPilot - assistant de candidature sourcé et mesuré

Projet **« IA générative · DATA&IA App »**, parcours **Texte** (LLM, RAG, agent), ECE Paris Ing5.
Équipe : Denis Vautrin, Mathis Bretonne, Frank Braud.
Dépôt : <https://github.com/frankigoes6/jobpilot> (branche `main`).

## Accès à la démo

- URL : <https://jobpilot-m0h0.onrender.com>
- Identifiant : `jury`
- Mot de passe UI : `5WT_g7a_FzMkyzui3BXcc2NS`
- Render plan Free : prévoir environ 1 min de cold start au premier accès.

## Ce que fait l'application

- **Chat en streaming SSE** token par token pour les niveaux **N0** (LLM seul), **N1** (RAG), **N2** (agent outillé) et **N3** (agent + critique), avec les étapes d'outils en direct.
- **Mémoire conversationnelle** : les 10 derniers messages restent exacts, les plus anciens sont fusionnés par le LLM dans un résumé glissant.
- **CV glissé-déposé** (PDF, DOCX, TXT, MD) attaché à la conversation, avec retour au CV du projet (`data/cv/cv.md`) sans écraser aucun fichier du dépôt.
- **Pied de réponse** : sources et citations, outils appelés, artefacts produits, offres citées cliquables (`Oxxx`), tokens, coût, latence et modèle.
- **Conversations persistées** dans Turso (si `TURSO_DATABASE_URL` et `TURSO_AUTH_TOKEN` sont définis), sinon dans SQLite local `out/ui_state/jobpilot.db`, avec repli navigateur.
- **Recherche live Jooble + La bonne alternance** (clés `JOOBLE_API_KEY` et `LA_BONNE_ALTERNANCE_API_KEY`, cache mémoire 10 min, plafond quotidien Jooble) avec repli automatique sur le snapshot versionné `data/snapshot/offers_2026-12-03.json` sans clé ou en cas d'échec.
- Les outils Excel de suivi restent réservés au backend/CLI et à l'évaluation (cas gelés M01/M04/M09/M10, MD01/MD02) ; l'interface ne les expose plus.

## Lancement local minimal

```bash
uv sync
cp .env.example .env      # renseigner OPENCODE_API_KEY (ne jamais committer .env)
cd frontend && npm ci && npm run build && cd ..
uv run uvicorn src.api.server:app --port 8000
```

Ouvrir <http://127.0.0.1:8000>.

## Résultats clés

Mesures live sans cache (15-16 décembre 2026), modèle `deepseek-v4.1-flash` via OpenCode Go, jeu officiel **v7** (40 cas).

| Mesure | N0 | N1 | N2 | N3 |
| --- | ---: | ---: | ---: | ---: |
| Succès global (40 cas) | 10/40 | 26/40 | **40/40** | **40/40** |
| Documents (20 cas) | 3/20 | 20/20 | 20/20 | 20/20 |
| Exactitude stricte (docs) | 0,15 | 1,00 | 1,00 | 1,00 |
| Recall@5 | 0,000 | 0,933 | 0,767 | 0,850 |
| Multi-étapes (10 cas) | 0/10 | 0/10 | 10/10 | 10/10 |
| Coût liste | 0,004187 $ | 0,009114 $ | 0,024251 $ | 0,021577 $ |

- **`pass^3`** (3 essais, sans cache) : N2 **38/40**, N3 **38/40**.
- **Jeu durci** (9 cas, 3 essais) : N2 **7/9**, N3 **8/9**.
- **Revue des 20 lettres** : 0 citation inconnue, 0 citation hors offre, 0 compétence non sourcée ; la double lecture humaine reste à faire.
- **Coût cumulé** des 3 CSV d'évaluation : **0,243455 $**.

Données brutes et synthèse : [`results/`](results/) (`results.csv`, `results_pass3.csv`, `results_durs.csv`, `revue_lettres.csv`, `premiers_resultats.md`).

## Stack et architecture

FastAPI (backend) + React 19 / TypeScript / Vite / `@assistant-ui/react` (frontend) ; modèle et embeddings via OpenCode Go ; classement déterministe BM25 + embeddings + RRF ; agent maison sans framework (9 outils) ; Turso optionnel pour la persistance partagée.

## Documentation

- [`docs/PASSATION.md`](docs/PASSATION.md) : état détaillé, chiffres et limites.
- [`docs/RENDER.md`](docs/RENDER.md) : déploiement Render et variables.
- [`docs/PERSISTANCE.md`](docs/PERSISTANCE.md) : persistance Turso / SQLite.
- [`docs/GITHUB.md`](docs/GITHUB.md) : publication et workflow Git.
- [`rapport/RAPPORT.pdf`](rapport/RAPPORT.pdf) (4 pages), sources `rapport/RAPPORT.md` et `rapport/rapport.html`.
- [`rapport/SCRIPT_VIDEO.md`](rapport/SCRIPT_VIDEO.md) : script de la vidéo de démonstration.
- [`eval/README.md`](eval/README.md) : protocole et jeu de test.
