# F-001 — Fiabilisation 1.1.0

Statut : En cours

Résumé : corrige en une seule livraison les défauts constatés sur la 1.0.0 (commit 24feb4a), sans changer le style du code.

Objectif(s) : O1, O2 · Dépend de : — · MoSCoW : Must

## Récit

En tant que développeur d'agents, je veux que ToolOps fasse ce que son README annonce afin de l'utiliser en production sans fuite ni blocage.

## Critères d'acceptation

« Reproduit » : constaté par un script. « Lu » : constaté dans le code seulement.

### Sécurité des données

| ID | Étant donné | Quand | Alors | Constat |
| --- | --- | --- | --- | --- |
| F-001.AC1 | un argument au nom sensible ou listé dans `sensitive_params` | l'outil est appelé | sa valeur est `***MASKED***` dans les logs | Reproduit |
| F-001.AC2 | un résultat en cache obtenu avec une clé d'API | le même appel arrive avec une autre clé | l'outil est réellement exécuté | Reproduit |
| F-001.AC3 | deux outils de même nom dans des modules différents | ils sont appelés avec les mêmes arguments | cache et circuit breaker restent séparés | Reproduit |

### Résilience

| ID | Étant donné | Quand | Alors | Constat |
| --- | --- | --- | --- | --- |
| F-001.AC4 | un circuit ouvert et `retry_count` > 0 | l'outil est appelé | il n'est jamais exécuté | Reproduit |
| F-001.AC5 | un premier essai en échec puis un retry réussi | l'appel se termine | le circuit ne compte aucun échec | Reproduit |
| F-001.AC6 | des appels regroupés | le premier appelant est annulé | les autres reçoivent leur résultat | Reproduit |
| F-001.AC7 | un outil synchrone et une boucle asyncio active | il est appelé | il rend son résultat sans blocage | Reproduit |
| F-001.AC8 | un outil synchrone avec `timeout` | il dépasse ce délai | `TimeoutError` est levée | Reproduit |
| F-001.AC25 | un circuit ouvert et une valeur périmée | elle est servie | elle reste périmée en cache | Lu, puis reproduit |

### Caches

| ID | Étant donné | Quand | Alors | Constat |
| --- | --- | --- | --- | --- |
| F-001.AC9 | un cache SQLite, Valkey, Redis ou Postgres sans `connect()` | il est utilisé | il se connecte seul, sans blocage | Reproduit |
| F-001.AC10 | un cache sémantique | une question est posée | l'embedder reçoit son texte, jamais un hash | Reproduit |
| F-001.AC11 | un cache sémantique | l'outil ou un autre argument diffère | aucune réponse n'est partagée | Lu |
| F-001.AC12 | un résultat en cache mémoire | l'appelant modifie l'objet reçu | la valeur en cache ne change pas | Reproduit |
| F-001.AC13 | un cache mémoire plein (`max_entries`) | une entrée est ajoutée | les entrées expirées puis les plus anciennes sont retirées | Reproduit |
| F-001.AC14 | un fichier de cache JSON invalide | `stats()` ou `invalidate_tags()` est appelé | le fichier est ignoré | Reproduit |
| F-001.AC15 | un résultat que JSON ne restitue pas à l'identique | il doit être mis en cache persistant | il n'est pas stocké et un avertissement est journalisé | Reproduit |
| F-001.AC16 | un DSN MySQL avec un mot de passe encodé | il est lu | le mot de passe est décodé | Reproduit |
| F-001.AC17 | un argument par défaut | il est omis ou donné explicitement | la clé de cache est la même | Reproduit |

### Observabilité, intégrations et CLI

| ID | Étant donné | Quand | Alors | Constat |
| --- | --- | --- | --- | --- |
| F-001.AC18 | une seule observation | l'histogramme est rendu | aucun bucket ne dépasse 1, les labels sont échappés | Reproduit |
| F-001.AC19 | un outil qui échoue sans fallback | l'appel se termine | une métrique `status="failed"` est enregistrée ; un retry n'est compté que s'il a lieu | Reproduit |
| F-001.AC20 | des annotations différées ou un `name=` personnalisé | la définition MCP est générée | types et nom sont corrects | Reproduit |
| F-001.AC21 | la version actuelle de CrewAI | `as_crewai_tool` est appelé | un outil valide est rendu | Lu : `Tool` n'est plus exporté par `crewai` |
| F-001.AC22 | la CLI | `toolops --version` est lancé, ou `doctor` trouve une erreur de connexion | la version s'affiche ; le code de sortie est non nul | Lu |

