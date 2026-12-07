"""bandit_gate.py — o Bandit só falha no que é NOVO, e um achado novo nunca se esconde atrás de um antigo (7 Dez 2026).

Porquê não o `bandit -b` do próprio Bandit: compara por PERTENÇA (texto, gravidade, ficheiro, teste — sem linha nem
código), por isso um 2.º `subprocess(..., shell=True)` num ficheiro que já tinha um triado passava em silêncio — a
classe do F-S11, nos ficheiros grandes onde vive o risco (achado da revisão independente de 7 Dez 2026). Aqui conta-se:
por (ficheiro, teste) o número de achados não pode SUBIR face ao baseline. Mover ou reescrever código não parte nada;
acrescentar um achado do mesmo tipo no mesmo ficheiro parte.

    python .github/sast/bandit_gate.py                    # corre o Bandit e compara com o baseline (o CI)
    python .github/sast/bandit_gate.py --write-baseline   # regrava o baseline — SÓ depois de triar o que é novo

Gravidade média ou alta, qualquer confiança. As exclusões vêm da env `EXCL` (a mesma do workflow). Códigos de saída:
0 = nada novo; 1 = achados novos; 2 = o Bandit não correu ou o baseline está ilegível (nunca passa em silêncio).
Só a biblioteca padrão (o Bandit é chamado como processo).
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile

BASELINE = os.path.join(".github", "sast", "bandit-baseline.json")
LEVELS = {"MEDIUM", "HIGH"}


def _gh(text: str) -> str:
    return str(text).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _key(result: dict) -> str:
    fname = str(result.get("filename", "")).replace("\\", "/")
    if fname.startswith("./"):
        fname = fname[2:]
    return f"{fname}::{result.get('test_id', '')}"


def counts(results) -> collections.Counter:
    """(ficheiro, teste) → número de achados de gravidade média ou alta."""
    return collections.Counter(_key(r) for r in results if str(r.get("issue_severity", "")).upper() in LEVELS)


def regressions(baseline: dict, current: collections.Counter) -> dict:
    """O que subiu: chave → (antes, agora). Uma chave que desce ou desaparece não conta."""
    return {k: (int(baseline.get(k, 0)), n) for k, n in current.items() if n > int(baseline.get(k, 0))}


def _run_bandit() -> list:
    """Os achados do Bandit — e o código 2 em tudo o que o tornaria cego: sem relatório, ficheiros que não leu (perdiam
    os achados e a contagem DESCIA), nada varrido, ou contas que não batem com as métricas do próprio Bandit."""
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "bandit.json")
        # `--ignore-nosec`: um `# nosec` (ou o `# nosecret-block:` do Studio, que o Bandit lê como nosec) nunca cala
        # um achado — o que se aceita vai para o baseline, triado (revisão de 7 Dez 2026).
        cmd = ["bandit", "-q", "-r", ".", "--ignore-nosec", "-ll", "-f", "json", "-o", out]
        if os.environ.get("EXCL"):
            cmd[4:4] = ["-x", os.environ["EXCL"]]
        rc = subprocess.run(cmd, check=False).returncode
        try:
            with open(out, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as e:
            _fail("o Bandit não produziu relatório (código %s, %s) — nada provado" % (rc, type(e).__name__))
    errors = data.get("errors") or []
    for e in errors:
        print("::error::" + _gh("Bandit não leu %s: %s" % (e.get("filename"), e.get("reason"))))
    if errors:
        _fail("%d ficheiro(s) por ler — os achados deles não contam, a contagem descia em silêncio" % len(errors))
    results = data.get("results")
    totals = (data.get("metrics") or {}).get("_totals") or {}
    if not isinstance(results, list) or not totals.get("loc"):
        _fail("relatório do Bandit sem resultados ou sem linhas varridas (formato mudou? EXCL a excluir tudo?)")
    expected = int(totals.get("SEVERITY.HIGH", 0)) + int(totals.get("SEVERITY.MEDIUM", 0))
    if expected != len(counts_list(results)):
        _fail("as métricas do Bandit contam %d médios/altos e o relatório traz %d" % (expected, len(counts_list(results))))
    return results


def counts_list(results) -> list:
    return [r for r in results if str(r.get("issue_severity", "")).upper() in LEVELS]


def _fail(msg: str) -> None:
    print("::error::" + _gh(msg))
    sys.exit(2)


def main(argv) -> int:
    results = _run_bandit()
    current = counts(results)
    if "--write-baseline" in argv:
        doc = {"generated": dt.date.today().isoformat(), "tool": "bandit", "levels": sorted(LEVELS),
               "counts": dict(sorted(current.items()))}
        with open(BASELINE, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
        print(f"baseline regravado: {sum(current.values())} achados em {len(current)} (ficheiro, teste).")
        return 0
    try:
        base = json.load(open(BASELINE, encoding="utf-8"))["counts"]
        assert isinstance(base, dict)
    except Exception as e:  # noqa: BLE001 — qualquer problema com o baseline falha fechado
        print("::error::" + _gh("baseline ilegível (%s: %s) — nada provado" % (BASELINE, type(e).__name__)))
        return 2
    new = regressions(base, current)
    by_key = collections.defaultdict(list)
    for r in results:
        by_key[_key(r)].append(r)
    for k, (before, now) in sorted(new.items()):
        for r in by_key[k]:
            where = "file=%s,line=%s" % (_gh(r.get("filename")), r.get("line_number"))
            msg = "%s %s: %s (neste ficheiro eram %d, agora %d: triar o novo antes de regravar o baseline)" % (
                r.get("test_id"), r.get("issue_severity"), r.get("issue_text"), before, now)
            print("::error " + where + "::" + _gh(msg))
    print(f"Bandit: {sum(current.values())} achados médios/altos; {len(new)} (ficheiro, teste) subiram.")
    return 1 if new else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
