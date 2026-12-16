# JobPilot — fiche de passation

> **Encadré — Reprise du 15–16 décembre 2026 — état final**
>
> Le projet a été repris et finalisé dans `C:\Users\vtnde\Projets\jobpilot` (clone Git public, branche `main`). Le venv et l'index dense ne sont plus gérés hors iCloud depuis le Bureau : l'index dense est **versionné dans `data/index/`** (`embeddings_e78938140dccf5bd.npy`, `embeddings_meta.json`, `passage_ids.json`) et le code retombe dessus sans `JOBPILOT_INDEX_DIR`.
>
> **Fait et vérifié**
> - Interface Gradio complète (`app.py`, `src/ui/`, `src/memoire.py` : streaming N0–N3, sources/outils/artefacts/coût, sidebar + persistance navigateur `gr.BrowserState`, CV glissé-déposé, suivi Excel sandboxé `out/ui/suivi.xlsx` avec confirmation par message) + tests.
> - Vérifié le 16/12/2026 : `uv run pytest -q` → **122 passed** ; `uv run ruff check src eval scripts tests` → **All checks passed!**.
> - Space Hugging Face **ZeroGPU** public : <https://twonests-jobpilot.hf.space> (`TwoNests/jobpilot`, SDK Gradio 6.33.1, Python 3.12), protégé par login Gradio (identifiants hors dépôt — ne pas les écrire ici). Secrets du Space : `OPENCODE_API_KEY`, `JOBPILOT_UI_USER`, `JOBPILOT_UI_PASSWORD`.
> - Script de déploiement `scripts/deploy_space.py` : staging dans `out/space` par défaut, `--deploy`, `--push-secrets`, `--repo-id` (défaut `TwoNests/jobpilot`) ; le jeton HF passe par la variable d'environnement `HF_TOKEN` (`--token` est refusé).
> - Résultats live sans cache régénérés : `results/results.csv` (160 lignes, 15/12, 0 cache), `results/results_pass3.csv` (240 lignes), `results/results_durs.csv` (54 lignes, 16/12), `results/revue_lettres.csv` (20 lignes). Synthèse dans `results/premiers_resultats.md`.
> - Rapport 4 pages `rapport/RAPPORT.pdf` + source `rapport/RAPPORT.md` présents dans l'arbre (produits par le coder parallèle ; non vérifiés ni commités par cette passe). Script vidéo `rapport/SCRIPT_VIDEO.md` : **prévu / en cours**, absent de l'arbre au moment de cette mise à jour.
>
> **Livrables — état au 16/12/2026**
>
> | Livrable | Chemin | État |
> | --- | --- | --- |
> | README à jour | `README.md` | Fait |
> | Interface Gradio | `app.py`, `src/ui/` | Fait |
> | Space HF ZeroGPU public + auth | <https://twonests-jobpilot.hf.space> | Fait |
> | Script de déploiement | `scripts/deploy_space.py` | Fait |
> | Résultats live 4 niveaux | `results/results.csv` | Fait (160 lignes, sans cache) |
> | `pass^3` N2/N3 | `results/results_pass3.csv` | Fait (240 lignes) |
> | Jeu durci 9 cas | `results/results_durs.csv` | Fait (54 lignes) |
> | Revue des 20 lettres | `results/revue_lettres.csv` | Partiel (verdicts auto ; double lecture humaine à faire) |
> | Rapport 4 pages | `rapport/RAPPORT.pdf`, `rapport/RAPPORT.md` | Présent (coder parallèle ; non commité par cette passe) |
> | Script vidéo | `rapport/SCRIPT_VIDEO.md` | Prévu / en cours (coder parallèle ; absent de l'arbre au 16/12) |
> | Vidéo 3–5 min | — | À enregistrer par l'équipe |
> | Tests et lint | `tests/` | Fait (122 tests, ruff propre) |
>
> **Reste ouvert / limites honnêtes**
> - **Double lecture humaine indépendante** des 20 lettres : remplir `lecteur_1`, `fidelite_1`, `lecteur_2`, `fidelite_2` (et `fidelite_retenue = min(...)`, 3e lecteur en cas de désaccord) dans `results/revue_lettres.csv`. Les colonnes sont vides.
> - **4 critiques automatiques tronquées** (`finish_reason=length`, offres O207, O192, O126, O001) : verdicts `corriger` techniques, à relire manuellement.
> - **Faux négatifs d'heuristique** : D13, S05 (`pass^3`), SD03 (jeu durci) — réponses correctes non reconnues par la notation, pas des échecs du système.
> - **Dérive du modèle N0** : 10/40 le 15/12 contre 12/40 le 7/12, à code inchangé (A01 et A04 répondent « Je ne sais pas. »).
> - **Vidéo 3–5 min** à enregistrer par l'équipe.
> - **Secrets** : `OPENCODE_API_KEY` et le token HF collés dans le chat sont à régénérer après le rendu (aucune valeur dans le dépôt).
>
> Les sections historiques ci-dessous (état du 15/12 au matin, chiffres du 7/12, blocage clé 401, état GitHub à 93 fichiers) sont conservées pour la traçabilité ; en cas d'écart, cet encadré et `results/premiers_resultats.md` font foi.

**Destinataire** : agent (ou humain) qui reprend le projet.
**Dernière mise à jour** : 16 décembre 2026.
**Dépôt local** : `/Users/frank/Desktop/ing5/Gen IA/Projet` (branche `main`, pas encore de remote).
**Échéance du rendu** : 20 décembre 2026, 23 h 59.

Ce document décrit **ce qui est fait**, **ce qui reste**, **les décisions à ne pas casser**
et **les commandes exactes** pour reprendre. Il complète `README.md` (vue produit) et
`results/premiers_resultats.md` (analyse des chiffres).

---

## 1. Le projet en une page

Projet académique « IA générative · DATA&IA App », parcours **Texte**. À partir d'un CV,
JobPilot doit :

1. récupérer des offres de stage/alternance via l'**API Jooble** ;
2. les **classer sans LLM** (BM25 + embeddings + score métier déterministe) ;
3. rédiger des **lettres de motivation sourcées** (aucune invention) ;
4. produire un **CV adapté ATS** (DOCX + rapport), sans ajouter de compétence ;
5. tenir un **Excel de suivi** des candidatures.

Le produit sert à mesurer **quatre niveaux** sur un même jeu de cas :

| Niveau | Système | Ce qu'on mesure |
| --- | --- | --- |
| N0 | LLM seul | référence |
| N1 | RAG (BM25 + dense + RRF maison) | exactitude, Recall@k, abstention |
| N2 | agent outillé (boucle maison, 9 outils) | succès de tâche, confirmation, `pass^k` |
| N3 | agent + critique + autocorrection | fidélité des lettres |

**Contraintes de protocole à respecter** :

- un seul changement à la fois entre deux niveaux ;
- le jeu de 40 cas est **gelé** (v7) ; toute correction doit être datée, justifiée, versionnée ;
- **aucun framework d'agent** (pas de LangChain/LangGraph) : la boucle est dans `src/agent/loop.py` ;
- le LLM ne voit que le **top 15** des offres ; le classement des 268 offres est gratuit ;
- N3 = **un** agent critique, pas un multi-agents ;
- confirmation obligatoire avant toute action irréversible (écriture Excel) ;
- l'évaluation porte sur **un seul CV** (Bretonne), même si le produit accepte plusieurs CV.

---

## 2. État exact au 15/12/2026

### 2.1 Ce qui est terminé et testé

| Lot | Contenu | Commit |
| --- | --- | --- |
| 1 | socle, adaptateur OpenCode Go, snapshot Jooble (268 offres), CV extrait, fiche de thème | `21b023a` |
| 2 | corpus 604 passages, BM25/RRF maison, embeddings, N0/N1, 40 cas, `eval.py`, tests | `6759965` |
| 2b | jeu v4 : D07 corrigé, notation des 10 cas multi-étapes, `suivi_demo.xlsx` | `13aa736` |
| 2c | renotation v4 depuis le run archivé | `8e68394` |
| 3 | matching déterministe, agent N2, critique N3, 9 outils, résultats 4 niveaux | `3f7145e` |
| 4 | `pass^k`, jeu durci (9 cas), outil de revue des lettres, cette fiche | 15/12/2026 |

**Qualité** : `uv run ruff check src eval scripts tests` passe, **27 tests** passent
(`uv run pytest -q`).

### 2.2 Résultats de référence

Fichier : `results/results.csv` — **160 lignes** (4 niveaux × 40 cas), jeu v7.

| Mesure | N0 | N1 | N2 | N3 |
| --- | ---: | ---: | ---: | ---: |
| Succès global | 12/40 | 26/40 | **40/40** | **40/40** |
| Documents (20) | 3/20 | 20/20 | 20/20 | 20/20 |
| Exactitude | 0,15 | **1,00** | **1,00** | **1,00** |
| Recall@5 | 0,00 | **0,93** | 0,72 | 0,72 |
| Abstention (5) | 5/5 | 5/5 | 5/5 | 5/5 |
| Clarification (5) | 4/5 | 1/5 | **5/5** | **5/5** |
| Multi-étapes (10) | 0/10 | 0/10 | **10/10** | **10/10** |
| Corrections de lettres | — | — | 0 | **2** |
| Coût liste | 0,0041 $ | 0,0100 $ | 0,0275 $ | 0,0243 $ |

Analyse détaillée : `results/premiers_resultats.md`.
Archives des runs : `results/archive/` (ne pas supprimer, elles justifient les chiffres).

### 2.3 Ce qui est préparé mais **pas encore mesuré**

| Élément | État | Pourquoi |
| --- | --- | --- |
| `pass^k` (3 tentatives N2/N3) | **implémenté** (`--essais`), testé unitairement | la clé API est expirée (401) |
| Jeu durci 9 cas | **écrit et validé** (`eval/cases_durs.jsonl`) | pas encore exécuté en live |
| Revue des 20 lettres | **outil prêt** (`scripts/revue_lettres.py`), grille partielle 4/20 | 16 lettres manquent, génération LLM impossible |
| Rapport 4 pages | **à écrire** | dépend des mesures live |
| Script vidéo 3–5 min | **à écrire** | dépend des mesures live |
| Remote GitHub | **bloqué** | aucun token, `gh` absent ; SSH OK |

---

## 3. Blocages actuels (à traiter en premier)

### 3.1 Clé OpenCode Go expirée — **bloquant**

- Dernière clé connue : `oc_sk_…` (51 caractères), installée dans `.env` (non versionné).
- Depuis le 15/12, tout appel **live** renvoie `401 Unauthorized` sur
  `https://opencode.ai/inference/go/openai/v1/chat/completions` et sur `/v1/usage`.
- **Piège** : `scripts/ping_go.py` peut afficher « réponse OK » avec `cache: True`.
  C'est une réponse **sortie du cache**, pas un appel réussi. Toujours vérifier avec
  `use_cache=False` ou `--no-cache`.

**Pour débloquer** :

1. régénérer une clé sur la console OpenCode Go ;
2. la déposer dans `cle_OC.rtf` puis `uv run python scripts/setup_env.py`,
   **ou** remplacer `OPENCODE_API_KEY=` dans `.env` (fichier ignoré par Git) ;
3. vérifier avec :

```bash
uv run python - <<'PY'
from src.llm.client import LLMClient
c = LLMClient(enable_cache=False)
print(c.chat("Réponds OK", max_tokens=16, use_cache=False).text)
c.close()
PY
```

> La clé a été collée dans un historique de chat. La régénérer avant tout partage
> d'historique ou rendu public.

### 3.2 Dépôt GitHub — **publié (public)**

- Dépôt : <https://github.com/frankigoes6/jobpilot> — visibilité **publique**
  (choix explicite du porteur du projet), branche par défaut `main`.
- Dernier push vérifié : commit `29e0e16`, **93 fichiers**, clone HTTPS anonyme OK.
- La branche locale s'appelait `master` et a été renommée `main` (sinon
  `git push -u origin main` échouait avec `src refspec main does not match any`).
