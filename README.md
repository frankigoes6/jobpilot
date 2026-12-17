# JobPilot - assistant de candidature sourcé et mesuré

🎥 [Vidéo de démonstration (7 min 39)](rapport/demo.mp4)

Projet **« IA générative · DATA&IA App »**, parcours **Texte** (LLM, RAG, agent), ECE Paris Ing5.
Équipe : Denis Vautrin, Mathis Bretonne, Frank Braud.
Dépôt : <https://github.com/frankigoes6/jobpilot> (branche `main`).

## Accès à la démo

- URL : <https://jobpilot-m0h0.onrender.com>
- Identifiant : `jury`
- Mot de passe : `5WT_g7a_FzMkyzui3BXcc2NS`
- Accès protégé par cookie de session (identifiants de démonstration pour le jury) ; aucun autre secret n'est versionné dans le dépôt.
- Render plan Free : prévoir environ 1 min de cold start au premier accès.

## Ce que fait l'application

- **Chat en streaming SSE** token par token pour les niveaux **N0** (LLM seul), **N1** (RAG), **N2** (agent outillé) et **N3** (agent + critique), avec les étapes d'outils en direct.
- **Mémoire conversationnelle** : les 10 derniers messages restent exacts, les plus anciens sont fusionnés par le LLM dans un résumé glissant.
- **CV glissé-déposé** (PDF, DOCX, TXT, MD) attaché à la conversation, avec retour au CV du projet (`data/cv/cv.md`) sans écraser aucun fichier du dépôt.
- **Modèles de documents** : modal « Paramètres » (bouton engrenage en bas de la sidebar gauche) avec cartes d'aperçu fidèles aux DOCX pour le CV (ATS, Moderne, Compact) et la lettre (Classique, Moderne, Compact) ; choix conservé dans le navigateur et envoyé à chaque requête (`template_cv`, `template_lettre`).
- **Paramètres** : modal regroupant niveau N0-N3, effort de raisonnement (`low` par défaut, `medium`, `high`, transmis au backend et aux appels LLM N0-N3/outils lettre), apparence Système/Clair/Sombre et option « Réduire les animations » ; réglages persistés dans le navigateur (localStorage `jobpilot_chat_state_v1`), le défaut `low` et les réglages par défaut ne changent pas le comportement d'évaluation.
- **Outils documentaires structurés** : génération de CV adapté (JSON + DOCX selon modèle) et de lettre sourcée (JSON + MD + DOCX) à partir de blocs éditables (`src/documents/`), outils `lire_lettre`, `modifier_lettre`, `modifier_cv`, vérification locale et critique N3, correction ciblée par patchs (2 passes max) avec repli sur rédaction complète, archives de versions uniques et écritures transactionnelles.
- **Pied de réponse** : sources et citations, outils appelés, artefacts produits, offres citées cliquables (`Oxxx`), tokens, coût, latence et modèle.
- **Conversations persistées** dans Turso (si `TURSO_DATABASE_URL` et `TURSO_AUTH_TOKEN` sont définis), sinon dans SQLite local `out/ui_state/jobpilot.db`, avec repli navigateur.
- **Recherche live Jooble + La bonne alternance** : l'application cherche les offres **exclusivement en live**, sans repli ni fusion avec le snapshot. Jooble (API gratuite, environ 100 requêtes/jour, sans carte bancaire) et La bonne alternance (quota 60 req/min, authentification requise) sont branchés en production Render. Cache positif 10 min et cache négatif 30 s conservant le type d'erreur réel ; codes d'offres live au-delà de O268 (base calculée depuis le corpus, O269+) ; isolation par fournisseur (si l'un échoue ou renvoie une réponse malformée, l'autre peut quand même livrer des offres, recherche partielle live, jamais de snapshot) ; erreurs françaises explicites sans fuite de clé et description d'outil adaptée au mode strict. Si aucune offre live n'aboutit ou en cas d'erreur, un message explicite est affiché.
- Le mode évaluation/CLI (`eval/eval.py`, `scripts/revue_lettres.py`) conserve `repli_snapshot=True` pour garder les 40 cas gelés reproductibles ; l'application passe `offres={}`, `repli_snapshot=False` et `base_codes_live` calculée depuis le corpus.
- Les outils Excel de suivi restent réservés au backend/CLI et à l'évaluation (cas gelés M01/M04/M09/M10, MD01/MD02) ; l'interface ne les expose plus.
- **Nettoyage** : code mort et dépendances inutilisées retirés (source `adzuna`, `typer`/`shellingham`, helpers d'anciennes interfaces et health checks inutilisés).

## Sources live

- **API Jooble** : portail France <https://fr.jooble.org/api/about>, documentation REST <https://help.jooble.org/fr/support/solutions/articles/60001448238-documentation-de-la-jooble-rest-api>.
- **API La bonne alternance** : site public <https://labonnealternance.apprentissage.beta.gouv.fr/>, espace développeurs <https://api.apprentissage.beta.gouv.fr/fr/explorer>, documentation technique <https://api.apprentissage.beta.gouv.fr/fr/documentation-technique>.

## Lancement local minimal

```bash
uv sync
cp .env.example .env      # renseigner OPENCODE_API_KEY (ne jamais committer .env)
cd frontend && npm ci && npm run build && cd ..
uv run uvicorn src.api.server:app --port 8000
```

Ouvrir <http://127.0.0.1:8000>. Sans `JOBPILOT_UI_USER` / `JOBPILOT_UI_PASSWORD`, l'API refuse de démarrer ; en local, renseigner ces variables dans `.env`. Les clés live (`JOOBLE_API_KEY`, `LA_BONNE_ALTERNANCE_API_KEY`) sont optionnelles pour lancer l'application mais nécessaires pour afficher des offres live.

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
- **Revue des 20 lettres** (deux lecteurs **IA indépendants**, non humains, avec un troisième lecteur IA pour 3 désaccords ; `results/revue_lettres.csv`) : **17 accords, 3 désaccords arbitrés** — O199 (L1=2, L2=0, arbitre=0), O009 (L1=1, L2=2, arbitre=1), O039 (L1=2, L2=1, arbitre=0). Bilan retenu : **13 lettres fidèles (score 2)**, **2 glissements mineurs (score 1 : O009, O031)**, **5 non fidèles (score 0 : O001, O199, O230, O220, O039)**. Le critère **« 0 affirmation non sourcée sur les 20 lettres » n'est pas atteint**. Pré-contrôles automatiques : 0 citation inconnue, 0 citation hors offre, 0 compétence non sourcée ; les 4 critiques automatiques tronquées (O207, O192, O126, O001) et les alertes liées à des passages CV tronqués (O190, O178, O009, O031, O220, O230) sont à distinguer de la revue. Cause racine des 5 non-fidélités : l'inférence de contrat par mots-clés (`inferer_contrat`) sur des formules du snapshot comme « hors stage / alternance » produit des passages `[Oxxx§1]` au contrat erroné ; les lettres présentent alors le poste en alternance ou en stage alors que le snapshot (source de vérité) indique Temps plein (O001), CDI (O220), Intérimaire (O230) ou un contrat vide (O199, O039), ces deux dernières confondant une exigence d'expérience avec le contrat. O009 et O031 sont des glissements de formulation (stages « en traitement de données » au pluriel ; Java/SQL présentés comme mobilisés dans plusieurs projets alors que CV§3 n'atteste que C/Python).
- **Coût cumulé** des 3 CSV d'évaluation : **0,243455 $**.

