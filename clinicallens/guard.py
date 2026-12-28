"""Researcher-facing aggregate queries with input checks and a differencing guard."""
import re
from .research import MIN_COHORT

QUERIES = {"diagnosis": ("conditions", "CODE"), "medication": ("medications", "GENERIC"),
           "laboratory": ("observations", "CODE")}

class Refused(Exception):
    pass

class Guard:
    """History lives in this object: one Guard per researcher session (not persisted)."""
    def __init__(self, con):
        self.con = con
        self.history = [self._ids("SELECT pid FROM patients", [])]
        self.audit: list[str] = []

    def _ids(self, sql, params) -> frozenset:
        return frozenset(r[0] for r in self.con.execute(sql, params).fetchall())

    def _refuse(self, rule):
        self.audit.append(f"refused:{rule}")
        raise Refused(rule)

    def count(self, kind: str, code: str) -> int:
        if kind not in QUERIES or not re.fullmatch(r"[A-Za-z0-9 .,/\-\[\]%]{1,120}", code):
            self._refuse("invalid_input")
        table, column = QUERIES[kind]
        ids = self._ids(f"SELECT DISTINCT pid FROM {table} WHERE {column} = ?", [code])
        if len(ids) < MIN_COHORT:
            self._refuse("small_cohort")
        if any(0 < len(ids ^ old) < MIN_COHORT for old in self.history):
            self._refuse("differencing_risk")
        self.history.append(ids)
        self.audit.append("released")
        return len(ids)
