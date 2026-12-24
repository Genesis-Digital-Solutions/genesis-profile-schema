"""
genesis_profile_schema/approval_signature.py — `actionRules.signed_approval` e `rules[].approval.signature` (v0.1.229, 24 Dez
2026): quem aprova uma ação do agente confirma-a com a chave de acesso (passkey) dela, sobre o resumo exato do que aprova, e a
Prova da tarefa mostra-o. Parecer `juridico/pareceres/2026-12-24-aprovacao-assinada-com-passkey.md` (C1 a C22).

  mode   off       (o que vale sem o bloco) ninguém confirma com chave; tudo como sempre
         optional  a pessoa pode confirmar com a chave, ou aprovar como até aqui
         required  sem uma confirmação válida a ação não corre. Recusar nunca pede chave

Só se liga com a instrução documentada do cliente (quem, em que função, quando, que versão do texto, onde está). Em
«obrigatório», cada sítio que o pede leva a justificação do cliente. Sem isto o save recusa (`problems`, a MESMA função no
core e no Studio). O core não volta a desligar uma obrigação por falta de papel: num perfil que diga `required` sem
instrução, a ação continua a exigir a confirmação (falha fechada).

Em linguagem jurídica é uma assinatura eletrónica NÃO QUALIFICADA (eIDAS). O produto nunca lhe chama outra coisa
(`FORBIDDEN_CLAIMS`, preso em teste neste repo, no core, no fecore e no Studio).

O TEXTO da instrução vive aqui, com versão, como no `channels_teams.py`: mudar uma palavra obriga a nova versão.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Literal, Mapping, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from genesis_profile_schema.channels_teams import (FUTURE_TOLERANCE_DAYS, TeamsInstruction, _date_of, _text_ok,
                                                   instruction_complete)

MODES: Tuple[str, ...] = ("off", "optional", "required")
OFF, OPTIONAL, REQUIRED = MODES
REASON_MAX = 500

TEXT_VERSION = "2026-12-24"
ACCEPTED_VERSIONS = (TEXT_VERSION,)

INSTRUCTION_TEXT: Dict[str, str] = {
    "pt": (
        "Ao ligar esta opção, o cliente, responsável pelo tratamento, instrui a Genesis a permitir ou a exigir que quem "
        "aprova ações do assistente o confirme com uma chave de acesso (passkey).\n"
        "1. Dados tratados: chave pública, identificador da credencial, nome que a pessoa dá ao aparelho, datas de registo e de "
        "última utilização, e a confirmação de cada aprovação. O PIN, a impressão digital e o rosto são verificados no aparelho "
        "e não chegam à Genesis nem ao cliente. O PIN vale sempre como alternativa.\n"
        "2. Meio: o cliente dá um meio da empresa (computador ou chave de segurança) a cada pessoa que tenha de confirmar. "
        "O telemóvel pessoal só se usa por escolha dela.\n"
        "3. Prazos: uma chave sai quando a pessoa a retira, quando deixa a equipa ou ao fim de 12 meses sem uso. A confirmação "
        "de cada aprovação fica pelo prazo do registo de atividade de quem aprovou.\n"
        "4. Antes de ligar, o cliente informou os trabalhadores e a comissão de trabalhadores, se a houver; registou a ponderação "
        "de interesses, quando é esse o fundamento; atualizou o registo de atividades, o anexo do contrato de subcontratação e a "
        "avaliação de impacto do assistente, ou registou porque não é necessária.\n"
        "5. Utilização: segurança e auditoria das aprovações. Não serve para avaliar o desempenho.\n"
        "6. Valor: é uma assinatura eletrónica não qualificada. Não substitui a assinatura do ato quando a lei a exige.\n"
        "Quem confirma tem poderes para dar esta instrução, que pode ser retirada a qualquer momento."),
    "en": (
        "By turning on this option, the client, as controller, instructs Genesis to allow or require people who approve the "
        "assistant's actions to confirm it with a passkey.\n"
        "1. Data processed: public key, credential identifier, the name the person gives the device, registration and last-use "
        "dates, and the confirmation of each approval. The PIN, fingerprint and face are checked on the device and reach "
        "neither Genesis nor the client. The PIN is always accepted as an alternative.\n"
        "2. Method: the client provides a company method (computer or security key) to each person who has to confirm. A "
        "personal phone is used only if the person chooses to.\n"
        "3. Retention: a passkey is removed when the person removes it, when they leave the team, or after 12 months without "
        "use. The confirmation of each approval is kept for the approver's activity record retention period.\n"
        "4. Before turning it on, the client informed the workers and the works council, if there is one; recorded the balancing "
        "of interests, where that is the legal basis; and updated the record of processing, the annex to the data processing "
        "agreement and the assistant's impact assessment, or recorded why an assessment is not needed.\n"
        "5. Use: security and audit of approvals. It is not used to assess performance.\n"
        "6. Value: it is a non-qualified electronic signature. It does not replace the signature of the act where the law "
        "requires one.\n"
        "The person confirming is entitled to give this instruction, which can be withdrawn at any time."),
}

# Códigos estáveis (o Studio e o core traduzem-nos; nunca levam o valor).
INVALID_MODE = "invalid_signature_mode"
#: A confirmação fica no registo das ações: sem ele não há onde a guardar nem Prova que a mostre, e o core recusa-a.
WITHOUT_LEDGER = "signature_without_ledger"
INSTRUCTION_MISSING = "signature_instruction_missing"
INSTRUCTION_OUTDATED = "signature_instruction_outdated"
INSTRUCTION_IN_FUTURE = "signature_instruction_date_in_future"
#: O cliente deu a instrução para menos do que se está a ligar (ou não diz para quê).
INSTRUCTION_OTHER_MODE = "signature_instruction_other_mode"
REQUIRED_WITHOUT_REASON = "signature_required_without_reason"
#: A camada de uma variante liga a opção e quem confere não trouxe o perfil do principal, de onde ela herda.
LAYER_UNVERIFIED = "signature_layer_unverified"
#: A regra da variante, com o id de uma do principal, deixou cair a confirmação que lá se exige.
WEAKER_THAN_MAIN = "signature_weaker_than_main"
CODES = (INVALID_MODE, WITHOUT_LEDGER, INSTRUCTION_MISSING, INSTRUCTION_OUTDATED, INSTRUCTION_OTHER_MODE, INSTRUCTION_IN_FUTURE,
         REQUIRED_WITHOUT_REASON, LAYER_UNVERIFIED, WEAKER_THAN_MAIN)

#: O que nenhum texto do produto pode dizer desta função (parecer, 2.5; C17). Os testes de cada repo varrem os textos dele com
#: `forbidden_claims`. «Não qualificada» é permitida: é o termo certo. A lista do parecer tem também «anónima» e «sem dados
#: pessoais», ditos da Prova: ficam ao cuidado de quem escreve sobre ela, porque noutras frases são legítimos.
_FORBIDDEN = (
    r"assinaturas? digita(l|is)", r"assinad[oa]s? digitalmente", r"digital signatures?", r"digitally signed",
    r"(?<!não )(?<!não-)assinaturas? (eletrónicas? )?(qualificada|avançada|certificada)s?",
    r"(?<!non-)(?<!not a )(qualified|advanced|certified) (electronic )?signatures?", r"assinaturas? biométricas?",
    r"biometric signatures?", r"cumpre o (regulamento da ia|ai act)", r"complies with the ai act",
    r"valor legal", r"legally binding", r"não repudi", r"non-repudia", r"força probatória plena", r"equivale à assinatura manuscrita",
    r"equivalent to a handwritten", r"prova quem aprovou", r"proves who approved", r"conformes? (com )?(o )?eidas", r"eidas[- ]compliant",
    r"assinado com impressão digital", r"signed with (a |your )?fingerprint",
)
FORBIDDEN_CLAIMS = re.compile("|".join(_FORBIDDEN), re.IGNORECASE)


def forbidden_claims(text: str) -> List[str]:
    return [m.group(0) for m in FORBIDDEN_CLAIMS.finditer(text or "")]


class ApprovalSignatureInstruction(TeamsInstruction):
    """A instrução do cliente: a mesma forma da do Teams (`given_by`, `role`, `date`, `text_version`, `reference`) e o `mode` até
    onde ele a deu. A instrução para «opcional» não serve para passar a «obrigatória»."""
    mode: Optional[Literal["optional", "required"]] = None


class ActionRulesSignedApproval(BaseModel):
    """`actionRules.signed_approval` — ver o topo. Tudo o que falta fica a `null`: na camada de uma variante, `null` herda do
    principal (um `off` ou `false` escrito por omissão tapava o que ele exige)."""
    model_config = ConfigDict(extra="allow")

    #: Ausente = `off`.
    mode: Optional[Literal["off", "optional", "required"]] = None
    #: Porque é que o cliente exige a confirmação em TODAS as aprovações (só com `required` aqui).
    required_reason: Optional[str] = Field(default=None, max_length=REASON_MAX)
    #: Onde a confirmação é obrigatória, recusar chaves que o aparelho diz poderem ser copiadas para outros (sem atestação, é
    #: o que o aparelho declara: não é uma garantia). Ausente = aceita-as.
    refuse_synced: Optional[StrictBool] = None
    instruction: Optional[ApprovalSignatureInstruction] = None


def _value(value: Any) -> str:
    """Um valor desconhecido vale `required`: quem o escreveu queria uma confirmação (falha fechada)."""
    return value if isinstance(value, str) and value in MODES else REQUIRED


def strictest(modes: Iterable[str]) -> str:
    return max(modes, key=MODES.index, default=OFF)


def _rules(block: Mapping[str, Any]) -> List[Mapping[str, Any]]:
    rules = block.get("rules")
    return [r for r in rules if isinstance(r, Mapping)] if isinstance(rules, list) else []


def _rule_value(rule: Mapping[str, Any]) -> Any:
    appr = rule.get("approval")
    return appr.get("signature") if isinstance(appr, Mapping) else None


def _block_mode(block: Mapping[str, Any]) -> str:
    sa = block.get("signed_approval")
    if sa is None:
        return OFF
    if not isinstance(sa, Mapping):
        return REQUIRED
    return OFF if sa.get("mode") is None else _value(sa["mode"])


def rule_signature_mode(block: Any, rule: Any) -> str:
    """O modo de UMA regra: o dela, senão o do bloco. O core usa-o no desempate de duas regras com a mesma força."""
    if not isinstance(block, Mapping):
        return OFF
    value = _rule_value(rule) if isinstance(rule, Mapping) else None
    return _block_mode(block) if value is None else _value(value)


def approval_signature_mode(block: Any, rule_id: str = "") -> str:
    """O modo que vale num pedido de aprovação nascido da regra `rule_id`: o da regra, senão o do bloco, senão `off`. Com o id
    repetido, ou em falta, vale o mais exigente das regras que podem ser essa. Os pedidos que não vêm de uma regra do cliente
    (um pacote de regras, um valor não confiável) seguem o bloco."""
    if not isinstance(block, Mapping):
        return OFF
    same = [rule_signature_mode(block, r) for r in _rules(block) if str(r.get("id") or "") == str(rule_id or "")]
    if rule_id:
        return strictest(same) if same else _block_mode(block)
    return strictest([_block_mode(block), *same])


def refuses_synced(block: Any) -> bool:
    """Um valor que não se percebe recusa: quem o escreveu queria recusar."""
    sa = block.get("signed_approval") if isinstance(block, Mapping) else None
    return isinstance(sa, Mapping) and sa.get("refuse_synced") not in (None, False)


def modes_in_use(block: Any) -> List[str]:
    """Os modos que o bloco pede em algum lado (o dele e os das regras), sem `off`."""
    if not isinstance(block, Mapping):
        return []
    found = {_block_mode(block)} | {rule_signature_mode(block, r) for r in _rules(block)}
    return [m for m in MODES if m != OFF and m in found]


def _touches(block: Mapping[str, Any]) -> bool:
    return block.get("signed_approval") is not None or any(_rule_value(r) is not None for r in _rules(block))


def _merged(base: Any, layer: Mapping[str, Any]) -> Dict[str, Any]:
    """A camada por cima do principal, como o core a funde (`config/variant_overlay.py`): objetos fundem-se, o resto
    substitui, `null` herda."""
    out = dict(base) if isinstance(base, Mapping) else {}
    for k, v in layer.items():
        if v is None:
            continue
        out[k] = _merged(out.get(k), v) if isinstance(v, Mapping) and isinstance(out.get(k), Mapping) else v
    return out


def _shape(block: Mapping[str, Any]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    sa = block.get("signed_approval")
    if sa is not None and (not isinstance(sa, Mapping) or (sa.get("mode") is not None and sa.get("mode") not in MODES)):
        out.append({"rule_id": "", "code": INVALID_MODE})
    for r in _rules(block):
        value, rid = _rule_value(r), str(r.get("id") or "")
        if value is None:
            continue
        if value not in MODES:
            out.append({"rule_id": rid, "code": INVALID_MODE})
        elif value == REQUIRED and not _text_ok(r["approval"].get("signature_reason"), REASON_MAX):
            out.append({"rule_id": rid, "code": REQUIRED_WITHOUT_REASON})
    return out


def problems(profile: Any, *, layer: bool = False, base: Any = None, separate: bool = False,
             today: Optional[str] = None) -> List[Dict[str, str]]:
    """`[{rule_id, code}]`, nunca o valor; `rule_id` vazio = o bloco.

    `layer`: `profile` é a camada de uma variante. Com o perfil do principal em `base` confere-se o que vai mesmo valer: numa
    Partilhada, os dois fundidos; numa Separada (`separate`), só o dela, que nada herda das regras. O registo de ações é sempre
    o do principal. Sem `base`, o que não se consegue confirmar diz-se (`signature_layer_unverified`): nunca passa calado."""
    block = profile.get("actionRules") if isinstance(profile, Mapping) else None
    if not isinstance(block, Mapping):
        return []
    known = isinstance(base, Mapping)
    inherits = layer and known and not separate
    if layer and not _touches(block):
        # A camada não fala disto: vale o que o principal já conferiu, salvo numa regra dela que o tenha deixado cair.
        return _dropped(base.get("actionRules"), _merged(base.get("actionRules"), block)) if inherits else []
    if inherits:
        block = _merged(base.get("actionRules"), block)
    out = _shape(block)
    raw = block.get("signed_approval")
    sa = raw if isinstance(raw, Mapping) else {}
    blind = layer and not known and not separate     # o que falta aqui pode vir do principal
    if inherits:
        out += _dropped(base.get("actionRules"), block)
    if not modes_in_use(block):
        # Mexe na instrução ou na justificação de um modo que só o principal conhece.
        return out + ([{"rule_id": "", "code": LAYER_UNVERIFIED}] if blind and any(v is not None for v in sa.values()) else [])
    reason_missing = sa.get("mode") == REQUIRED and not _text_ok(sa.get("required_reason"), REASON_MAX)
    ins = sa.get("instruction")
    if blind and (reason_missing or not instruction_complete(_ins(ins))):
        return out + [{"rule_id": "", "code": LAYER_UNVERIFIED}]
    if reason_missing:
        out.append({"rule_id": "", "code": REQUIRED_WITHOUT_REASON})
    out += [{"rule_id": "", "code": c} for c in _instruction_codes(ins, strictest(modes_in_use(block)), today)]
    from genesis_profile_schema.action_ledger import is_high_risk, ledger_policy
    if layer and not known:
        if not is_high_risk(profile):
            out.append({"rule_id": "", "code": LAYER_UNVERIFIED})
    elif not ledger_policy(base if layer else profile)["on"] and not is_high_risk(profile):
        out.append({"rule_id": "", "code": WITHOUT_LEDGER})
    return out


def _dropped(main: Any, block: Mapping[str, Any]) -> List[Dict[str, str]]:
    """A lista de regras da camada substitui a do principal: uma regra com o mesmo id, sem dizer nada da confirmação, perdia a
    que lá se exige. Um `off` escrito é uma escolha e passa."""
    if not isinstance(main, Mapping):
        return []
    was = {str(r.get("id")): rule_signature_mode(main, r) for r in _rules(main) if r.get("id") and _rule_value(r) is not None}
    return [{"rule_id": str(r["id"]), "code": WEAKER_THAN_MAIN} for r in _rules(block)
            if str(r.get("id") or "") in was and _rule_value(r) is None
            and MODES.index(rule_signature_mode(block, r)) < MODES.index(was[str(r["id"])])]


def _ins(ins: Any) -> Any:
    """A instrução sem o `mode`, que é só daqui (a completude confere-a a função do Teams)."""
    return {k: v for k, v in ins.items() if k != "mode"} if isinstance(ins, Mapping) else ins


def _instruction_codes(ins: Any, mode: str, today: Optional[str]) -> List[str]:
    if not instruction_complete(_ins(ins)):
        return [INSTRUCTION_MISSING]
    out: List[str] = []
    if ins.get("text_version") not in ACCEPTED_VERSIONS:
        out.append(INSTRUCTION_OUTDATED)
    given = ins.get("mode")
    if given not in (OPTIONAL, REQUIRED) or MODES.index(given) < MODES.index(mode):
        out.append(INSTRUCTION_OTHER_MODE)
    limit = _date_of(today) or datetime.now(timezone.utc).date()
    when = _date_of(ins.get("date"))
    if when is not None and when > limit + timedelta(days=FUTURE_TOLERANCE_DAYS):
        out.append(INSTRUCTION_IN_FUTURE)
    return out


def text_sha256(lang: str = "pt") -> str:
    return hashlib.sha256(INSTRUCTION_TEXT[lang].encode("utf-8")).hexdigest()


__all__ = ["ACCEPTED_VERSIONS", "ActionRulesSignedApproval", "ApprovalSignatureInstruction", "CODES", "INSTRUCTION_TEXT",
           "INSTRUCTION_IN_FUTURE", "INSTRUCTION_MISSING", "INSTRUCTION_OUTDATED", "INVALID_MODE", "MODES", "OFF", "OPTIONAL",
           "REASON_MAX", "REQUIRED", "REQUIRED_WITHOUT_REASON", "TEXT_VERSION", "WEAKER_THAN_MAIN", "WITHOUT_LEDGER",
           "INSTRUCTION_OTHER_MODE",
           "LAYER_UNVERIFIED", "approval_signature_mode", "forbidden_claims", "modes_in_use", "problems", "refuses_synced",
           "rule_signature_mode", "strictest", "text_sha256"]
