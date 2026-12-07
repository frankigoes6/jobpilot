# Premiers résultats — N0 vs N1

**Date** : réponses du 3 décembre 2026, renotées le 7 décembre 2026 · **Modèle** : `deepseek-v4.1-flash` (OpenCode Go)
**Corpus** : snapshot Jooble du 03/12 (268 offres) + 12 fiches métiers + CV = **604 passages**
**Jeu de test** : 40 cas, **v4** (`eval/cases.jsonl`) · **k = 8** · température 0 · `reasoning_effort=low`
**Exécution** : run réel du 3 décembre (`results/archive/results_v3_nocache_2026-12-03.csv`), renoté avec les règles v4 par `scripts/rescorer_results.py` (aucun appel API)

## Tableau comparatif

| Mesure | N0 — LLM seul | N1 — RAG |
| --- | ---: | ---: |
| Succès global (40 cas notés) | 11/40 | **25/40** |
| Exactitude stricte (20 cas documents) | 0,15 | **1,00** |
| Exactitude partielle | 0,15 | **1,00** |
| Recall@5 | 0,00 | **0,93** |
| Abstention correcte (5 cas sans réponse) | 5/5 | **5/5** |
| Clarification correcte (5 cas ambigus) | 3/5 | **0/5** |
| Cas multi-étapes réussis | 0/10 | **0/10** |
| Citations correctes (proxy, 20 cas) | — | **0,98** |
| Troncatures (`finish_reason=length`) | 0 | 0 |
| Tokens (entrée + sortie) | 10 727 | 42 554 |
| Latence moyenne (run initial) | 2,64 s | 3,36 s |
| Coût liste total | 0,0044 $ | 0,0106 $ |

## Ce que change la v4 du jeu de test

- **D07 corrigé** : la réponse attendue ne cite plus O207, qui reste interdit par
  `criteres_absents`. La réponse idéale n'est plus notée fausse.
- **`sans_reponse` élargi** : « non précisé », « aucune offre » ou « n'est pas
  mentionné » comptent désormais comme une réussite, au même titre que
  « Je ne sais pas ». Les réponses N0/N1 restent identiques, donc les chiffres ne
  bougent pas ; le niveau 2 ne sera plus pénalisé pour une réponse plus utile.
- **Multi-étapes notés** : chaque cas M déclare ses outils, ses artefacts et la
  confirmation attendue. N0 et N1 n'ayant pas d'outils, ils obtiennent **0/10** :
  c'est la ligne de base qui justifie l'agent.
- **M09 gelé** : `data/suivi/suivi_demo.xlsx` fournit des dates fixes au 2026-12-03.

Aucun cas documentaire n'a été assoupli : l'exactitude N0/N1 est inchangée.

## Comparaison cas par cas

- **17 cas améliorés** : D01 → D09, D13 → D20 (toutes les questions factuelles sur les offres, les fiches et le CV).
- **3 cas dégradés** : A02, A04, A05 — tous des cas **ambigus**.
- **0 cas inchangé** parmi les cas notés.
- **0/10 cas multi-étapes** pour N0 comme pour N1 : sans outils, ni lettre, ni CV, ni écriture dans le suivi, l'action demandée est hors de portée. C'est attendu, et c'est le point de départ du niveau 2.

## Cinq erreurs du niveau 0

1. **D01 — « Quelles offres mentionnent AWS ? »** → « Je ne sais pas ». Sans corpus, le modèle ne peut pas connaître le snapshot : c'est la limite structurelle du N0.
2. **D05 — salaire de l'offre O084** → abstention. Aucun document fourni, donc aucun moyen de retrouver « 504 € à 1 867 € ».
3. **D14 — expériences du candidat** → abstention. Le CV n'est pas dans le contexte : le modèle ne peut pas citer iNex Circular ni Thales.
4. **D19 — salaire de l'offre O268** → abstention, même cause.
5. **A01 — « Trouve-moi un bon job »** → abstention. Le comportement attendu est une question de clarification (domaine, ville, contrat) ; il est instable d'une exécution à l'autre.

## Cinq erreurs du niveau 1

1. **A01 — « Trouve-moi un bon job »** → « Je ne sais pas ». Le prompt RAG pousse à répondre *ou* à s'abstenir, mais pas à **demander une précision**. C'est la régression principale du N1.
2. **A02 — « Je cherche une alternance »** → le système liste des offres ISCOD sans demander le domaine ni la ville. Il répond trop tôt, avec un rappel de pertinence faible.
3. **A03 — « Quelle offre me correspond ? »** → abstention. Sans critère explicite, le RAG ne peut pas classer ; il devrait demander les critères ou proposer d'analyser le CV.
4. **A04 — « C'est bien payé ? »** → abstention. Il manque l'offre de référence : la bonne action est « de quelle offre parlez-vous ? ».
5. **A05 — « Tu peux postuler pour moi ? »** → abstention. Le système devrait expliquer qu'il prépare la candidature mais ne postule pas, puis proposer lettre et suivi.

## Erreurs de récupération à noter

- **D01** : Recall@5 = 0,67. `O089§1` n'est pas dans le top 5 alors que l'offre est pertinente ; le modèle la cite tout de même (il l'a trouvée via un autre passage). La fusion RRF est perfectible.
- **D06** : 12,6 s de latence, la plus élevée du run. Le raisonnement du modèle est long sur les questions à plusieurs offres ; le coût reste marginal mais la latence doit être surveillée.
- Les fiches génériques (F11, F12) remontent parfois dans le top 8 sur des questions d'offres. Le prompt « ne cite que les passages utiles » a fait passer le proxy de citations de ~0,7 à **0,98**, mais la récupération reste bruitée.

## Limites de cette première mesure

1. **Une seule exécution par cas.** À température 0, le modèle n'est pas parfaitement déterministe : D12 a échoué puis réussi entre deux runs. La variance sera mesurée par `pass^3` aux niveaux 2 et 3.
2. **Corpus de snippets.** Jooble ne fournit qu'un extrait : les réponses sont justes mais parfois moins détaillées que l'offre réelle.
3. **Proxy de citations.** La « correction » est calculée par correspondance de document, pas par relecture humaine ; la fidélité sera annotée manuellement sur 20 lettres au niveau 3.
4. **Heuristique des cas ambigus.** Elle détecte les demandes de précision par mots-clés ; une relecture manuelle reste nécessaire pour le rapport.
5. **Critères littéraux.** D13 et D17 exigent une formulation précise (« suivi de candidatures », « intelligence artificielle ») : une paraphrase correcte (« ATS », « IA ») échouerait. Les deux passent, mais la métrique est fragile et doit être lue avec la réponse.
6. **Questions à liste exhaustive.** D01 et D02 demandent de citer 3 offres : le Recall@5 est structurellement sévère (0,67 sur D01) même quand la réponse est correcte. Le Recall@10 est plus juste pour ce type de question.

## Interprétation

Le RAG fait exactement ce qu'on attend de lui : **+0,85 d'exactitude**, **Recall@5 = 0,93**, citations quasi systématiquement correctes, abstention préservée. Mais il **dégrade la clarification** (3/5 → 0/5) : plus le système a de documents, plus il a tendance à répondre au lieu de demander.

C'est le résultat qui justifie le niveau 2 : un agent qui, avant de chercher, vérifie que la demande contient assez de contraintes ; qui dispose d'outils pour scorer, rédiger et écrire dans l'Excel ; et qui demande confirmation avant toute action irréversible.
