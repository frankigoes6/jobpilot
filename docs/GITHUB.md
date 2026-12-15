# Publication sur GitHub

**État au 15/12/2026** : le dépôt local est propre et commité ; il n'a **pas encore de
remote**. `gh` n'est pas installé, aucun token n'est stocké sur la machine. En revanche,
la clé SSH est authentifiée :

```text
$ ssh -T git@github.com
Hi frankigoes6! You've successfully authenticated, but GitHub does not provide shell access.
```

Il manque donc uniquement la **création du dépôt** (GitHub ne la fait pas via SSH).

---

## Option A — interface web (la plus simple)

1. Ouvrir <https://github.com/new>.
2. Nom : `jobpilot` · Visibilité : **Private**.
3. **Ne rien initialiser** (pas de README, pas de `.gitignore`, pas de licence).
4. Cliquer sur **Create repository**.
5. Dans le terminal :

```bash
cd "/Users/frank/Desktop/ing5/Gen IA/Projet"
git remote add origin git@github.com:frankigoes6/jobpilot.git
git push -u origin main
```

---

## Option B — token + script (automatique)

1. Créer un token *fine-grained* sur <https://github.com/settings/tokens> avec :
   - **Repository access** : au moins la création de dépôt (ou « All repositories ») ;
   - **Permissions** : `Administration` → *Read and write* (fine-grained),
     ou scope `repo` pour un token classic.
2. Lancer, **sans mettre le token dans un fichier** :

```bash
cd "/Users/frank/Desktop/ing5/Gen IA/Projet"
GITHUB_TOKEN=github_pat_xxx ./scripts/publier_github.sh jobpilot
```

Le script :

- vérifie le compte via `GET /user` ;
- crée `jobpilot` en **privé** (`POST /user/repos`) ;
- tolère un dépôt déjà existant (HTTP 422) ;
- configure `origin` en SSH et pousse `main`.

---

## Vérifications après publication

```bash
git remote -v
git log --oneline | head
git status
```

Le dépôt doit contenir :

- le code (`src/`, `eval/`, `scripts/`, `tests/`) ;
- les données de travail (`data/snapshot`, `data/corpus`, `data/cv`, `data/suivi`) ;
- les résultats (`results/results.csv`, `results/premiers_resultats.md`) ;
- la documentation (`README.md`, `docs/PASSATION.md`, `docs/GITHUB.md`, `fiche_theme.md`).

Il ne doit **pas** contenir :

- `.env`, `cle_OC.rtf`, `jooble.rtf` (ignorés par `.gitignore`) ;
- `cache/`, `logs/*.jsonl`, `out/` (régénérables) ;
- le venv `.venv` (symlink hors iCloud) ;
- l'index dense (`JOBPILOT_INDEX_DIR`, hors dépôt).

## Si le push échoue

| Erreur | Cause | Solution |
| --- | --- | --- |
| `Repository not found` | dépôt non créé, ou mauvaise orthographe | créer le dépôt, vérifier le nom |
| `Permission denied (publickey)` | SSH non chargé | `ssh-add ~/.ssh/id_ed25519` puis `ssh -T git@github.com` |
| `remote origin already exists` | remote déjà configuré | `git remote set-url origin git@github.com:frankigoes6/jobpilot.git` |
| `GH013` / secret détecté | un secret a été commité | retirer le fichier, réécrire l'historique, régénérer la clé |

> Le token ne doit jamais être ajouté à `.env`, à un fichier versionné, ni collé dans
> un historique de chat. S'il a fuité, le révoquer immédiatement.
