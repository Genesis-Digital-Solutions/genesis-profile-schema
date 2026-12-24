"""v0.1.207 (passo 10 F3 do épico «Agente colega»; D1, D3, D4, D6, D12): a agenda.

`mcp.servers[].roles.calendar` (que tool dá o livre/ocupado e qual cria o evento), `agentic.calendar` (horário de
trabalho, duração, quantos horários) e o tipo `slot` nos formulários de qualificação. Ausente = como hoje (nada no
dump)."""
import json

import pytest
from pydantic import ValidationError

from genesis_profile_schema.agentic import ProfileAgentic
from genesis_profile_schema.agentic_calendar import AgenticCalendar, calendar_of
from genesis_profile_schema.channels_qualification import QUALIFICATION_FIELD_TYPES, QualificationForm
from genesis_profile_schema.client_profile_schema import ClientProfileSchema, ProfileMCPServer
from genesis_profile_schema.exposure import EXPOSURE
from genesis_profile_schema.mcp_roles import ProfileMCPRoles, roles_of

SRV = {"name": "crm", "url": "https://mcp"}
FB = {"tool": "calendar_free_busy", "start_param": "start", "end_param": "end"}
CE = {"tool": "calendar_create_event", "start_param": "start", "end_param": "end", "title_param": "title",
      "note_param": "note"}
CAL = {"free_busy": FB, "create_event": CE}


# ── roles.calendar ───────────────────────────────────────────────────────────────────────────────────────────────
def test_papel_agenda_ida_e_volta_e_so_com_valor():
    perfil = ClientProfileSchema.model_validate(
        {"client_id": "x", "mcp": {"servers": [dict(SRV, trusted=True, roles={"calendar": CAL,
                                                                             "acting_for_param": "acting_for"})]}})
    srv = perfil.to_blob_dict()["mcp"]["servers"][0]
    assert srv["roles"] == {"calendar": CAL, "acting_for_param": "acting_for"}
    again = ClientProfileSchema.model_validate(json.loads(json.dumps(perfil.to_blob_dict())))
    assert again.to_blob_dict()["mcp"]["servers"][0]["roles"] == srv["roles"]


def test_so_a_agenda_conta_como_papel():
    r = roles_of({"roles": {"calendar": CAL}})
    assert r is not None and r.calendar.free_busy.tool == "calendar_free_busy" and r.record is None
    m = ProfileMCPServer.model_validate(dict(SRV, roles={"calendar": CAL}))
    assert m.model_dump(mode="json")["roles"] == {"calendar": CAL}


def test_sem_agenda_o_dump_de_f2a_fica_igual():
    rec = {"tool": "crm_get_lead", "id_param": "lead_id", "email_field": "lead.email"}
    m = ProfileMCPServer.model_validate(dict(SRV, roles={"record": rec}))
    assert m.model_dump(mode="json")["roles"] == {"record": rec}


def test_campos_opcionais_saem_quando_vazios():
    r = ProfileMCPRoles.model_validate({"calendar": {"free_busy": dict(FB, busy_field="", busy_start=None),
                                                     "create_event": dict(CE, note_param="", id_field=None)}})
    out = r.model_dump(mode="json")["calendar"]
    assert out == {"free_busy": FB, "create_event": {k: v for k, v in CE.items() if k != "note_param"}}


def test_caminhos_dos_ocupados():
    r = ProfileMCPRoles.model_validate({"calendar": {"free_busy": dict(FB, busy_field="data.busy", busy_start="s",
                                                                       busy_end="e"),
                                                     "create_event": dict(CE, id_field="event.id")}})
    assert r.calendar.free_busy.busy_field == "data.busy" and r.calendar.create_event.id_field == "event.id"


@pytest.mark.parametrize("cal", [
    {"free_busy": FB},                                                            # faltam as duas
    {"create_event": CE},
    {"free_busy": dict(FB, end_param="start"), "create_event": CE},              # parâmetros repetidos
    {"free_busy": FB, "create_event": dict(CE, title_param="start")},
    {"free_busy": FB, "create_event": dict(CE, note_param="title")},
    {"free_busy": FB, "create_event": dict(CE, tool="calendar_free_busy")},     # a mesma tool
    {"free_busy": dict(FB, tool="cal free"), "create_event": CE},               # formas inválidas
    {"free_busy": dict(FB, start_param="1x"), "create_event": CE},
    {"free_busy": dict(FB, busy_field="busy[*]"), "create_event": CE},
    {"free_busy": FB, "create_event": dict(CE, id_field="$.id")},
    {"free_busy": dict(FB, url="https://x"), "create_event": CE},               # D12: nada de REST genérico
    {"free_busy": FB, "create_event": dict(CE, attendees_param="to")},          # D3: sem convidados
    {"free_busy": FB, "create_event": CE, "member_param": "who"},
])
def test_agenda_invalida_recusada(cal):
    with pytest.raises(ValidationError):
        ProfileMCPRoles.model_validate({"calendar": cal})


