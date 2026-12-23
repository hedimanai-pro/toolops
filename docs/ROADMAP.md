# Feuille de route

Résumé : référentiel adopté ; versions correctives 1.1.0 et 1.1.1 réalisées. Version corrective 1.2.0 (F-003) réalisée ; F-004 proposée, à valider.

Documents : `PROJECT.md` (quoi et pourquoi), `adr/0001-niveau-et-profils.md` (règles et écarts), `features/F-001-reliability.md` (plan de corrections), `features/F-002-documentation.md` (correctif de documentation), `features/F-003-cache-isolation.md` (correctif 1.2.0), `features/F-004-light-install.md` (version 2.0).

## Validations humaines (CYC-04)

| Porte | Objet | Date | Par |
| --- | --- | --- | --- |
| Adoption | PROJECT.md, ADR-0001, ROADMAP.md | 2026-12-22 | Hedi Manai |
| Fiche | F-001 : critères et décisions D1 à D4 | 2026-12-22 | Hedi Manai |
| Fiche | F-003 : critères et décisions D1 à D6 | 2026-12-23 | Hedi Manai |

## Fonctionnalités, dans l'ordre de réalisation (PLN-06)

| Ordre | ID | Fonctionnalité | Objectif | Dépend de | Risque | MoSCoW | Statut |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | F-001 | Fiabilisation 1.1.0 | O1, O2 | — | Élevé | Must | Terminée |
| 2 | F-002 | Correctif : documentation exacte | O1 | F-001 | Faible | Should | Terminée |
| 3 | F-003 | Correctif : isolation des caches et outils synchrones (1.2.0) | O1, O2 | F-002 | Élevé | Must | Terminée |
| 4 | F-004 | Installation légère (2.0.0) | O1 | F-003 | Moyen | Should | En cours |