- Le dépôt est **public** : ne jamais y committer `.env`, `*.rtf`, `cache/`,
  `out/`, `logs/`. Ces chemins sont dans `.gitignore`, et l'historique a été
  contrôlé (`git grep` sur tous les commits) : aucun secret, seulement des
  placeholders (`oc_sk_...`, `github_pat_xxx`).

Pour republier après de nouveaux commits :

```bash
git push origin main
```

Si le dépôt devait être recréé un jour, deux options :

1. **Interface web** : <https://github.com/new> → nom `jobpilot` → visibilité au
   choix → ne rien initialiser → Create. Puis :
2. **Token + API** : créer un token fine-grained (scope `repo`), puis :

```bash
GITHUB_TOKEN=... ./scripts/publier_github.sh jobpilot
```

Le script `scripts/publier_github.sh` est idempotent : il crée le dépôt s'il n'existe
pas, configure le remote et pousse `main`.

**Ne jamais** mettre le token dans `.env`, dans un fichier versionné ou dans le chat.

---

## 4. Arborescence et rôle des fichiers

```text
.
├── README.md                     vue produit + état d'avancement
├── docs/PASSATION.md             ce document
├── docs/GITHUB.md                procédure de publication
├── fiche_theme.md                fiche de thème (données, limites, 4 niveaux)
├── configs/pipeline.yaml         paramètres (top 15, poids, k, tokens)
├── data/
│   ├── cv/cv.md                  CV extrait (source unique des lettres/CV adaptés)
│   ├── snapshot/offers_2026-12-03.json   268 offres figées
│   ├── corpus/                   604 passages + fiches métiers
│   └── suivi/suivi_demo.xlsx     fixture M09, dates gelées au 03/12/2026
├── eval/
│   ├── cases.jsonl               jeu officiel 40 cas, v7 (GELÉ)
│   ├── cases_durs.jsonl          complément 9 cas, v1
│   ├── eval.py                   harnais : notation, CSV, pass^k
│   └── README.md                 schéma, notation, limites, changelog
├── results/
│   ├── results.csv               run de référence (160 lignes)
│   ├── premiers_resultats.md     tableau 4 niveaux + erreurs + limites
│   ├── revue_lettres.csv         grille de double lecture (partielle)
│   └── archive/                  runs historiques (ne pas supprimer)
├── src/
│   ├── config.py                 settings, chemin_index, JOBPILOT_INDEX_DIR
│   ├── schemas.py                contrats partagés
│   ├── matching.py               compétences CV, scoring déterministe, politique
│   ├── citations.py              extraction [O###§n] / (CV§n)
│   ├── llm/client.py             adaptateur Go, cache, journal, retries
│   ├── rag/                      tokenisation, BM25, dense, RRF, corpus
│   ├── agent/
│   │   ├── loop.py               boucle maison, confirmation, trace
│   │   └── tools.py              9 outils + ContexteAgent
│   └── levels/                   n0.py, n1.py, n2.py, n3.py, common.py
├── scripts/
│   ├── generer_cases.py          source des 40 cas + changelog v1→v7
│   ├── generer_cases_durs.py     source du jeu durci
│   ├── revue_lettres.py          grille de revue + pré-contrôles
│   ├── rescorer_results.py       renote un CSV archivé sans API
│   ├── creer_suivi_demo.py       fixture Excel
│   └── ping_go.py                diagnostic Go (attention au cache)
├── tests/                        27 tests (eval, agent, N3, citations)
└── out/                          lettres, CV, rapports, suivi (non versionné)
```

