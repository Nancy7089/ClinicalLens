# ClinicalLens
Turns four synthetic healthcare CSVs into a pseudonymized DuckDB database with aggregate-only queries.

    python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    export CLINICALLENS_SECRET="long-random-string"     # PowerShell: $env:CLINICALLENS_SECRET="..."
    python main.py --data-dir ./data/coherent-clinical-data-csv
    streamlit run app.py
    python -m pytest -q

Outputs: data/clinical.duckdb, reports/quality.json, reports/rejections.csv (all git-ignored).
Design decisions: DECISIONS.md.
The secret must be at least 16 characters.
