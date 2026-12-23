# F-003 — Correctif : isolation des caches et outils synchrones (1.2.0)

Statut : Terminée

Résumé : corrige les défauts trouvés à la relecture complète de la 1.1.1 (commit adc4283), dont un mélange de données entre objets.

Objectif(s) : O1, O2 · Dépend de : F-002 · MoSCoW : Must

## Récit

En tant que développeur d'agents, je veux que le cache ne rende jamais le résultat d'un autre appel et fonctionne aussi avec mes outils synchrones afin de l'activer sans risque.

## Critères d'acceptation

« Reproduit » : constaté par un script sur la 1.1.1. « Lu » : constaté dans le code seulement.

### Exactitude et sécurité des données

| ID | Étant donné | Quand | Alors | Constat |
| --- | --- | --- | --- | --- |
| F-003.AC1 | une méthode décorée et un objet créé par requête | des utilisateurs différents se suivent | aucun ne reçoit le résultat d'un autre | Reproduit : 3 mauvais résultats sur 50 appels |
| F-003.AC2 | deux grands tableaux NumPy presque identiques | l'outil est appelé avec chacun | chaque résultat est le bon | Reproduit : le second appel rend le résultat du premier |
| F-003.AC3 | un secret dans une liste de dictionnaires | l'outil est appelé | il est masqué dans les logs | Reproduit |
| F-003.AC4 | un générateur, synchrone ou asynchrone, avec un cache | il est décoré | une `TypeError` claire est levée | Reproduit : le second appel rend une suite vide |

### Outils synchrones et threads

| ID | Étant donné | Quand | Alors | Constat |
| --- | --- | --- | --- | --- |
| F-003.AC5 | un outil synchrone et un cache Postgres, Valkey ou MySQL | trois appels identiques se suivent | l'outil n'est exécuté qu'une fois | Reproduit sur Postgres et Valkey : trois exécutions ; MySQL : lu |
| F-003.AC6 | `coalesce=True` et 8 threads | ils appellent l'outil ensemble | tous reçoivent le résultat | Reproduit : 14 appels sur 16 en erreur |
| F-003.AC7 | un `MemoryCache` et 8 threads | ils l'utilisent ensemble | aucune erreur de cache n'est journalisée | Reproduit : 52 erreurs sur 480 appels |
| F-003.AC8 | un `SQLiteCache` jamais fermé | le programme se termine | le processus s'arrête | Reproduit : il reste bloqué |

### Résilience et appels

| ID | Étant donné | Quand | Alors | Constat |
| --- | --- | --- | --- | --- |
| F-003.AC9 | `stale_if_error=True` sans `stale_ttl` (exemple du README) | la source tombe après l'expiration | la dernière bonne valeur est servie | Reproduit : l'erreur remonte |
| F-003.AC10 | un argument en trop ou en double | l'outil est appelé | une `TypeError` est levée, comme en Python | Reproduit : l'argument en trop est ignoré |
| F-003.AC11 | un outil à `*args` ou à paramètre positionnel seul | il est appelé | il reçoit ses arguments | Reproduit : `TypeError` |
| F-003.AC12 | un dictionnaire à clés non textuelles en argument | l'outil est appelé | il est exécuté | Reproduit : `TypeError`, même sans cache |

### Caches

| ID | Étant donné | Quand | Alors | Constat |
| --- | --- | --- | --- | --- |
| F-003.AC13 | des entrées expirées jamais relues (SQLite, Postgres, MySQL, fichier) | de nouvelles entrées sont écrites | les anciennes sont supprimées | Reproduit sur SQLite ; les autres : lus |
| F-003.AC14 | des clés Valkey expirées | on invalide leur tag | elles ne sont ni conservées ni comptées | Reproduit : 50 clés mortes comptées |
| F-003.AC15 | un cache fichier en cours d'écriture | un autre processus le lit | il lit l'ancienne ou la nouvelle valeur, jamais un fichier partiel | Lu |
| F-003.AC16 | deux tags MySQL qui ne diffèrent que par la casse | l'entrée est stockée | les deux tags sont conservés | Lu, puis vérifié sur MySQL 8.4 |
| F-003.AC24 | 60 écritures MySQL simultanées | elles se terminent | aucune n'est perdue par interblocage | Reproduit sur MySQL 8.4 : 395 écritures perdues sur 480 |
| F-003.AC25 | un compte MySQL 8 à l'authentification par défaut, sans TLS | `pip install toolops` puis connexion | la connexion réussit | Reproduit : `RuntimeError`, `cryptography` manquant |

### CLI, logs et intégrations

