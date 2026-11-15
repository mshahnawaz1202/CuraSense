# CuraSense — Vibe Coding Guide
### A complete, phase-by-phase prompt playbook for building this project with an AI coding agent (Antigravity, Claude Code, Cursor, or similar)

---

## 0. How to Use This Guide

1. **Start a fresh agent session** in your repo (the one with `backend/`, `frontend/`, `ML/`, `docs/`).
2. **Paste the Master Context Prompt (Section 1) first**, every time you start a new session or switch agents. This re-grounds the agent in what the project actually is, so it doesn't invent scope.
3. **Work through the phases in Section 5 in order.** Each phase has a ready-to-paste prompt. Do not skip ahead — the dependency order matters (you cannot build the recommendation endpoint before the model is trained, you cannot build Safety before the recommendation endpoint exists, etc.).
4. **After each phase**, check the "Definition of Done" box before moving to the next prompt. If the agent produced something that doesn't match it, correct it before continuing — don't let drift accumulate across phases.
5. **Commit to Git after every phase.** Small, reviewable commits mean you can always roll back one phase if an agent goes off the rails.
6. **Re-paste the Master Context Prompt** whenever you notice the agent forgetting scope boundaries (e.g., trying to build Simulation before Safety exists).

---

## 1. Master Context Prompt (paste this first, every session)

```
You are working on CuraSense, a Final Year Project (FAST-NUCES, 2026): a research-oriented
clinical decision-support PROTOTYPE that recommends IV-fluid and vasopressor treatment levels
for ICU sepsis patients, using Offline Deep Reinforcement Learning trained entirely on historical
MIMIC-III/IV data. It does NOT administer treatment, interact with real patients, or replace
physicians — it is decision support only, labelled "Research Prototype — not medical advice."

TECH STACK (do not introduce anything outside this list without flagging it first):
Python, Pandas, NumPy, Scikit-learn, PyTorch, SHAP, FastAPI, React, PostgreSQL,
Plotly/React visualization libraries (recharts is fine), Jupyter Notebook, Git/GitHub.

ARCHITECTURE: layered and modular, NOT object-oriented/class-based. Strict separation between
the OFFLINE phase (data prep, model training, policy evaluation) and the RUNTIME phase
(patient-state input, inference, safety/uncertainty/explanation, dashboard). Runtime NEVER
retrains models or reprocesses the full historical dataset.

REPO STRUCTURE:
  backend/   — FastAPI app
  frontend/  — React app (Vite)
  ML/        — data_prep/, models/, notebooks/, artifacts/ (gitignored)
  docs/      — full project documentation (already written, do not contradict it)

CRITICAL RULES — NEVER VIOLATE THESE:
1. Never build a module, endpoint, or UI panel for a feature that hasn't been reached yet in
   the phase sequence below. Don't add "stub" safety checks, fake confidence scores, or empty
   placeholder panels that LOOK finished but aren't — this misrepresents progress.
2. Never skip safety-related honesty: if a recommendation hasn't passed a real safety check yet,
   it must say so explicitly in the response/UI, not imply it's validated.
3. Preprocessing used at training time and at runtime must be IDENTICAL logic — never duplicate
   it into two implementations that can drift apart.
4. Model artifacts are versioned and must never be silently overwritten.
5. PostgreSQL stores application/research data only — trained model weights live in separate
   Model Storage (filesystem), never in the database.
6. There is no multi-user system and no complex auth — only ONE Clinician account. Any login
   you build is a simple convenience gate, not a security system — say so in code comments.
7. Always ask me which phase (see Section 5 of the guide) we're on before writing code, if
   it's ambiguous. Do not jump ahead to a later phase "because it's easy."
8. Dataset details (exact path, exact files, cohort definition) are fixed in Section 2 of this
   guide — never guess at file locations or table names, use exactly what's listed there.
9. Dashboard colors, typography, and layout are fixed in Section 3 of this guide — never invent
   a different palette or layout, use those tokens verbatim.

I will tell you which phase to work on using the phase prompts from my vibe-coding guide.
Confirm you understand the current phase's scope and its explicit exclusions before writing code.
```

