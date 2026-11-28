"""
genesis_profile_schema/minutes_convocation.py — as REGRAS DA CONVOCATÓRIA e os TIPOS DE DOCUMENTO do dossier da
reunião na biblioteca de modelos de ata (F1a do «dossier da reunião», 28 Nov 2026; v0.1.188).

São DADOS da biblioteca (nunca do perfil): o core lê-os pelo `minutes_library.organ_info` para o verificador da
convocatória (`core/meetings/dossier/convocation_check.py`), que só AVISA — nunca recusa a reunião nem afirma que
uma convocatória é «válida». Valores confirmados no DRE a 28 Nov 2026 (versões consolidadas; secção 7 do
`DESENHO_atas_dossier_reuniao.md`). O que for interpretação fica dito como tal e o produto diz «confirmar» — nunca
afirma validade legal.

`convocation` (no modelo ou no órgão — o órgão sobrepõe o modelo, como o `weight`):
  law                  — a norma, mostrada ao lado de cada aviso (obrigatória);
  min_days | min_hours — a antecedência mínima entre a convocatória e a reunião (um dos dois, ou nenhum);
  days_unit            — `calendar` (omissão) | `business` (dias úteis, com o calendário do cliente);
  means                — [{id ∈ MEANS, min_days?, min_months?, note?{pt,en}}]: os meios que a lei admite (lista
                         vazia ou ausente = o meio não se verifica); a antecedência própria de um meio sobrepõe a geral;
  required_contents    — [ids ∈ CONTENTS]: o que a convocatória tem de dizer;
  required_contents_extraordinary — idem, só numa reunião extraordinária (CPA, art.º 24.º);
  extraordinary_law    — a norma dessa lista (obrigatória com ela);
  convened_by          — [frases em minúsculas]: quem pode convocar (comparação sem acentos, por conter);
  nullity              — {law, contents[CONTENTS], convened_by: bool}: o que, faltando, torna o órgão NÃO
                         CONVOCADO (aviso de gravidade alta — IPSS, art.º 21.º-D, n.º 2);
  unanimity_keywords   — [frases]: pontos da ordem do dia que costumam exigir unanimidade e têm de vir
                         assinalados (condomínio, CC 1432.º); sempre «confirmar», nunca afirmado;
  unanimity_law        — obrigatória com as palavras;
  second_call          — {law, same_day_min_minutes?, default_days_after?, days_between_more_than?,
                          min_hours_between?}: a 2.ª convocatória.

`dossier_kinds` (no modelo ou no órgão): [{id, label{pt,en}, extract ∈ EXTRACTORS | null}] — os tipos de documento
que se carregam no Preparar; `extract` diz o motor de extração (null = só guardado). Tem de haver `outro`.
"""

from __future__ import annotations

import re
from typing import Any

_ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_LANGS = ("pt", "en")

#: Meios de convocar (o que a extração devolve e o que a biblioteca admite — a mesma lista).
MEANS = ("registered_letter", "receipt_notice", "email", "postal_notice", "publication", "posting",
         "website", "hand_delivery")
#: O que uma convocatória diz (o que o verificador sabe procurar nos factos confirmados).
CONTENTS = ("date", "time", "location", "agenda", "unanimity_items", "remote_means", "convened_by")
#: Motores de extração do dossier (F1a: só a convocatória).
EXTRACTORS = ("convocation",)
DAYS_UNITS = ("calendar", "business")
MAX_ITEMS = 20
MAX_TEXT = 300
MAX_DAYS = 366
MAX_HOURS = 720


def _fail(name: str, part: str, why: str) -> None:
    raise ValueError(f"{name}: `{part}` {why}")


def _int(v: Any, lo: int, hi: int) -> bool:
    return not isinstance(v, bool) and isinstance(v, int) and lo <= v <= hi


