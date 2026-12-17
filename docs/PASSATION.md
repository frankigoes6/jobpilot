# État du dépôt et reproductibilité

État du dépôt au **17 décembre 2026** : ce document décrit l'application déployée,
les mesures, les limites restantes et les commandes de vérification.

## 1. État actuel

- **Application** : FastAPI (`src/api/server.py`) + frontend React 19 / TypeScript /
  Vite / `@assistant-ui/react` (`frontend/`), déployée sur Render :
  <https://jobpilot-m0h0.onrender.com>. Identifiants transmis séparément, hors dépôt.
- **Niveaux** : N0 (LLM seul), N1 (RAG), N2 (agent outillé), N3 (agent critique +
  autocorrection), sélectionnables dans l'interface et tous implémentés dans
  `src/levels/`.
- **Évaluation** : jeu gelé v7 de 40 cas, inchangé ; `eval/eval.py` reste hors live et
  recalcule tous les chiffres depuis les CSV de `results/`. Le mode évaluation/CLI
  conserve `repli_snapshot=True` pour que les 40 cas restent reproductibles.
- **Tests** : `uv run pytest -q` donne **174 passed** ; `uv run ruff check src eval
  scripts tests` est propre ; `cd frontend; npm test -- --run` donne **8 fichiers / 50
  tests passés** ; `npm run build` passe (typecheck TypeScript + build Vite).
- **Dépôt** : public sur <https://github.com/frankigoes6/jobpilot>, branche `main`.

## 2. Architecture et fonctionnalités

1. **Interface web** FastAPI + React/assistant-ui.
2. **Streaming SSE** token par token pour N0 à N3 avec étapes d'outils, sources,
   artefacts, coût et tokens dans le pied de réponse.
3. **Sidebar conversations** avec repli mémorisé, suppression et « Nouvelle
   conversation ».
4. **Persistance partagée** : conversations stockées dans Turso (API Hrana HTTP) si
   `TURSO_DATABASE_URL` et `TURSO_AUTH_TOKEN` sont définis, sinon SQLite local
   `out/ui_state/jobpilot.db` (non persistant sur Render). Détails :
   [`PERSISTANCE.md`](PERSISTANCE.md).
5. **CV glissé-déposé** attaché à la conversation (PDF, DOCX, TXT, MD), avec retour au CV
   du projet et sans écrasement de `data/cv/cv.md`.
6. **Outils Excel de suivi** conservés côté backend/CLI pour les seuls cas d'évaluation
   gelés (M01/M04/M09/M10, MD01/MD02) ; l'interface ne les expose plus (ni case de
   confirmation, ni bouton de réinitialisation).
7. **Pastilles d'offres cliquables `Oxxx`** renvoyant vers l'offre.
8. **Recherche live d'offres strictement live** : l'application interroge Jooble (API
   gratuite, environ 100 requêtes/jour, sans carte bancaire) et La bonne alternance
   (quota 60 req/min, authentification requise), sans repli ni fusion avec le snapshot.
   Cache positif 10 min et cache négatif 30 s conservant le type d'erreur réel ; codes
   d'offres live au-delà de O268 (base calculée depuis le corpus, O269+) ; isolation par
   fournisseur (si l'un échoue ou renvoie une réponse malformée, l'autre peut livrer une
   recherche partielle live) ; erreurs françaises explicites sans fuite de clé et
   description d'outil adaptée au mode strict. Si aucune offre live n'aboutit ou en cas
   d'erreur, un message explicite est affiché. L'évaluation officielle reste hors live
   sur le snapshot gelé.
9. **Authentification UI** par cookie de session (`JOBPILOT_UI_USER` /
   `JOBPILOT_UI_PASSWORD`, `JOBPILOT_SESSION_SECRET`).
10. **Déploiement Render** : `render.yaml`, `requirements-api.txt`,
    `docs/RENDER.md`. URL actuelle : <https://jobpilot-m0h0.onrender.com>.