def test_parametro_da_agenda_nunca_e_o_por_quem_se_age():
    with pytest.raises(ValidationError):
        ProfileMCPRoles.model_validate({"calendar": CAL, "acting_for_param": "start"})
    with pytest.raises(ValidationError):
        ProfileMCPRoles.model_validate({"calendar": CAL, "acting_for_param": "note"})
    assert ProfileMCPRoles.model_validate({"calendar": CAL, "acting_for_param": "acting_for"}).calendar


def test_tool_que_cria_o_evento_nunca_em_read_tools():
    # Revisão de 9 Dez 2026: seria uma escrita declarada leitura pela organização (fora do portão de confirmação).
    with pytest.raises(ValidationError):
        ProfileMCPServer.model_validate(dict(SRV, roles={"calendar": CAL}, read_tools=["calendar_create_event"]))
    assert ProfileMCPServer.model_validate(dict(SRV, roles={"calendar": CAL}, read_tools=["calendar_free_busy"]))


def test_modulo_da_agenda_importa_sozinho():
    # Revisão de 9 Dez 2026: sem ciclo com `mcp_roles` (import num processo novo, sem o `__init__` à frente).
    import subprocess
    import sys
    code = ("import importlib, sys; sys.modules.pop('genesis_profile_schema.mcp_roles', None); "
            "importlib.import_module('genesis_profile_schema.mcp_roles_calendar'); "
            "importlib.import_module('genesis_profile_schema.mcp_roles')")
    assert subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0


# ── agentic.calendar ─────────────────────────────────────────────────────────────────────────────────────────────
def test_agenda_do_agente_com_omissoes():
    c = AgenticCalendar.model_validate({"server": "crm"})
    assert (c.provider, c.duration_minutes, c.slots, c.lookahead_days, c.min_notice_hours) == ("mcp", 60, 3, 10, 24)
    assert (c.hours.start, c.hours.end, c.hours.business_days_only) == ("09:00", "18:00", True)


def test_agenda_do_agente_no_perfil_e_ausente_igual():
    a = ProfileAgentic.model_validate({"enabled": True, "calendar": {"server": "crm", "slots": 4,
                                                                     "hours": {"start": "10:00", "end": "17:00"}}})
    assert calendar_of(a).slots == 4 and calendar_of(a).hours.start == "10:00"
    assert calendar_of(ProfileAgentic.model_validate({"enabled": True})) is None
    assert calendar_of({"calendar": {"server": ""}}) is None          # inválida = sem agenda (falha fechada)


@pytest.mark.parametrize("raw", [
    {}, {"server": ""}, {"server": "crm x"}, {"server": "crm", "provider": "graph"},
    {"server": "crm", "provider": "google"}, {"provider": "graph"}, {"provider": "graph", "control_mailbox": ""},
    {"provider": "graph", "control_mailbox": "geral"}, {"provider": "graph", "control_mailbox": "Geral <a@b.pt>"},
    {"provider": "graph", "server": "crm"}, {"provider": "mcp", "control_mailbox": "a@b.pt"},
    {"server": "crm", "hours": {"start": "18:00", "end": "09:00"}}, {"server": "crm", "hours": {"start": "9h"}},
    {"server": "crm", "hours": {"start": "24:00"}}, {"server": "crm", "duration_minutes": 10},
    {"server": "crm", "duration_minutes": 241}, {"server": "crm", "slots": 1}, {"server": "crm", "slots": 6},
    {"server": "crm", "lookahead_days": 0}, {"server": "crm", "lookahead_days": 31},
    {"server": "crm", "min_notice_hours": 0}, {"server": "crm", "min_notice_hours": 169},
    {"server": "crm", "hours": {"start": "09:00", "end": "09:30"}, "duration_minutes": 60},   # não cabe
    {"server": "crm", "attendees": True},
    {"server": "crm", "lookahead_days": 1, "min_notice_hours": 24},                          # nunca haveria horário
    {"server": "crm", "hours": {"business_days_only": "yes"}},                               # StrictBool
    {"server": "crm", "duration_minutes": 60.0}, {"server": "crm", "slots": "3"},            # StrictInt (core/Studio)
    {"server": "crm", "lookahead_days": True},
])
def test_agenda_do_agente_invalida(raw):
    with pytest.raises(ValidationError):
        AgenticCalendar.model_validate(raw)


