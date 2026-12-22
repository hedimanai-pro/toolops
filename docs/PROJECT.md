# ToolOps

Résumé : bibliothèque Python qui ajoute cache, résilience et observabilité aux outils d'agents IA par un décorateur. Publiée sur PyPI (1.0.0, 2026-05-30).

## Problème

Les appels externes d'un agent (LLM, API, bases) sont coûteux, lents et peu fiables. Chaque équipe réécrit le même code de cache, de retry et de circuit breaker.

## Utilisateurs

| Rôle | Besoin principal |
| --- | --- |
| Développeur d'agents IA | Fiabiliser un outil sans modifier sa logique |
| Mainteneur (Hedi Manai) | Publier des versions sûres et compatibles |

## Objectifs mesurables

| ID | Objectif | Mesure de réussite |
| --- | --- | --- |
| O1 | Tenir les promesses documentées | Chaque fonction annoncée dans le README est couverte par un test |
| O2 | Ne jamais exposer de données sensibles | Aucun secret dans les logs, aucun partage de cache entre identifiants différents |

## Périmètre

Décorateurs, pipeline de middlewares, caches (mémoire, fichier, SQLite, Postgres, MySQL, Valkey/Redis, sémantique), métriques Prometheus, traces OpenTelemetry, CLI, intégrations LangChain, LangGraph, CrewAI, LlamaIndex et MCP.

## Hors périmètre

Tableau de bord web, contrôle de budget, serveur MCP autonome, streaming (idées du CHANGELOG, non planifiées).

## Contraintes

Python 3.9 et plus. API publique stable depuis la 1.0.0 (SemVer). Style de code existant conservé.

## Niveau et profils

N2 ; bibliothèque et CLI. Voir `adr/0001-niveau-et-profils.md`.
