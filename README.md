# CuraSense

Realistic synthetic ICU sepsis dataset with patient records, clinical
observations, IV fluid and vasopressor administration, and treatment
trajectories for offline reinforcement learning research.

CuraSense is a research prototype for personalized sepsis-treatment
recommendations from offline clinical data. It combines a MIMIC-IV data
preparation pipeline, a temporal LSTM encoder, an offline CQL/dueling-DQN
policy, a FastAPI backend, PostgreSQL persistence, and a React frontend.

<<<<<<< HEAD
<<<<<<< HEAD
<<<<<<< HEAD
## What is included
=======
> **Research prototype — not medical advice.** Recommendations are raw model
> outputs. Safety validation, uncertainty/OOD detection, explanations,
> counterfactual analysis, simulation, and full policy evaluation are not
> implemented in this milestone.

=======
>>>>>>> 7d52159 (Remove Guide.md from .gitignore and add it to the repository; update README.md to clarify project status and limitations)
## What is included
>>>>>>> 9165f4d (Update README.md to enhance project documentation and clarify setup instructions)
=======
## What is included
>>>>>>> f946e51 (Your commit message)

- MIMIC-IV sanity checking and ICD-code-based sepsis cohort selection.
- Leakage-safe hourly state and treatment-trajectory construction.
- Baseline temporal model training.
- Offline DRL policy training with 25 discrete fluid/vasopressor actions.
- Hash-verified, versioned model artifacts.
- PostgreSQL migrations and verification checks.
- FastAPI endpoints for authentication, dashboard statistics, patient states,
  and raw recommendations.
- React/Vite clinician login, signup, dashboard, and recommendation workflow.

## Technology stack

