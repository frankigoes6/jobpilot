# Archives des exécutions

Ces fichiers conservent les runs intermédiaires, pour la traçabilité. **Le run de
référence est `../results.csv`** : 80 lignes, niveaux 0 et 1, obtenu en renotant
le run réel du 3 décembre (`results_v3_nocache_2026-12-03.csv`) avec les règles
**v4** le 7 décembre 2026, via `scripts/rescorer_results.py`. Aucune réponse n'a
été régénérée : seules les règles de notation ont changé.

| Fichier | Contenu | Pourquoi il est archivé |
| --- | --- | --- |
| `results_smoke_2026-12-03.csv` | 16 lignes, 8 cas | premier test de bout en bout, ancien prompt |
| `results_v1_2026-12-03.csv` | 80 lignes | bug : les codes d'offre n'étaient pas indexés ; 6 réponses tronquées |
| `results_v2_2026-12-03.csv` | 80 lignes | correction du corpus et de `max_tokens`, sans exactitude partielle |
| `results_v3_cached_2026-12-03.csv` | 80 lignes | re-run depuis le cache, latence nulle |
| `results_v3_nocache_2026-12-03.csv` | 80 lignes | run de référence avant v4 (cas multi-étapes non notés, `sans_reponse` limité à l'abstention) |

Les corrections sont documentées dans le changelog de `scripts/generer_cases.py`
(versions v2, v3 et v4 du jeu de test).