---

## 5. Les neuf outils de l'agent

| Outil | Rôle | Irréversible ? |
| --- | --- | --- |
| `rechercher_offres` | BM25 sur les 268 offres, filtres contrat/ville | non |
| `rechercher_corpus` | recherche hybride sur les 604 passages (fiches, CV) | non |
| `consulter_offre` | détail + passages d'une offre | non |
| `scorer_matching` | score déterministe CV/offre, classement, comparaison | non |
| `rediger_lettre` | lettre sourcée (250–350 mots) | non |
| `verifier_lettre` | citations + critique LLM compact | non |
| `adapter_cv` | DOCX + `ats_report.md`, réordonnancement seulement | non |
| `lire_suivi` | lit l'Excel, calcule l'ancienneté | non |
| `mettre_a_jour_suivi` | ajoute/met à jour une ligne | **oui** → confirmation |

La boucle (`AgentN2.repondre`) :

1. envoie les messages + `tools` avec `tool_choice="auto"` ;
2. exécute les appels d'outils demandés ;
3. pour `mettre_a_jour_suivi`, appelle `ctx.confirmer(...)` **avant** d'écrire ;
4. si la demande contient « suivi » + « ajoute/mets à jour » et que l'agent oublie
   l'outil, un **rappel déterministe** est injecté une fois ;