---

## 2. Dataset Configuration — MIMIC-IV v3.1 (confirmed, do not deviate)

**Location:** `D:\FYP\Code\CuraSense\data\mimic-iv-3.1\mimic-iv-3.1` (local) — also mirrored on Drive. Set this as an environment variable, never hardcode it in scripts:

```
# .env (backend/ML) — Windows path, note the double backslashes in Python strings
MIMIC_DATA_PATH=D:\FYP\Code\CuraSense\data\mimic-iv-3.1\mimic-iv-3.1
```

**CRITICAL RULE — do not extract any files.** PhysioNet distributes MIMIC-IV as `.csv.gz` (gzip-compressed CSV) files inside the `hosp/` and `icu/` module folders. **Never decompress these to raw `.csv` first.** `pandas.read_csv()` reads `.csv.gz` directly and transparently — there is no reason to extract, and extracting just doubles your disk usage for files that are already large (`chartevents.csv.gz` and `labevents.csv.gz` are tens of GB uncompressed). Every script in this project must read `.csv.gz` files in place:

```python
import pandas as pd
df = pd.read_csv(filepath, compression="gzip")          # works directly on .csv.gz
# for huge tables, always read in chunks instead of loading the whole file:
for chunk in pd.read_csv(filepath, compression="gzip", chunksize=1_000_000):
    process(chunk)
```

**Exact files to use, by module:**

| Module | File | Why you need it |
|---|---|---|
| `hosp/` | `patients.csv.gz` | Demographics: `subject_id`, gender, age, date of death |
| `hosp/` | `admissions.csv.gz` | Hospital admission info: `subject_id`, `hadm_id`, admit/discharge times, mortality flag |
| `hosp/` | `diagnoses_icd.csv.gz` | ICD diagnosis codes per admission — used for sepsis cohort identification |
| `hosp/` | `d_icd_diagnoses.csv.gz` | Lookup table to turn ICD codes into readable diagnosis names (join on `icd_code`, `icd_version`) |
| `hosp/` | `labevents.csv.gz` | Lab results — **this is where lactate and creatinine come from**. Huge file — read in chunks, filter by `itemid` early |
| `hosp/` | `d_labitems.csv.gz` | Lookup table to find the `itemid` for "Lactate" and "Creatinine" — read this FIRST, before filtering `labevents` |
| `icu/` | `icustays.csv.gz` | ICU stay info: `subject_id`, `hadm_id`, `stay_id`, `intime`, `outtime` — this defines your cohort's ICU episodes |
| `icu/` | `chartevents.csv.gz` | Vitals — **this is where MAP and heart rate come from**. The largest table in MIMIC-IV (hundreds of millions of rows) — always chunk-read and filter by `itemid` immediately |
| `icu/` | `d_items.csv.gz` | Lookup table to find the `itemid` for "Mean Arterial Pressure" (or its components, since MAP is sometimes derived from systolic/diastolic) and "Heart Rate" — read this FIRST, before filtering `chartevents` |
| `icu/` | `outputevents.csv.gz` | Urine output per `stay_id` |
| `icu/` | `inputevents.csv.gz` | **IV fluids and vasopressor administration — this is your action data.** Filter by `itemid` using `d_items.csv.gz` to find crystalloid/fluid bolus items and vasopressor items (norepinephrine, vasopressin, epinephrine, etc.) |

**Not needed for the 40–45% scope** (skip these for now): `prescriptions.csv.gz`, `procedures_icd.csv.gz`, `microbiologyevents.csv.gz`, `ed/` module files (if downloaded), `note/` module files. These matter more for a stricter Sepsis-3 clinical definition (suspected-infection timing) — flag it to me if you want to add that rigor later, but it's not required to get a working cohort for this phase.

**Recommended sepsis cohort definition for this stage (pragmatic, not full Sepsis-3):** filter `diagnoses_icd.csv.gz` for sepsis-related ICD codes (ICD-10 codes starting `A41*`, `R65.2*`; ICD-9 codes starting `038*`, `995.9*`) joined to `icustays.csv.gz` via `hadm_id`. This is a reasonable, defensible FYP-stage proxy — a full Sepsis-3 criteria (suspected infection + SOFA score increase) is more rigorous and can be layered in later if time allows; flag this tradeoff explicitly in your report rather than silently picking one.

