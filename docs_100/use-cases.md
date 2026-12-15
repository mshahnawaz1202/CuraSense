# End-to-end use-case demonstrations

Each entry gives the evidence a reviewer needs to close it. The second field records implementation progress from source inspection. Update the verdict and evidence fields after testing the candidate release. See the [review procedure](README.md).

## Clinical workflow, offline work and accounts

- UC-01 | Partial | OPEN | — | Enter or select an owned state. Read the stored row and reproduce the model window, including the missing-measurement case. Covers FR-01–06.
- UC-02 | Partial | OPEN | — | Generate a recommendation from that state, repeat the request and reopen it. Compare action, model version and linked assessments. Covers FR-07–12, 31–32.
- UC-03 | Partial | OPEN | — | Demonstrate baseline unavailable, normal and flagged cases. Retrieve the original safety status and reason after a new login. Covers FR-13–15.
- UC-04 | Missing | OPEN | — | Open reference-like and shifted states side by side. Compare saved scores, OOD flags and the warning text. Covers FR-16–18.
- UC-05 | Missing | OPEN | — | Select a recommendation, display its ranked SHAP features, refresh and match them to persisted contributions for the selected action. Covers FR-19–20.
- UC-06 | Partial | OPEN | — | Compare all ranked treatment pairs with the selected action, inspect ties and show the model-based interpretation after reopening. Covers FR-21–22.
- UC-07 | Missing | OPEN | — | Request a bounded rollout, inspect each step and reload it. Verify observed state history is unchanged. Covers FR-23–27, 31.
- UC-08 | Partial | OPEN | — | Repeat historical preprocessing and offline training from a recorded split and seed, then publish and load an accepted version. Covers FR-32–40.
- UC-09 | Partial | OPEN | — | Select a frozen version, reproduce WIS and complementary analyses, retrieve persisted metrics and inspect the limitations. Covers FR-31, 41–42.
- UC-10 | Partial | OPEN | — | Review one complete, one incomplete and one unassessed state in the browser. Switch patients and verify every panel and empty state. Covers FR-28–30.
- UC-11 | Partial | OPEN | — | Register, log in, access owned data, test invalid credentials, then log out and verify old-token rejection. Repeat across idle expiry. Covers FR-43–48.
