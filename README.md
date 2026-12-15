# Risk Builder

A small risk matrix for ranking severity, occurrence, and detectability, then computing criticality and risk scores.

Criticality is severity rank times occurrence rank. Risk is that product times the detectability rank. Higher ranks mean worse impact, more frequent occurrence, or harder detection. Each dimension needs at least one level before the matrix can be computed. Ranks are unique within a dimension and must be whole numbers from 1 to 100.

The API keeps levels and computed records in memory. Restarting the server clears them. A sample catalog of five levels per dimension is available from the UI or `POST /api/sample`.

## Layout

- `backend/` — FastAPI service on port 8001
- `frontend/` — React app (Vite) on port 5174, proxying `/api` to the backend

## Requirements

- Python 3.11 or newer
- Node.js 18 or newer
- PostgreSQL 14 or newer, for risk assessments

The risk matrix itself stays in memory. Risk assessments are stored in PostgreSQL. Set `DATABASE_URL` if the default does not match the local server:

```text
postgresql+psycopg://postgres:postgres@127.0.0.1:5432/risk_builder
```

The service creates the `risk_builder` database and the `risk_assessments` table when it can reach the server.

## Run

Start the API from `backend/`:

```bash
python -m venv .venv
```

Windows (PowerShell):

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8001
```

macOS and Linux:

```bash
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8001
```

Interactive docs are at [http://127.0.0.1:8001/docs](http://127.0.0.1:8001/docs).

Start the UI from `frontend/`:

```bash
npm install
npm run dev
```

Open [http://localhost:5174](http://localhost:5174) for risk matrices. Risk assessments are at [http://localhost:5174/assessments](http://localhost:5174/assessments). Risk Builder is at [http://localhost:5174/builder](http://localhost:5174/builder). All three pages expect the API on port 8001.

## Agent

`agent/` asks a local [Ollama](https://ollama.com) model what to do, then carries out those instructions through an MCP server. The server calls this application's API. It can create severity, occurrence, and detectability levels, compute and save the working matrix, create a risk assessment, and assign a saved matrix to that assessment.

The API on port 8001 and Ollama both need to be running. The model must support tool calling. `llama3.2` is the default.

Install the agent dependencies into the backend virtual environment, from the repository root:

```powershell
.\backend\.venv\Scripts\python -m pip install -r agent\requirements.txt
```

Serve the tools over MCP on standard input and output:

```powershell
.\backend\.venv\Scripts\python -m agent mcp
```

An MCP client should launch that command with the repository root as its working directory. `RISK_BUILDER_URL` overrides the API address, which otherwise is `http://127.0.0.1:8001`.

Ask the model to carry out one instruction:

```powershell
$env:OLLAMA_MODEL = "llama3.2"
.\backend\.venv\Scripts\python -m agent run "Create one severity, occurrence, and detectability level, compute the matrix, save it as Line trial, and assign it to a new assessment for a packaging line jam."
```

`OLLAMA_URL` defaults to `http://127.0.0.1:11434`. Each tool call is printed to standard error. The model's summary is printed to standard output.

The chat page listens on port 5176, separate from the Risk Builder UI:

```powershell
.\backend\.venv\Scripts\python -m agent chat
```

Open [http://127.0.0.1:5176](http://127.0.0.1:5176). Each instruction is sent to the local model, which calls the API through MCP. Earlier messages in the page are included so a follow-up can refer to the last result. `AGENT_CHAT_PORT` changes the port.

## Tests

Backend, from `backend/`:

```bash
pytest
```

Frontend, from `frontend/`:

```bash
npm test
```

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Liveness check |
| `GET` | `/api/state` | Current levels, criticalities, and risks |
| `POST` | `/api/levels` | Add a level |
| `PATCH` | `/api/levels/{id}` | Update rank, name, or description |
| `DELETE` | `/api/levels/{id}` | Remove a level |
| `POST` | `/api/compute` | Rebuild criticality and risk records |
| `POST` | `/api/sample` | Replace levels with the sample catalog |
| `GET` | `/api/risks/{id}` | One risk with linked level names |
| `GET` | `/api/score-groups` | Risks sharing a criticality score and detectability (`score`, `detectability_id`) |
| `GET` | `/api/matrices` | Saved risk matrices, by name |
| `POST` | `/api/matrices` | Save the computed matrix. The same name replaces that matrix and keeps its id |
| `POST` | `/api/matrices/{id}/load` | Replace the working matrix with a saved one |
| `GET` | `/api/assessments` | Risk assessments stored in PostgreSQL |
| `POST` | `/api/assessments` | Create an assessment (`description`, optional `risk_matrix_id`) |
| `PATCH` | `/api/assessments/{id}` | Update the description or risk matrix reference |
| `GET` | `/api/matrices/{id}/levels` | Severity, occurrence, and detectability levels stored for a matrix |
| `GET` | `/api/assessments/{id}/risk-records` | Risk records linked to an assessment |
| `POST` | `/api/assessments/{id}/risk-records` | Create a risk record for an assessment |
| `PATCH` | `/api/risk-records/{id}` | Update a risk record's name, description, or SOD levels |

Changing a level's rank, or adding or deleting a level, clears computed criticalities and risks until the next compute.

A saved matrix has an `id` (UUID) and a `name`. Each cell stores one severity, occurrence, and detectability combination and its score. The same scale is also stored as level records linked to that matrix. Saving a name that already exists, including a difference in letter case only, replaces that matrix's cells and keeps the same id. A level keeps its id when its kind and rank are still on the scale.

An assessment has an `id` (UUID), a `description` string, and `risk_matrix_id`. The Risk Matrix column chooses that id from the saved matrices, or leaves it empty.

A risk record belongs to one assessment. Its severity, occurrence, and detectability are levels from that assessment's matrix. Criticality is the severity rank times the occurrence rank. The risk score multiplies criticality by the detectability rank. Name, description, and the record id are stored with it.