11. **Nettoyage** : code legacy et dépendances inutilisées retirés (source `adzuna`,
    `typer`/`shellingham`, helpers d'anciennes interfaces, health checks inutilisés).

## 3. Fonctionnalités de l'application

- Chat en français, niveaux N0 à N3 sélectionnables, rendu Markdown, citations et blocs
  d'offres cliquables.
- Étapes d'outils en direct (statut, outil en cours, succès ou refus) et métadonnées de
  réponse (tokens, coût, latence, modèle).
- Mémoire conversationnelle : 10 derniers messages exacts, résumé glissant au-delà.
- Conversations multiples persistées côté serveur (Turso ou SQLite local) ou dans le
  navigateur en mode local ; le footer indique le mode actif.
- Dépôt d'un CV par conversation (PDF, DOCX, TXT, MD, 5 Mo maximum côté API) et bouton
  « Revenir au CV du projet ».
- L'interface n'expose plus le suivi Excel ; la mécanique Excel reste dans le backend
  et la CLI pour les cas d'évaluation gelés (M01/M04/M09/M10, MD01/MD02), sans changer
  les mesures.
- Recherche live d'offres Jooble et La bonne alternance, strictement live, sans repli
  ni fusion snapshot.
- Authentification HTTP simple par cookie de session, déconnexion, page de connexion.

## 4. Où trouver les résultats, le rapport et les scripts

| Élément | Chemin |
| --- | --- |
| Résultats du jeu officiel (160 lignes) | `results/results.csv` |
| `pass^3` jeu officiel (240 lignes) | `results/results_pass3.csv` |
| Jeu durci (54 lignes) | `results/results_durs.csv` |
| Revue des 20 lettres | `results/revue_lettres.csv` |
| Synthèse détaillée | `results/premiers_resultats.md` |
| Harnais d'évaluation | `eval/eval.py`, cas `eval/cases.jsonl` et `eval/cases_durs.jsonl` |
| Revue des lettres | `scripts/revue_lettres.py` |
| Rapport 4 pages | `rapport/RAPPORT.pdf`, sources `rapport/RAPPORT.md` et `rapport/rapport.html` |
| Script vidéo | `rapport/SCRIPT_VIDEO.md` |
| Captures d'écran | `docs/screens/` |
| Déploiement | `docs/RENDER.md`, `docs/GITHUB.md`, `render.yaml` |
| Persistance | `docs/PERSISTANCE.md`, `src/api/persistance.py` |

Commandes de vérification :

```bash
uv run pytest -q
uv run ruff check src eval scripts tests
cd frontend
npm test -- --run
npm run build
```

Commandes de production des mesures (live, sans cache) :

```bash
uv run python eval/eval.py --run --niveaux 0 1 2 3 --no-cache
uv run python eval/eval.py --run --niveaux 2 3 --essais 3 --sortie results/results_pass3.csv
uv run python eval/eval.py --cases eval/cases_durs.jsonl --run --niveaux 2 3 --essais 3
uv run python scripts/revue_lettres.py --generer --verifier
```

## 5. Chiffres mesurés (15 et 16 décembre 2026)

- Jeu officiel (40 cas, sans cache) : N0 10/40, N1 26/40, N2 40/40, N3 40/40 ;
  exactitude documents 0,15 / 1,00 / 1,00 / 1,00 ; Recall@5 0,000 / 0,933 / 0,767 /
  0,850 ; abstention 5/5 partout ; multi-étapes 0/10, 0/10, 10/10, 10/10 ;
  corrections de lettres N3 : 3.
- `pass^3` : N2 38/40, N3 38/40 ; multi-étapes 10/10 aux deux niveaux ; 1 troncature N3
  (M03 e3) notée réussie.
- Jeu durci : N2 7/9, N3 8/9 ; SD03 faux négatif d'heuristique, MD01 instable en N2.
- Revue des 20 lettres (deux lecteurs **IA indépendants**, non humains, + arbitre IA
  pour 3 désaccords) : 17 accords, 3 désaccords arbitrés — O199 (L1=2, L2=0,
  arbitre=0), O009 (L1=1, L2=2, arbitre=1), O039 (L1=2, L2=1, arbitre=0). Bilan :
  **13 lettres fidèles (score 2)**, **2 glissements mineurs (score 1 : O009, O031)**,
  **5 non fidèles (score 0 : O001, O199, O230, O220, O039)**. Le critère « 0 affirmation
  non sourcée sur les 20 lettres » n'est **pas atteint**.
- Pré-contrôles automatiques : 0 citation inconnue, 0 citation hors offre, 0 compétence
  non sourcée ; 10 verdicts `ok`, 10 `corriger` (4 échecs techniques du critique LLM,
  6 alertes à distinguer de la revue indépendante).
- Coût cumulé des trois CSV : **0,243455 $** (coût liste indicatif, 454 lignes).

## 6. Limites connues et points ouverts

- **Revue des 20 lettres** : critère « 0 affirmation non sourcée » non atteint ; cause
  racine identifiée dans l'inférence de contrat par mots-clés (`inferer_contrat` sur
  `data/corpus/docs.json`) qui transforme des formules du snapshot comme « hors stage /
  alternance » en passages `[Oxxx§1]` au contrat erroné. Les lecteurs sont des IA
  indépendantes, pas des humains.
- **Évaluation mono-CV** (CV Bretonne) et **snapshot Jooble figé** au 03/12/2026 ;
  l'interface accepte d'autres CV mais hors tableau officiel.
- **Heuristiques d'évaluation** : faux négatifs D13, S05, SD03 malgré des réponses
  correctes sur le fond.
- **Dérive N0** : 10/40 contre 12/40 le 7 décembre (A01/A04), code inchangé.
- **Fiabilité du critique** : 4 réponses de critique vides ou tronquées ; coût et latence
  supplémentaires sans gain de succès automatique.
- **Render plan Free** : cold start d'environ 1 minute, disque éphémère (artefacts et
  CV importés hors conversations ne survivent pas à un redémarrage), pas de montée en
  charge ni de comptes multiples.
- **Persistance** : espace partagé unique protégé par un seul couple identifiant / mot de
  passe ; SQLite local non persistant sur Render ; Turso optionnel mais recommandé pour
  conserver les conversations.
- **Recherche live** : `JOOBLE_API_KEY` optionnelle (quota gratuit d'environ 100
  requêtes par jour, sans CB, cache positif 10 min et plafond quotidien côté code) ;
  `LA_BONNE_ALTERNANCE_API_KEY` requise pour La bonne alternance (API gratuite,
  authentification Bearer obligatoire, 60 appels/min) ; isolation par fournisseur,
  cache négatif 30 s conservant le type d'erreur réel ; aucun repli ni fusion snapshot
  dans l'application ; non mesurée par l'évaluation officielle.
- **Frontend** : les tests couvrent la logique (store, SSE, sync, formatage, sidebar,
  offres, Markdown, aperçu) mais pas un parcours navigateur de bout en bout.

## 7. Variables et secrets

Toutes les variables sont documentées sans valeurs dans `.env.example` et dans
`docs/RENDER.md`. Aucun secret n'est versionné : ne jamais committer `.env`, une clé API
ou un mot de passe. Les identifiants de la démo Render sont transmis séparément, hors
dépôt. En cas de doute : `git status`, puis recherche des motifs sensibles dans les
fichiers suivis.
