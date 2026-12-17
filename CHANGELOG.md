# Changelog

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versions [SemVer](https://semver.org/lang/fr/).

## [0.1.0] - 2026-12-17

### Ajouté
- Agent A2A v1.0 exposé en JSON-RPC (`/jsonrpc`) et REST (`/rest`), streaming SSE, Agent Card.
- Extraction par règles : catégorie, gravité, élément d'ouvrage, localisation (niveau, axe, PK), mesures.
- Catégories bâtiment, voirie (`chaussee`) et ouvrages hydrauliques (`hydraulique`).
- Actions recommandées adaptées à la catégorie et à la gravité.
- Livrables : `inspection.json` (schéma 1.1), `rapport.md`, `inspection.xlsx`.
- Client CLI, page de démonstration `/demo`, endpoint `/health`.
- Jeu d'évaluation annoté (30 cas) et commande `inspection-eval`.
- Simulateur de campagnes et commande `inspection-simulate`.
- Image Docker multi-étapes (utilisateur non root, healthcheck), `docker-compose.yml`.
- CI GitHub Actions : lint, tests, évaluation, simulation, image Docker.
