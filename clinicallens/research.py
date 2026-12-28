"""Mandatory research question and its suppression rules."""
MIN_COHORT = 10

SQL = """
WITH dx AS (SELECT DISTINCT pid FROM conditions WHERE CODE = '44054006'),
met AS (SELECT pid, MIN(START) AS first_met FROM medications
        WHERE GENERIC = 'metformin' GROUP BY pid),
started AS (SELECT dx.pid, first_met, BIRTHDATE FROM dx
            JOIN met USING (pid) JOIN patients USING (pid)),
adult AS (SELECT * FROM started WHERE
    year(first_met) - year(BIRTHDATE)
    - CASE WHEN month(first_met) * 100 + day(first_met)
              < month(BIRTHDATE) * 100 + day(BIRTHDATE) THEN 1 ELSE 0 END >= 18),
hit AS (SELECT DISTINCT a.pid FROM adult a JOIN observations o USING (pid)
        WHERE o.CODE = '4548-4' AND o.UNITS = '%' AND o.NUM > 5.7 AND o.DATE > a.first_met)
SELECT (SELECT count(*) FROM dx) AS with_diagnosis,
       (SELECT count(*) FROM started) AS with_metformin_date,
       (SELECT count(*) FROM adult) AS adult_at_start,
       (SELECT count(*) FROM hit) AS qualifying,
       (SELECT count(*) FROM adult a WHERE NOT EXISTS (SELECT 1 FROM observations o
          WHERE o.pid = a.pid AND o.CODE = '4548-4' AND o.DATE > a.first_met)) AS no_later_test
"""

def stages(con) -> dict:
    """Raw funnel counts. Internal and tests only."""
    cur = con.execute(SQL)
    return dict(zip([d[0] for d in cur.description], cur.fetchone()))

def release(raw: dict) -> dict:
    """Suppress any stage that is small, or differs from the last released one by 1-9."""
    hidden = "suppressed"
    out, last = {}, None
    for key in ("with_diagnosis", "with_metformin_date", "adult_at_start", "qualifying"):
        n = raw[key]
        ok = n >= MIN_COHORT and (last is None or last - n == 0 or last - n >= MIN_COHORT)
        out[key] = n if ok else hidden
        last = n if ok else last
    # Split of the adults who did not qualify; released only if both parts are safe.
    no_test = raw["no_later_test"]
    not_above = raw["adult_at_start"] - raw["qualifying"] - no_test
    safe = hidden not in (out["adult_at_start"], out["qualifying"]) and all(v == 0 or v >= MIN_COHORT for v in (no_test, not_above))
    out["excluded_no_later_hba1c_test"] = no_test if safe else hidden
    out["excluded_later_tests_none_above_5.7"] = not_above if safe else hidden
    return out

def research(con) -> dict:
    """The only result meant for display; unsuppressed counts come from stages()."""
    return release(stages(con))
