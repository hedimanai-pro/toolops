# F-002 — Correctif : documentation exacte

Statut : Terminée

Résumé : corrige les commandes, l'exemple et les affirmations du README qui ne correspondent pas au code, dans les 10 langues.

Objectif(s) : O1 · Dépend de : F-001 · MoSCoW : Should

## Récit

En tant que développeur, je veux que les exemples du README fonctionnent tels quels afin de démarrer sans chercher.

## Critères d'acceptation

| ID | Étant donné | Quand | Alors |
| --- | --- | --- | --- |
| F-002.AC1 | une commande `toolops` de la documentation | elle est lancée | la CLI l'accepte |
| F-002.AC2 | un README | on le lit | il ne promet aucun chiffre non mesuré (« 90 % ») |
| F-002.AC3 | l'exemple CrewAI | deux instances posent la même question | un seul appel réel a lieu (vérifié à la main avec CrewAI 1.15.54) |
| F-002.AC4 | les en-têtes des modules | on lit `Updated_by` | le nom est celui de l'auteur (revue) |

## Hors périmètre

Aucun changement de comportement du code.

## Impact

`README.md`, `readme/`, `docs/index.md`, `SECURITY.md`, `CHANGELOG.md`, en-têtes de `toolops/cache/`, `tests/test_observability.py`.

## Tâches

- [x] T-002.1 — Corriger la documentation et les en-têtes, avec tests.

## Historique

| Date | Type | Description | Validé par |
| --- | --- | --- | --- |
| 2026-12-22 | Création | Correctif demandé par le responsable | À valider à la relecture de la PR |
