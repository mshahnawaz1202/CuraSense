# CuraSense — Vibe Coding Guide (40% Milestone)
### A phase-by-phase prompt playbook for building the 40% scope with an AI coding agent

**Scope note:** This guide covers the 40% milestone — the raw data → trained model →
authentication flow → core backend endpoints → frontend pipeline, with no safety/confidence/
explanation layers, no styled dashboard, no counterfactual/simulation. Everything beyond this
(the full safety and analysis layers, the multi-step wizard, counterfactual analysis, simulation,
WIS evaluation) belongs to later milestones and is deliberately NOT in this document, so this
guide can't be mistaken for scope it isn't covering. Build those phases from a separate guide
once 40% is actually done and demonstrated.

---

## 0. How to Use This Guide

1. **Start a fresh agent session** in your repo (`backend/`, `frontend/`, `ML/`, `docs/`).
2. **Paste the Master Context Prompt (Section 1) first**, every time you start a new session
   or switch agents.
3. **Work through the phases in Section 4 in order** — there are 11 (Phase 0 through
   Phase 10). Do not add anything beyond Phase 10 using this guide.
4. **Check each phase's Definition of Done** before moving to the next prompt.
5. **Commit to Git after every phase.**
6. **If an agent suggests building safety checks, analysis layers, or anything past Phase 10**,
   stop it — that's out of scope for this guide and this milestone.

---

## 1. Master Context Prompt (paste this first, every session)

```
You are working on CuraSense, a Final Year Project (FAST-NUCES, 2026): a
clinical decision-support system that recommends IV-fluid and vasopressor treatment levels
for ICU sepsis patients, using Offline Deep Reinforcement Learning trained entirely on historical
MIMIC-III/IV data. It does NOT administer treatment, interact with real patients, or replace
physicians.

RIGHT NOW WE ARE BUILDING ONLY THE 40% MILESTONE. This means:
- A trained baseline temporal model + DRL policy, from real MIMIC-IV data
- Five database tables, including the clinicians table for authentication
- Authentication endpoints: POST /auth/signup, POST /auth/login, POST /auth/logout
- Core endpoints: POST /patient-states and POST /recommendations
- A frontend with clinician signup, login, logout, and the recommendation workflow
- The recommendation endpoint returns the RAW model output with NO safety check, NO
  confidence score, NO explanation — just the recommended action plus a visible disclaimer
  note that it hasn't been validated

DO NOT build, even partially or as a stub: safety validation, confidence/OOD detection, SHAP
explanation, counterfactual analysis, simulation, or WIS evaluation. All of that is explicitly
out of scope for this milestone and belongs to a
later phase with its own separate guide. If you think one of these would be easy to add "while
you're in there," don't — flag it to me instead.

TECH STACK for this milestone: Python, Pandas, NumPy, Scikit-learn, PyTorch, FastAPI, React
(bare, unstyled), PostgreSQL, Jupyter Notebook, Git/GitHub. Nothing else.

ARCHITECTURE: layered and modular, NOT object-oriented/class-based. Offline phase (data prep,
model training) is fully separate from the runtime phase (the 2 endpoints). Runtime never
retrains models or reprocesses the full historical dataset.

REPO STRUCTURE:
  backend/   — FastAPI app
  frontend/  — React app (Vite), including authentication and recommendation workflow
  ML/        — data_prep/, models/, notebooks/, artifacts/ (gitignored except final model
               artifacts, which get pushed deliberately for teammates)
  docs/      — full project documentation (don't contradict it, but only build what's in scope
               above regardless of what docs/ describes for later milestones)

CRITICAL RULES:
1. Never build anything beyond the 11 phases listed in this guide's Phase Map.
2. Preprocessing used at training time and at runtime must be IDENTICAL logic.
3. Model artifacts are versioned and must never be silently overwritten.
4. PostgreSQL stores application data only — trained model weights live in separate Model
   Storage (filesystem), never in the database.
5. Every recommendation response must include a visible note saying it has not passed safety
   validation — never imply it's a finished, validated recommendation.
6. Ask me which phase we're on before writing code if it's ambiguous.

Dataset location, exact files, and cohort definition are fixed in Section 2 of this guide —
use exactly what's listed there, never guess at file locations or table names.

I will tell you which phase to work on using the phase prompts from this guide. Confirm you
understand the current phase's scope and its explicit exclusions before writing code.
```

