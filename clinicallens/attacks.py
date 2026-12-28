"""Synthetic bad inputs, shared by pytest and the dashboard."""
import pandas as pd
from .pipeline import clean, build
from .research import stages

def fixture(n=1):
    ids = [f"fake-{i}" for i in range(n)]
    per_patient = lambda **row: pd.DataFrame([{**row, "PATIENT": i} for i in ids])
    return {"patients": pd.DataFrame({"Id": ids, "BIRTHDATE": "1980-05-10", "GENDER": "F"}),
        "conditions": per_patient(START="2021-01-01", STOP="", CODE="44054006", DESCRIPTION="Diabetes"),
        "medications": per_patient(START="2020-01-01T23:00:00Z", STOP="", CODE="860975", DESCRIPTION="Metformin 500 MG"),
        "observations": per_patient(DATE="2020-01-02T00:00:00Z", CODE="4548-4", DESCRIPTION="HbA1c", VALUE="6.0", UNITS="%", TYPE="numeric")}

ATTACKS = {"Wrong lab unit": {"UNITS": "mmol/mol"},
           "Impossible date": {"DATE": "2020-02-30"},
           "Unknown patient": {"PATIENT": "nobody"}}

def run_attack(change: dict):
    raw = fixture()
    bad = {**raw["observations"].iloc[0].to_dict(), "VALUE": "9.9", **change}
    raw["observations"] = pd.DataFrame([bad])  # the only HbA1c is the bad one
    tables, rejects, metrics = clean(raw, "test-only")
    return rejects.rule.tolist(), stages(build(tables, rejects, metrics))["qualifying"]
