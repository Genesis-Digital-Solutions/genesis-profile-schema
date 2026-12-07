"""O guarda do Bandit (`.github/sast/bandit_gate.py`) não deixa um achado novo esconder-se atrás de um antigo (7 Dez 2026).

O `bandit -b` compara por pertença: um 2.º `shell=True` num ficheiro que já tinha um triado passava. O guarda conta por
(ficheiro, teste) — este canário parte se a contagem deixar de apanhar o 2.º achado do mesmo tipo.
"""
from __future__ import annotations

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _gate():
    spec = importlib.util.spec_from_file_location("bandit_gate", ROOT / ".github" / "sast" / "bandit_gate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _r(fname, test_id, sev="HIGH"):
    return {"filename": fname, "test_id": test_id, "issue_severity": sev}


def test_second_finding_of_same_type_in_same_file_fails():
    g = _gate()
    base = dict(g.counts([_r("./app.py", "B602")]))
    assert g.regressions(base, g.counts([_r("./app.py", "B602"), _r("./app.py", "B602")])) == {"app.py::B602": (1, 2)}


def test_moved_or_fewer_findings_pass_and_low_is_ignored():
    g = _gate()
    base = dict(g.counts([_r("./app.py", "B602"), _r("./x.py", "B310", "MEDIUM")]))
    assert g.regressions(base, g.counts([_r("app.py", "B602")])) == {}
    assert g.regressions(base, g.counts([_r("./app.py", "B602"), _r("./y.py", "B101", "LOW")])) == {}


def test_new_file_or_new_type_fails():
    g = _gate()
    base = dict(g.counts([_r("./app.py", "B602")]))
    assert g.regressions(base, g.counts([_r("./app.py", "B602"), _r("./app.py", "B608", "MEDIUM")])) == {"app.py::B608": (0, 1)}
    assert g.regressions(base, g.counts([_r("./app.py", "B602"), _r("./new.py", "B602")])) == {"new.py::B602": (0, 1)}


def test_windows_paths_match_the_linux_baseline():
    g = _gate()
    assert g.counts([_r(".\\core\\x.py", "B602")]) == g.counts([_r("./core/x.py", "B602")])