### Backend and database

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-14%2B-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Uvicorn](https://img.shields.io/badge/Uvicorn-ASGI-499848?logo=gunicorn&logoColor=white)](https://www.uvicorn.org/)

### Frontend

[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-8-646CFF?logo=vite&logoColor=white)](https://vite.dev/)
[![JavaScript](https://img.shields.io/badge/JavaScript-ES2022-F7DF1E?logo=javascript&logoColor=black)](https://developer.mozilla.org/en-US/docs/Web/JavaScript)
[![Node.js](https://img.shields.io/badge/Node.js-npm-339933?logo=node.js&logoColor=white)](https://nodejs.org/)

### Machine learning and data

[![PyTorch](https://img.shields.io/badge/PyTorch-2.15%2B-EE4C2C?logo=pytorch&logoColor=white)](https://pytorch.org/)
[![NumPy](https://img.shields.io/badge/NumPy-2.5%2B-013243?logo=numpy&logoColor=white)](https://numpy.org/)
[![Pandas](https://img.shields.io/badge/Pandas-Data%20processing-150458?logo=pandas&logoColor=white)](https://pandas.pydata.org/)
[![scikit--learn](https://img.shields.io/badge/scikit--learn-ML-F7931E?logo=scikit-learn&logoColor=white)](https://scikit-learn.org/)
[![Jupyter](https://img.shields.io/badge/Jupyter-Notebooks-F37626?logo=jupyter&logoColor=white)](https://jupyter.org/)

### Development and data source

[![Git](https://img.shields.io/badge/Git-Version%20control-F05032?logo=git&logoColor=white)](https://git-scm.com/)
[![MIMIC--IV](https://img.shields.io/badge/MIMIC--IV-Clinical%20dataset-6B4FBB)](https://physionet.org/content/mimiciv/)

## Repository layout

```text
backend/
  app/                 FastAPI application, authentication, repositories
  db/                  PostgreSQL migrations and schema checks
  checks/              HTTP and database verification scripts
frontend/
  src/                 React application
ML/
  data_prep/           Dataset preparation pipeline
  models/              Temporal model, DRL policy, and artifact tooling
  artifacts/           Generated datasets, checkpoints, and model artifacts
data/                  Local MIMIC-IV files (not committed)
docs/                  Detailed requirements and design documentation
```

## Prerequisites

Install the following before setup:

- Windows 10/11 (commands below use PowerShell), or an equivalent Unix shell.
- Python 3.10+ and `pip`.
- Node.js and npm.
- PostgreSQL 14+ with a user that can create databases, or an existing
  `curasense_db` database.
- MIMIC-IV v3.1 access from PhysioNet for the data-preparation pipeline.

Raw MIMIC data is restricted data. Do not commit it or upload it to services
outside the approved project environment.

## Initial setup on Windows

From the repository root (`D:\FYP\Code\CuraSense`):

```powershell
# Backend environment
py -m venv backend\venv
backend\venv\Scripts\python.exe -m pip install --upgrade pip
backend\venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# ML environment
py -m venv ML\venv
ML\venv\Scripts\python.exe -m pip install --upgrade pip
ML\venv\Scripts\python.exe -m pip install -r ML\requirements.txt

# Frontend dependencies
Set-Location frontend
npm install
Set-Location ..
```

Create the backend configuration:

```powershell
Copy-Item backend\.env.example backend\.env
```

Edit `backend\.env` and set values similar to:

```dotenv
DATABASE_URL=postgresql://db-user@localhost:5432/curasense_db
MODEL_STORAGE_PATH=ML/artifacts/models
MODEL_VERSION=latest
JWT_SECRET=generate-a-long-random-secret
ACCESS_TOKEN_MINUTES=480
```

`MODEL_VERSION=latest` loads the highest versioned artifact. Set it to an
explicit version such as `v0.1.0` when a specific artifact is required.
`MODEL_STORAGE_PATH` may also be an absolute Windows path.

## Database setup

Start PostgreSQL, then apply the idempotent migrations from the repository
root:

```powershell
backend\venv\Scripts\python.exe backend\db\migrate.py
```

The migration runner creates `curasense_db` when the configured PostgreSQL
role has `CREATEDB` permission. Otherwise create it manually, then rerun the
command:

```powershell
createdb -U postgres curasense_db
backend\venv\Scripts\python.exe backend\db\migrate.py
```

Verify the schema and seed data:

```powershell
backend\venv\Scripts\python.exe backend\db\verify_schema.py
```

## Model and MIMIC-IV pipeline

The repository already contains generated artifacts under `ML\artifacts`.
The backend can run with those artifacts if the selected model version is
present. To rebuild the pipeline, place the authorized MIMIC-IV v3.1 files
under `data\mimic-iv-3.1\mimic-iv-3.1` and run:

```powershell
Set-Location ML
$env:MIMIC_DATA_PATH = "D:\FYP\Code\CuraSense\data\mimic-iv-3.1\mimic-iv-3.1"

venv\Scripts\python.exe data_prep/sanity_check.py
venv\Scripts\python.exe data_prep/cohort_selection.py
venv\Scripts\python.exe data_prep/build_trajectories.py

venv\Scripts\python.exe models/train_temporal.py
venv\Scripts\python.exe models/check_temporal.py

Set-Location ..
ML\venv\Scripts\python.exe ML\models\train_drl.py
ML\venv\Scripts\python.exe ML\models\check_drl.py
ML\venv\Scripts\python.exe ML\models\save_artifact.py --version v0.1.0 --notes "baseline"
```

For a quick CPU smoke test:

```powershell
ML\venv\Scripts\python.exe ML\models\train_temporal.py --smoke-test
ML\venv\Scripts\python.exe ML\models\train_drl.py --smoke-test
```

Do not use smoke-test outputs as a clinical or research result. Training can
take substantially longer than the smoke tests and is CPU/RAM intensive.
List saved model versions with:

```powershell
ML\venv\Scripts\python.exe ML\models\save_artifact.py --list
```

## Run the application

Open two PowerShell windows from the repository root.

**Terminal 1 — backend**

```powershell
Set-Location backend
..\backend\venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

If already inside `backend`, the equivalent command is:

```powershell
venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

The API is available at `http://localhost:8000`. Health check and interactive
OpenAPI documentation:

- `GET http://localhost:8000/health`
- `http://localhost:8000/docs`

**Terminal 2 — frontend**

```powershell
Set-Location frontend
npm run dev
```

Open the URL printed by Vite, normally `http://localhost:5173`. To use another
backend URL, create `frontend\.env.local`:

```dotenv
VITE_API_BASE_URL=http://localhost:8000
```

The frontend flow is: create an account, log in, open the dashboard, submit a
patient state, and request a recommendation. The dashboard routes require a
Bearer token; patient-state and recommendation routes are the current
milestone's raw model workflow.

## API endpoints

| Method | Route | Purpose |
|---|---|---|
| GET | `/health` | Process health check |
| POST | `/auth/signup` | Create a clinician account |
| POST | `/auth/login` | Issue a signed session token |
| POST | `/auth/logout` | Acknowledge client-side logout |
| GET | `/dashboard/stats` | Token-protected aggregate counts |
| POST | `/patient-states` | Validate and store a patient state |
| POST | `/recommendations` | Generate a model recommendation for a state |

Example patient-state request:

```json
{
  "patient_id": 318,
  "map_value": 62.5,
  "heart_rate": 108,
  "lactate": 3.2,
  "urine_output": 22.0,
  "creatinine": 1.4,
  "timestamp": "2026-02-10T09:00:00Z"
}
```

The recommendation response includes fluid and vasopressor levels, the action
label, Q-values for the 25 actions, and a disclaimer that it has not passed
safety validation.

## Verification and development commands

With PostgreSQL, the model artifacts, and the backend running:

```powershell
backend\venv\Scripts\python.exe backend\checks\verify_api.py
backend\venv\Scripts\python.exe backend\checks\verify_auth.py
```

Frontend checks:

```powershell
Set-Location frontend
npm run lint
npm run build
```

The API verification script creates temporary test records and removes them
when it finishes. Use `--keep` only when intentionally inspecting test data.

## Troubleshooting

- **`DATABASE_URL is not set`**: create `backend\.env` from
  `backend\.env.example`, or set `DATABASE_URL` in the process environment.
- **Database connection refused**: start PostgreSQL and check the host, port,
  username, password, and database name.
- **Model not found or hash verification fails**: run the artifact save step,
  check `MODEL_STORAGE_PATH` and `MODEL_VERSION`, and ensure the complete
  version directory contains `manifest.json`.
- **Frontend cannot reach the API**: confirm Uvicorn is running on port 8000
  and that `VITE_API_BASE_URL` is correct.
- **MIMIC files not found**: set `MIMIC_DATA_PATH` to the directory containing
  the `hosp` and `icu` folders. Keep files compressed as `.csv.gz`.

## Documentation

See the documents in `docs/` for the product requirements, architecture,
database design, API contracts, setup details, authentication/security,
testing, debugging, and feature-development plans.

## Contributors

- Muhammad Shah Nawaz (23F-3077)
- Haider Abbas (23F-0632)
- Muhammad Ahmad (23F-0558)
- Mr. Muhammad Adeel Tahir — Supervisor
- Dr. Tahir Farooq — Co-Supervisor