def test_agenda_microsoft_365():
    c = AgenticCalendar.model_validate({"provider": "graph", "control_mailbox": " Geral@Cliente.PT "})
    assert c.server is None and c.control_mailbox == "geral@cliente.pt" and c.duration_minutes == 60
    assert "server" not in c.model_dump(mode="json")


def test_variante_que_muda_de_fornecedor_herda_o_campo_do_outro():
    # Na fusão de uma Partilhada o campo do principal fica lá: sai, em vez de a variante ficar sem agenda.
    both = {"server": "crm", "control_mailbox": "a@b.pt"}
    g = AgenticCalendar.model_validate({"provider": "graph", **both})
    assert g.server is None and g.control_mailbox == "a@b.pt" and "server" not in g.model_dump(mode="json")
    m = AgenticCalendar.model_validate({"provider": "mcp", **both})
    assert m.server == "crm" and "control_mailbox" not in m.model_dump(mode="json")


def test_agenda_mcp_sai_sem_a_chave_nova():
    # Um core anterior à v0.1.226 (`extra="forbid"`) recusava o perfil inteiro com `control_mailbox: null`.
    assert set(AgenticCalendar.model_validate({"server": "crm"}).model_dump(mode="json")) == {
        "provider", "server", "hours", "duration_minutes", "slots", "lookahead_days", "min_notice_hours"}


def test_acoes_da_agenda_sao_de_um_nome_reservado():
    from genesis_profile_schema import action_rules as ar
    from genesis_profile_schema import agentic_calendar as ac
    from genesis_profile_schema.client_profile_schema import RESERVED_MCP_SERVER_NAMES
    assert ar.CALENDAR_ACTIONS == ac.CALENDAR_ACTIONS and ac.CALENDAR_SERVER in RESERVED_MCP_SERVER_NAMES
    assert all(a.split(".", 1)[0] == ac.CALENDAR_SERVER for a in ac.CALENDAR_ACTIONS)
    with pytest.raises(ValidationError):
        ProfileMCPServer.model_validate(dict(SRV, name="Calendar"))
    prof = {"actionRules": {"enabled": True, "rules": [{"id": "r1", "action": "calendar.create_event", "mode": "allow"}]}}
    assert ar.UNKNOWN_SERVER not in [p["code"] for p in ar.action_rules_problems(prof)]


# ── campo `slot` ─────────────────────────────────────────────────────────────────────────────────────────────────
def _form(*fields):
    return {"id": "visita", "label": "Marcar visita", "fields": list(fields)}


def test_campo_slot():
    assert "slot" in QUALIFICATION_FIELD_TYPES
    f = QualificationForm.model_validate(_form({"name": "zona", "label": "Zona"},
                                               {"name": "horario", "label": "Horário da visita", "type": "slot"}))
    assert f.fields[1].type == "slot"


def test_no_maximo_um_slot_e_sem_opcoes():
    with pytest.raises(ValidationError):
        QualificationForm.model_validate(_form({"name": "a", "label": "A", "type": "slot"},
                                               {"name": "b", "label": "B", "type": "slot"}))
    with pytest.raises(ValidationError):
        QualificationForm.model_validate(_form({"name": "a", "label": "A", "type": "slot",
                                                "choices": ["segunda", "terça"]}))


# ── exposição ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_folhas_internas():
    for leaf in ("tool", "start_param", "end_param", "busy_field", "busy_start", "busy_end"):
        assert EXPOSURE[f"mcp.servers.roles.calendar.free_busy.{leaf}"] == "internal"
    for leaf in ("tool", "start_param", "end_param", "title_param", "note_param", "id_field"):
        assert EXPOSURE[f"mcp.servers.roles.calendar.create_event.{leaf}"] == "internal"
    for leaf in ("provider", "server", "control_mailbox", "hours.start", "hours.end", "hours.business_days_only", "duration_minutes",
                 "slots", "lookahead_days", "min_notice_hours"):
        assert EXPOSURE[f"agentic.calendar.{leaf}"] == "internal"
