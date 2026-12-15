# Non-functional requirement checks

Each entry gives the evidence a reviewer needs to close it. The second field records implementation progress from source inspection. Update the verdict and evidence fields after testing the candidate release. See the [review procedure](README.md).

## Performance, reliability and usability

- NFR-01 | Partial | OPEN | — | Measure complete inference including safety, confidence and explanation on the candidate hardware. Report cold and warm latency against an agreed interactive target.
- NFR-02 | Present | OPEN | — | Instrument model loads. Two successive requests in one worker should reuse the loaded model.
- NFR-03 | Partial | OPEN | — | Compare offline and runtime outputs for the same timestamped fixtures through normalization and feature ordering.
- NFR-04 | Partial | OPEN | — | Omit a physiological measurement. Verify training-consistent imputation and an appropriate confidence indication.
- NFR-05 | Present | OPEN | — | Trigger invalid-input, inaccessible-state and unavailable-artifact cases. Verify explicit HTTP and browser feedback.
- NFR-06 | Partial | OPEN | — | Review the full decision screen. Identify the action, its explanation, its reliability and the alternatives from the displayed results.
- NFR-07 | Present | OPEN | — | Run the complete clinician workflow in a supported standard browser and record its version.
- NFR-08 | Partial | OPEN | — | Compare normal, safety-flagged and OOD states. Verify warnings remain distinguishable in text and visible on review.

## Maintainability, reproducibility, integrity and scale

- NFR-09 | Present | OPEN | — | Trace browser, API, repository, model and offline boundaries. Exercise the computation modules independently.
- NFR-10 | Present | OPEN | — | Record the reviewed Git revision and verify its corresponding GitHub revision is accessible to the project reviewer.
- NFR-11 | Partial | OPEN | — | Reproduce a run from identified source, data, seed and configuration. Record the resulting artifact version and any numerical tolerance.
- NFR-12 | Partial | OPEN | — | Retrieve persisted offline metrics by producing model version and evaluation run.
- NFR-13 | Partial | OPEN | — | Follow foreign keys from each result to its originating recommendation or state. Check simulation steps through their parent run.
- NFR-14 | Present | OPEN | — | Attempt to save an existing artifact version in a disposable storage directory. Verify the original hashes remain unchanged.
- NFR-15 | Present | OPEN | — | Demonstrate the intended single research deployment and document the interface for replacing an individual component.

## Safety, explanation, portability, testing and security

- NFR-16 | Present | OPEN | — | Trace every output path. Confirm research-only display, human interpretation and absence of treatment administration or real-patient interaction.
- NFR-17 | Partial | OPEN | — | Verify every returned action and each simulated step has its documented safety assessment.
- NFR-18 | Present | OPEN | — | Review runtime paths and model artifact hashes before and after requests. Confirm learning occurs only offline on historical data.
- NFR-19 | Partial | OPEN | — | Read a completed recommendation after restart. Verify safety status, confidence and feature-level explanation belong to it.
- NFR-20 | Partial | OPEN | — | Review comparison and simulation labels for model-based estimates and limits on causal and clinical interpretation.
- NFR-21 | Partial | OPEN | — | Record the release environment and browser. Check the SRS stack against actual dependencies and tools, including SHAP and the visualization library.
- NFR-22 | Partial | OPEN | — | Run independent module checks and reproduce robustness and ablation results outside the dashboard.
- NFR-23 | Present | OPEN | — | Inspect hash verification and sanitized synthetic signup/login/reset logs. Verify plaintext passwords are never persisted or logged.
- NFR-24 | Missing | OPEN | — | Exercise the documented inactivity interval. Show active use extends the session as designed and an idle session receives 401 after the deadline.