**Golden rule for every data-loading script:** always read the relevant `d_items.csv.gz` / `d_labitems.csv.gz` lookup table first to resolve the exact `itemid` values you need, then filter the big event tables (`chartevents`, `labevents`, `inputevents`, `outputevents`) by those specific `itemid`s while chunk-reading — never load a full big table into memory unfiltered.

---

## 3. Design System Reference — Dashboard Styles (use exactly these tokens)

This is the agreed visual language for the dashboard (Phase 16). Any agent building UI must use these tokens, not invent its own palette.

**Colors:**
```css
--ink-slate: #121826;      /* sidebar background */
--canvas: #f7f8fa;         /* main content background */
--card-bg: #ffffff;
--card-border: #e6e9ef;
--teal: #0f7a6d;           /* reserved ONLY for safe / high-confidence states */
--teal-bg: #e6f3f1;
--amber: #c98a2c;          /* reserved ONLY for flagged / low-confidence states */
--amber-bg: #fbf0df;
--slate-blue: #4c5b74;     /* charts and secondary data, never for safe/flagged states */
--text-primary: #121826;
--text-secondary: #6b7585;
--text-muted: #9aa3b2;
```

**Typography:** one sans-serif family throughout (Inter or equivalent). Two weights only — Medium for labels, Semibold for "big number" moments (recommended action, confidence score). No all-caps labels, no tracked-out eyebrow text.

**Layout:**
- Left sidebar (`--ink-slate` background): **Patient Input**, **Dashboard** (with in-page anchors to Safety & Confidence and Explanation sections), plus **Alternatives** and **Simulation** shown visually disabled / labelled "Coming soon" until Phases 18–19 are built.
- Main canvas (`--canvas` background): patient-measurement input form at top, then four cards — a large hero card for the **Recommended Action** (IV-fluid level + vasopressor level as the dominant number), a **Confidence** card, a **Safety Status** badge card (teal if safe, amber if flagged, with the reason shown when flagged), and a **Feature Contribution** panel (SHAP top 3, donut or ranked list).
- Below the cards: a line chart (recharts) of the patient's MAP and lactate trend over recent time steps.
- The bottom action bar's button must read **"Acknowledge Recommendation"**, never "Accept & Transmit Orders" — this system does not transmit treatment orders (NFR-16: it does not administer treatment or interact with real patients).
- Top bar: "CuraSense" branding + a persistent "Research Prototype — not medical advice" tag, the logged-in Clinician's name, and a sign-out control.

**Rule:** teal and amber never appear as decoration — they are reserved exclusively for the safe/flagged and confident/uncertain states respectively, so their meaning stays unambiguous at a glance.

---

## 4. The Full Phase Map (which milestone each phase belongs to which)

| Phase | Name | Milestone |
|---|---|---|
| 0 | Environment & repo setup | Pre-work |
| 1 | MIMIC sanity check | 40% |
| 2 | Sepsis cohort extraction | 40% |
| 3 | Data cleaning & trajectory/action-space construction | 40% |
| 4 | Baseline temporal model training | 40% |
| 5 | Reward engineering + baseline DRL training | 40% |
| 6 | Model storage & versioning | 40% |
| 7 | Core database schema (4 tables) | 40% |
| 8 | Backend: patient-state + raw recommendation endpoints | 40% |
| 9 | Minimal frontend (bare form + raw result) | 40% |
| 10 | Basic Safety Constraint Module | 45% |
| 11 | Basic Confidence/OOD heuristic | 45% |
| 12 | Basic SHAP Explanation | 45% |
| 13 | DB tables for Safety/Uncertainty/Explanation | 45% |
| 14 | Backend integration (recommendation returns all 4 pieces) | 45% |
| 15 | Clinician login (single account, simple gate) | 45% |
| 16 | Full dashboard UI (stat cards, chart, explanation panel) | 45% |
| 17 | Testing pass for 45% scope | 45% |
| 18 | Counterfactual Analysis (UC-06) | 60%+ |
| 19 | Treatment Simulation (UC-07) | 60%+ |
| 20 | WIS Offline Policy Evaluation (UC-09) | 60%+ |
| 21 | Full dashboard polish (Alternatives + Simulation views) | 60%+ |
| 22 | Final testing, documentation sync, demo rehearsal | 100% |

