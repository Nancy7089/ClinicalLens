import json, os
from pathlib import Path
import pandas as pd, streamlit as st
import duckdb
from clinicallens.guard import Guard, Refused
from clinicallens.research import SQL
from clinicallens.attacks import ATTACKS, run_attack

st.set_page_config(page_title="ClinicalLens")
st.title("ClinicalLens")
st.caption("Privacy-first clinical data platform. Synthetic data, aggregate results only.")
path = Path("reports/quality.json")
if not path.exists():
    st.info("Run main.py first to build the reports.")
    st.stop()
rep = json.loads(path.read_text())
a, b, c, d = st.tabs(["Research question", "Data quality", "Bad-input tests", "Query and provenance"])
with a:
    st.write("How many patients aged 18 or over when they started metformin, with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?")
    st.metric("Qualifying patients", rep["research"]["qualifying"])
    st.table(pd.DataFrame(rep["research"].items(), columns=["Step", "Patients"]).astype(str))
    with st.expander("SQL used"):
        st.code(SQL, language="sql")
with b:
    st.table(pd.DataFrame(rep["metrics"].items(), columns=["Metric", "Value"]))
    st.table(pd.DataFrame(rep["rejections"]))
with c:
    for name, change in ATTACKS.items():
        rules, count = run_attack(change)
        st.write(f"{name}: rejected by {', '.join(rules)}. Qualifying count from this record: {count}.")
with d:
    if "run" not in rep:
        st.info("Run main.py again to create a run report.")
        st.stop()
    st.write(f"Run {rep['run']['id']} at {rep['run']['utc']}")
    st.json(rep["run"], expanded=False)
    if os.path.exists("data/clinical.duckdb"):
        # A new pipeline run gets a new guard, so results are never stale.
        if st.session_state.get("run") != rep["run"]["id"]:
            con = duckdb.connect()
            con.execute("ATTACH 'data/clinical.duckdb' AS db (READ_ONLY)")
            con.execute("USE db")
            st.session_state.guard, st.session_state.run = Guard(con), rep["run"]["id"]
        kind = st.selectbox("Count patients by", ["diagnosis", "medication", "laboratory"])
        code = st.text_input("Code, or generic name for medication", "44054006")
        if st.button("Run count"):
            try:
                st.metric("Patients", st.session_state.guard.count(kind, code))
            except Refused as e:
                st.warning(f"Refused to protect privacy: {e}")
