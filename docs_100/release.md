# Release review record

Release: UNSET

**Decision:** Open. The source inventory was prepared from the workspace at Git HEAD `890d216` with local changes. The saved baseline model is `v0.1.0`. These details identify the inspection starting point. Select the actual release before running acceptance.

## Candidate details to record

- Source revision and identity of any additional changes included in the running build
- API and frontend build identifiers, review date, reviewer and browser version
- PostgreSQL schema/migration level and disposable test database identifier
- Model version, manifest hash, preprocessing version, feature schema, action catalog and data split identity
- Safety rules and baseline policy, confidence method and OOD threshold, SHAP background, transition model and supported simulation horizons
- Idle timeout, interactive latency target and numerical tolerances used for the run. Record the rationale for values the SRS leaves open.

## Evidence file template

Create a Markdown file at the path named in the register. Place the following lines near its top, substituting actual values. Include each covered ID literally, such as FR-02. Record sanitized output inline or link accessible logs, queries, plots or screenshots.

~~~text
Release: <candidate identifier exactly as above>
Checks: <requirement or use-case IDs>
Reviewer and date:
Environment, fixture and version:
Procedure or command:
Expected result for each ID:
Observed result for each ID:
Supporting output and location:
Verdict for each ID:
Open defect, owner and retest condition, if applicable:
~~~

## Verification totals

Update these counts when evidence changes. Each register's four verdict counts must add up to its expected size.

- **Functional, FR-01 through FR-48:** 48 OPEN, 0 FAIL, 0 BLOCKED, 0 PASS.
- **Quality, NFR-01 through NFR-24:** 24 OPEN, 0 FAIL, 0 BLOCKED, 0 PASS.
- **Use cases, UC-01 through UC-11:** 11 OPEN, 0 FAIL, 0 BLOCKED, 0 PASS.

## Final decision

Record the register totals, outstanding IDs, links to the offline report and end-to-end demonstration, reviewer name and date. A failed or blocked in-scope item stays open. Sign off when the reviewed evidence supports every pass.
