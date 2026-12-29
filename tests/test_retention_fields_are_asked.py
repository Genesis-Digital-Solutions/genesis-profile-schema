"""Um campo de prazo ou de conservação não entra no perfil sem que alguém o peça (v0.1.243, F6, 29 Dez 2026).

Quanto tempo se guardam os dados é, em regra, uma decisão do cliente. O prazo dos pedidos concluídos (`reviewQueues.<fila>.expiry`) e a
conservação deles (`conservation`) entraram sem um passo essencial que os pedisse: nem a página «O que falta», nem o agente os diziam, e nada
se apagava sem ninguém saber porquê. Aqui, cada campo destes está num passo essencial de um percurso, com uma regra que não dá por feito
o que está vazio, ou em `NOT_ASKED`, com a razão. Uma razão que já não serve também parte a suite."""
import re

import pytest

from genesis_profile_schema import exposure, module_guides as mg
from genesis_profile_schema.side_shapes import side_shape_leaves

#: O nome de um campo que diz durante quanto tempo se guarda alguma coisa, ou o que lhe acontece no fim. Tudo o que acaba numa unidade de tempo
#: entra: um nome novo («closedMonths») não se adivinha, e classificar um prazo de outra coisa custa uma linha.
RETENTION = re.compile(r"(?i)retention|retain|conserv|archival|expir|ttl|dispos|purge|eras(e|ure)|delete_after|keep_(for|days|months|years)|(anonymous|authenticated)_(days|never)$"
                       r"|(days|months|years|hours)$")

#: Os que nenhum passo pede, com a razão.
NOT_ASKED = {
    "actionLedger.retention_days": "registo de ações: a omissão do produto cumpre o mínimo legal, e o passo avançado das Regras de ações deixa mudá-la",
    "actionRules.rules.approval.expires_hours": "validade de um pedido de aprovação: não apaga nada",
    "agentic.budget.wall_clock_hours": "teto de tempo de uma tarefa do agente: não guarda nada",
    "agentic.calendar.lookahead_days": "até quando se marcam reuniões: não guarda nada",
    "agentic.calendar.min_notice_hours": "antecedência de uma reunião: não guarda nada",
    "agentic.user_mandates.categories.max_days": "validade de uma autorização dada ao agente: não guarda nada",
    "calendar.holidays": "os feriados do calendário: não é um prazo",
    "channels.outbound.contact.answer_max_hours": "até quando se espera por uma resposta: não guarda nada",
    "channels.outbound.contact.qualification.handoff_reply.business_days": "prazo para responder a quem escreveu: não guarda nada",
    "channels.outbound.deliveries.route.deadline_days": "prazo de uma entrega: não guarda nada",
    "channels.routes.to.join.window_days": "até quando um email novo se junta ao mesmo caso: não guarda nada",
    "ingest.alerts.aging_hours": "quando um pedido conta como parado: não apaga nada",
    "ingest.alerts.email_interval_hours": "de quanto em quanto tempo sai o aviso: não guarda nada",
    "ingest.sources.lookback_hours": "quanto para trás se lê a caixa na primeira vez: não guarda nada",
    "intake.definitions.access.link_valid_days": "validade da ligação enviada: não apaga o processo",
    "intake.definitions.communications.reminder_days": "quando sai o lembrete: não guarda nada",
    "compliance.high_risk.log_retention_days": "registos do alto risco: vale o mínimo do AI Act, com campo no passo das obrigações",
    "compliance.retention.conversations_anonymous_days": "conversas: vale o prazo do produto, dito no passo «Conservação» da Conformidade",
    "compliance.retention.conversations_authenticated_days": "conversas: vale o prazo do produto, dito no passo «Conservação» da Conformidade",
    "compliance.retention.conversations_anonymous_never": "conversas: a escolha de não apagar, ao lado do prazo",
    "compliance.retention.conversations_authenticated_never": "conversas: a escolha de não apagar, ao lado do prazo",
    "compliance.retention.redact_on_expiry": "conversas: o que se faz no fim do prazo, ao lado dele",
    "compliance.retention.internal_audit_days": "registo de trabalho dos colaboradores: o prazo segue o tipo de entidade, que tem o seu passo",
    "frontend.anonymousDataRetentionDays": "o que o site guarda no navegador do visitante; segue o prazo das conversas",
    "frontend.shareDefaultExpiryDays": "validade de uma ligação de partilha: não apaga a conversa",
    "frontend.shareExpiryOptionsDays": "validade de uma ligação de partilha: não apaga a conversa",
    "ingest.sources.resolver.learn_from_operator.ttl_days": "o que se aprende com a equipa vale um ano por omissão; passo avançado da caixa",
    "intake.definitions.access.code_ttl_minutes": "validade do código de acesso: não guarda nada",
    "intake.definitions.uploads.retention": "por omissão os ficheiros carregados apagam-se na entrega; guardá-los é uma escolha do passo do acesso",
    "intake.archival_regime": "regime da entidade: segue o tipo de entidade, que tem o seu passo; sem ele, a fila diz que falta (`archival_regime_off`)",
    "mcp.discovery_cache_ttl_seconds": "cache técnica, sem dados do cliente",
    "query_cache.ttl_seconds": "cache técnica, com validade curta",
    "retrieval.source_url_sas_ttl_days": "validade das ligações aos documentos: não apaga nada",
    "tools.config.analyse_cv.retention_days": "registo da triagem: vale o mínimo do produto (183 dias, até 365), que o passo avançado deixa subir",
    "tools.config.read_attached_document.retention_hours": "durante quanto tempo o assistente lê um anexo: a cópia apaga-se sempre aos 7 dias",
    "tools.config.verify_documents.archival_regime": "regime da entidade: vazio herda o do Intake; está no passo da conservação dos casos",
    "voice.capture_consent.retention_ack": "confirmação do prazo das gravações, no passo da gravação de chamadas",
    "voice.recording.retention_days": "gravações de chamadas: desligadas por omissão, com prazo do produto",
    "voice.transcription.retention_days": "transcrições de chamadas: prazo do produto, no passo delas",
}


