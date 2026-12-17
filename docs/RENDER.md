# Déploiement Render (plan Free)

## URL actuelle

- Application : <https://jobpilot-m0h0.onrender.com>
- Health check : <https://jobpilot-m0h0.onrender.com/api/health>
- Authentification : `jury` / `5WT_g7a_FzMkyzui3BXcc2NS` (identiques au README).
- Cold start : ~1 min (plan Free).

## Architecture de déploiement

Le Blueprint [`render.yaml`](../render.yaml) décrit un Web Service Python nommé
`jobpilot`, en plan **Free**, avec health check `/api/health`.

- **Build** : `pip install -r requirements-api.txt && cd frontend && npm ci && npm run build`
  (dépendances Python du serveur, puis installation npm et build Vite/TypeScript du
  frontend vers `frontend/dist`).
- **Start** : `uvicorn src.api.server:app --host 0.0.0.0 --port $PORT`.
- **Static** : FastAPI sert le build `frontend/dist` et les routes `/api/*`.
- **Versions** : `PYTHON_VERSION=3.12.8`, `NODE_VERSION=22.14.0`.
- **Données versionnées** : le snapshot d'offres, l'index dense, le CV du projet, les
  fiches métiers et l'Excel de démonstration (cas d'évaluation gelés) sont dans le dépôt
  et donc présents au build. Aucun disque persistant n'est attaché.

## Variables d'environnement

À saisir dans le dashboard Render (ne jamais les committer). Sans valeurs dans
[`.env.example`](../.env.example).

| Variable | Rôle | Remarque |
| --- | --- | --- |
| `OPENCODE_API_KEY` | Clé du LLM et des embeddings | Indispensable au chat et à l'évaluation. |
| `JOBPILOT_UI_USER`, `JOBPILOT_UI_PASSWORD` | Identifiants de connexion à l'UI | Définis ensemble ; si un seul est défini, l'API refuse de démarrer. |
| `JOBPILOT_SESSION_SECRET` | Signature HMAC du cookie de session | Généré par le Blueprint (`generateValue: true`). Si absent, dérivé du mot de passe UI. |
| `JOBPILOT_COOKIE_SECURE` | Cookie `Secure` | `1` sur Render (HTTPS). |
| `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN` | Persistance partagée Turso | Optionnelles ; définies ensemble. |
| `JOBPILOT_LIVE_JOBS` | Active ou désactive la recherche live | `1` sur Render ; `0` la désactive (message explicite, aucun repli snapshot). |
| `JOOBLE_API_KEY` | Recherche live Jooble | Optionnelle ; API gratuite, environ 100 requêtes/jour, sans carte bancaire ; cache positif 10 min, cache négatif 30 s, plafond quotidien côté code. |
| `LA_BONNE_ALTERNANCE_API_KEY` | Recherche live La bonne alternance | Requise pour La bonne alternance ; API gratuite mais authentification Bearer obligatoire (quota 60 appels/min). |
| `JOBPILOT_DB_PATH` | Chemin SQLite local | Non défini sur Render (`out/ui_state/jobpilot.db` par défaut). |

Les variables `OPENCODE_API_KEY`, `JOBPILOT_UI_USER`, `JOBPILOT_UI_PASSWORD`,
`TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`, `JOOBLE_API_KEY` et
`LA_BONNE_ALTERNANCE_API_KEY` sont déclarées en `sync: false` dans `render.yaml`.

## Comportement sans clés

- **Sans Turso** (`TURSO_DATABASE_URL` ou `TURSO_AUTH_TOKEN` absent) : les conversations
  sont stockées dans SQLite local `out/ui_state/jobpilot.db`. Sur Render le disque est
  éphémère : ces conversations ne survivent ni à un redémarrage ni à un redéploiement,
  et le frontend affiche que l'espace n'est pas partagé durablement. Si Turso est
  configuré mais indisponible, l'API répond 503 et le frontend bascule en stockage
  navigateur.
- **Recherche live stricte** (`JOOBLE_API_KEY` ou `LA_BONNE_ALTERNANCE_API_KEY`
  absente, `JOBPILOT_LIVE_JOBS=0`, quota épuisé ou erreur réseau) : la recherche
  d'offres est **exclusivement live**, sans repli ni fusion avec le snapshot
  `data/snapshot/offers_2026-12-03.json` (268 offres) ; un message explicite en
  français est affiché. L'isolation par fournisseur permet à l'autre source de livrer
  une recherche partielle live si l'un échoue ou renvoie une réponse malformée ; le
  cache négatif de 30 s conserve le type d'erreur réel et les codes d'offres live sont
  au-delà de O268 (base calculée depuis le corpus, O269+). L'évaluation officielle
  reste hors live sur le snapshot dans tous les cas.
