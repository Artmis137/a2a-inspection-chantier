# Agent Inspection Chantier (A2A)

Agent conforme au protocole **Agent2Agent (A2A v1.0)** qui aide les ingénieurs et conducteurs de
travaux sur le terrain : il transforme des **notes d'inspection brutes** (saisie rapide, dictée)
en **observations structurées**, puis produit les livrables attendus :

| Artefact          | Format                | Usage                                                       |
|-------------------|-----------------------|-------------------------------------------------------------|
| `inspection.json` | `application/json`    | Intégration : ERP, GED, outil de suivi des réserves, BIM…   |
| `rapport.md`      | `text/markdown`       | Rapport lisible, convertible en PDF/Word                    |
| `inspection.xlsx` | Excel (OpenXML)       | Tableau de suivi : synthèse, observations, statut, filtres  |

Chaque observation porte une **référence**, une **catégorie** (sécurité, fissure, corrosion, béton,
humidité, géométrie, structure…), une **gravité** (critique / majeur / mineur / info), l'**élément
d'ouvrage** (`poteau P3`), la **localisation** (`R+1, axe B`), les **mesures** relevées et une
**action recommandée**.

## Pourquoi A2A ?

A2A est un protocole ouvert de communication entre agents. Exposer cet agent en A2A, c'est le rendre
**consommable par n'importe quel système** sans couplage :

- une application mobile de terrain, en simple HTTP/JSON ;
- un orchestrateur multi-agents qui le découvre via son **Agent Card** ;
- un autre agent (planning, métrés, conformité…) qui lui délègue la rédaction des rapports.

## Démarrage rapide

Prérequis : [uv](https://docs.astral.sh/uv/) et Python 3.12.

```bash
uv sync
cp .env.example .env

# Terminal 1 : l'agent
uv run --env-file .env inspection-agent

# Terminal 2 : un client
uv run inspection-client examples/notes_chantier.txt \
    --project "Résidence Les Tilleuls" --site "Bât. A" --inspector "J. Martin" \
    --out livrables/
```

Sortie attendue :

```
[working] Analyse des notes de terrain…
[working] 7 observation(s) structurée(s), génération des livrables…
  -> livrables/inspection.json
  -> livrables/rapport.md
  -> livrables/inspection.xlsx
[completed] Rapport prêt : 1 critique(s), 2 majeur(s), 3 mineur(s), 1 info.
```

## Intégrer l'agent dans une autre application

### 1. Découverte

```bash
curl http://127.0.0.1:8000/.well-known/agent-card.json
```

L'Agent Card décrit la compétence `site-inspection-report`, les formats acceptés et les deux
points d'accès :

| Binding     | URL        | Quand l'utiliser                                         |
|-------------|------------|----------------------------------------------------------|
| `JSONRPC`   | `/jsonrpc` | Clients A2A (SDK officiels Python, JS, Java, Go, .NET)    |
| `HTTP+JSON` | `/rest`    | Intégration simple depuis n'importe quel langage          |

### 2. Appel REST (sans SDK)

```bash
curl -X POST http://127.0.0.1:8000/rest/message:send \
  -H 'Content-Type: application/json' -H 'A2A-Version: 1.0' \
  -d '{
    "message": {
      "role": "ROLE_USER",
      "messageId": "8f1c…",
      "parts": [
        {"text": "Fissure poteau P2 R+1 ouverture 0,5 mm\nGarde-corps absent R+3"},
        {"data": {"project": "Pont RN7", "inspector": "A. Koné", "inspection_date": "2026-12-17"}}
      ]
    }
  }'
```

La réponse contient la tâche terminée et ses trois artefacts. Le fichier Excel est renvoyé en
base64 dans `parts[0].raw`. Pour suivre la progression en direct (SSE), utiliser
`POST /rest/message:stream`.

### 3. Métadonnées acceptées (DataPart, toutes optionnelles)

| Champ             | Type          | Exemple               |
|-------------------|---------------|-----------------------|
| `project`         | texte         | `"Résidence Les Tilleuls"` |
| `site`            | texte         | `"Bât. A"`            |
| `inspector`       | texte         | `"J. Martin"`         |
| `inspection_date` | `AAAA-MM-JJ`  | `"2026-12-17"`        |
| `weather`         | texte         | `"Pluie, 8 °C"`       |

Des métadonnées invalides font passer la tâche à l'état `rejected`. Des notes vides la font passer
à `input-required` : le client renvoie alors un message sur la même tâche.

### Contrat de données

Le schéma de `inspection.json` est défini dans `src/agent_to_agent/models.py` et versionné par
`schema_version`. Toute évolution incompatible incrémente cette version.

## Architecture

```
src/agent_to_agent/
├── models.py      Contrat de données (Pydantic) : Observation, InspectionReport…
├── extraction.py  Notes brutes -> observations (interface + implémentation par règles)
├── reports.py     Rendu Markdown et Excel
├── executor.py    Pont A2A <-> métier : cycle de vie de la tâche, artefacts
├── card.py        Agent Card (compétences, interfaces, formats)
├── server.py      Application ASGI : /health, Agent Card, JSON-RPC, REST
├── client.py      Client CLI de référence
└── config.py      Configuration par variables d'environnement
```

Le métier (`models`, `extraction`, `reports`) ne dépend pas d'A2A. On peut le réutiliser
ailleurs (API FastAPI, traitement par lots) ou changer de protocole sans le toucher.

**Extraction.** `RuleBasedExtractor` est déterministe (mots-clés + expressions régulières) : il
tourne sans clé API, il est rapide et testable. Il sert de **référence** pour évaluer un futur
extracteur LLM, qui implémentera la même interface `ObservationExtractor`. Les seuils (ex. ouverture
de fissure ≥ 0,3 mm ⇒ majeur) sont **indicatifs** et doivent être validés par l'équipe technique.

## Développement

```bash
uv run pytest            # tests unitaires + test de bout en bout A2A (sans réseau)
uv run ruff check .      # lint
uv run ruff format .     # formatage
```

## Configuration

| Variable     | Défaut      | Rôle                                                        |
|--------------|-------------|-------------------------------------------------------------|
| `HOST`       | `127.0.0.1` | Interface d'écoute                                          |
| `PORT`       | `8000`      | Port d'écoute                                               |
| `PUBLIC_URL` | —           | URL publique annoncée dans l'Agent Card (reverse proxy)     |
| `LOG_LEVEL`  | `info`      | Niveau de log                                               |

## Feuille de route

1. **Extracteur LLM** derrière `ObservationExtractor`, avec sortie JSON validée par le schéma
   Pydantic. Le jeu de notes de référence permet de comparer règles et LLM.
2. **Entrées terrain riches** : photos (FilePart) rattachées aux observations, géolocalisation,
   transcription des notes vocales.
3. **Gabarits d'entreprise** : remplissage des fichiers Excel et Word existants (PV de réception,
   fiches de non-conformité, registre des réserves) au lieu d'un format générique.
4. **Persistance et sécurité** : `DatabaseTaskStore` (PostgreSQL), authentification OAuth2/API key
   déclarée dans l'Agent Card, notifications push vers les systèmes métiers.
5. **Écosystème multi-agents** : agents spécialisés (métrés, planning, conformité réglementaire)
   orchestrés via A2A, cet agent restant le point d'entrée « inspection ».