def _paths() -> set:
    """Todas as folhas do perfil, também as de cada item de um mapa (uma fila, uma caixa, um questionário)."""
    out = {*exposure.leaf_paths(), *exposure.open_map_paths(), *exposure.tool_config_shapes(), *side_shape_leaves()}
    for g in mg.loaded_guides():
        if g["scope"] == "map":
            model = mg._item_model(g["item_model"])
            root = tuple(g["root"].split("."))
            out |= set(exposure._walk_json_schema(model.model_json_schema(by_alias=True), root)[3])
            out |= {f"{g['root']}.{name}" for name in mg._item_fields(g["item_model"])}
    return out


def _asked(guides) -> set:
    """O que um passo essencial pede. Um passo em que a omissão chega sempre (`default_ok`) não pede nada."""
    out = set()
    for g in guides:
        prefix = f"{g['root']}." if g["scope"] == "map" else ""
        for s in g["steps"]:
            rule = s.get("done") or {}
            if s["level"] == "essential" and rule and not rule.get("default_ok"):
                out |= {prefix + f for f in s["essential"]}
    return out


def _not_asked(paths, guides) -> set:
    asked = _asked(guides)
    return {p for p in paths if RETENTION.search(p) and not any(p == a or p.startswith(a + ".") for a in asked)}


def test_todo_o_campo_de_prazo_tem_um_passo_que_o_pede_ou_uma_razao():
    found = _not_asked(_paths(), mg.loaded_guides())
    assert found - set(NOT_ASKED) == set(), "campo de prazo ou conservação sem passo essencial que o peça: criar o passo, ou escrever a razão em NOT_ASKED"
    assert set(NOT_ASKED) - found == set(), "razão a mais em NOT_ASKED: o campo já não existe ou já tem um passo que o pede"
    assert all(len(why) > 20 for why in NOT_ASKED.values())


@pytest.mark.parametrize("path", ["reviewQueues.expiry.months", "reviewQueues.conservation.years", "intake.definitions.retention.years",
                                  "tools.config.verify_documents.retention_months", "tools.config.record_contact_details.retention_days"])
def test_os_prazos_do_cliente_sao_vistos_e_pedidos(path):
    """O teste vê mesmo os campos dentro de cada item, e estes têm quem os peça."""
    assert path in _paths() and RETENTION.search(path) and path not in _not_asked(_paths(), mg.loaded_guides())


def test_um_campo_novo_sem_passo_parte_a_suite():
    """O que aconteceu com o prazo dos pedidos: existia, num passo opcional."""
    guides = mg.list_guides()
    step = next(s for g in guides if g["module"] == "review_queues" for s in g["steps"] if s["key"] == "retention")
    step["level"] = "optional"
    assert {"reviewQueues.expiry.months", "reviewQueues.conservation.years"} <= _not_asked(_paths(), guides)
    assert _not_asked({"surveys.answers_retention_days"}, mg.loaded_guides()) == {"surveys.answers_retention_days"}
