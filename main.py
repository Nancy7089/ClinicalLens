import argparse, hashlib, json, os, sys, time, uuid
from datetime import datetime, timezone
from pathlib import Path
from clinicallens.pipeline import load, clean, build
from clinicallens.research import SQL, research

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    args = ap.parse_args()
    secret = os.environ.get("CLINICALLENS_SECRET")
    if not secret or len(secret) < 16:
        sys.exit("Set the CLINICALLENS_SECRET environment variable (at least 16 characters).")
    timings, clock = {}, [time.perf_counter()]
    def lap(stage):
        now = time.perf_counter()
        timings[stage] = round(now - clock[0], 3)
        clock[0] = now
    try:
        raw = load(args.data_dir)
    except (FileNotFoundError, ValueError) as e:
        sys.exit(str(e))
    lap("load")
    tables, rejects, metrics = clean(raw, secret)
    lap("clean_and_pseudonymize")
    con = build(tables, rejects, metrics, "data/clinical.duckdb")
    lap("database")
    result = research(con)
    lap("research_query")
    fingerprint = {}
    for name in raw:
        with open(Path(args.data_dir) / f"{name}.csv", "rb") as f:
            fingerprint[name] = hashlib.file_digest(f, "sha256").hexdigest()
    rules = rejects.groupby(["source", "rule"]).size().reset_index(name="count")
    Path("reports").mkdir(exist_ok=True)
    rejects.to_csv("reports/rejections.csv", index=False)
    report = {"metrics": metrics, "rejections": rules.to_dict("records"), "research": result,
              "run": {"id": str(uuid.uuid4()), "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "pipeline_version": "2.0", "query_sha256": hashlib.sha256(SQL.encode()).hexdigest(),
                      "input_sha256": fingerprint, "stage_seconds": timings}}
    Path("reports/quality.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