Données brutes : [`results/`](results/) (`results.csv`, `results_pass3.csv`, `results_durs.csv`, `revue_lettres.csv`).

## Stack et architecture

FastAPI (backend) + React 19 / TypeScript / Vite / `@assistant-ui/react` (frontend) ; modèle et embeddings via OpenCode Go ; classement déterministe BM25 + embeddings + RRF ; agent maison sans framework (12 outils : `rechercher_offres`, `rechercher_corpus`, `consulter_offre`, `scorer_matching`, `lire_suivi`, `mettre_a_jour_suivi`, `rediger_lettre`, `verifier_lettre`, `adapter_cv`, `lire_lettre`, `modifier_lettre`, `modifier_cv`) ; `src/documents/` (modèles et rendus structurés CV/lettre) ; sources d'offres live Jooble et La bonne alternance ; Turso optionnel pour la persistance partagée ; `eval/eval.py` reste sur le snapshot versionné comme référence gelée. Tests : `uv run pytest -q` (268 passed backend), `cd frontend && npm test -- --run` (63 passed, 10 fichiers), `uv run ruff check src eval scripts tests` propre, `npm run build` OK.

## Documentation

- [`rapport/RAPPORT.pdf`](rapport/RAPPORT.pdf) (4 pages).
- [`eval/README.md`](eval/README.md) : protocole et jeu de test.