- **Sans identifiants UI** : l'API locale est ouverte ; ce cas ne doit pas être utilisé
  sur l'instance publique Render (toujours définir les deux variables UI).

## Authentification de l'UI

- Un seul couple identifiant / mot de passe : `JOBPILOT_UI_USER` et
  `JOBPILOT_UI_PASSWORD`. Pas de comptes multiples, pas d'inscription, pas de rôles.
- Connexion via `POST /api/login`, cookie `jobpilot_session` signé HMAC-SHA256,
  `HttpOnly`, `SameSite=Lax`, durée 7 jours, `Secure` en HTTPS
  (`JOBPILOT_COOKIE_SECURE=1`).
- Routes protégées : `/api/me`, `/api/chat`, `/api/conversations`, `/api/cv/extract`,
  `/api/artefacts/*` ; `/api/health` et la page de connexion restent accessibles.
- Tous les utilisateurs connectés partagent le même espace de conversations.

## Déploiement via Blueprint (recommandé)

1. Dans Render : **New > Blueprint**, sélectionner le dépôt
   `frankigoes6/jobpilot` (branche `main`).
2. Render lit `render.yaml` et crée le Web Service `jobpilot` (plan Free, health check
   `/api/health`).
3. Renseigner les variables `sync: false` demandées (au minimum `OPENCODE_API_KEY`,
   `JOBPILOT_UI_USER`, `JOBPILOT_UI_PASSWORD`, puis Turso et les clés live si
   souhaitées).
4. Déployer et vérifier `GET /api/health`.

### Création manuelle

Créer un **Web Service** Python (plan Free) avec :

- Build Command : `pip install -r requirements-api.txt && cd frontend && npm ci && npm run build`
- Start Command : `uvicorn src.api.server:app --host 0.0.0.0 --port $PORT`
- Health Check Path : `/api/health`
- Variables : `PYTHON_VERSION=3.12.8`, `NODE_VERSION=22.14.0`, `OPENCODE_API_KEY`,
  `JOBPILOT_UI_USER`, `JOBPILOT_UI_PASSWORD`, `JOBPILOT_SESSION_SECRET`,
  `JOBPILOT_COOKIE_SECURE=1`, et les variables optionnelles ci-dessus.

## Plan Free et limites

- **Cold start** : le service s'endort après une période d'inactivité ; le premier accès
  peut prendre environ 1 minute.
- **Disque éphémère** : les artefacts produits et les données de session non stockées
  dans Turso sont perdus à chaque redémarrage ou redéploiement. Les conversations et le
  CV attaché à une conversation sont conservés si Turso est configuré. Les outils Excel
  de suivi restent côté backend/CLI pour l'évaluation et ne sont plus exposés dans l'UI.
- **Ressources** : une seule instance Free, pas de montée en charge, pas de disque
  persistant, pas de sauvegarde automatique de `out/`.
- **Sécurité** : un seul mot de passe partagé, pas de limitation de tentatives de
  connexion côté application ; ne pas réutiliser ce mot de passe ailleurs.
- **Quotas externes** : Jooble environ 100 requêtes par jour (API gratuite sans carte
  bancaire, plafond quotidien côté code), La bonne alternance 60 appels par minute
  (authentification requise), quota du fournisseur LLM OpenCode Go ; la recherche live
  est mise en cache positif 10 minutes et en cache négatif 30 secondes en mémoire.
- **Build** : toute modification du frontend nécessite un nouveau build Render
  (`npm ci && npm run build`).

## Lancement local

```bash
cp .env.example .env  # puis renseigner OPENCODE_API_KEY
uv sync
cd frontend && npm ci && npm run build && cd ..
# Pour activer l'auth en local, exporter les variables (PowerShell : $env:...):
# export JOBPILOT_UI_USER=... JOBPILOT_UI_PASSWORD=...
uv run uvicorn src.api.server:app --port 8000
```

Ouvrir <http://127.0.0.1:8000>. Sans `JOBPILOT_UI_USER` / `JOBPILOT_UI_PASSWORD`,
l'API locale est ouverte (auth désactivée).
