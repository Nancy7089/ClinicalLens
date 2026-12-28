import pandas as pd, pytest
from clinicallens.attacks import ATTACKS, fixture, run_attack
from clinicallens.pipeline import load, clean, build, pseudonym
from clinicallens.research import stages

def count(raw):
    return stages(build(*clean(raw, "s")))["qualifying"]

@pytest.mark.parametrize("name,rule", [("Wrong lab unit", "invalid_hba1c_unit"),
    ("Impossible date", "invalid_date"), ("Unknown patient", "unknown_patient")])
def test_attacks(name, rule):
    assert run_attack(ATTACKS[name]) == ([rule], 0)

@pytest.mark.parametrize("table,col,value,expected", [
    ("observations", "DATE", "2020-01-01T23:59:00Z", 0),  # same day
    ("observations", "VALUE", "5.7", 0),
    ("patients", "BIRTHDATE", "2002-01-01", 1),  # 18th birthday
    ("patients", "BIRTHDATE", "2002-01-02", 0)])
def test_edges(table, col, value, expected):
    raw = fixture(); raw[table][col] = value
    assert count(raw) == expected

def test_earliest_metformin_and_duplicates():
    raw = fixture()
    later = raw["medications"].assign(START="2022-01-01")
    raw["medications"] = pd.concat([later, raw["medications"]], ignore_index=True)
    raw["observations"] = pd.concat([raw["observations"]] * 2, ignore_index=True)
    assert count(raw) == 1

def test_privacy():
    tables, *_ = clean(fixture(), "s")
    assert not any("fake-" in t.to_csv() for t in tables.values())
    assert pseudonym("x", "a") == pseudonym("x", "a") != pseudonym("x", "b")

def test_suppression():
    from clinicallens.guard import Guard, Refused
    guard = lambda n: Guard(build(*clean(fixture(n), "s")))
    assert guard(10).count("diagnosis", "44054006") == 10
    with pytest.raises(Refused, match="small_cohort"):
        guard(9).count("diagnosis", "44054006")

def test_date_shift():
    raw = fixture(); before = count(raw)
    for t, cols in {"patients": ["BIRTHDATE"], "conditions": ["START"], "medications": ["START"], "observations": ["DATE"]}.items():
        for c in cols:
            raw[t][c] = (pd.to_datetime(raw[t][c].str[:10]) + pd.Timedelta(days=1461)).dt.strftime("%Y-%m-%d")
    assert count(raw) == before == 1

def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load(tmp_path)

def test_differencing_and_bad_input():
    from clinicallens.guard import Guard, Refused
    raw = fixture(21)
    raw["observations"] = raw["observations"].iloc[:20]  # one patient differs
    g = Guard(build(*clean(raw, "s")))
    assert g.count("diagnosis", "44054006") == 21
    for args, rule in [(("laboratory", "4548-4"), "differencing_risk"),
                       (("diagnosis", "x' OR 1=1 --"), "invalid_input"),
                       (("patients", "1"), "invalid_input")]:
        with pytest.raises(Refused, match=rule):
            g.count(*args)

def test_funnel_suppresses_small_differences():
    from clinicallens.research import release
    out = release({"with_diagnosis": 100, "with_metformin_date": 95, "adult_at_start": 80,
                   "qualifying": 50, "no_later_test": 3})
    assert out["with_metformin_date"] == "suppressed" and out["adult_at_start"] == 80
    assert out["excluded_no_later_hba1c_test"] == "suppressed"