---

## 2. Dataset Configuration — MIMIC-IV v3.1 (confirmed, do not deviate)

**Location:** `D:\FYP\Code\CuraSense\data\mimic-iv-3.1\mimic-iv-3.1` (local, also on Drive).
Set as an environment variable, never hardcode it in scripts:

```
MIMIC_DATA_PATH=D:\FYP\Code\CuraSense\data\mimic-iv-3.1\mimic-iv-3.1
```

**Do not extract any files.** All MIMIC-IV files are `.csv.gz`. Read them directly with
`pandas.read_csv(filepath, compression="gzip")`, chunked for the huge tables:

```python
import pandas as pd
for chunk in pd.read_csv(filepath, compression="gzip", chunksize=1_000_000):
    process(chunk)
```

**Exact files to use, by module:**

| Module | File | Why you need it |
|---|---|---|
| `hosp/` | `patients.csv.gz` | Demographics |
| `hosp/` | `admissions.csv.gz` | Admission info, `hadm_id` |
| `hosp/` | `diagnoses_icd.csv.gz` | Sepsis cohort identification via ICD codes |
| `hosp/` | `d_icd_diagnoses.csv.gz` | Lookup for ICD code descriptions |
| `hosp/` | `labevents.csv.gz` | Lactate, creatinine — huge, chunk-read, filter by `itemid` |
| `hosp/` | `d_labitems.csv.gz` | Lookup to find `itemid` for Lactate/Creatinine — read FIRST |
| `icu/` | `icustays.csv.gz` | Defines cohort's ICU stays, `stay_id` |
| `icu/` | `chartevents.csv.gz` | MAP, heart rate — largest table, chunk-read, filter by `itemid` |
| `icu/` | `d_items.csv.gz` | Lookup for MAP/HR/fluid/vasopressor `itemid`s — read FIRST |
| `icu/` | `outputevents.csv.gz` | Urine output |
| `icu/` | `inputevents.csv.gz` | **IV fluids and vasopressor doses — this is your action data** |

**Not needed for 40%:** `prescriptions.csv.gz`, `procedures_icd.csv.gz`,
`microbiologyevents.csv.gz`, `ed/` or `note/` module files.

**Cohort definition for this milestone (pragmatic, not full Sepsis-3):** filter
`diagnoses_icd.csv.gz` for ICD-10 codes starting `A41*`/`R65.2*` and ICD-9 codes starting
`038*`/`995.9*`, joined to `icustays.csv.gz` via `hadm_id`. Document this as a proxy, not full
Sepsis-3 criteria — that refinement is optional later work, not required for 40%.

**Golden rule:** always read `d_items.csv.gz` / `d_labitems.csv.gz` first to resolve exact
`itemid`s, then filter the big event tables by those `itemid`s while chunk-reading. Never load
a big table unfiltered.

---

## 3. The Phase Map (all 11 phases are 40%-milestone scope — nothing more)

| Phase | Name |
|---|---|
| 0 | Environment & repo setup |
| 1 | MIMIC sanity check |
| 2 | Sepsis cohort extraction |
| 3 | Data cleaning, trajectory & action-space construction |
| 4 | Baseline temporal model training |
| 5 | Reward engineering + baseline DRL training |
| 6 | Model storage & versioning |
| 7 | Core database schema + clinicians table |
| 8 | Backend: authentication, patient-state, and raw recommendation endpoints |
| 9 | Frontend authentication and recommendation workflow |
| 10 | Integration testing and 40% demonstration |

---

## 4. Phase-by-Phase Prompts

