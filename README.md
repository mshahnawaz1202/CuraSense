# CuraSense

Realistic synthetic ICU sepsis dataset with patient records, clinical
observations, IV fluid and vasopressor administration, and treatment
trajectories for offline reinforcement learning research.

CuraSense is a clinical decision-support system for personalized
sepsis-treatment recommendations from offline clinical data. It combines a
MIMIC-IV data preparation pipeline, a temporal LSTM encoder, an offline
CQL/dueling-DQN policy, a FastAPI backend, PostgreSQL persistence, and a React
frontend.

> **Model output.** Recommendations are raw model outputs. Safety validation,
> uncertainty/OOD detection, explanations, counterfactual analysis, simulation,
> and full policy evaluation are not implemented in this milestone.

## Documentation

- **`docs/` explains the 40% milestone.** Use it to understand the original scope, architecture, setup and workflows delivered for the first milestone. [40% milestone overview](docs/7.%20README.md)
- **`docs_complete/` guides implementation of the remaining 60%.** Its 16 Markdown guides mirror the topics in `docs/` and identify what already exists, what is partially implemented and what still needs to be built. [Completion guide](docs_complete/7.%20README.md)
- **`docs_100/` is the manual checklist for final acceptance.** Use it to verify 48 functional requirements, 24 non-functional requirements and 11 use cases against the project SRS. Record evidence for each pass and review open, failed or blocked checks to see what remains before sign-off. [Verification guide](docs_100/README.md) and [Release record](docs_100/release.md)

## Live deployment

| Piece | URL | Status |
|---|---|---|
| Frontend | <https://cura-sense-topaz.vercel.app> | 200 OK |
| Backend API | <https://curasense-api-swz-ultra-1202s-projects.vercel.app> | 200 OK |
| Short API alias | <https://curasense-api.vercel.app> | 200 OK |
| Health check | <https://curasense-api.vercel.app/health> | `{"status":"ok","model_artifact":"v0.1.0"}` |
| API docs | <https://curasense-api.vercel.app/docs> | 200 OK |

### Scan to open

