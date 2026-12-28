"""O que a equipa pode fazer num pedido já criado (v0.1.239): comentários, ficheiros, mensagens com modelos aprovados."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema import action_ledger as al
from genesis_profile_schema import team as T
from genesis_profile_schema.client_profile_schema import ProfileReviewQueue as Q, ProfileReviewQueueNotification as N
from genesis_profile_schema.module_progress import cases


def test_por_omissao_tudo_desligado():
    q = Q()
    assert q.comments is False and q.attachments is None and q.citizenMessages is False
    assert Q(attachments={}).attachments.add is False
    assert N(when="create", text="t").template == ""


def test_ligado():
    q = Q(comments=True, attachments={"add": True}, citizenMessages=True)
    assert q.comments is True and q.attachments.add is True and q.citizenMessages is True


@pytest.mark.parametrize("bad", [
    {"comments": "true"}, {"comments": 1}, {"comments": None}, {"citizenMessages": "true"}, {"citizenMessages": 1},
    {"attachments": True}, {"attachments": {"add": "true"}}, {"attachments": {"add": True, "maxFiles": 5}}])
def test_outra_forma_recusa(bad):
    with pytest.raises(ValidationError):
        Q(**bad)


@pytest.mark.parametrize("tid", ["a", "0", "pedido-resolvido", "pedido_resolvido_2", "a" * 48])
def test_modelo_aceite_sem_texto(tid):
    assert N(when="resolve", to="payload.tel", template=tid).template == tid
    assert N(when="resolve", channel="email", to="requester", template=tid).template == tid


@pytest.mark.parametrize("tid", ["A", "-a", "_a", "a b", "a.b", "a/b", "á", "a" * 49, "a\n", " "])
def test_id_de_modelo_recusado(tid):
    with pytest.raises(ValidationError):
        N(when="resolve", to="payload.tel", template=tid)


def test_modelo_num_canal_que_o_core_nao_envia_recusa():
    with pytest.raises(ValidationError):
        N(when="resolve", channel="whatsapp", to="payload.tel", template="pedido-resolvido")
    assert N(when="resolve", channel="whatsapp", to="payload.tel", text="t").text == "t"      # sem modelo: como antes


def test_email_com_modelo_continua_a_exigir_um_destino_valido():
    with pytest.raises(ValidationError):
        N(when="resolve", channel="email", to="ana@x.pt", template="pedido-resolvido")


def test_texto_livre_e_por_fila_e_nao_vem_em_nenhum_papel_pronto():
    cap = next(c for c in T.CAPABILITIES if c["id"] == "queue.reply_free")
    assert cap["target"] == "queue" and cap["module"] == T.MODULE_QUEUES
    given = {c for roles in T._TEMPLATES.values() for r in roles for c in r["capabilities"]}
    assert not any(c.split(":")[0] == "queue.reply_free" for c in given)
    assert T.team_problems({"team": {"roles": [{"id": "a", "capabilities": ["queue.reply_free:pedidos"]}]}}) == []


def test_so_texto_livre_nao_conta_como_papel_da_fila():
    def codes(*caps):
        roles = [{"id": "g", "capabilities": ["team.manage", *caps]}]
        return [p["code"] for p in T.team_problems({"team": {"enabled": True, "modules": {T.MODULE_QUEUES: True}, "roles": roles}})]
    assert codes("queue.reply_free:pedidos") == [T.MODULE_WITHOUT_ROLE]
    assert codes("queue.reply_free:pedidos", "queue.operate:pedidos") == []


def test_evento_no_fim_sem_mudar_a_cadeia():
    assert al.EVENTS[-1] == "replied" and al.EVENTS.count("replied") == 1
    assert al.CHAIN_V == 5 and al.CHAIN_V_SIGNED == 6


def test_percurso_so_conta_o_que_esta_ligado():
    on = {"comments": True, "attachments": {"add": True}, "citizenMessages": True}
    off = {"comments": False, "attachments": {"add": False}, "citizenMessages": False}
    for f in on:
        assert cases.queue_has(on, f) is True and cases.queue_has(off, f) is False and cases.queue_has({}, f) is False


def test_o_prazo_de_conservacao_definido_conta_no_percurso():
    assert cases.queue_has({"conservation": {"classes": "mixed"}}, "conservation") is True
    assert cases.queue_has({"conservation": None}, "conservation") is False and cases.queue_has({}, "conservation") is False
