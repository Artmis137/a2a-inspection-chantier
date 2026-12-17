# Contribuer

Merci de votre intérêt ! Les retours d'ingénieurs terrain sont particulièrement précieux.

## Signaler un cas mal traité

Le plus utile : une **note de terrain réelle (anonymisée)** que l'agent classe mal, avec le résultat
attendu. Ouvrez une issue avec :

```json
{"texte": "…", "attendu": {"category": "…", "severity": "…", "element": "…", "location": "…"}}
```

Ces cas enrichissent `evaluation/cas_reference.jsonl`.

## Proposer une modification

1. Créer une branche : `feature/<sujet>` ou `fix/<sujet>`.
2. Écrire d'abord le test qui illustre le besoin.
3. Vérifier localement :
   ```bash
   uv run ruff format . && uv run ruff check . && uv run pytest && uv run inspection-eval
   ```
4. Ouvrir une pull request en décrivant le besoin terrain et l'effet sur le score d'évaluation.

## Règles

- Le module métier (`models`, `extraction`, `reports`) n'importe jamais `a2a`.
- Toute modification incompatible du schéma JSON incrémente `SCHEMA_VERSION` et figure dans le CHANGELOG.
- Messages de commit en français, à l'impératif.