---

## 5. Phase-by-Phase Prompts

### Phase 0 — Environment & Repo Setup
**Prompt:**
```
Set up the project skeleton. In ML/, create data_prep/, models/, notebooks/, artifacts/
(add artifacts/ to .gitignore). Create a Python venv and requirements.txt with pandas, numpy,
scikit-learn, torch, jupyter, pyarrow. In backend/, scaffold a minimal FastAPI app with a
/health endpoint and a requirements.txt (fastapi, uvicorn, psycopg2-binary). In frontend/,
scaffold a Vite + React app. Do not write any business logic yet — just confirm everything runs.
```
**Definition of Done:** `uvicorn app.main:app --reload` responds on `/health`; `npm run dev` shows a blank React app; ML venv installs cleanly.

---

### Phase 1 — MIMIC Sanity Check
**Prompt:**
```
We are using MIMIC-IV v3.1, located at the path in env var MIMIC_DATA_PATH
(D:\FYP\Code\CuraSense\data\mimic-iv-3.1\mimic-iv-3.1). All files are .csv.gz — DO NOT extract
them, read them directly with pandas' compression="gzip". Write ML/data_prep/sanity_check.py
that looks inside the hosp/ and icu/ subfolders for exactly these files: hosp/patients.csv.gz,
hosp/admissions.csv.gz, hosp/diagnoses_icd.csv.gz, hosp/d_icd_diagnoses.csv.gz,
hosp/labevents.csv.gz, hosp/d_labitems.csv.gz, icu/icustays.csv.gz, icu/chartevents.csv.gz,
icu/d_items.csv.gz, icu/outputevents.csv.gz, icu/inputevents.csv.gz. For each file, read only
the header + a 5-row sample using nrows=5 (never load the big files fully) and print the file
path, column names, and the sample. Report any missing files at the end.
```
**Definition of Done:** Script runs against the real path and confirms all 11 files are found, with real column names printed for each — especially confirm `subject_id`, `hadm_id`, `stay_id`, and `itemid` columns exist where expected.

---

### Phase 2 — Sepsis Cohort Extraction
**Prompt:**
```
Write ML/data_prep/cohort_selection.py using the pragmatic sepsis-cohort definition: filter
hosp/diagnoses_icd.csv.gz for ICD-10 codes starting with A41 or R65.2, and ICD-9 codes starting
with 038 or 995.9 (join hosp/d_icd_diagnoses.csv.gz if needed to sanity-check code descriptions).
Join the matching hadm_ids to icu/icustays.csv.gz to get the cohort's stay_ids. Read all files
as .csv.gz directly (no extraction). Save the resulting cohort (subject_id, hadm_id, stay_id) to
ML/artifacts/cohort.parquet. Print the resulting cohort size. Note in a code comment that this
is a pragmatic ICD-code-based proxy, not full Sepsis-3 criteria (suspected infection + SOFA
increase) — flag that as a possible later refinement, not something to silently upgrade now.
```
**Definition of Done:** A non-empty, saved cohort file; a printed patient/stay count you can sanity-check against known MIMIC-IV sepsis cohort sizes in the literature (roughly tens of thousands of stays for the full dataset, so a wildly different number is worth double-checking).

---

