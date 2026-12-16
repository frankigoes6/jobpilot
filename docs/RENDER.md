# Déploiement Render (plan Free)

## Prérequis

- Un compte Render et le dépôt GitHub de JobPilot connecté à Render.
- Les secrets suivants, saisis **dans le dashboard Render** (ne jamais les committer) :
  - `OPENCODE_API_KEY` : clé du LLM / embeddings.
  - `JOBPILOT_UI_USER` et `JOBPILOT_UI_PASSWORD` : identifiants de connexion à l'UI (auth activée dès que les deux sont renseignés).
  - `JOBPILOT_SESSION_SECRET` : généré automatiquement par le Blueprint (`generateValue: true`).

## Déploiement

### Via Blueprint (recommandé)

1. Dans Render : **New > Blueprint**, sélectionner le dépôt.
2. Render lit `render.yaml` et crée le Web Service `jobpilot` (plan free, health check `/api/health`).
3. Renseigner `OPENCODE_API_KEY`, `JOBPILOT_UI_USER`, `JOBPILOT_UI_PASSWORD` quand demandé.
4. Déployer : build = `pip install -r requirements-api.txt && cd frontend && npm ci && npm run build`, start = `uvicorn src.api.server:app --host 0.0.0.0 --port $PORT`.

### Création manuelle

Créer un **Web Service** Python (plan Free) avec :

- Build Command : `pip install -r requirements-api.txt && cd frontend && npm ci && npm run build`
- Start Command : `uvicorn src.api.server:app --host 0.0.0.0 --port $PORT`
- Health Check Path : `/api/health`
- Variables : `PYTHON_VERSION=3.12.8`, `NODE_VERSION=22.14.0`, `OPENCODE_API_KEY`, `JOBPILOT_UI_USER`, `JOBPILOT_UI_PASSWORD`, `JOBPILOT_SESSION_SECRET`.

## Après déploiement

- URL attendue : `https://jobpilot-<suffixe>.onrender.com` (page de connexion puis chat).
- Le plan Free met le service en veille : le premier accès peut prendre ~1 min (cold start).
- Le disque est éphémère : le suivi Excel sandbox (`out/ui/suivi.xlsx`), les artefacts et les CV importés ne sont pas persistés entre redémarrages.

## Lancement local

```bash
cp .env.example .env  # puis renseigner OPENCODE_API_KEY
uv sync
cd frontend && npm ci && npm run build && cd ..
# Pour activer l'auth en local, exporter les variables (PowerShell : $env:...):
# export JOBPILOT_UI_USER=... JOBPILOT_UI_PASSWORD=...
uv run uvicorn src.api.server:app --port 8000
```

Sans `JOBPILOT_UI_USER` / `JOBPILOT_UI_PASSWORD`, l'API locale est ouverte (auth désactivée).
