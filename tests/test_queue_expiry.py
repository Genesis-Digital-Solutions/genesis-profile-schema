"""reviewQueues.<fila>.expiry (v0.1.240): o prazo dos pedidos concluídos de uma entidade privada."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema import queue_expiry as E, team as T
from genesis_profile_schema.client_profile_schema import ProfileReviewQueue as Q
from genesis_profile_schema.module_progress import cases


def test_ausente_e_por_definir():
    assert Q().expiry is None and Q(expiry=None).expiry is None
    assert E.months_of({}) is None and E.months_of({"expiry": None}) is None and E.months_of(None) is None


@pytest.mark.parametrize("months", [6, 24, 240])
def test_prazo_certo(months):
    q = Q(expiry={"months": months})
    assert q.expiry.months == months and E.months_of({"expiry": {"months": months}}) == months


@pytest.mark.parametrize("bad", [True, {}, {"months": 5}, {"months": 241}, {"months": "24"}, {"months": True}, {"months": 24.0}, {"months": 24, "outro": 1},
                                 {"months": 24, "commercial": "sim"}, {"months": 24, "originals_kept": 1}, {"months": 24, "reference": "x" * 121},
                                 {"months": 24, "reference": "ana@cliente.pt"}, {"months": 24, "reference": "NIF 501 442 600"},
                                 {"months": 24, "reference": "a\nb"}])
def test_outra_forma_recusa(bad):
    with pytest.raises(ValidationError):
        Q(expiry=bad)


@pytest.mark.parametrize("raw", [5, 241, "24", True, 24.5, None])
def test_lido_em_bruto_fora_da_regra_nao_ha_prazo(raw):
    assert E.months_of({"expiry": {"months": raw}}) is None


@pytest.mark.parametrize("extra", [{"onValidate": {"server": "erp", "tool": "post"}}, {"commercial": True}])
def test_uma_fila_comercial_pede_a_confirmacao(extra):
    def queue(**exp):
        own = {k: v for k, v in extra.items() if k == "commercial"}
        return {**{k: v for k, v in extra.items() if k != "commercial"}, "expiry": {**own, **exp}}
    with pytest.raises(ValidationError, match="originais"):
        Q(**queue(months=131))
    assert E.problem(queue(months=131)) == E.NEEDS_CONFIRMATION and E.months_of(queue(months=131)) is None
    for ok in (queue(months=132), queue(months=24, originals_kept=True)):
        assert Q(**ok).expiry and E.problem(ok) is None and E.months_of(ok) == ok["expiry"]["months"]


def test_o_papel_de_quem_retem():
    caps = {r["id"]: r["capabilities"] for r in T.role_templates(T.MODULE_QUEUES)}
    assert caps["administrador-fila"] == ["queue.retain"]
    for good in ("queue.retain", "queue.retain:pedidos"):
        assert T.team_problems({"team": {"roles": [{"id": "a", "capabilities": [good]}]}}) == []


def test_o_percurso_conta_o_prazo():
    assert cases.queue_has({"expiry": {"months": 24}}, "expiry") is True and cases.queue_has({"expiry": None}, "expiry") is False
