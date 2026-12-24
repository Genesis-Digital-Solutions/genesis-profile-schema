"""
genesis_profile_schema/channels_teams.py — `channels.outbound.contact.teams` (v0.1.226, passo 11 do épico «Agente colega»,
23 Dez 2026): o agente das tarefas pergunta ou avisa um COLEGA da equipa por um cartão no Microsoft Teams.

Desligado por omissão. O interruptor só VALE com a instrução documentada do cliente (RGPD, art. 28.º, n.º 3, al. a); parecer
`juridico/pareceres/2026-12-23-agente-cartoes-no-teams.md`, R1): quem a deu, em que função, quando, que versão do texto e,
quando foi a Genesis a registá-la, a referência do documento. Sem ela completa, o save recusa (`teams_problems`, a MESMA
função no core e no Studio) e o core trata o canal como desligado (`teams_on`) — falha fechada, nunca «ligado a meio».

  enabled      o canal nesta frente (o tipo `contact.ask`/`contact.tell` continua a ligar-se em `outbound.kinds`)
  free_text    o colega pode escrever uma resposta livre no cartão (até 300 caracteres). Desligado = só sim/não, opções,
               número e data; uma pergunta de resposta livre segue por email
  instruction  o registo da instrução

O que NÃO vive aqui (é do env do Container App, posto pelo Studio): a app do bot e o tenant. O que o cartão nunca leva
(dados pessoais, temas sensíveis, o que a tarefa leu nos sistemas) decide-o o genai-core em cada envio; não se configura.

O TEXTO da instrução vive aqui, com versão: mudar uma palavra obriga a nova versão (`tests/test_channels_teams.py` prende o
hash), e uma instrução dada sobre uma versão que já não está em `ACCEPTED_VERSIONS` deixa de valer.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import date, timedelta
from typing import Any, Dict, List, Mapping, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr

TEXT_VERSION = "2026-12-24"
#: As versões que ainda valem como instrução (uma mudança material tira daqui a anterior: pede-se outra vez).
ACCEPTED_VERSIONS = (TEXT_VERSION,)

INSTRUCTION_TEXT: Dict[str, str] = {
    "pt": (
        "Ao ligar este canal, o cliente, responsável pelo tratamento, instrui a Genesis a enviar perguntas e avisos do "
        "assistente de IA aos membros da equipa pelo Microsoft Teams.\n"
        "1. Dados tratados: identificadores da conta Microsoft 365, texto do cartão, resposta e data. De quem tem a app "
        "instalada e ainda não está na equipa, a Genesis guarda só o identificador da conta, uma impressão com chave do nome "
        "de utilizador e do email, e a data, apenas para ligar a conta à ficha quando essa pessoa entrar na equipa, sem lhe "
        "enviar mensagens. Estes dados apagam-se nesse momento, quando a app é desinstalada, a pedido, ao desligar o canal ou "
        "ao fim de 12 meses sem novo aviso da Microsoft.\n"
        "2. Onde: o Azure Bot é criado com definição regional na Europa Ocidental. A Microsoft indica que podem existir "
        "transferências limitadas para fora da UE e da EFTA (por exemplo, acesso remoto de suporte, segurança e "
        "identificadores técnicos). Baseiam-se na decisão de adequação UE-EUA e nas cláusulas contratuais-tipo do contrato "
        "da Microsoft.\n"
        "3. Cópias: os cartões ficam no histórico do Teams do cliente, segundo as regras de retenção dele. A Genesis não "
        "controla essas cópias.\n"
        "4. Antes de ligar, o cliente informou a equipa e as pessoas a quem a app é instalada; ouviu o encarregado de proteção de dados, se o tiver; atualizou o "
        "registo de atividades e a avaliação de impacto, ou registou porque não é necessária; e definiu o horário de "
        "contacto.\n"
        "5. Utilização: as respostas não servem para avaliar o desempenho. O canal não se liga em frentes de recursos "
        "humanos, processos disciplinares, denúncias ou saúde.\n"
        "Quem confirma tem poderes para dar esta instrução, que pode ser retirada a qualquer momento."),
    "en": (
        "By turning on this channel, the client, as controller, instructs Genesis to send questions and notices from the AI "
        "assistant to team members through Microsoft Teams.\n"
        "1. Data processed: Microsoft 365 account identifiers, card text, reply and date. For people who have the app installed "
        "but are not yet on the team, Genesis keeps only the account identifier, a keyed hash of the username and email, and the "
        "date, solely to link the account to the team record when that person joins the team, without sending them messages. "
        "This data is deleted at that point, when the app is uninstalled, on request, when the channel is turned off, or after "
        "12 months without a new notice from Microsoft.\n"
        "2. Where: the Azure Bot is created with the West Europe regional setting. Microsoft states that limited transfers "
        "outside the EU and EFTA may take place (for example, remote support access, security and technical identifiers). "
        "They rely on the EU-US adequacy decision and on the standard contractual clauses in Microsoft's agreement.\n"
        "3. Copies: the cards stay in the client's Teams history under the client's retention rules. Genesis does not "
        "control those copies.\n"
        "4. Before turning it on, the client informed the team and the people for whom the app is installed; consulted the data protection officer, if there is one; "
        "updated the record of processing and the impact assessment, or recorded why none is needed; and set the contact "
        "hours.\n"
        "5. Use: replies are not used to assess performance. The channel is not turned on in fronts for human resources, "
        "disciplinary proceedings, whistleblowing or health.\n"
        "The person confirming is entitled to give this instruction, which can be withdrawn at any time."),
}

NAME_MAX = 120
ROLE_MAX = 120
REFERENCE_MAX = 120
#: Tolerância de uma data «hoje» escrita noutro fuso.
FUTURE_TOLERANCE_DAYS = 1

# Códigos estáveis (o Studio e o core traduzem-nos; nunca levam o valor).
INSTRUCTION_MISSING = "teams_instruction_missing"
INSTRUCTION_OUTDATED = "teams_instruction_outdated"
DATE_IN_FUTURE = "teams_instruction_date_in_future"
HOURS_MISSING = "teams_contact_hours_missing"
CODES = (INSTRUCTION_MISSING, INSTRUCTION_OUTDATED, DATE_IN_FUTURE, HOURS_MISSING)

_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)


class TeamsInstruction(BaseModel):
    """A instrução do cliente. Os campos obrigatórios para contar decidem-se em `instruction_complete`."""
    model_config = ConfigDict(extra="forbid")

    given_by: Optional[StrictStr] = Field(default=None, max_length=NAME_MAX)
    role: Optional[StrictStr] = Field(default=None, max_length=ROLE_MAX)
    date: Optional[StrictStr] = Field(default=None, max_length=10, json_schema_extra={"format": "date"})
    text_version: Optional[StrictStr] = Field(default=None, max_length=20)
    #: Onde está o documento ou a mensagem com a instrução (obrigatória: quem grava é a Genesis).
    reference: Optional[StrictStr] = Field(default=None, max_length=REFERENCE_MAX)


class ContactTeams(BaseModel):
    """`channels.outbound.contact.teams` — ver o topo."""
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool = False
    free_text: StrictBool = False
    instruction: Optional[TeamsInstruction] = None


def _text_ok(value: Any, max_len: int) -> bool:
    if not isinstance(value, str) or not value.strip() or len(value) > max_len:
        return False
    return not any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") for c in value)


def _date_of(value: Any) -> Optional[date]:
    if not isinstance(value, str) or not _DATE_RE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def text_sha256(lang: str = "pt") -> str:
    return hashlib.sha256(INSTRUCTION_TEXT[lang].encode("utf-8")).hexdigest()


def instruction_complete(raw: Any) -> bool:
    """Todos os campos preenchidos na forma certa (a versão do texto confere-se à parte)."""
    if not isinstance(raw, Mapping):
        return False
    return (_text_ok(raw.get("given_by"), NAME_MAX) and _text_ok(raw.get("role"), ROLE_MAX)
            and _date_of(raw.get("date")) is not None and _text_ok(raw.get("reference"), REFERENCE_MAX)
            and _text_ok(raw.get("text_version"), 20))


def _contact(profile: Any) -> Mapping[str, Any]:
    node: Any = profile
    for key in ("channels", "outbound", "contact"):
        node = node.get(key) if isinstance(node, Mapping) else None
    return node if isinstance(node, Mapping) else {}


def _teams(profile: Any) -> Mapping[str, Any]:
    t = _contact(profile).get("teams")
    return t if isinstance(t, Mapping) else {}


def teams_problems(profile: Any, today: Optional[str] = None) -> List[Dict[str, str]]:
    """Os problemas de `channels.outbound.contact.teams` de um perfil: `{code, loc}`, nunca o valor. Desligado = nada."""
    t = _teams(profile)
    if t.get("enabled") is not True:
        return []
    base = "channels.outbound.contact"
    out: List[Dict[str, str]] = []
    ins = t.get("instruction")
    if not instruction_complete(ins):
        out.append({"code": INSTRUCTION_MISSING, "loc": f"{base}.teams.instruction"})
    else:
        if ins.get("text_version") not in ACCEPTED_VERSIONS:
            out.append({"code": INSTRUCTION_OUTDATED, "loc": f"{base}.teams.instruction.text_version"})
        limit = _date_of(today)
        if limit is not None and _date_of(ins.get("date")) > limit + timedelta(days=FUTURE_TOLERANCE_DAYS):
            out.append({"code": DATE_IN_FUTURE, "loc": f"{base}.teams.instruction.date"})
    if not isinstance(_contact(profile).get("hours"), Mapping):
        out.append({"code": HOURS_MISSING, "loc": f"{base}.hours"})
    return out


def teams_on(profile: Any) -> bool:
    """O canal VALE nesta frente: ligado E com a instrução completa, na versão atual, e o horário definido."""
    return _teams(profile).get("enabled") is True and not teams_problems(profile)


def free_text_on(profile: Any) -> bool:
    return teams_on(profile) and _teams(profile).get("free_text") is True


__all__ = ["ContactTeams", "TeamsInstruction", "INSTRUCTION_TEXT", "TEXT_VERSION", "ACCEPTED_VERSIONS", "CODES",
           "INSTRUCTION_MISSING", "INSTRUCTION_OUTDATED", "DATE_IN_FUTURE", "HOURS_MISSING", "NAME_MAX", "ROLE_MAX",
           "REFERENCE_MAX", "text_sha256", "instruction_complete", "teams_problems", "teams_on", "free_text_on"]