### Paquet et documentation (vérification par revue et par contenu du wheel)

| ID | Étant donné | Quand | Alors | Constat |
| --- | --- | --- | --- | --- |
| F-001.AC23 | le wheel construit | on l'inspecte | il contient `py.typed` | Reproduit |
| F-001.AC24 | README, 9 traductions, SECURITY, CONTRIBUTING, CHANGELOG | on les compare au code | métriques, couverture, versions supportées, dossiers et procédure de publication sont exacts | Reproduit |

## Décisions à valider

| # | Sujet | Proposition |
| --- | --- | --- |
| D1 | `sensitive_params` | La valeur entre dans la clé, déjà hachée en SHA-256, et reste masquée dans les logs. Le test `test_decorator_with_sensitive_params` fige le comportement dangereux : il est réécrit (CHG-08). |
| D2 | Version | 1.1.0 : `max_entries` et `--version` sont des ajouts. Les clés de cache changent : les caches existants repartent à vide. |
| D3 | Question du cache sémantique | Premier paramètre texte non sensible ; les autres arguments doivent être identiques. |
| D4 | Dépendances lourdes (PyTorch, environ 1 Go) | Conservées : les retirer casserait `pip install toolops`. À revoir pour une 2.0. |

## Exigences du référentiel applicables

| ID | Comment elle est respectée | Preuve attendue |
| --- | --- | --- |
| ADP-03 | Le comportement conservé est figé avant modification | 44 tests existants, hors D1 |
| LIB-02 | Aucune signature publique retirée | Revue du diff |
| LIB-04 | `py.typed` distribué | AC23 |
| LIB-05 | Le logger n'installe plus de handler global | Hors de cette fiche : changement visible, voir Hors périmètre |

## Règles de style à conserver

- En-tête de module existant ; seule la date `Last_updated` change.
- Docstrings avec Args, Returns et Raises, comme dans chaque fichier actuel.
- Noms, découpage des modules et ordre des fonctions inchangés ; aucun reformatage hors des lignes corrigées.
- Black 88 colonnes, Ruff et mypy strict sans nouvelle exemption.
- Tests ajoutés dans les fichiers existants, avec leur style.

## Hors périmètre

Refactoring, nouveaux backends, dépendances optionnelles (D4), handler de log global (LIB-05), clés de cache des méthodes (`self` reste dans la clé), outils à `*args`.

## Impact

| Fichier | Correction |
| --- | --- |
| `toolops/decorators.py` | AC1, AC2, AC3, AC7, AC17 ; retrait du doublon inutilisé `_call_fallback` |
| `toolops/middlewares.py` | AC1, AC4, AC5, AC8, AC10, AC15, AC19 ; le circuit breaker passe avant le retry, chaque retry reparcourt la suite du pipeline |
| `toolops/coalescer.py` | AC6 |
| `toolops/cache/` | AC9 à AC16 |
| `toolops/observability.py` | AC18, AC19 |
| `toolops/integrations/mcp.py`, `crewai.py` | AC20, AC21 |
| `toolops/cli.py`, `pyproject.toml`, `toolops/__init__.py` | AC22, AC23, version |
| `tests/` | Un test par critère ; le test vide `test_sync_wrapper_standard_usage` devient AC7 |
| `README.md`, `readme/`, `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md` | AC24 |

## Séquence

Ordre du pipeline corrigé : Fallback, Logging, Cache, CircuitBreaker, Retry, Coalescing, outil.

## Tâches

- [x] T-001.1 — Écrire les tests des critères, corriger tous les défauts, mettre à jour la documentation et la version : une branche, une PR.

## Historique

| Date | Type | Description | Validé par |
| --- | --- | --- | --- |
| 2026-12-22 | Création | Fiche initiale | Hedi Manai |
| 2026-12-22 | Changement | AC25 ajouté : défaut découvert dans les lignes corrigées pour AC4 | Hedi Manai |
| 2026-12-22 | Changement | `test_stale_if_error_returns_last_good_value` lit la clé par `__toolops__` : conséquence d'AC3 (CHG-08) | Hedi Manai |
