# Archives des exécutions

**Le run de référence est `../results.csv`** : **160 lignes**, quatre niveaux × 40 cas,
généré le 7 décembre 2026 avec le jeu **v7**. Les chiffres N0/N1 ont été régénérés en
direct ; N2/N3 ont été rejoués depuis le cache pour la renotation finale.

| Fichier | Contenu | Pourquoi il est archivé |
| --- | --- | --- |
| `results_smoke_2026-12-03.csv` | 16 lignes, 8 cas | premier test de bout en bout, ancien prompt |
| `results_v1_2026-12-03.csv` | 80 lignes | bug : les codes d'offre n'étaient pas indexés ; 6 réponses tronquées |
| `results_v2_2026-12-03.csv` | 80 lignes | correction du corpus et de `max_tokens`, sans exactitude partielle |
| `results_v3_cached_2026-12-03.csv` | 80 lignes | re-run depuis le cache, latence nulle |
| `results_v3_nocache_2026-12-03.csv` | 80 lignes | run réel du 3 décembre, avant la notation multi-étapes |
| `results_v4_n0_n1_2026-12-07.csv` | 80 lignes | N0/N1 renotés avec les règles v4, avant l'agent |
| `results_n2_smoke_2026-12-07.csv` | 4 lignes | premier smoke test de l'agent (D01, M01, S01, A01) |
| `results_n2_2026-12-07.csv` | 40 lignes | avant-dernier run N2 (39/40, M10 non terminé) |
| `results_n3_2026-12-07.csv` | 40 lignes | run N3 à 40/40 avec 2 corrections de lettres |

Les corrections du jeu de test sont documentées dans le changelog de
`scripts/generer_cases.py` (versions v2 à v7).
