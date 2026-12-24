"""Registo dos apagamentos de conversas dos colaboradores (3 Dez 2026; parecer D1–D8, decisões do Bruno)."""

import re
import typing

import pytest
from pydantic import ValidationError

from genesis_profile_schema import ClientProfileSchema
from genesis_profile_schema.deletion_trail import (
    ENTRY_FIELDS, WARN_DPO, WARN_ENTITY_TYPE, WARN_LIA, WARN_POLICY_URL, WARN_WORKERS, DeletionTrailEntry, ProfileDeletionTrail,
    missing_info, policy_url, trail_enabled)
from genesis_profile_schema.exposure import exposure_of, unclassified_paths

HEX = "a" * 64


def _entry(**kw):
    base = dict(id="dt_" + "0" * 32, client_id="_deletion_trail", event_type="conversation_deleted", gesture_id="1" * 32,
                actor_member_ref="tm_" + "b" * 32, actor_login_id="0000-oid", occurred_at="2026-12-03T10:00:00Z",
                conversation_ref=HEX, ref_kid="v1", conversation_created_on="2026-11-30", message_count=4,
                linked_actions_count=0, app_id="", regime_proof="team_record", identity_source_id="entra",
                config_version=7, expires_at=1_900_000_000, ttl=100)
    base.update(kw)
    return base


# ── D1: ligado por omissão; desligar com motivo ──────────────────────────────

def test_without_block_trail_is_on_and_profile_validates_unchanged():
    prof = ClientProfileSchema.model_validate({"client_id": "x"})
    assert prof.compliance.deletion_trail is None
    d = prof.to_blob_dict()
    assert trail_enabled(d) is True
    assert trail_enabled({}) is True
    assert policy_url(d) == ""


def test_only_explicit_false_turns_it_off():
    assert trail_enabled({"compliance": {"deletion_trail": {"enabled": False, "reason": "x"}}}) is False
    for weird in ("false", 0, None, "no", [], {}):
        assert trail_enabled({"compliance": {"deletion_trail": {"enabled": weird}}}) is True


def test_turning_off_needs_a_reason():
    with pytest.raises(ValidationError):
        ProfileDeletionTrail.model_validate({"enabled": False})
    with pytest.raises(ValidationError):
        ProfileDeletionTrail.model_validate({"enabled": False, "reason": "   ​ "})
    ok = ProfileDeletionTrail.model_validate({"enabled": False, "reason": "Instrução do responsável de 3/12"})
    assert ok.enabled is False


def test_dates_url_and_reference_are_validated():
    for bad in ({"workers_informed_at": "3/12/2026"}, {"dpo_informed_at": "2026-02-31"},
                {"policy_url": "http://intranet/politica"}, {"policy_url": "https://a b"},
                {"policy_url": "javascript:alert(1)"}, {"policy_url": "https://x/\"><script>"},
                {"controller_instruction_ref": "linha\nnova"}):
        with pytest.raises(ValidationError):
            ProfileDeletionTrail.model_validate(bad)
    ok = ProfileDeletionTrail.model_validate({"workers_informed_at": "2026-12-01", "policy_url": " https://x.pt/p ",
                                              "controller_instruction_ref": "DPA-2026/12 #3"})
    assert ok.policy_url == "https://x.pt/p"


def test_missing_info_warns_and_never_refuses():
    # v0.1.229: com o tipo de entidade por confirmar pede-se o tipo; a avaliação só num cliente Privado
    assert missing_info({"compliance": {}}) == [WARN_WORKERS, WARN_DPO, WARN_ENTITY_TYPE, WARN_POLICY_URL]
    p = {"compliance": {"subject_regime": {"controller_type": "private"}}}
    assert missing_info(p) == [WARN_WORKERS, WARN_DPO, WARN_LIA, WARN_POLICY_URL]
    p = {"compliance": {"subject_regime": {"controller_type": "public"},
                        "deletion_trail": {"workers_informed_at": "2026-12-01", "dpo_informed_at": "2026-12-01",
                                           "policy_url": "https://x.pt/p"}}}
    assert missing_info(p) == []                       # na AP não há avaliação de interesse legítimo (al. e))
    off = {"compliance": {"deletion_trail": {"enabled": False, "reason": "x"}}}
    assert missing_info(off) == []


def test_profile_fields_are_classified_and_client_cannot_write_them():
    assert not [p for p in unclassified_paths() if "deletion_trail" in p]
    for k in ("enabled", "reason", "workers_informed_at", "dpo_informed_at", "lia_done_at", "policy_url",
              "controller_instruction_ref"):
        assert exposure_of(f"compliance.deletion_trail.{k}") == "client_read"


# ── D3: a entrada — lista positiva, nenhum texto livre ──────────────────────