### Phase 0 — Environment & Repo Setup
**Prompt:**
```
Set up the project skeleton for the 40% milestone only. In ML/, create data_prep/, models/,
notebooks/, artifacts/ (add artifacts/ to .gitignore, except we will later deliberately
un-ignore the final model artifacts folder). Create a Python venv and requirements.txt with
pandas, numpy, scikit-learn, torch, jupyter, pyarrow. In backend/, scaffold a minimal FastAPI
app with a /health endpoint and requirements.txt (fastapi, uvicorn, psycopg2-binary). In
frontend/, scaffold a bare Vite + React app — no styling, no component library. Do not write
any business logic yet.
```
**Definition of Done:** `uvicorn app.main:app --reload` responds on `/health`; `npm run dev`
shows the default blank React app; ML venv installs cleanly.

---

### Phase 1 — MIMIC Sanity Check
**Prompt:**
```
We are using MIMIC-IV v3.1 at the path in env var MIMIC_DATA_PATH. All files are .csv.gz — DO
NOT extract them, use pandas' compression="gzip" directly. Write ML/data_prep/sanity_check.py
that looks inside hosp/ and icu/ for exactly these files: hosp/patients.csv.gz,
hosp/admissions.csv.gz, hosp/diagnoses_icd.csv.gz, hosp/d_icd_diagnoses.csv.gz,
hosp/labevents.csv.gz, hosp/d_labitems.csv.gz, icu/icustays.csv.gz, icu/chartevents.csv.gz,
icu/d_items.csv.gz, icu/outputevents.csv.gz, icu/inputevents.csv.gz. For each, read only the
header + a 5-row sample (nrows=5, never load big files fully) and print the file path, column
names, and sample. Report any missing files at the end.
```
**Definition of Done:** Script confirms all 11 files are found, with real column names
printed, including `subject_id`, `hadm_id`, `stay_id`, and `itemid` columns where expected.

---

### Phase 2 — Sepsis Cohort Extraction
**Prompt:**
```
Write ML/data_prep/cohort_selection.py using the cohort definition from Section 2 of this
guide: filter hosp/diagnoses_icd.csv.gz for ICD-10 codes starting A41 or R65.2, and ICD-9
codes starting 038 or 995.9. Join matching hadm_ids to icu/icustays.csv.gz to get stay_ids.
Read all files as .csv.gz directly. Save the cohort (subject_id, hadm_id, stay_id) to
ML/artifacts/cohort.parquet. Print the cohort size. Add a code comment noting this is a
pragmatic ICD-code proxy, not full Sepsis-3 criteria.
```
**Definition of Done:** A non-empty, saved cohort file; a printed, sanity-checkable count.

---

### Phase 3 — Cleaning, Trajectories, Action Space
**Prompt:**
```
Write ML/data_prep/build_trajectories.py that: (1) reads icu/d_items.csv.gz and
hosp/d_labitems.csv.gz first to resolve itemids for MAP (or systolic/diastolic), Heart Rate,
Lactate, and Creatinine; (2) chunk-reads icu/chartevents.csv.gz and hosp/labevents.csv.gz
filtered to only those itemids and only the Phase 2 cohort's stay_ids/hadm_ids — never load
these unfiltered; (3) reads icu/outputevents.csv.gz filtered to the cohort for urine output;
(4) cleans and time-aligns this into a numerical patient state per time step, handling missing
values; (5) builds state-action-next-state trajectories; (6) reads icu/d_items.csv.gz to find
itemids for IV-fluid boluses and vasopressors in icu/inputevents.csv.gz, and discretizes doses
into a discrete action space (confirm level count with me — proposal example is 5x5=25). Save
the trajectory dataset and action-space definition to ML/artifacts/.
```
**Definition of Done:** Saved trajectory dataset and action-space definition; no future-data
leakage in states; no unfiltered full-table loads (check memory usage during the run).

---

### Phase 4 — Baseline Temporal Model
**Prompt:**
```
Write ML/models/temporal_model.py implementing an LSTM or GRU (your choice, document which)
that takes a window of recent patient states and produces a fixed-size temporal embedding.
Write ML/models/train_temporal.py to train it on the Phase 3 trajectories. Save the checkpoint
to ML/artifacts/. Do not train the DRL policy yet.
```
**Definition of Done:** Training runs without error; a saved checkpoint exists; embeddings
have the correct shape on a sample window.

---