### Phase 3 — Cleaning, Trajectories, Action Space
**Prompt:**
```
Write ML/data_prep/build_trajectories.py that: (1) first reads icu/d_items.csv.gz and
hosp/d_labitems.csv.gz to resolve the itemids for Mean Arterial Pressure (or systolic/diastolic
to derive it), Heart Rate, Lactate, and Creatinine; (2) chunk-reads icu/chartevents.csv.gz and
hosp/labevents.csv.gz filtered to only those itemids and only the cohort's stay_ids/hadm_ids
from Phase 2 (never load these files unfiltered); (3) reads icu/outputevents.csv.gz filtered to
the cohort for urine output; (4) cleans and time-aligns all of this into a numerical patient
state per time step, handling missing values; (5) builds state-action-next-state trajectories;
(6) reads icu/d_items.csv.gz to find the itemids for IV-fluid boluses and vasopressors
(norepinephrine, vasopressin, epinephrine, etc.) in icu/inputevents.csv.gz, and discretizes
doses into a discrete action space (confirm the number of levels with me — proposal example is
5x5=25). Save the trajectory dataset and action space definition to ML/artifacts/.
```
**Definition of Done:** Saved trajectory dataset; saved action-space definition; a quick check shows no future-data leakage (states only use past/current observations); confirm no unfiltered full-table loads happened (check memory usage during the run).

---

### Phase 4 — Baseline Temporal Model
**Prompt:**
```
Write ML/models/temporal_model.py implementing an LSTM or GRU (your choice, document which)
that takes a window of recent patient states and produces a fixed-size temporal embedding.
Write ML/models/train_temporal.py to train it on the Phase 3 trajectories. Save the checkpoint
to ML/artifacts/. Do not train the DRL policy yet — this phase is temporal model only.
```
**Definition of Done:** Training runs without error; a saved checkpoint exists; a quick script shows the model produces correctly-shaped embeddings on a sample window.

---

### Phase 5 — Reward Engineering + Baseline DRL Training
**Prompt:**
```
Write ML/data_prep/reward_function.py defining a reward from patient outcomes/physiological
change (confirm the exact shaping with me before finalizing). Then write
ML/models/train_drl.py implementing CQL or Dueling DDQN (your choice, document which), using
the Phase 4 temporal embeddings, the Phase 3 action space, and this reward function. Train on
historical trajectories only — never live interaction. Log the training loss curve.
```
**Definition of Done:** Training loss stabilizes/converges (not diverging); loss curve saved/plotted; the model produces a deterministic recommended action for a sample state.

---

### Phase 6 — Model Storage & Versioning
**Prompt:**
```
Write ML/models/save_artifact.py that saves the trained temporal model and DRL policy together
under a version identifier (e.g. a timestamp or semantic version) in ML/artifacts/models/<version>/.
Never overwrite an existing version folder — fail loudly if asked to. Write a loader function
load_model(version) that the backend will use later.
```
**Definition of Done:** A versioned folder exists with both model files; re-running the save script under the same version fails/warns instead of overwriting; the loader function successfully reloads both models.

---

### Phase 7 — Core Database Schema (4 tables)
**Prompt:**
```
In backend/, set up PostgreSQL access and create exactly these 4 tables (see docs_40_percent/
4. DATABASE.md for exact fields): Patient, PatientStateRecord, TreatmentActionRecord,
TreatmentRecommendationRecord. Do not create any other tables yet. Use whatever migration
approach fits the stack (raw SQL or a lightweight tool) — confirm with me which you'd prefer.
```
**Definition of Done:** All 4 tables exist with correct columns/FKs; a manual insert/read test succeeds for each.

---

### Phase 8 — Backend: Two Core Endpoints
**Prompt:**
```
Implement exactly two endpoints in backend/, per docs_40_percent/5. API.md:
POST /patient-states — validates and stores a patient state, returns state_id (201) or
validation errors (422).
POST /recommendations — loads the Phase 6 model artifact, runs inference for a given state_id,
returns the top-value action as IV-fluid level + vasopressor level + action_values, and
includes a visible "note" field saying this has NOT passed safety validation yet. Return 404
for an unknown state_id. Do not add any other endpoints or any safety/confidence/explanation
logic yet — that's Phase 10+.
```
**Definition of Done:** Both endpoints work via curl/Postman on real stored data; 422 and 404 paths verified; the recommendation response includes the disclaimer note.

---

