# CuraSense 100% verification guide

**Current verdict: incomplete.** The repository contains the core patient-to-recommendation workflow and trained model artifacts. Source inspection found implementation gaps in confidence/OOD, SHAP, simulation, offline evaluation, durable analysis results and session enforcement. No final-release test run has been recorded in this folder.

## How to find what remains

Open the three registers below. Each entry has five fields in order: check ID, implementation status, review verdict, evidence path and acceptance check.

- **Missing** identifies capabilities to implement. **Partial** identifies capabilities to finish. **Present** identifies capabilities found during source inspection.
- **OPEN** means the release check is pending. **FAIL** records an observed mismatch. **BLOCKED** records a prerequisite preventing verification. **PASS** requires reviewed evidence for the selected release.
- In your editor, search this folder for the exact field `| Missing | OPEN |` to find unimplemented items awaiting work. Search the three registers for `| OPEN |`, `| FAIL |` and `| BLOCKED |` to list outstanding verification work.

At handoff, all 48 functional checks, 24 quality checks and 11 use-case demonstrations are OPEN. These counts describe the review workload. The baseline implementation status appears on each row.

## What to verify

1. [Functional register](functional.md) covers the 48 functional requirements in SRS section 3.2.
2. [Quality register](quality.md) covers the 24 non-functional requirements in section 3.3.
3. [Use-case register](use-cases.md) covers the 11 complete workflows in section 5. One demonstration can supply evidence for several individual requirements.
4. [Verification runbook](runbook.md) gives prerequisites, starting commands, test cases, offline evaluation steps and a review sequence.
5. [Release record](release.md) identifies the candidate, review conditions and location of evidence. It includes a reusable evidence template.

The [project SRS](../srs/SRS_v9.pdf) defines the scope. The [40% milestone](../docs/7.%20README.md) records the starting point. The [completion plan](../docs_complete/7.%20README.md) supplies detailed design, API, database, setup, security and implementation guidance for the remaining features. MCP is outside the SRS scope.

## How to close a check

1. Enter the candidate identifier in the release record and fill in its environment details. Use the same identifier in every evidence file for this review.
2. Follow the runbook. Save sanitized observations in a Markdown evidence file under this folder, using the template. A shared evidence file may cover multiple IDs if it records the observed result for each.
3. Edit the matching register entry. For example, after verifying manual input, its fields could read `FR-02 | Present | PASS | evidence/state-entry.md` followed by the existing acceptance text. Paths are relative to this folder. For FAIL or BLOCKED record the defect or prerequisite in the evidence file and keep the check open for retesting.
4. Count the verdicts in each register and enter the totals in the release record. Check that every ID appears once, every PASS has implementation status Present, and its evidence names both the ID and the candidate release. The 100% decision requires 48 functional passes, 24 quality passes and 11 use-case passes. Inspect the observed results before signing off.
5. For a new candidate, archive the prior review separately, reset the live verdicts to OPEN, and identify the new release. Reuse evidence only after establishing that it applies to the new build.
