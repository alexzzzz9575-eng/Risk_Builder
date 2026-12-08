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

Open [http://localhost:5174](http://localhost:5174). The page expects the API on port 8001.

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

Changing a level's rank, or adding or deleting a level, clears computed criticalities and risks until the next compute.