### Phase 9 — Minimal Frontend
**Prompt:**
```
Build a single React page: a form for patient measurements (MAP, heart rate, lactate, urine
output, creatinine), a submit button that calls POST /patient-states, then a "Get
Recommendation" button that calls POST /recommendations and displays the raw IV-fluid/
vasopressor levels plus the disclaimer note. No styling polish needed yet — function over form.
```
**Definition of Done:** You can submit a patient and see a real recommendation returned live in the browser, end to end.

---

### Phase 10 — Basic Safety Constraint Module
**Prompt:**
```
Implement a basic Safety Constraint Module in backend/: flag the recommended action if it
changes more than [confirm threshold with me, e.g. ±2 levels] from the patient's previous
treatment level. Return is_safe (bool) and flag_reason (string, nullable). This is intentionally
simple — not the full clinically-validated constraint set, which comes later.
```
**Definition of Done:** A deliberately "jumpy" test case correctly gets flagged; a normal case correctly passes as safe.

---

### Phase 11 — Basic Confidence/OOD Heuristic
**Prompt:**
```
Implement a basic confidence/OOD heuristic in backend/: compute either (a) the spread/variance
of Q-values across candidate actions, or (b) distance of the current state from the training
data's feature distribution (your call — document which). Return confidence_score (0-1) and
is_ood (bool). This is a simplified stand-in for full OOD detection, which comes later.
```
**Definition of Done:** A typical in-distribution patient state gets a reasonably high confidence score; a deliberately extreme/unusual state gets flagged as OOD or low-confidence.

---

### Phase 12 — Basic SHAP Explanation
**Prompt:**
```
Add a basic explanation step using SHAP against the trained DRL policy for the current state,
returning the top 3 contributing features and their values. Use whichever SHAP explainer fits
the model architecture (KernelExplainer is a safe default for non-tree models).
```
**Definition of Done:** A sample recommendation returns 3 named features with non-trivial SHAP values that make physiological sense (e.g., lactate, MAP are commonly influential).

---

### Phase 13 — Database Tables for Safety/Uncertainty/Explanation
**Prompt:**
```
Add 3 more tables: SafetyResultRecord, UncertaintyResultRecord, ExplanationRecord — each
foreign-keyed to TreatmentRecommendationRecord (see the full docs/4. DATABASE.md for exact
schema). Do not add CounterfactualResultRecord, SimulationTrajectoryRecord,
SimulationStepRecord, or PolicyEvaluationRecord yet.
```
**Definition of Done:** All 3 new tables exist, correctly linked by FK; inserts work from the Phase 10-12 modules.

---

### Phase 14 — Backend Integration
**Prompt:**
```
Update POST /recommendations so a single response includes: the recommended action, the
safety result (Phase 10), the confidence/OOD result (Phase 11), and the explanation (Phase 12)
— all persisted to their respective tables (Phase 13) and returned together in one JSON body.
```
**Definition of Done:** One API call returns all four pieces together, and all four are visible afterward via a direct database query.

---

### Phase 15 — Clinician Login (Simple Gate)
**Prompt:**
```
Add a simple login page to the frontend and a lightweight check in the backend for a single
hardcoded Clinician account (credentials from environment variables, not committed to Git).
Use session-based gating (e.g. a token in sessionStorage checked by a ProtectedRoute wrapper).
Clearly comment in the code that this is a convenience gate for a single-user research
prototype, NOT a real security system — there is no multi-user auth in this project's scope.
```
**Definition of Done:** Visiting the dashboard without logging in redirects to login; correct credentials grant access; the comment disclaimer is present in the code.

---

### Phase 16 — Full Dashboard UI
**Prompt:**
```
Build the dashboard exactly per Section 3 (Design System Reference) of this guide — use those
color tokens, typography rules, and layout structure verbatim, do not invent your own palette
or layout. Sidebar items: Patient Input, Dashboard (with in-page anchors to Safety & Confidence
and Explanation), Alternatives and Simulation shown disabled/"Coming soon". Main canvas: patient
input form, hero Recommended Action card, Confidence card, Safety Status badge card, SHAP
Feature Contribution panel, and a recharts line chart of MAP/lactate trend. Bottom action button
must read "Acknowledge Recommendation" — never "Accept & Transmit Orders". Top bar: CuraSense
branding, "Research Prototype — not medical advice" tag, logged-in Clinician name, sign-out.
```
**Definition of Done:** The dashboard visually matches Section 3's tokens exactly (verify hex values in the rendered CSS, not just approximately similar colors) and shows real, live data from the Phase 14 endpoint — not mock data.

