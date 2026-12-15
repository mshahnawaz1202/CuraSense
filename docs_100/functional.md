# Functional requirement checks

Each entry gives the evidence a reviewer needs to close it. The second field records implementation progress from source inspection. Update the verdict and evidence fields after testing the candidate release. See the [review procedure](README.md).

## Patient input · UC-01

- FR-01 | Partial | OPEN | — | Select an authorized, stored MIMIC-derived state and show that the chosen timestamp and features reach inference. Capture its de-identified provenance.
- FR-02 | Present | OPEN | — | Enter MAP, heart rate, lactate, urine output and creatinine manually. Read back each value and its unit.
- FR-03 | Present | OPEN | — | Submit missing required metadata, an invalid type and an out-of-range measurement. Capture field-specific feedback and confirm invalid input creates no record.
- FR-04 | Partial | OPEN | — | Compare training and API transformations for identical complete, incomplete and irregularly timed observations. Verify alignment, imputation and normalization.
- FR-05 | Present | OPEN | — | Compare the five ordered model input columns with the released manifest and check a fixture with deliberately distinct values.
- FR-06 | Partial | OPEN | — | Reconstruct a known trailing window from timestamped history. Check cutoff, gaps, early padding and absence of future data.

## Recommendation · UC-02

- FR-07 | Present | OPEN | — | Run two different histories ending in the same observation. Verify the encoder consumes the expected history and matches the offline embedding.
- FR-08 | Present | OPEN | — | Start from the released artifact directory, request inference and record the loaded version. Verify repeated requests perform no training.
- FR-09 | Present | OPEN | — | Check that the score vector contains exactly one finite value for every released action ID.
- FR-10 | Present | OPEN | — | Round-trip all 25 IDs through the action catalog and recover each unique fluid/vasopressor level pair.
- FR-11 | Partial | OPEN | — | Use a known score vector and a flagged top candidate. Verify the returned action follows the documented safety decision and retains the flag.
- FR-12 | Present | OPEN | — | Compare the two treatment levels in the response and browser with the selected action row.

## Safety, reliability and explanations · UC-03 to UC-05

- FR-13 | Partial | OPEN | — | Exercise the configured safety constraints below, at and above each boundary. Include the first observation and identify the source of its baseline.
- FR-14 | Present | OPEN | — | Generate a flagged result and a normal result. Verify status and a specific reason for each flag in the API and UI.
- FR-15 | Partial | OPEN | — | Reload a flagged recommendation after a configuration change. Retrieve its original reason and any replacement action decision from storage.
- FR-16 | Missing | OPEN | — | Produce a confidence score for a recommendation. Record the method, interpretation and calibration or validation evidence.
- FR-17 | Missing | OPEN | — | Compare training-like and shifted fixtures against a training-derived reference. Record the threshold and returned OOD flag.
- FR-18 | Missing | OPEN | — | Open the OOD case in the browser. Verify a prominent low-confidence warning survives reload.
- FR-19 | Missing | OPEN | — | Compute signed SHAP contributions for the actual final action using the released model and background sample.
- FR-20 | Missing | OPEN | — | Display the most influential physiological features. Compare labels, contribution signs and ordering with the stored explanation.

## Comparison and simulation · UC-06 and UC-07

- FR-21 | Present | OPEN | — | Compare every candidate value against the stored vector. Verify ranking, tie handling and the selected action alongside alternatives.
- FR-22 | Partial | OPEN | — | Inspect the comparison screen for an explicit model-based policy interpretation and a clear limit on causal interpretation.
- FR-23 | Missing | OPEN | — | Request one step and a longer valid horizon. Verify invalid step counts return feedback.
- FR-24 | Missing | OPEN | — | Start from a known state and trace the policy action, state transition and next window through successive steps.
- FR-25 | Missing | OPEN | — | Read back each simulated step with physiological values, action, safety status and model confidence.
- FR-26 | Missing | OPEN | — | Trigger a flag or OOD condition during a rollout. Verify every step was checked and retains its own result.
- FR-27 | Missing | OPEN | — | Reopen the stored trajectory as an ordered table or timeline with a model-estimate label and clinical interpretation limit.

## Dashboard and persistence · UC-02, UC-07, UC-09, UC-10

- FR-28 | Present | OPEN | — | Open the clinician dashboard in a standard browser using the candidate frontend and API.
- FR-29 | Partial | OPEN | — | Switch between two stored states. Verify recommendation, safety, confidence, SHAP, alternatives, observed trends and available simulation all match the selected state.
- FR-30 | Partial | OPEN | — | Select a state without a recommendation and confirm it prompts for one. Select a state without a simulation and confirm its trajectory is empty.
- FR-31 | Partial | OPEN | — | Reconstruct state, recommendation, safety, uncertainty, explanation, comparison, simulation and evaluation from PostgreSQL after restarting the service.
- FR-32 | Present | OPEN | — | Load versioned temporal and DRL artifacts from model storage. Confirm PostgreSQL stores their references and review data.

## Historical training and evaluation · UC-08 and UC-09

- FR-33 | Present | OPEN | — | Rebuild the historical sepsis cohort from recorded inclusion criteria and input versions. Compare counts and exclusions.
- FR-34 | Present | OPEN | — | Audit an example trajectory across gaps and duplicate times. Check cleaning, missing-value handling and the common time grid.
- FR-35 | Present | OPEN | — | Inspect ordered state/action/next-state transitions. Confirm patient and stay boundaries and terminal handling.
- FR-36 | Present | OPEN | — | Rebuild the dose bins and match boundary examples and level pairs to the saved action catalog.
- FR-37 | Present | OPEN | — | Load the trained temporal model and reproduce held-out embeddings with its recorded window and preprocessing.
- FR-38 | Present | OPEN | — | Hand-check a shaped reward and a terminal reward against the recorded formula, units and outcome labels.
- FR-39 | Present | OPEN | — | Reproduce the offline training configuration and inspect split integrity, checkpoints and validation metrics.
- FR-40 | Partial | OPEN | — | Record the decision accepting a version, then reload the exact encoder and DRL artifacts using its manifest.
- FR-41 | Missing | OPEN | — | Compute WIS on held-out historical trajectories, check against a hand calculation and retrieve the model-versioned metrics from PostgreSQL.
- FR-42 | Partial | OPEN | — | Report agreement, safety, robustness, distribution shift, patient-specific analysis and ablation using defined splits and denominators.

## Clinician accounts · UC-11

- FR-43 | Present | OPEN | — | Register with a name, email and password. Verify the resulting clinician account.
- FR-44 | Present | OPEN | — | Submit malformed email and an inadequate password. Verify a 400 or 422 validation response and useful feedback.
- FR-45 | Partial | OPEN | — | Inspect hash storage, sanitized logging and encrypted transport on the candidate deployment with a synthetic account.
- FR-46 | Present | OPEN | — | Log in using valid credentials and use the issued token on a protected route.
- FR-47 | Present | OPEN | — | Log in with incorrect credentials. Verify 401 and absence of an issued session.
- FR-48 | Partial | OPEN | — | Log out and replay the old token on protected routes. Verify rejection, login redirect and access restrictions on runtime workflows and any exposed offline controls.