def _law(v: Any, name: str, part: str) -> None:
    if not isinstance(v, str) or not v.strip() or len(v) > MAX_TEXT:
        _fail(name, part, f"tem de ser a norma (texto até {MAX_TEXT})")


def _bilingual(v: Any, name: str, part: str) -> None:
    if not isinstance(v, dict) or any(not str(v.get(l) or "").strip() or len(str(v.get(l))) > MAX_TEXT
                                      for l in _LANGS):
        _fail(name, part, f"tem de existir em {list(_LANGS)} (até {MAX_TEXT})")


def _ids(v: Any, allowed: tuple, name: str, part: str) -> None:
    if not isinstance(v, list) or len(v) > MAX_ITEMS or any(x not in allowed for x in v) or len(set(v)) != len(v):
        _fail(name, part, f"tem de ser uma lista sem repetidos de {list(allowed)}")


def _phrases(v: Any, name: str, part: str) -> None:
    if (not isinstance(v, list) or not v or len(v) > MAX_ITEMS
            or any(not isinstance(x, str) or not x.strip() or len(x) > 120 or x != x.lower() for x in v)):
        _fail(name, part, "tem de ser uma lista de frases em minúsculas (até 120)")


def check_convocation(c: Any, name: str, part: str = "convocation") -> None:
    """Valida o bloco `convocation`; levanta `ValueError` com o sítio exato."""
    if not isinstance(c, dict):
        _fail(name, part, "tem de ser um objeto")
    known = {"law", "min_days", "min_hours", "days_unit", "means", "required_contents",
             "required_contents_extraordinary", "extraordinary_law", "convened_by", "nullity",
             "unanimity_keywords", "unanimity_law", "second_call"}
    extra = set(c) - known
    if extra:
        _fail(name, part, f"tem campos desconhecidos: {sorted(extra)}")
    _law(c.get("law"), name, f"{part}.law")
    if "min_days" in c and "min_hours" in c:
        _fail(name, part, "tem `min_days` e `min_hours` (um só)")
    if "min_days" in c and not _int(c["min_days"], 1, MAX_DAYS):
        _fail(name, f"{part}.min_days", f"tem de estar em 1–{MAX_DAYS}")
    if "min_hours" in c and not _int(c["min_hours"], 1, MAX_HOURS):
        _fail(name, f"{part}.min_hours", f"tem de estar em 1–{MAX_HOURS}")
    if c.get("days_unit", "calendar") not in DAYS_UNITS:
        _fail(name, f"{part}.days_unit", f"tem de ser um de {list(DAYS_UNITS)}")
    means = c.get("means", [])
    if not isinstance(means, list) or len(means) > MAX_ITEMS:
        _fail(name, f"{part}.means", "tem de ser uma lista")
    seen = set()
    for m in means:
        if not isinstance(m, dict) or m.get("id") not in MEANS or m["id"] in seen:
            _fail(name, f"{part}.means", f"cada meio tem de ter `id` de {list(MEANS)}, sem repetidos")
        seen.add(m["id"])
        if set(m) - {"id", "min_days", "min_months", "note"}:
            _fail(name, f"{part}.means.{m['id']}", "tem campos desconhecidos")
        if "min_days" in m and "min_months" in m:
            _fail(name, f"{part}.means.{m['id']}", "tem `min_days` e `min_months` (um só)")
        if "min_days" in m and not _int(m["min_days"], 1, MAX_DAYS):
            _fail(name, f"{part}.means.{m['id']}.min_days", f"tem de estar em 1–{MAX_DAYS}")
        if "min_months" in m and not _int(m["min_months"], 1, 12):
            _fail(name, f"{part}.means.{m['id']}.min_months", "tem de estar em 1–12")
        if "note" in m:
            _bilingual(m["note"], name, f"{part}.means.{m['id']}.note")
    _ids(c.get("required_contents", []), CONTENTS, name, f"{part}.required_contents")
    if "required_contents_extraordinary" in c:
        _ids(c["required_contents_extraordinary"], CONTENTS, name, f"{part}.required_contents_extraordinary")
        _law(c.get("extraordinary_law"), name, f"{part}.extraordinary_law")
    elif "extraordinary_law" in c:
        _fail(name, f"{part}.extraordinary_law", "sem `required_contents_extraordinary`")
    if "convened_by" in c:
        _phrases(c["convened_by"], name, f"{part}.convened_by")
    if "nullity" in c:
        n = c["nullity"]
        if not isinstance(n, dict) or set(n) - {"law", "contents", "convened_by"}:
            _fail(name, f"{part}.nullity", "tem de ser {law, contents, convened_by}")
        _law(n.get("law"), name, f"{part}.nullity.law")
        _ids(n.get("contents", []), CONTENTS, name, f"{part}.nullity.contents")
        if not isinstance(n.get("convened_by", False), bool):
            _fail(name, f"{part}.nullity.convened_by", "tem de ser verdadeiro ou falso")
        if n.get("convened_by") and "convened_by" not in c:
            _fail(name, f"{part}.nullity.convened_by", "exige `convened_by` na convocatória")
    if "unanimity_keywords" in c:
        _phrases(c["unanimity_keywords"], name, f"{part}.unanimity_keywords")
        _law(c.get("unanimity_law"), name, f"{part}.unanimity_law")
    elif "unanimity_law" in c:
        _fail(name, f"{part}.unanimity_law", "sem `unanimity_keywords`")
    if "second_call" in c:
        s = c["second_call"]
        rules = {"same_day_min_minutes": 1440, "default_days_after": 60, "days_between_more_than": MAX_DAYS,
                 "min_hours_between": MAX_HOURS}
        if not isinstance(s, dict) or set(s) - set(rules) - {"law"}:
            _fail(name, f"{part}.second_call", f"só aceita `law` e {sorted(rules)}")
        _law(s.get("law"), name, f"{part}.second_call.law")
        if not any(k in s for k in rules):
            _fail(name, f"{part}.second_call", "não tem nenhuma regra")
        for k, hi in rules.items():
            if k in s and not _int(s[k], 0 if k == "days_between_more_than" else 1, hi):
                _fail(name, f"{part}.second_call.{k}", f"fora do intervalo (até {hi})")


