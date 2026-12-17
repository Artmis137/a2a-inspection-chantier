# Agent Inspection Chantier (A2A)

![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Protocole](https://img.shields.io/badge/protocole-A2A%201.0-1F3A5F)
![Licence](https://img.shields.io/badge/licence-MIT-green)
![Docker](https://img.shields.io/badge/docker-ready-2496ED?logo=docker&logoColor=white)

Agent conforme au protocole **Agent2Agent (A2A v1.0)** qui aide les ingénieurs et conducteurs de
travaux sur le terrain. Il transforme des **notes d'inspection brutes** (saisie rapide, dictée) en
**observations structurées**, puis produit les livrables attendus : JSON pour les systèmes, rapport
Markdown, tableau Excel.

![Démonstration](docs/demo.png)

## Pourquoi

Sur un chantier, une visite d'inspection produit des notes en vrac : « fissure poteau P3 R+1 0,4 mm »,
« garde-corps manquant rive R+2 », « dalot PK 12+350 ensablé ». Les remettre en forme dans un rapport et
un tableau de suivi prend souvent plus de temps que la visite elle-même.

Cet agent fait ce travail en quelques millisecondes et, grâce au protocole **A2A**, il est utilisable par
**n'importe quelle application** : appli mobile de terrain, ERP, GED, ou un autre agent.

| Livrable          | Format             | Usage                                                     |
|-------------------|--------------------|-----------------------------------------------------------|
| `inspection.json` | `application/json` | Intégration : ERP, GED, suivi des réserves, SIG, BIM      |
| `rapport.md`      | `text/markdown`    | Rapport lisible, convertible en PDF ou Word               |
| `inspection.xlsx` | Excel (OpenXML)    | Tableau de suivi : synthèse, observations, statut, filtres |

Chaque observation porte une **référence**, une **catégorie** (sécurité, structure, fissure, corrosion,
béton, humidité, géométrie, chaussée, hydraulique), une **gravité** (critique, majeur, mineur, info),
l'**élément d'ouvrage** (`poteau P3`, `dalot D4`), la **localisation** (`R+1, axe B`, `PK 12+350`), les
**mesures** et une **action recommandée** adaptée.

## Démarrage rapide

Prérequis : [uv](https://docs.astral.sh/uv/) et Python 3.12, ou Docker.

```bash
# Avec Docker
docker compose up --build
# -> http://127.0.0.1:8000/demo

# Avec uv
uv sync
uv run inspection-agent                       # terminal 1
uv run inspection-client examples/notes_chantier.txt --out livrables/   # terminal 2
```

```
[working] Analyse des notes de terrain…
[working] 7 observation(s) structurée(s), génération des livrables…
  -> livrables/inspection.json
  -> livrables/rapport.md
  -> livrables/inspection.xlsx
[completed] Rapport prêt : 1 critique(s), 2 majeur(s), 3 mineur(s), 1 info.
```

## Intégrer l'agent dans une application

### Découverte

```bash
curl http://127.0.0.1:8000/.well-known/agent-card.json
```

L'Agent Card décrit la compétence `site-inspection-report`, les formats acceptés et deux points d'accès :

| Binding     | URL        | Usage                                                  |
|-------------|------------|--------------------------------------------------------|
| `JSONRPC`   | `/jsonrpc` | Clients A2A (SDK officiels Python, JS, Java, Go, .NET)  |
| `HTTP+JSON` | `/rest`    | Intégration directe depuis n'importe quel langage      |

### Appel REST

```bash
curl -X POST http://127.0.0.1:8000/rest/message:send \
  -H 'Content-Type: application/json' -H 'A2A-Version: 1.0' \
  -d '{
    "message": {
      "role": "ROLE_USER",
      "messageId": "c0a8…",
      "parts": [
        {"text": "Fissure poteau P2 R+1 ouverture 0,5 mm\nGarde-corps absent R+3"},
        {"data": {"project": "Résidence Les Tilleuls", "inspector": "J. Martin", "inspection_date": "2026-12-17"}}
      ]
    }
  }'
```

La réponse contient la tâche terminée et ses trois artefacts (l'Excel en base64 dans `parts[0].raw`).
Pour suivre la progression en direct (SSE) : `POST /rest/message:stream`.

### Métadonnées (DataPart, toutes optionnelles)

| Champ             | Type         | Exemple                    |
|-------------------|--------------|----------------------------|
| `project`         | texte        | `"Résidence Les Tilleuls"` |
| `site`            | texte        | `"Bât. A"`                 |
| `inspector`       | texte        | `"J. Martin"`              |
| `inspection_date` | `AAAA-MM-JJ` | `"2026-12-17"`             |
| `weather`         | texte        | `"Pluie, 8 °C"`            |

Métadonnées invalides → tâche `rejected`. Notes vides → `input-required` (le client complète sur la même tâche).

### Contrat de données

Le schéma de `inspection.json` est défini dans [`models.py`](src/agent_to_agent/models.py) et versionné
par `schema_version` (actuellement `1.1`). Toute évolution incompatible incrémente la version majeure.

## Qualité mesurée

### Évaluation de l'extraction

Un jeu de 30 cas annotés ([`evaluation/cas_reference.jsonl`](evaluation/cas_reference.jsonl)) mesure la
précision de l'extracteur champ par champ : 22 notes « propres » et 8 notes « dictées » (abréviations,
langage parlé).

```bash
uv run inspection-eval --details
```

```
  category    90.0%  ██████████████████
  severity    86.7%  █████████████████
  element     93.3%  ███████████████████
  location    90.0%  ██████████████████

  Tous les champs corrects : 83.3%
```

Les notes propres sont toutes correctement traitées ; les écarts portent sur les notes dictées, cible
d'un futur extracteur LLM. Un test de non-régression empêche le score de baisser.

### Simulation de charge

```bash
uv run inspection-simulate --campagnes 100 --concurrence 10
```

```
Campagnes : 100/100 réussies en 1.0 s (99.8 campagnes/s)
Latence   : p50 88.8 ms · p95 111.2 ms · max 112.3 ms
Observations structurées : 798
```

Le simulateur génère des campagnes réalistes (bâtiment, pistes, ouvrages hydrauliques) et les envoie via
le protocole A2A, à un agent en mémoire ou déployé (`--agent-url`).

## Architecture

```mermaid
flowchart LR
    C["Client<br/>(appli, ERP, agent)"] -->|"A2A : JSON-RPC / REST / SSE"| S["server.py<br/>Agent Card · routes"]
    S --> E["executor.py<br/>cycle de vie de la tâche"]
    E --> X["extraction.py<br/>notes → observations"]
    E --> R["reports.py<br/>JSON · Markdown · Excel"]
    X --> M["models.py<br/>contrat versionné"]
    R --> M
```

```
src/agent_to_agent/
├── models.py       Contrat de données (Pydantic)
├── extraction.py   Notes → observations (interface + implémentation par règles)
├── reports.py      Rendu Markdown et Excel
├── executor.py     Pont A2A ⇄ métier : cycle de vie, artefacts
├── card.py         Agent Card
├── server.py       Application ASGI : /health, /demo, Agent Card, JSON-RPC, REST
├── client.py       Client CLI de référence
├── evaluation.py   Score de l'extracteur sur le jeu annoté
├── simulation.py   Générateur de campagnes et mesure de charge
└── config.py       Configuration par variables d'environnement
```

Le métier (`models`, `extraction`, `reports`) ne dépend pas d'A2A : il est réutilisable ailleurs et
indépendant du protocole. L'extraction passe par l'interface `ObservationExtractor` : l'implémentation
par règles sert de référence mesurable pour un futur extracteur LLM.

> Les seuils (ex. ouverture de fissure ≥ 0,3 mm ⇒ majeur) et les actions recommandées sont **indicatifs**
> et doivent être validés par l'équipe technique avant tout usage contractuel.

## Développement

```bash
uv run pytest                 # tests unitaires, intégration A2A, évaluation, simulation
uv run ruff check . && uv run ruff format .
docker build -t a2a-inspection-chantier .
```

La CI GitHub Actions exécute lint, tests, évaluation, simulation et construction de l'image à chaque push.

## Configuration

| Variable     | Défaut      | Rôle                                                    |
|--------------|-------------|---------------------------------------------------------|
| `HOST`       | `127.0.0.1` | Interface d'écoute (`0.0.0.0` dans l'image Docker)      |
| `PORT`       | `8000`      | Port d'écoute                                           |
| `PUBLIC_URL` | —           | URL publique annoncée dans l'Agent Card (reverse proxy) |
| `LOG_LEVEL`  | `info`      | Niveau de log                                           |

## Feuille de route

- [x] Agent A2A (JSON-RPC, REST, SSE), livrables JSON / Markdown / Excel
- [x] Évaluation sur jeu annoté, simulation de charge, Docker, CI
- [ ] Extracteur LLM avec sortie structurée, comparé à la référence par règles
- [ ] Photos et notes vocales rattachées aux observations
- [ ] Remplissage des gabarits Excel / Word propres à chaque entreprise, export PDF
- [ ] Persistance PostgreSQL, authentification, notifications push

## Licence

[MIT](LICENSE)
