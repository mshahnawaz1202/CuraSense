# Running the final review

## 1. Prepare the candidate

Pin the build and model in the [release record](release.md). Use a disposable PostgreSQL database, two synthetic clinician accounts, a populated milestone snapshot for migration testing and authorized de-identified historical fixtures for offline work. Some existing checks create or delete test rows. Confirm both the API and cleanup scripts point to the same disposable database. Follow [environment setup](../docs_complete/9.%20SETUP.md) and [database upgrade instructions](../docs_complete/DB_SETUP.md).

Use a normal history, a short history, irregular timestamps, a missing measurement, a boundary safety case, a shifted state and an unassessed state. Record expected results independently of the UI. Keep patient-level data and secrets out of the submitted evidence.

## 2. Check the baseline installation

From the repository root, using the backend Python environment for database/API scripts and the ML environment for model scripts, run the applicable commands below. Start the API before HTTP checks. Supply the synthetic test account arguments for verify_api.py. Review phase-specific assertions in the existing scripts against the final API contract.

~~~powershell
python backend/db/migrate.py --list
python backend/db/verify_schema.py
python backend/checks/verify_auth.py
python backend/checks/verify_api.py --help
python backend/checks/verify_data_isolation.py
python ML/models/check_temporal.py
python ML/models/check_drl.py
npm --prefix frontend run lint
npm --prefix frontend run build
~~~

Run verify_api.py with its documented arguments after inspecting its help. Record exit codes and failures. Repeat schema verification on both a fresh database and an upgraded copy. Compare pre-upgrade patient/state/recommendation IDs and counts. Extend coverage for the final analysis tables, foreign keys, retry behavior and legacy rows. [Database acceptance procedure](../docs_complete/4.%20DATABASE.md)

## 3. Trace one complete recommendation

Sign in, submit a timestamped state and record patient, state, recommendation and model identifiers. Compare the ordered input window and scores with the offline model for the same fixture. Read back the candidate and selected actions, safety baseline and reason, confidence and OOD, signed SHAP values and comparison ranking. Reload after service restart. Check timestamps, units and ownership through database, API and browser. Repeat with missing and shifted inputs. A preview screen or an unavailable score leaves the corresponding analysis open.

Use a second clinician to request the same state and its derived results. Check invalid credentials, logout replay and inactivity expiry using a controlled clock or timed test. Verify no previous patient's results remain visible when switching states. [API contract](../docs_complete/5.%20API.md) · [Access checks](../docs_complete/11.%20AUTHENTICATION_AND_SECURITY.md)

## 4. Verify simulation and dashboard

Run one step and multiple steps starting from the same observed state. Compare step order, advancing window, chosen action, safety reason, confidence and OOD. Confirm flags persist, the horizon is enforced and observed history is untouched. Reopen the trajectory after a new login and inspect its model-based label. Demonstrate states with no recommendation, no simulation and an interrupted analysis. Capture the retry and verify the database contains one canonical result per intended assessment.

## 5. Reproduce training and evaluation

Identify cohort rules, split by patient, preprocessing, rewards, seed and model version. Reproduce a held-out prediction and inspect the original manifest. Evaluate the frozen target policy on held-out historical trajectories. Check the WIS calculation using a small hand-computed trajectory set, record behavior-policy and target probabilities, sample support, weight concentration and uncertainty, then retrieve the saved metrics by version. Record insufficient support explicitly. Compare clinician agreement, safety, shifts, patient-specific behavior and controlled ablations on the same split. Attach the report and artifact acceptance decision. [Detailed evaluation design](../docs_complete/8.%20PROJECT_IMPLEMENTATION.md)

## 6. Review operational evidence and sign off

Measure cold and warm latency with all required analyses enabled. Observe caching on repeated requests. Verify explicit dependency failure responses, artifact version collision behavior and the research-only output path. Run every use case in the candidate browser and record code revision, versions, observed values and evidence locations. For warnings and model-based labels, include the actual wording seen by the clinician. Review OPEN, FAIL and BLOCKED entries across the three registers and complete the release decision only after reviewing all passes.
