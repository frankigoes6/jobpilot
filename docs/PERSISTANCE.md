# Persistance des conversations

Les conversations JobPilot sont stockées côté serveur dans un espace partagé unique.
Il n'y a pas de comptes multiples, pas d'inscription et pas de rôles : l'authentification
unique existante (`JOBPILOT_UI_USER` / `JOBPILOT_UI_PASSWORD`) protège l'API et tous
les utilisateurs connectés voient les mêmes conversations. Il n'y a pas de clé par
utilisateur.

## Choix : Turso (libSQL)

Turso est retenu pour la production :

- Offre gratuite 2026 : 100 bases, 500M lectures de lignes et 10M écritures de lignes par mois, sans carte bancaire.
- Base SQLite exposée en SQL over HTTP (`/v2/pipeline`, protocole Hrana), aucun driver supplémentaire : `httpx` suffit.
- Pas de mise en pause pour inactivité (contrairement à Supabase).

Alternatives écartées :

- Neon free : exige un driver PostgreSQL supplémentaire.
- Supabase free : projet mis en pause après 7 jours d'inactivité.
- Render Postgres free : expire après 30 jours.
- Cloudflare D1 : demande un compte et une API dédiées.

## Créer la base Turso

Avec la CLI Turso :

```bash
turso db create jobpilot
turso db show jobpilot --http-url
turso db tokens create jobpilot
```

La commande `turso db show jobpilot --http-url` renvoie une URL du type
`libsql://jobpilot-xxx.turso.io` (ou `https://...`). Le client la normalise
automatiquement vers `https://.../v2/pipeline`.

## Variables sur Render

À saisir dans le dashboard Render (service `jobpilot`, environnement) :

| Variable | Valeur |
| --- | --- |
| `TURSO_DATABASE_URL` | URL de la base, par exemple `libsql://jobpilot-xxx.turso.io` |
| `TURSO_AUTH_TOKEN` | token créé par `turso db tokens create jobpilot` |

Les deux variables sont déclarées en `sync: false` dans `render.yaml` : elles ne
sont jamais commitées. Sans elles, l'application bascule en SQLite local.

## Repli SQLite local

Si `TURSO_DATABASE_URL` ou `TURSO_AUTH_TOKEN` est absent, ou pour les tests et le
développement local, le stockage utilise SQLite (module `sqlite3` de la bibliothèque
standard) dans `out/ui_state/jobpilot.db`. Le chemin est surchargeable avec
`JOBPILOT_DB_PATH`. Ce fichier vit sur le disque local : sur Render (système de
fichiers éphémère) il n'est pas persistant d'un redéploiement à l'autre.

Si Turso est configuré mais indisponible (réseau, HTTP, réponse invalide), l'API
répond 503 avec `{"detail": "..."}` et le frontend bascule en stockage local.
Le token n'apparaît jamais dans les messages d'erreur ni dans les logs.

## API

Routes protégées par l'authentification existante :

- `GET /api/conversations` : `{"backend": "turso" | "local", "persistant": bool, "conversations": [...]}`.
- `PUT /api/conversations/{conv_id}` : corps `{"conversation": {...}, "metas": {...}}`, réponse `{"ok": true, "id": ..., "updated_at": ...}`.
- `DELETE /api/conversations/{conv_id}` : `{"ok": true}`, idempotent.

Validation : identifiant `^[A-Za-z0-9_-]{1,80}$`, `conversation.id` égal à l'identifiant
de l'URL, `messages` liste, `titre` chaîne, payload JSON de 5 Mo maximum.

Table unique :

```sql
CREATE TABLE IF NOT EXISTS jobpilot_conversations (
  id TEXT PRIMARY KEY,
  titre TEXT NOT NULL,
  payload TEXT NOT NULL,
  updated_at REAL NOT NULL
);
```

`payload` contient le JSON `{"conversation": {...}, "metas": {...}}`.

## Limites

- **Espace partagé unique** : pas de comptes multiples, pas de séparation par
  utilisateur ; toutes les personnes connectées voient et peuvent modifier les mêmes
  conversations.
- **Synchronisation** : le frontend envoie les conversations utiles au serveur, avec le
  CV attaché à la conversation ; les messages et le CV markdown sont donc conservés
  dans Turso. En cas d'indisponibilité de Turso (503), le frontend bascule en stockage
  local du navigateur et le signale dans le footer.
- **Non persisté** : les artefacts produits et les journaux restent sur le disque local
  du serveur (éphémère sur Render). Le suivi Excel n'est plus exposé dans l'interface
  (mécanique conservée côté backend/CLI pour l'évaluation).
- **Taille** : payload JSON limité à 5 Mo par conversation ; les identifiants sont
  limités à 80 caractères (`^[A-Za-z0-9_-]{1,80}$`).
- **Rotation des secrets** : changer `TURSO_AUTH_TOKEN` dans le dashboard Render en cas
  de fuite ; le token n'est jamais renvoyé au navigateur ni journalisé dans les erreurs.

## Tests

```bash
uv run pytest -q tests/test_persistance.py tests/test_api.py
uv run ruff check src tests
```