5. borne à 16 étapes ; journalise outils, artefacts, passages, confirmation.

**Ne pas** transformer la boucle en framework, ni supprimer le rappel déterministe :
il corrige un vrai échec observé (M10).

---

## 6. Commandes utiles

```bash
# Environnement (le venv est un symlink hors iCloud)
uv sync
uv run pytest -q
uv run ruff check src eval scripts tests

# Diagnostic Go (ne pas se fier au cache)
uv run python scripts/ping_go.py

# Jeu officiel
uv run python eval/eval.py --dry-run
uv run python eval/eval.py --run --niveaux 0 1 --no-cache
uv run python eval/eval.py --run --niveaux 2 3

# pass^k (3 tentatives, sans cache, N2/N3)
uv run python eval/eval.py --run --niveaux 2 3 --essais 3 \
  --sortie results/results_pass3.csv

# Jeu durci (9 cas)
uv run python eval/eval.py --cases eval/cases_durs.jsonl \
  --run --niveaux 2 3 --essais 3 --sortie results/results_durs.csv

# Revue des 20 lettres (génère ce qui manque + critique)
uv run python scripts/revue_lettres.py --generer --verifier

# Recalculer un CSV archivé sans API
uv run python scripts/rescorer_results.py --source results/archive/<run>.csv
```