def check_dossier_kinds(v: Any, name: str, part: str = "dossier_kinds") -> None:
    """Valida os tipos de documento do dossier: ids únicos, rótulos PT/EN, motor da lista; `outro` obrigatório."""
    if not isinstance(v, list) or not v or len(v) > MAX_ITEMS:
        _fail(name, part, f"tem de ser uma lista não vazia (até {MAX_ITEMS})")
    ids = []
    for k in v:
        if not isinstance(k, dict) or not isinstance(k.get("id"), str) or not _ID_RE.fullmatch(k["id"]):
            _fail(name, part, "tem um tipo com `id` inválido")
        if set(k) - {"id", "label", "extract"}:
            _fail(name, f"{part}.{k['id']}", "tem campos desconhecidos")
        _bilingual(k.get("label"), name, f"{part}.{k['id']}.label")
        if k.get("extract") is not None and k.get("extract") not in EXTRACTORS:
            _fail(name, f"{part}.{k['id']}.extract", f"tem de ser null ou um de {list(EXTRACTORS)}")
        ids.append(k["id"])
    if len(set(ids)) != len(ids):
        _fail(name, part, "tem tipos repetidos")
    if "outro" not in ids:
        _fail(name, part, "tem de ter o tipo `outro` (sem extração)")
    if any(k["id"] == "outro" and k.get("extract") is not None for k in v):
        _fail(name, f"{part}.outro.extract", "tem de ser null")


__all__ = ["check_convocation", "check_dossier_kinds", "MEANS", "CONTENTS", "EXTRACTORS", "DAYS_UNITS"]
