# Decisions
- Pandas for cleaning, DuckDB for SQL: local, no server. Rejected PostgreSQL (setup burden).
- Flat package over many src/ folders: easier to explain.
- Dates: first 10 characters of a validated ISO string; no timezone conversion. Other formats and impossible dates are rejected and logged. Time-of-day range is not checked.
- Age: year difference minus 1 if birthday not reached. Feb 29 birthdays count from Mar 1.
- Metformin: RxNorm 860975 (the only metformin code in this data) OR whole word "metformin" in the description. Risk: a future combination product also matches, which counts as metformin exposure.
- Duplicates: only fully identical source rows. Same test at same time with a different value is kept.
- Units: g/dL->g/L (x10) for 10834-0; [iU]/L->U/L (x1). eGFR 33914-3 keeps mL/min and mL/min/{1.73_m2} separate (not convertible without body surface area), so that test is NOT in one unit. HbA1c not in % is rejected.
- Blanks: blank STOP is allowed; missing required fields reject the row; nothing is imputed.
- IDs: HMAC-SHA256, truncated to 96 bits; no mapping table is stored.
- Schema: patients, conditions, medications, observations (numeric only, free text dropped), rejected_records, quality_metrics. Joined on pid; no enforced foreign keys (checked in validation).
- Privacy: allow-list columns; counts under 10 suppressed (including 0).
## Limitations
Pseudonymized, not anonymized: full birthdate, gender and event dates remain. Anyone with DB file access can read rows; restrictions apply only through research.py.
Overlapping queries can isolate one person by subtraction, including between research-funnel stages. Proposed, not built: query audit log, block cohorts differing by fewer than 10, per-user query budget or differential-privacy noise.

## 2.0
- Funnel: a stage is hidden if under 10 or 1-9 below the last released stage.
- Guard refuses a cohort differing by 1-9 patients from any earlier one (or the whole population). Does not catch three-query combinations, new sessions, or differencing against the funnel.
- Secret must be 16+ characters (length only, not randomness).

- One researcher count path (Guard) and one displayable research result (research()), so suppression cannot be skipped by accident.