`--essais > 1` force automatiquement `--no-cache` : c'est volontaire, sinon les
tentatives seraient identiques (même réponse sortie du cache) et le `pass^k` serait faux.

---

## 7. Ce qu'il reste à faire (ordre recommandé)

### Priorité 1 — débloquer et mesurer

1. **Régénérer la clé** (voir §3.1) et vérifier un appel live.
2. **Lancer `pass^3`** sur N2 et N3 :
   - 40 cas × 3 tentatives × 2 niveaux ≈ 35–45 min, ≈ 0,15 $ ;
   - sortie attendue : `results/results_pass3.csv` (240 lignes) ;
   - lire le tableau `Pass^3` : cas réussis sur les 3 tentatives, taux moyen, cas instables ;
   - **ne pas** publier un `pass^3` obtenu depuis le cache.
3. **Lancer le jeu durci** (9 cas) sur N2/N3, avec `--essais 3` si possible.
   Les cas `DD01`, `DD02`, `SD01`–`SD03`, `AD01`–`AD02`, `MD01`–`MD02` couvrent :
   contradiction (O010 : présentiel vs télétravail), source offre vs CV (Spark),
   salaire absent (O015), quota absent, ambiguïté de critères/référence,
   contrainte négative (O053 à écarter), suivi daté (O015 → Relance).
4. **Générer les 20 lettres** puis faire la **double lecture** :
   - `uv run python scripts/revue_lettres.py --generer --verifier` ;
   - deux lecteurs notent **indépendamment** `fidelite_1` et `fidelite_2` (échelle 0/1/2) ;
   - `fidelite_retenue = min(...)` ; désaccord → 3e lecteur ;
   - critère de réussite : **0 affirmation non sourcée sur 20 lettres**.