---

### Phase 17 — Testing Pass for 45% Scope
**Prompt:**
```
Write test cases (per docs_40_percent/14. TESTING_AND_QA.md pattern) for: both endpoints'
success/error paths, the Safety module's flag/no-flag behavior, the Confidence module's
in-distribution/OOD behavior, and the Explanation module's output shape. Run them and report
actual results — do not mark anything "passed" without actually executing it.
```
**Definition of Done:** A test report exists with genuinely executed results, not placeholders.

---

### Phase 18 — Counterfactual Analysis (UC-06) — 60%+
**Prompt:**
```
Implement the Counterfactual Analysis Module: rank all candidate actions by their estimated
policy value (already computed in the recommendation's action_values), return them sorted,
and label the output explicitly as "model-based policy analysis — not causal proof of clinical
outcome." Add a CounterfactualResultRecord table and a way to view this on the dashboard
(enable the previously-disabled Alternatives nav item).
```
**Definition of Done:** The dashboard's Alternatives view shows a real ranked list with the required disclaimer label.

---

### Phase 19 — Treatment Simulation (UC-07) — 60%+
**Prompt:**
```
Implement the Patient Treatment Simulation Module: given an initial state and a number of
steps, iteratively apply the DRL policy and a simple simulated state-transition function,
recording physiological variables, action, safety status, and confidence at each step. Add
SimulationTrajectoryRecord and SimulationStepRecord tables. Label all output as a "model-based
estimate — not a clinical prediction." Enable the Simulation nav item on the dashboard.
```
**Definition of Done:** A multi-step trajectory is generated, persisted, and displayed as a table/timeline with the required disclaimer.

---

### Phase 20 — WIS Offline Policy Evaluation (UC-09) — 60%+
**Prompt:**
```
Implement offline policy evaluation using Weighted Importance Sampling against the historical
trajectory holdout set, plus a basic policy-agreement check against historical clinician
decisions. Add a PolicyEvaluationRecord table (standalone, linked only by model_version).
Produce a short evaluation report.
```
**Definition of Done:** A WIS score is computed and stored, tied to the specific model version it evaluates.

---

### Phase 21 — Full Dashboard Polish — 60%+
**Prompt:**
```
Polish the dashboard: finalize the Alternatives and Simulation views built in Phases 18-19,
tighten spacing/typography consistency across all panels, and verify every model-based output
(counterfactual, simulation) carries its required non-causal disclaimer visibly, not just in
an API field nobody reads.
```
**Definition of Done:** A full click-through of every nav item shows a complete, consistent, correctly-labelled experience.

---

### Phase 22 — Final Testing, Docs Sync, Demo Rehearsal — 100%
**Prompt:**
```
Run a full regression pass across all endpoints and UI views. Update docs/ to reflect final
implementation details (any deviations from the original plan). Prepare a demo script covering
3-5 sample patients showing the full pipeline: input -> recommendation -> safety -> confidence
-> explanation -> alternatives -> simulation -> (if applicable) evaluation metrics.
```
**Definition of Done:** A clean, rehearsed, end-to-end demo that matches the documentation.

---

## 6. Golden Rules (keep these visible while vibe-coding)

- **Never build ahead of the current phase**, even if it looks trivial — dependency order exists for a reason (exact safety thresholds, reward shaping, etc. are still being confirmed as you go).
- **Never fake a result to make a demo look more finished** — an honest "not yet validated" note is always better than a fabricated safety check.
- **Always re-paste the Master Context Prompt** when starting a new agent session or switching tools.
- **Commit after every phase**, not after every file — small, revertible checkpoints.
- **Cross-check against `docs/` and `docs_40_percent/`** before accepting agent output that seems to deviate from the written schema/API spec.
- **If the agent proposes a new technology, library, or architectural change**, stop and confirm it's actually needed before accepting — don't let scope or stack drift silently.
