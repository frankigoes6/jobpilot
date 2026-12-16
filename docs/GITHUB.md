# Publication et workflow GitHub

**État au 16/12/2026** : le dépôt est **public** sur
<https://github.com/frankigoes6/jobpilot> (branche `main`, 187 fichiers suivis).
`origin` pointe sur `https://github.com/frankigoes6/jobpilot`, et `main` suit
`origin/main`. Render déploie cette branche via `render.yaml`
(voir [`RENDER.md`](RENDER.md)).

## Workflow courant

```powershell
git status
git add <fichiers>
git commit -m "<message impératif court>"
git push origin main
```

Avant chaque commit :

```powershell
uv run pytest -q
uv run ruff check src eval scripts tests
cd frontend
npm test
npm run build
cd ..
git status
```

Ne pousser que des commits vérifiés et laisser l'arbre de travail propre
(`git status` sans fichier modifié non commité).

## Fichiers suivis et exclus

Le dépôt contient :

- le code (`src/`, `frontend/`, `eval/`, `scripts/`, `tests/`) ;
- les données de travail (`data/snapshot`, `data/corpus`, `data/cv`, `data/suivi`,
  `data/index`) ;
- les résultats (`results/*.csv`, `results/premiers_resultats.md`) ;
- les livrables (`rapport/RAPPORT.pdf`, `rapport/RAPPORT.md`,
  `rapport/rapport.html`, `rapport/SCRIPT_VIDEO.md`, `docs/`, `docs/screens/`) ;
- le déploiement (`render.yaml`, `requirements-api.txt`, `.env.example` sans valeurs).

Il ne doit **pas** contenir :

- `.env` ou tout fichier de secrets (`*.rtf` sont ignorés par `.gitignore`) ;
- `cache/`, `logs/*.jsonl`, `out/` (régénérables) ;
- `.venv`, `frontend/node_modules/`, `frontend/dist/` ;
- l'index dense externe si `JOBPILOT_INDEX_DIR` pointe hors dépôt (l'index versionné
  dans `data/index/` reste suivi) ;
- les captures ou fichiers temporaires non destinés au dépôt.

## Aucun secret versionné

- Ne jamais ajouter `.env`, une clé API ou un token dans un fichier suivi, un message de
  commit, une capture ou un rapport ; le seul identifiant UI versionné est le couple de
  démo jury documenté dans la section « Accès à la démo » du `README.md`.
- Avant de committer, vérifier les fichiers modifiés :

```powershell
git diff --cached --name-only
Select-String -Path <fichiers_modifies> -Pattern 'cles API','mots de passe'  # verifier qu'aucun secret n'apparait
```

- Les variables `sync: false` de `render.yaml` (`OPENCODE_API_KEY`,
  `JOBPILOT_UI_USER`, `JOBPILOT_UI_PASSWORD`, `TURSO_DATABASE_URL`,
  `TURSO_AUTH_TOKEN`, `JOOBLE_API_KEY`, `LA_BONNE_ALTERNANCE_API_KEY`) se saisissent
  uniquement dans le dashboard Render.
- `.env.example` ne contient que des noms de variables et des valeurs d'exemple non
  sensibles.
- Si un secret a été exposé : le révoquer immédiatement, retirer le fichier de
  l'historique, puis régénérer la clé.

## Commandes de lancement local

```bash
uv sync
cp .env.example .env      # renseigner OPENCODE_API_KEY, ne jamais committer .env
cd frontend
npm ci
npm run build
cd ..
uv run uvicorn src.api.server:app --port 8000
```

Ouvrir <http://127.0.0.1:8000>. Tests :

```bash
uv run pytest -q                              # 175 tests backend
uv run ruff check src eval scripts tests
cd frontend
npm test                                      # 8 fichiers, 50 tests
npm run build
```

Évaluation et revue (commandes détaillées dans le `README.md`) :

```bash
uv run python eval/eval.py --dry-run
uv run python eval/eval.py --run --niveaux 0 1 2 3 --no-cache
uv run python scripts/revue_lettres.py --generer --verifier
```

## Vérifications après publication

```powershell
git remote -v
git log --oneline -5
git status
```

## Si le push échoue

| Erreur | Cause | Solution |
| --- | --- | --- |
| `Repository not found` | mauvaise URL ou authentification absente | vérifier `git remote -v` et les identifiants GitHub |
| `Authentication failed` | token ou identifiants expirés | se reconnecter avec un credential valide (jamais dans un fichier suivi) |
| `remote origin already exists` | remote déjà configuré | `git remote set-url origin https://github.com/frankigoes6/jobpilot` |
| `GH013` / secret détecté | un secret a été commité | retirer le secret, réécrire l'historique, régénérer la clé |

Le dépôt étant déjà créé et poussé, la création initiale via l'interface GitHub ou
`scripts/publier_github.sh` n'est utile qu'en cas de recréation complète.