[![QR code for the live CuraSense app](QR_Code.jpeg)](https://cura-sense-topaz.vercel.app)

Both run on free tiers: React/Vite on Vercel, FastAPI + NumPy inference on
Vercel Python Functions, PostgreSQL on Neon. No credit card is required.

### Accounts and patient data

Each clinician account owns its own patients. A new account starts with an
empty dashboard, and `GET /patients`, patient details, status/identity updates,
dashboard counts and recommendations are all scoped to the signed-in account.
Demo patients are **not** seeded automatically; `backend/checks/seed_demo_patients.py`
can populate one account explicitly via `--email`.

The first API request after a period of inactivity can take a couple of seconds
(Vercel cold start); subsequent requests are fast.

### Session and logout

The JWT is stored in `localStorage` so an explicit logout in one tab clears the
token and immediately signs out every other open tab through the browser
`storage` event. Logout is client-side only: tokens are stateless and are not
revoked on the server. Server-side token revocation/denylisting is noted as a
future improvement, not part of this build.

**Migration decision (Option B).** The rows that existed before ownership was
introduced were disposable demo/test data, so they were deleted before
`patient.clinician_id` became `NOT NULL` (see `backend/db/migrations/008_patient_owner.sql`).
There was no historical clinical data to preserve. Run `backend/checks/verify_data_isolation.py`
against the deployed API to reproduce the two-account isolation checks.

## What is included

- MIMIC-IV sanity checking and ICD-code-based sepsis cohort selection.
- Leakage-safe hourly state and treatment-trajectory construction.
- Baseline temporal model training.
- Offline DRL policy training with 25 discrete fluid/vasopressor actions.
- Hash-verified, versioned model artifacts.
- PostgreSQL migrations and verification checks.
- FastAPI endpoints for authentication, dashboard statistics, patient states,
  and raw recommendations.
- React/Vite clinician login, signup, dashboard, and recommendation workflow.

## Use Cases

The following clinician workflows are supported in this build:

| Use Case | Description |
|---|---|
| **Patient Dashboard** | View registered patients with search, bed and status filters; sortable columns; clickable rows for patient details; mobile-adaptive table hiding non-essential columns (Bed, MRN, Demographics, Sepsis Day/Hour); Assessment and Patient Status shown as separate count-card panels with clarifying copy |
| **Add New Patient** | Record patient with prefixed MRN (`#` + 6 digits) and Bed (`ICU-` + digits); English-only full name validation; six-digit MRN padding for leading zeros; numeric sanitization (age, weight, MAP, HR, lactate, urine output, creatinine); patient status must be explicitly chosen (Stable/Monitoring/Critical/Discharged) before submission |
| **Edit Patient Details** | Prefilled edit mode with all Add Patient fields; baseline signature comparison: unchanged → reuses existing recommendation without regenerating; any change → generates new recommendation; patient status editable (Stable/Monitoring/Critical/Discharged) |
| **Total Patients Modal** | Complete roster of all registered patients, independent of active table filters/search; opens as popup dialog from the "Total Patients" stat card; shows editable status and View action for each patient |
| **Patient Status Editing** | Edit patient status from the dashboard table or patient view; status badges with color coding; changes persisted via `PATCH /patients/{id}/status`; recommendation generation never changes status |
| **Reset Password** | Old Password → New Password → Confirm New Password flow; max 2 incorrect old-password attempts per calendar day; lockout until next day after 2 failures; exact inline error `Password does not match.`; success redirects to Dashboard |
| **Profile Management** | View clinician details (full name, email, member since, clinician ID); avatar navigation to security settings; logout moved to Profile page only; verified session badge |
| **Signup & Login** | Gmail-only email validation; password strength (min 8 chars, letter + number); "Suggest Password" field with Generate/Use buttons; larger input text and native `autocomplete` attributes on auth pages; English-only full name restriction |
| **Recommendation Workflow** | Add patient → Confirm Details → Generate recommendation; View recommendation with assessment summary, status editing, and notes; dosage ranges displayed alongside level categories (IV fluid: 0–>1000 mL/hr crystalloid; Vasopressor: 0–>0.40 mcg/kg/min NE-equiv); "Physiological Trajectory" chart removed; improved content layout and scrolling; counterfactual, explanation, and simulation steps available in workflow navigation |

### GUI Polish Scope (included)

- Larger input text on Login/Signup pages only
- Native browser `autocomplete` attributes on all form fields
- Header pill changed from "Clinical Decision Support" to "Sepsis Decision Support"
- Avatar beside Log out; header Log out removed; logout only on Profile page
- Dashboard stat-card load/count-up animations (< 500ms, cubic-bezier, non-looping)
- Calm hover animations on clickable stat cards
- Recommendation page without "Physiological Trajectory" chart; improved content scrolling
- Dosage ranges displayed alongside level categories on Recommendation page:
  IV fluid: 0–>1000 mL/hr crystalloid (Levels 0–4)
  Vasopressor: 0–>0.40 mcg/kg/min NE-equiv (Levels 0–4)
  With disclaimer: actual prescribed rates must be determined by clinician in EMR

#### Dosage Range Table

| Level | IV Fluid (mL/hr crystalloid) | Vasopressor (mcg/kg/min NE-equiv) |
|------|------------------------------|-----------------------------------|
| **0** | 0 (no infusion) | 0 (no vasopressor) |
| **1** | 1–250 | >0 to 0.10 |
| **2** | 251–500 | >0.10 to 0.20 |
| **3** | 501–1000 | >0.20 to 0.40 |
| **4** | >1000 | >0.40 |

*Levels are model-defined intensity categories. Actual prescribed infusion rates must be determined by the clinician in the EMR based on patient weight, condition, and clinical judgment.*

### Feature Scope (included)

- MRN: fixed `#` prefix, numeric only, exactly 6 digits, max length 6, no spinner arrows
- Bed Number: fixed `ICU-` prefix, numeric only; reject letters/symbols/spaces
- Navigating to Dashboard from any mid-workflow step resets/clears the workflow
- View opens Edit Patient Details prefilled with all Add Patient fields; no changes → existing recommendation; any change → new recommendation
- Only "Total Patients" stat card is clickable; other three stat cards are static/non-clickable
- Workshop workflow reset on Dashboard mount (clears in-progress assessment)
- Mobile patient table: only Name, Status, Last Assessment, View columns visible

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
curaSense.bat          Windows local-development launcher (setup, run, checks)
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

Create the backend configuration. There is one env file, `backend\.env`:

Edit `backend\.env` and set values similar to:

```dotenv
DATABASE_URL=postgresql://db-user@localhost:5432/curasense_db
MODEL_STORAGE_PATH=ML/artifacts/models
MODEL_VERSION=latest
JWT_SECRET=generate-a-long-random-secret
ACCESS_TOKEN_MINUTES=480

# Optional local/deployment settings
# ALLOWED_ORIGINS=https://your-app.vercel.app
# SAFETY_MAX_LEVEL_JUMP=2
# EMAIL_OTP_DEBUG=false
# SMTP_HOST=smtp.gmail.com
# SMTP_PORT=587
# SMTP_USERNAME=<smtp-user>
# SMTP_PASSWORD=<smtp-app-password>
# SMTP_FROM=CuraSense <no-reply@example.com>
# SMTP_USE_TLS=true
# SMTP_USE_SSL=false
# SMTP_TIMEOUT=15
# FRONTEND_URL=https://your-frontend.vercel.app
# PUBLIC_BASE_URL=https://your-backend.vercel.app
# CURASENSE_DB_IPV4=1
# TORCH_NUM_THREADS=1
```

`backend\.env` is git-ignored. Never commit the real file or paste its values
into documentation, issues, or chat.

`MODEL_VERSION=latest` loads the highest versioned artifact. Set it to an
explicit version such as `v0.1.0` when a specific artifact is required.
`MODEL_STORAGE_PATH` may also be an absolute Windows path.

### Environment variables (local and deployment)

The same variables work locally and on a deployed backend. Use placeholders
below for your own values. **Never commit real secrets** — the actual values
live in the git-ignored `DEPLOY_SECRETS.local.md`.

| Variable | Required | Example / purpose |
|---|---|---|
| `DATABASE_URL` | yes | `postgresql://user:password@host:5432/curasense_db?sslmode=require` — local PostgreSQL or Neon (use the **pooled** string at runtime, the **direct** string for migrations) |
| `MODEL_STORAGE_PATH` | yes | `ML/artifacts/models` (resolved from the repo root, so it also works when the backend runs with a `backend/` root directory) |
| `MODEL_VERSION` | yes | `latest`, or an explicit version such as `v0.1.0` |
| `JWT_SECRET` | yes | long random string; generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Use a different value per environment |
| `ACCESS_TOKEN_MINUTES` | no | session lifetime in minutes (default `480`) |
| `ALLOWED_ORIGINS` | deployment | comma-separated extra CORS origins, e.g. `https://your-app.vercel.app`. `http://localhost:5173` is always allowed |
| `SMTP_HOST` | optional | `smtp.gmail.com` — required only for real email delivery (OTP / verification) |
| `SMTP_PORT` | optional | `587` (STARTTLS) or `465` (SSL) |
| `SMTP_USERNAME` | optional | SMTP login user |
| `SMTP_PASSWORD` | optional | SMTP app password (keep secret) |
| `SMTP_FROM` | optional | sender address shown in emails |
| `SMTP_USE_TLS` / `SMTP_USE_SSL` | optional | `true` / `false`; inferred from the port when unset |
| `SMTP_TIMEOUT` | optional | SMTP socket timeout in seconds (default `15`) |
| `EMAIL_OTP_DEBUG` | optional | `true` returns the login OTP in the API response instead of emailing it. **Local testing only** |
| `FRONTEND_URL` | optional | deployed frontend URL used for the "Open CuraSense" email button |
| `PUBLIC_BASE_URL` | optional | deployed backend URL used for the hosted copy-code page |
| `SAFETY_MAX_LEVEL_JUMP` | optional | maximum allowed IV-fluid/vasopressor level jump between recommendations (default `2`) |
| `CURASENSE_DB_IPV4` | optional | `1` (default) forces IPv4 for PostgreSQL connections to avoid IPv6 resolution issues |
| `TORCH_NUM_THREADS` | optional | CPU threads for PyTorch inference (default `1`, suited to small hosts) |

The backend reads these from `backend\.env` (loaded at startup) or from the
host's environment variables. Only names are documented here — never commit
values for `JWT_SECRET`, `SMTP_PASSWORD`, or `DATABASE_URL`.

For the frontend, set one build-time variable in the host (e.g. Vercel):

| Variable | Example |
|---|---|
| `VITE_API_BASE_URL` | `https://your-backend.vercel.app` |

When it is unset the frontend falls back to `http://localhost:8000`.

## Database setup

For the complete PostgreSQL installation, migration, integration, backup, and
troubleshooting guide, see [docs/DB_SETUP.md](docs/DB_SETUP.md).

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

There is no seeded demo data. Sign up in the app with your own credentials; a
new account starts with an empty dashboard.

### One-click local launcher: `curaSense.bat`

`curaSense.bat` at the repository root checks the whole environment, installs
anything missing, configures the project, applies migrations, and starts both
servers. It has no menu — run it and wait:

```powershell
.\curaSense.bat
```

What it does, in order:

1. **Checks** Python 3.10+, Node.js, PostgreSQL, `backend\.env`, `backend\venv`,
   and `frontend\node_modules`, and prints an `[OK]` / `[MISS]` report.
2. **Installs missing tools** — Python 3.12 and Node.js LTS through `winget`,
   PostgreSQL 18 through Chocolatey when available (otherwise the official
   EnterpriseDB installer). Installing needs administrator rights, so Windows
   shows one UAC prompt; approve it and the script continues.
3. **Starts PostgreSQL** if the Windows service exists but is stopped.
4. **Creates `backend\venv`** and installs `backend\requirements.txt` when needed.
5. **Runs `npm install`** in `frontend` when `node_modules` is missing.
6. **Creates `backend\.env`** only if it does not already exist, with
   `DATABASE_URL=postgresql://postgres:postgres@localhost:5432/curasense_db`
   and a randomly generated `JWT_SECRET`.
7. **Applies migrations** with `backend\db\migrate.py`.
8. **Runs the backend and frontend inside the same console window** — no extra
   terminal windows are opened. It waits until `/health` answers, then opens the
   app in the browser. Server output is written to
   `%TEMP%\CuraSense\api.log` and `%TEMP%\CuraSense\web.log`.
9. **Keeps running until you stop it.** Press any key in the launcher window, or
   close that window, and both servers are stopped. There is no hot reload in
   this mode; run the launcher again after changing code.

Notes:

- If PostgreSQL was installed by the script, its `postgres` password is
  `postgres`. If you use a different password, edit `DATABASE_URL` in
  `backend\.env` before launching again.
- The script never overwrites an existing `backend\.env`, and it never seeds
  demo accounts or patients. Sign up with your own credentials.
- To inspect the environment without changing anything, run
  `curaSense.bat check`.
- If a server is left behind after a forced close, run `curaSense.bat stop` to
  free ports 8000 and 5173.

## Deployment (free tier, no credit card)

The project deploys at $0 with **Neon** (PostgreSQL), **Vercel** (FastAPI
backend) and **Vercel** (React frontend). Render and Hugging Face Docker Spaces
are not used because both now require a card or a paid plan.

**1. Database — Neon**

Use the pooled connection string as the backend `DATABASE_URL` and the direct
string (without `-pooler`) only for migrations:

```powershell
$env:DATABASE_URL = "<neon-direct-url>"
backend\venv\Scripts\python.exe backend\db\migrate.py
backend\venv\Scripts\python.exe backend\db\verify_schema.py
```

**2. Backend — Vercel Python Functions**

The repository root is the Vercel project root. `pyproject.toml` declares the
runtime dependencies and `[tool.vercel] entrypoint = "backend.app.main:app"`;
`vercel.json` configures the function and bundles the model artifacts.

A CPU PyTorch wheel does not fit the free function bundle. The backend
therefore ships the same frozen weights twice:

- `encoder.pt` / `policy.pt` for local runs (PyTorch installed), and
- `numpy_weights.npz` for deployment, evaluated by
  `backend/app/numpy_inference.py` with plain NumPy.

The two paths were verified to produce the same actions (max Q-value difference
~2e-6). Regenerate the NumPy file after saving a new model version:

```powershell
backend\venv\Scripts\python.exe ML\models\export_numpy.py --version latest
```

Deploy from the repository root and set the environment variables listed
above (at minimum `DATABASE_URL`, `MODEL_STORAGE_PATH`, `MODEL_VERSION`,
`JWT_SECRET`, and `ALLOWED_ORIGINS`):

```powershell
npx vercel@latest deploy --prod
```

**3. Frontend — Vercel**

Set the project root to `frontend/`, framework preset Vite, and add the
build-time variable `VITE_API_BASE_URL=https://<backend>.vercel.app`. Deploy:

```powershell
Set-Location frontend
npx vercel@latest deploy --prod
```

The backend CORS allow-list reads `ALLOWED_ORIGINS` (comma-separated), so no
code change is needed when the frontend domain changes. `http://localhost:5173`
and `http://localhost:4173` stay allowed for local development.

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
label, and Q-values for the 25 actions.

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

- **`DATABASE_URL is not set`**: create `backend\.env` with `DATABASE_URL`, or
  set `DATABASE_URL` in the process environment.
- **Database connection refused**: start PostgreSQL and check the host, port,
  username, password, and database name.
- **Model not found or hash verification fails**: run the artifact save step,
  check `MODEL_STORAGE_PATH` and `MODEL_VERSION`, and ensure the complete
  version directory contains `manifest.json`.
- **Frontend cannot reach the API**: confirm Uvicorn is running on port 8000
  and that `VITE_API_BASE_URL` is correct.
- **MIMIC files not found**: set `MIMIC_DATA_PATH` to the directory containing
  the `hosp` and `icu` folders. Keep files compressed as `.csv.gz`.

## Contributors

- Muhammad Shah Nawaz (23F-3077)
- Haider Abbas (23F-0632)
- Muhammad Ahmad (23F-0558)
- Mr. Muhammad Adeel Tahir — Supervisor
- Dr. Tahir Farooq — Co-Supervisor