def test_entry_accepts_the_positive_list():
    DeletionTrailEntry.model_validate(_entry())
    DeletionTrailEntry.model_validate(_entry(event_type="all_conversations_deleted", conversation_ref=None,
                                             conversation_refs=[HEX, "b" * 64], conversation_count=2))
    DeletionTrailEntry.model_validate(_entry(event_type="conversation_deleted_by_admin",
                                             subject_member_ref="tm_" + "c" * 32))
    # pseudonimizada (D4): o login e a ficha levam o pseudónimo da lápide
    DeletionTrailEntry.model_validate(_entry(actor_login_id="erased:" + "d" * 24,
                                             actor_member_ref="erased:" + "d" * 24, pseudonymised=True))


@pytest.mark.parametrize("field,value", [
    ("title", "Plano de despedimentos"), ("excerpt", "texto"), ("content", "texto"), ("content_hash", HEX),
    ("first_message", "x"), ("client_id", "acme-dev"), ("summary", "x"), ("file_names", ["a.pdf"]), ("ip", "10.0.0.1"),
    ("user_agent", "Mozilla/5.0"), ("device", "iPhone"), ("duration_s", 30), ("conversation_id", "c-123"),
])
def test_canary_entry_refuses_content_and_device_fields(field, value):
    with pytest.raises(ValidationError):
        DeletionTrailEntry.model_validate(_entry(**{field: value}))


@pytest.mark.parametrize("field,value", [
    ("actor_login_id", "Maria Silva apagou isto"), ("app_id", "Aplicação de RH"), ("conversation_ref", "c-123"),
    ("identity_source_id", "fonte com espaços"), ("ref_kid", "v 1"), ("actor_member_ref", "Maria"),
    ("occurred_at", "ontem"), ("conversation_created_on", "2026-11-30T10:00:00Z"),
])
def test_canary_text_fields_have_closed_shapes(field, value):
    with pytest.raises(ValidationError):
        DeletionTrailEntry.model_validate(_entry(**{field: value}))


def test_canary_every_text_field_is_a_pattern_or_an_enum():
    """Um campo de texto novo sem padrão fechado (ou enumeração) parte este teste: texto livre não entra."""
    free = []
    for name, f in DeletionTrailEntry.model_fields.items():
        ann = f.annotation
        args = typing.get_args(ann) or (ann,)
        if str not in args and typing.List[str] != ann and ann is not str:
            continue
        if typing.get_origin(ann) is typing.Literal:
            continue
        patterns = [m.pattern for m in f.metadata if getattr(m, "pattern", None)]
        if name == "conversation_refs":
            continue                                       # validada item a item (`_refs`)
        if not patterns:
            free.append(name)
        for p in patterns:
            assert not re.search(r"\\s| ", p), f"{name}: o padrão aceita espaços"
    assert free == [], f"campos de texto livre na entrada: {free}"
    assert "conversation_id" not in ENTRY_FIELDS and "ip" not in ENTRY_FIELDS


def test_entry_shape_rules():
    with pytest.raises(ValidationError):                   # «apagar tudo» leva as referências em lista
        DeletionTrailEntry.model_validate(_entry(event_type="all_conversations_deleted"))
    with pytest.raises(ValidationError):                   # o objeto só num apagamento por um administrador
        DeletionTrailEntry.model_validate(_entry(subject_member_ref="tm_" + "c" * 32))
    with pytest.raises(ValidationError):
        DeletionTrailEntry.model_validate(_entry(event_type="conversation_deleted_by_admin"))
    with pytest.raises(ValidationError):                   # só as provas do D2
        DeletionTrailEntry.model_validate(_entry(regime_proof="issuer_claim"))
    with pytest.raises(ValidationError):
        DeletionTrailEntry.model_validate(_entry(regime="external"))
    with pytest.raises(ValidationError):
        DeletionTrailEntry.model_validate(_entry(retention_basis="gdpr_art17_3_e"))
    with pytest.raises(ValidationError):
        DeletionTrailEntry.model_validate(_entry(conversation_refs=["x"] * 201,
                                                 event_type="all_conversations_deleted", conversation_ref=None))


def test_enabled_estrito_e_null_e_o_valor_por_omissao():
    """Revisão independente de 3 Dez 2026 (C6): "false"/0 não podem valer False aqui e ligado no `trail_enabled`."""
    import pydantic
    from genesis_profile_schema.deletion_trail import ProfileDeletionTrail
    assert ProfileDeletionTrail.model_validate({"enabled": None}).enabled is True
    for bad in ("false", 0, "no", 1):
        try:
            ProfileDeletionTrail.model_validate({"enabled": bad, "reason": "Instrução do responsável"})
        except pydantic.ValidationError:
            continue
        raise AssertionError(f"aceitou {bad!r}")
