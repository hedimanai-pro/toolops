# ADR-0001 — Niveau de rigueur, profils et politique d'attribution

Statut : Accepté · Date : 2026-12-22 · Commit d'adoption : 24feb4a

## Contexte

Bibliothèque open source déjà publiée et utilisable par des tiers. Elle traite les arguments et les résultats des outils de ses utilisateurs, qui peuvent contenir des secrets ou des données personnelles.

## Décision

- Version du référentiel suivie : 1.3.1.
- Niveau : N2.
- Profils : bibliothèque, CLI.
- Objets présents : caches persistants (SQLite, Postgres, MySQL, Valkey/Redis), modèle d'embedding. Absents : service déployé, interface web, authentification, paiement.
- Base de référence des défauts (ADP-02) : vide, car Ruff, Black et mypy strict passent sur 24feb4a.
- Attribution des commits : aucune ligne d'attribution automatique (GAT-05).
- Langue : code en anglais ; documents de cadrage en français (COD-13).

## Écarts acceptés

| Exigence | Écart | Raison |
| --- | --- | --- |
| COD-10 | L'en-tête de module (Name, Last_updated, Updated_by, liens) est conservé | Style de l'auteur |
| COD-12 | Les décorateurs gardent plus de 5 paramètres | API publique |
| DOC-04 | Pas de `docs/INDEX.md` : ce nom entre en collision avec `docs/index.md` sous Windows et macOS ; ROADMAP.md liste les documents | Documentation publique existante |
| CHG-01, CHG-06 | F-001 regroupe tous les correctifs en une tâche et une PR | Demande du responsable |

## Conséquences

Les exigences LIB et CLI s'appliquent au code nouveau ou modifié.
