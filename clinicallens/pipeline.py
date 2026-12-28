"""Load -> validate -> normalize -> deduplicate -> pseudonymize -> DuckDB."""
import hashlib, hmac, os
from pathlib import Path
import duckdb, pandas as pd

REQUIRED = {"patients": ["Id", "BIRTHDATE", "GENDER"],
    "conditions": ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"],
    "medications": ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"],
    "observations": ["DATE", "PATIENT", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"]}
UNIT_MAP = {("10834-0", "g/dL"): ("g/L", 10), ("1742-6", "[iU]/L"): ("U/L", 1),
            ("1920-8", "[iU]/L"): ("U/L", 1), ("6768-6", "[iU]/L"): ("U/L", 1)}
METFORMIN_CODES = {"860975"}  # verified in the supplied data

def pseudonym(pid: str, secret: str) -> str:
    return "P" + hmac.new(secret.encode(), pid.encode(), hashlib.sha256).hexdigest()[:24]

def load(folder) -> dict:
    out = {}
    for name, cols in REQUIRED.items():
        path = Path(folder) / f"{name}.csv"
        if not path.is_file():
            raise FileNotFoundError(f"Missing required file: {name}.csv")
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        missing = set(cols) - set(df.columns)
        if missing:
            raise ValueError(f"{name}.csv missing columns: {sorted(missing)}")
        out[name] = df
    return out

def dates(s: pd.Series) -> pd.Series:
    """Calendar date exactly as written; no timezone conversion. Invalid -> NaT."""
    ok = s.str.fullmatch(r"\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?")
    return pd.to_datetime(s.str[:10].where(ok), format="%Y-%m-%d", errors="coerce")

def clean(raw: dict, secret: str):
    tables, rejects, metrics = {}, [], {}
    known = set()  # filled by patients, which load() always puts first
    for name, df in raw.items():
        df = df.copy()
        reason = pd.Series("", index=df.index)
        def fail(mask, rule):
            reason.loc[mask & (reason == "")] = rule
        metrics[f"{name}.loaded"] = len(df)
        fail(df.duplicated(), "exact_duplicate")
        if name == "patients":
            fail(df.Id == "", "missing_patient_id")
            fail(df.Id.duplicated(keep=False) & ~df.duplicated(), "conflicting_patient_id")
            birth = dates(df.BIRTHDATE)
            fail(birth.isna(), "invalid_birthdate")
            df["BIRTHDATE"] = birth
            known = set(df.Id[reason == ""])
        else:
            key = "DATE" if name == "observations" else "START"
            fail(df.PATIENT == "", "missing_patient_reference")
            fail(~df.PATIENT.isin(known), "unknown_patient")
            fail(df.CODE == "", "missing_code")
            when = dates(df[key])
            fail(when.isna(), "invalid_date")
            if "STOP" in df:
                stop = dates(df.STOP)
                fail((df.STOP != "") & stop.isna(), "invalid_stop_date")
                df["STOP"] = stop
            df[key] = when
        if name == "medications":
            met = df.CODE.isin(METFORMIN_CODES) | df.DESCRIPTION.str.contains(r"\bmetformin\b", case=False, regex=True)
            df["GENERIC"] = df.DESCRIPTION.str.lower().where(~met, "metformin")
            metrics["medications.metformin_normalized"] = int((met & (reason == "")).sum())
        if name == "observations":
            fail(df.VALUE == "", "missing_value")
            num = pd.to_numeric(df.VALUE, errors="coerce")
            num = num.where(num.abs() != float("inf"))
            a1c = df.CODE == "4548-4"
            fail((a1c | (df.TYPE == "numeric")) & num.isna(), "invalid_numeric_value")
            fail(a1c & (df.UNITS != "%"), "invalid_hba1c_unit")
            for (code, unit), (target, factor) in UNIT_MAP.items():
                m = (df.CODE == code) & (df.UNITS == unit)
                num.loc[m] *= factor
                df.loc[m, "UNITS"] = target
                metrics[f"observations.converted.{code}"] = int((m & (reason == "")).sum())
            df["NUM"] = num
        bad = reason != ""
        rejects.append(pd.DataFrame({"source": f"{name}.csv", "row": df.index[bad] + 2, "rule": reason[bad]}))
        metrics[f"{name}.rejected"] = int(bad.sum())
        metrics[f"{name}.accepted"] = int((~bad).sum())
        metrics[f"{name}.blank_cells"] = int((raw[name] == "").sum().sum())
        good = df[~bad]
        idcol = "Id" if name == "patients" else "PATIENT"
        ids = {i: pseudonym(i, secret) for i in good[idcol].unique()}
        good = good.assign(pid=good[idcol].map(ids))
        # Allow-list: nothing else from the source ever reaches the database.
        keep = {"patients": ["pid", "BIRTHDATE", "GENDER"],
                "conditions": ["pid", "START", "STOP", "CODE", "DESCRIPTION"],
                "medications": ["pid", "START", "STOP", "CODE", "GENERIC"],
                "observations": ["pid", "DATE", "CODE", "DESCRIPTION", "NUM", "UNITS"]}[name]
        # Raw VALUE is not kept: free-text answers can hold anything.
        tables[name] = good[keep]
    return tables, pd.concat(rejects, ignore_index=True), metrics

DATE_COLUMNS = {"BIRTHDATE", "START", "STOP", "DATE"}
# Types are explicit because DuckDB guesses DOUBLE for an empty (fully rejected) column.
TEXT_COLUMNS = {"pid", "CODE", "DESCRIPTION", "GENERIC", "GENDER", "UNITS", "source", "rule", "metric"}

def column_sql(name: str) -> str:
    kind = "DATE" if name in DATE_COLUMNS else "VARCHAR" if name in TEXT_COLUMNS else None
    return f'CAST("{name}" AS {kind}) AS "{name}"' if kind else f'"{name}"'

def build(tables, rejects, metrics, db_path=":memory:"):
    if db_path != ":memory:" and os.path.exists(db_path):
        os.remove(db_path)
    con = duckdb.connect(db_path)
    quality = pd.DataFrame({"metric": list(metrics), "value": list(metrics.values())})
    for name, df in {**tables, "rejected_records": rejects, "quality_metrics": quality}.items():
        con.register("tmp", df)
        cast = ", ".join(map(column_sql, df.columns))
        con.execute(f"CREATE TABLE {name} AS SELECT {cast} FROM tmp")
        con.unregister("tmp")
    return con