### Phase 5 — Reward Engineering + Baseline DRL Training
**Prompt:**
```
Write ML/data_prep/reward_function.py defining a reward from patient outcomes/physiological
change (confirm the exact shaping with me before finalizing). Write ML/models/train_drl.py
implementing CQL or Dueling DDQN (your choice, document which), using the Phase 4 embeddings,
the Phase 3 action space, and this reward function. Train on historical trajectories only.
Log the training loss curve.
```
**Definition of Done:** Loss stabilizes/converges, not diverging; loss curve saved; the model
produces a deterministic recommended action for a sample state.

---

### Phase 6 — Model Storage & Versioning
**Prompt:**
```
Write ML/models/save_artifact.py that saves the trained temporal model and DRL policy together
under a version identifier in ML/artifacts/models/<version>/. Never overwrite an existing
version — fail loudly if asked to. Write a load_model(version) loader function for the backend
to use in Phase 8.
```
**Definition of Done:** A versioned folder with both model files; re-saving under the same
version fails/warns instead of overwriting; the loader successfully reloads both models.

---

### Phase 7 — Core Database Schema and Clinician Accounts
**Prompt:**
```
In backend/, set up PostgreSQL access and create the five 40%-scope tables: Patient,
PatientStateRecord, TreatmentActionRecord, TreatmentRecommendationRecord, and clinicians
(see docs/4. DATABASE.md for exact fields). Do not create the deferred safety, uncertainty,
explanation, counterfactual, simulation, or evaluation tables.
```
**Definition of Done:** All five tables exist with correct columns/FKs; manual insert/read
tests succeed, and clinician passwords are stored only as bcrypt hashes.

---

### Phase 8 — Backend: Authentication and Core Endpoints
**Prompt:**
```
Implement the authentication and core endpoints, per docs/5. API.md:
POST /auth/signup — creates a clinician account with a bcrypt password hash.
POST /auth/login — verifies credentials and returns a bearer JWT.
POST /auth/logout — acknowledges logout; the client clears the stateless token.
POST /patient-states — validates and stores a patient state, returns state_id (201) or
validation errors (422).
POST /recommendations — loads the Phase 6 model artifact, runs inference for a given state_id,
returns the top-value action as IV-fluid level + vasopressor level + action_values, and
includes a visible "note" field stating this has NOT passed safety validation. Return 404 for
an unknown state_id. Do not add safety, confidence, or explanation logic — those are out of
scope for this milestone.
```
**Definition of Done:** Authentication and both core endpoints work on real stored data; signup,
login, logout, 422, and 404 paths are verified; the recommendation response includes the
disclaimer note.

---

### Phase 9 — Frontend Authentication and Recommendation Workflow
**Prompt:**
```
Build the React authentication and recommendation workflow. Add signup and login forms that
call POST /auth/signup and POST /auth/login, retain the returned bearer token for the current
session, and add a logout control that calls POST /auth/logout and clears the local session.
The signed-in workflow must let the clinician submit patient measurements and request a raw
recommendation, displaying the disclaimer note. Do not add safety, confidence, explanation,
counterfactual, simulation, or WIS features.
```
**Definition of Done:** A clinician can sign up, log in, use the recommendation workflow,
log out, and see a real recommendation returned live in the browser.

---

### Phase 10 — Integration Testing and Demonstration
**Prompt:**
```
Run the authentication, patient-state, recommendation, model-loading, and persistence checks.
Demonstrate signup, login, authenticated use of the frontend, logout, and recommendations
for multiple sample patients. Record only results that were actually executed.
```
**Definition of Done:** The authentication flow and the end-to-end recommendation workflow
are demonstrated successfully, with known deferred safety and analysis features clearly labelled.

---

## 5. Golden Rules

- **This guide stops at Phase 10.** Safety/confidence/explanation, counterfactual, simulation,
  or evaluation are different guide topics for later milestones, not extensions of this one.
- **Never build ahead of the current phase.**
- **Never fake a result to make a demo look more finished** — an honest "not yet validated"
  note is always better than a fabricated check.
- **Commit after every phase.**
- **Cross-check against `docs/`** before accepting agent output that deviates from
  the written schema/API spec.
- **If the agent proposes a new technology or scope item**, stop and confirm it's actually
  part of these 11 phases before accepting it.