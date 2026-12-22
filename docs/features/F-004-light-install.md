# F-004 — Installation légère (2.0.0)

Statut : Proposée

Résumé : `pip install toolops` n'installe plus PyTorch. Le modèle d'embedding local devient une option que la bibliothèque indique elle-même.

Objectif(s) : O1 · Dépend de : F-003 · MoSCoW : Should

## Récit

En tant que développeur d'agents, je veux installer ToolOps rapidement sans perdre les caches habituels afin de l'adopter sans télécharger PyTorch pour rien.

## Constat

| Installation (Windows, Python 3.12) | Taille |
| --- | --- |
| Actuelle, outils de développement compris | environ 950 Mo, dont 541 Mo pour PyTorch |
| Sans `sentence-transformers`, pytest compris | 77 Mo |

Les 74 tests passent sans `sentence-transformers`. Aucun module lourd n'est chargé à l'import. `prometheus-client` est installé mais jamais utilisé.

Les options `toolops[postgres]` et similaires avaient été vidées parce que les utilisateurs ne les découvraient pas. Tous les backends restent donc installés par défaut ; seul PyTorch sort, et le message d'erreur donne la commande.

## Critères d'acceptation

| ID | Étant donné | Quand | Alors |
| --- | --- | --- | --- |
| F-004.AC1 | un environnement vide | `pip install toolops` | ni `torch` ni `sentence-transformers` ne sont installés ; mémoire, fichier, SQLite, Postgres, MySQL, Valkey/Redis et OpenAI fonctionnent |
| F-004.AC2 | cette installation | `SentenceTransformerEmbedder()` est créé | l'erreur affiche `pip install "toolops[semantic]"` |
| F-004.AC3 | cette installation | `SemanticCache` est utilisé avec `OpenAIEmbedder` ou un embedder maison | il fonctionne sans paquet supplémentaire |
| F-004.AC4 | un environnement vide | `pip install "toolops[semantic]"` ou `"toolops[all]"` | l'embedder local fonctionne |
| F-004.AC5 | un projet qui utilise `toolops[postgres]` ou une autre option existante | il installe la 2.0 | l'installation réussit sans avertissement |
| F-004.AC6 | `toolops doctor` sans l'option | il est lancé | il indique la commande à lancer pour l'embedder local |
| F-004.AC7 | le README et ses 9 traductions | on lit la section d'installation | les deux commandes et la migration depuis la 1.x y figurent |
| F-004.AC8 | la CI | elle s'exécute | les tests passent avec l'installation légère et avec `[all]` |

## Décisions à valider

| # | Sujet | Proposition |
| --- | --- | --- |
| D1 | Ce qui devient optionnel | `sentence-transformers` seulement. `SemanticCache` et `OpenAIEmbedder` restent inclus. |
| D2 | `prometheus-client` | Retiré : le code ne l'importe jamais. |
| D3 | Version | 2.0.0 : ceux qui utilisent l'embedder local doivent changer leur commande d'installation. |
| D4 | Licence dans `pyproject.toml` | Passage au format SPDX, exigé par setuptools avant le 18 février 2027. |

## Exigences du référentiel applicables

| ID | Comment elle est respectée | Preuve attendue |
| --- | --- | --- |
| CHG-09 | La modification de la CI (AC8) est validée avec cette fiche | Historique |
| LIB-02 | Rupture limitée à l'installation, annoncée dans le CHANGELOG | AC7 |

## Hors périmètre

Aucune signature ni aucun comportement de cache ne change.

## Impact

`pyproject.toml`, `toolops/cache/semantic.py` (message), `toolops/cli.py`, `.github/workflows/ci.yml`, `README.md`, `readme/`, `docs/index.md`, `CHANGELOG.md`.

## Tâches

- [ ] T-004.1 — Alléger les dépendances, adapter le message, la CI et la documentation : une branche, une PR.

## Historique

| Date | Type | Description | Validé par |
| --- | --- | --- | --- |
| 2026-12-23 | Création | Fiche initiale | À valider |