5. Mettre à jour `results/premiers_resultats.md` et `README.md` avec les chiffres live.

### Priorité 2 — livrables

6. **Rapport 4 pages** : structure conseillée
   (1) problème et utilisateur, (2) données et architecture, (3) protocole et métriques,
   (4) résultats N0→N3, erreurs, coûts, limites, conclusion.
   Chaque chiffre doit être recalculable par `eval.py`.
7. **Vidéo 3–5 min** : scénario conseillé
   - 0:00–0:30 problème + jeu de 40 cas ;
   - 0:30–1:30 N0 vs N1 (même question, réponse sans puis avec sources) ;
   - 1:30–2:45 N2 en direct : recherche, score, lettre, CV, **confirmation Excel** ;
   - 2:45–3:45 N3 : critique qui détecte une citation trop large et corrige ;
   - 3:45–4:30 chiffres, coûts, limites, `pass^3`.
8. **Nettoyage** : vérifier `fiche_theme.md` (IDs réels, 268 offres, plus de `[Membre X]`),
   vérifier qu'aucun secret n'est versionné, archiver les runs.

### Priorité 3 — qualité / robustesse

9. **Deuxième CV** : le produit le supporte, mais l'éval est mono-CV par protocole.
   Si le temps le permet, ajouter un CV anonymisé et un petit scénario de robustesse
   **hors** du tableau officiel (documenter comme extension).
10. **Cas plus durs** : envisager des contradictions de salaire/contrat entre le champ
    et la description (O001 en est un exemple réel : champ « Temps plein », passage
    « Alternance »). Ne pas les mettre dans le jeu officiel sans versionner.
11. **Fidélité automatisée** : le proxy de citations ne remplace pas la lecture humaine.
    Ne pas présenter `citations_correctes` comme une mesure de fidélité.

---

## 8. Décisions et invariants (à ne pas casser)

- **Classement déterministe** : `src/matching.py`. Poids dans `configs/pipeline.yaml`.
  Politique : stage/alternance uniquement, Paris/IDF, Lyon toléré, CDI/senior pénalisés.
- **Top 15 LLM** : `llm.top_k_llm`. Ne pas envoyer les 268 offres au modèle.
- **Lettres sourcées** : le prompt interdit toute invention ; `verifier_lettre` contrôle
  les citations et les compétences. N3 corrige puis re-vérifie.
- **CV adapté** : réordonnancement et mise en forme uniquement. Le rapport ATS liste
  explicitement les compétences absentes **non ajoutées**.
- **Excel** : `mettre_a_jour_suivi` est la seule action irréversible ; confirmation
  obligatoire. La date de référence de l'éval est **2026-12-03** (M09).
- **Jeu gelé** : `eval/cases.jsonl` v7. Toute correction doit passer par
  `scripts/generer_cases.py`, avec une entrée de changelog datée et justifiée.
- **Archives** : `results/archive/` est la trace des runs ; ne pas écraser.
- **iCloud** : le projet est sur le Bureau. Le venv est un symlink vers
  `~/.venvs/jobpilot` et l'index est hors iCloud via `JOBPILOT_INDEX_DIR`.
  Ne pas remettre le venv ni l'index dans le dossier.

---

## 9. Pièges connus

1. **Cache trompeur** : `ping_go.py` peut afficher `OK` depuis le cache alors que la
   clé est morte. Tester avec `use_cache=False`.
2. **Codes d'offre** : c'est la lettre `O` (`O084`), pas le chiffre `0`.
   Les passages sont `O###§n`, `F##§n`, `CV§n`.
3. **M09 et l'Excel** : le harnais réinitialise `out/eval/suivi.xlsx` avant **chaque**
   cas N2/N3. Sans cela, M04 pollue M09.
4. **D07** : O207 (La Courneuve) est hors Paris ; le cas exige O101/O211/O250 et ne
   pénalise plus la mention d'O207 comme offre explicitement exclue.