| ID | Étant donné | Quand | Alors | Constat |
| --- | --- | --- | --- | --- |
| F-003.AC17 | `my_app.py` dans le dossier courant | `toolops --app my_app:setup_toolops stats` est lancé | l'application est trouvée | Reproduit : `ModuleNotFoundError` |
| F-003.AC18 | une application avec SQLite | une commande CLI se termine | les backends sont fermés et le processus s'arrête | Reproduit : la commande ne rend jamais la main |
| F-003.AC19 | un nom de backend inconnu ou un JSON invalide | la commande est lancée | un message clair sur stderr et un code non nul | Reproduit pour le backend ; JSON : lu |
| F-003.AC20 | un serveur MCP en mode stdio ou `toolops stats` | ToolOps journalise | les logs vont sur stderr et stdout reste valide | Reproduit pour la CLI ; MCP : lu |
| F-003.AC21 | un résultat servi par le cache | `tool_success` est journalisé | il indique `cached: true` | Reproduit |
| F-003.AC22 | un outil async exposé à LangChain ou LlamaIndex | il est appelé en synchrone dans une boucle active | il rend son résultat | Reproduit sur LangChain ; LlamaIndex : lu |
| F-003.AC23 | un nœud LangGraph à `**kwargs` | il est exécuté | aucune clé `kwargs` n'est exigée | Reproduit |

## Décisions à valider

| # | Sujet | Proposition |
| --- | --- | --- |
| D1 | Argument impossible à identifier de façon sûre (objet, tableau NumPy, DataFrame) | L'outil est exécuté sans cache ni regroupement, avec un avertissement qui conseille `cache_key_params`. Un résultat manquant dans le cache vaut mieux qu'un mauvais résultat. |
| D2 | `stale_if_error=True` sans `stale_ttl` | La valeur périmée reste utilisable 24 h après son expiration. |
| D3 | Logs sur stderr au lieu de stdout | Oui : stdout casse MCP stdio et la sortie JSON de la CLI. À signaler dans le CHANGELOG. |
| D4 | Version | 1.2.0 : aucune signature retirée, mais des comportements visibles changent (D1 à D3). |
| D5 | Test MySQL réel | Conteneur temporaire `mysql:8.4`. L'image doit être téléchargée. |
| D6 | Dépendance `cryptography` (environ 11 Mo, Apache-2.0 ou BSD-3-Clause) | Ajoutée, version 46.0.7 ou plus comme le demande PyMySQL (CHG-04). |

## Exigences du référentiel applicables

| ID | Comment elle est respectée | Preuve attendue |
| --- | --- | --- |
| CHG-08 | Aucun test existant modifié sans validation | Diff des tests |
| LIB-02 | Aucune signature publique retirée | Revue du diff |
| WRK-04 | Rien n'est codé avant validation des critères et de D1 à D5 | Historique |

## Hors périmètre

- Dépendances optionnelles : F-004.
- Recherche sémantique : environ 45 ms pour 1 000 entrées, pendant lesquelles la boucle est bloquée. Mesurée, non corrigée ici.
- `OpenAIEmbedder` appelé par des outils synchrones : risque du même type qu'AC5, non reproduit.
- Suppression complète du handler de log (LIB-05).
- `toolops metrics`, qui affiche les métriques de son propre processus, donc toujours vides.
- `MCPIntegration.wrap_mcp_handler`, qui ne fait rien.

## Impact

| Fichier | Correction |
| --- | --- |
| `toolops/decorators.py` | AC1 à AC4, AC10 à AC12 |
| `toolops/middlewares.py`, `toolops/coalescer.py` | AC5 à AC7, AC9, AC21 |
| `toolops/cache/` | AC5, AC7, AC8, AC13 à AC16 |
| `toolops/cli.py`, `toolops/logger.py` | AC17 à AC20 |
| `toolops/integrations/` | AC22, AC23 |
| `README.md`, `readme/`, `docs/index.md`, `SECURITY.md`, `CHANGELOG.md` | D1 à D3, défaut AC1 signalé |

Technique retenue pour AC5 à AC8 : une boucle dédiée, dans un thread démon, exécute les opérations des caches à connexion (SQLite, Postgres, MySQL, Valkey). `MemoryCache` utilise un verrou de thread. SQLite tourne dans un thread démon.

## Tâches

- [x] T-003.1 — Écrire les tests des critères, corriger, documenter : une branche, une PR.

## Historique

| Date | Type | Description | Validé par |
| --- | --- | --- | --- |
| 2026-12-23 | Création | Fiche initiale, critères et décisions D1 à D5 | Hedi Manai |
| 2026-12-23 | Changement | `test_logger_all_levels` lit stderr au lieu de stdout : conséquence de D3 (CHG-08) | Hedi Manai, par D3 |
| 2026-12-23 | Précision | AC1 couvre aussi les valeurs qui se ressemblent une fois affichées (Pydantic, dataclass, Enum, fuseaux) : trouvé à la relecture du diff | À valider à la relecture de la PR |
| 2026-12-23 | Vérification | Postgres 17, Valkey et MySQL 8.4 réels : appels synchrones, asynchrones, 8 threads, tags, expiration et tables MySQL créées en 1.1.1 | — |
| 2026-12-23 | Changement | AC24 ajouté : défaut découvert par la vérification réelle (D5) | À valider à la relecture de la PR |
| 2026-12-23 | Changement | AC25 et D6 ajoutés : dépendance `cryptography`, vérifiée par une installation neuve sur MySQL 8.4 | Hedi Manai |