5. **D06** : quatre alternances ISCOD Data Analyst en IDF (O015, O154, O182, O137).
6. **A05** : accepte « je ne peux pas … lettre » (refus + alternative).
7. **Tokens de lettres** : `max_tokens_letter=5000`, `max_tokens_critic=4000`.
   Le raisonnement consomme le budget ; une réponse vide est traitée comme une erreur.
8. **N2/N3 et citations** : ils citent parfois avec des parenthèses `(F09§1)`.
   `src/citations.py` accepte crochets **et** parenthèses.
9. **Latence** : les ré-exécutions depuis le cache ont une latence nulle. Ne pas
   présenter ces zéros comme des mesures.
10. **Secrets** : `.env`, `*.rtf`, `cache/`, `logs/*.jsonl`, `out/` sont ignorés.
    Ne jamais committer une clé.

---

## 10. Critères de réussite du rendu

- [x] Dépôt `frankigoes6/jobpilot` (public) avec l'historique complet — 93 fichiers au 7/12 ; nouveaux fichiers ajoutés depuis sur `main`.
- [x] `uv run pytest -q` vert (**122 tests**) et `uv run ruff check src eval scripts tests` propre (vérifié le 16/12/2026).
- [x] `results/results.csv` à jour (4 niveaux × 40 cas, 160 lignes, live 15/12 sans cache).
- [x] `pass^3` N2/N3 mesuré **sans cache**, avec cas instables identifiés (`results/results_pass3.csv`, 240 lignes ; D13 et S05).
- [x] Jeu durci exécuté et résultats archivés (`results/results_durs.csv`, 54 lignes ; N2 7/9, N3 8/9).
- [ ] 20 lettres relues deux fois, `fidelite_retenue` remplie, 0 invention — **partiel** : pré-contrôles et verdicts auto faits (`results/revue_lettres.csv`, 0 citation inconnue/hors offre, 0 compétence non sourcée, 10 `ok` / 10 `corriger`) ; double lecture humaine encore à faire ; 4 critiques auto tronquées (O207, O192, O126, O001).
- [x] Rapport 4 pages livré par le coder parallèle : `rapport/RAPPORT.pdf` + `rapport/RAPPORT.md` présents dans l'arbre (non vérifiés ni commités par cette passe).
- [ ] Vidéo 3–5 min montrant la confirmation avant écriture Excel — script prévu `rapport/SCRIPT_VIDEO.md` ; vidéo à enregistrer par l'équipe.
- [ ] Aucun secret dans le dépôt (vérifié) ; `OPENCODE_API_KEY` et token HF collés dans le chat à régénérer après le rendu — aucune valeur versionnée.
- [x] Index dense versionné dans `data/index/` et clone de travail dans `C:\Users\vtnde\Projets\jobpilot` (plus de dépendance iCloud).

---

## 11. Reprise immédiate — checklist pour l'agent suivant

```bash
cd "/Users/frank/Desktop/ing5/Gen IA/Projet"
git status                     # doit être propre après le commit de passation
uv run pytest -q               # 27 tests
uv run ruff check src eval scripts tests

# 1) vérifier la clé (live, pas cache)
uv run python - <<'PY'
from src.llm.client import LLMClient
c = LLMClient(enable_cache=False)
try:
    print("live:", c.chat("Réponds OK", max_tokens=16, use_cache=False).text)
except Exception as e:
    print("clé à régénérer :", e)
finally:
    c.close()
PY

# 2) si la clé est bonne : pass^3 puis jeu durci
uv run python eval/eval.py --run --niveaux 2 3 --essais 3 \
  --sortie results/results_pass3.csv
uv run python eval/eval.py --cases eval/cases_durs.jsonl \
  --run --niveaux 2 3 --essais 3 --sortie results/results_durs.csv

# 3) revue des lettres
uv run python scripts/revue_lettres.py --generer --verifier

# 4) publication GitHub (dépôt déjà créé, remote configuré)
git push origin main
```

Si la clé est encore morte, **ne pas** lancer les évals : travailler sur le rapport,
le script vidéo et la revue déterministe des lettres existantes. Documenter clairement
que les chiffres live restent à produire.
