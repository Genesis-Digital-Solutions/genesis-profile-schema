"""
genesis_profile_schema/queue_questionnaire.py — uma fila que recebe um pedido quando alguém responde a um questionário do Intake
(`reviewQueues.<fila>.onQuestionnaire`, v0.1.242, módulo de fluxos, contrato 520; parecer de 28 Dez 2026, O1 a O11).

O questionário continua a avaliar-se só na Área da equipa; o pedido é o que vem a seguir. Leva a referência do processo, a data da entrega, o
resultado (quando já há) e as respostas que o cliente escolheu, uma a uma. Escolher uma resposta é dizer que ela é comum: o que não se
escolhe não passa, e nada se adivinha. Nunca passam ficheiros, pontuações, alertas nem a fundamentação.

  definition   a chave do questionário (`intake.definitions`, do perfil principal)
  when         `submitted` = com a entrega, por avaliar; `decided` = depois de a equipa validar
  outcomes     com que resultados se cria (só com `decided`); vazio = nenhum: por criar até se escolher
  answers      {chave da pergunta: chave do campo do pedido}

As regras que cruzam blocos do perfil estão em `problems`, para o core (ao gravar e ao criar) e o Studio (ao gravar e em «O que falta») dizerem
o mesmo.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Literal, Mapping, NamedTuple, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .field_definition import FieldKey as Key

MAX_QUESTIONNAIRES = 10
MAX_ANSWERS = 30
SUBMITTED, DECIDED = "submitted", "decided"
#: Questionários cujas respostas nunca saem deles: a finalidade é exclusiva (KYC) ou só a equipa de análise precisa delas.
REFERENCE_ONLY = frozenset({"appropriateness", "suitability", "onboarding", "conflict_of_interest"})
#: O resultado negativo de uma adesão podia revelar a análise (Lei 83/2017, art. 54.º): só o positivo cria um pedido.
POSITIVE_ONLY = frozenset({"onboarding"})
#: Os campos que o core escreve no pedido. Uma resposta não pode ocupar nenhum.
OWN_FIELDS = ("category", "description", "referencia", "questionario", "entregue_em", "avaliacao", "resultado")
#: Uma tabela fica no questionário (os ficheiros entregues não são respostas: nunca passam).
_NOT_AN_ANSWER = frozenset({"table"})


class QueueQuestionnaire(BaseModel):
    model_config = ConfigDict(extra="forbid")
    definition: Key
    when: Literal["submitted", "decided"] = DECIDED
    outcomes: List[Key] = Field(default_factory=list, max_length=20)
    answers: Dict[Key, Key] = Field(default_factory=dict, max_length=MAX_ANSWERS)

    @model_validator(mode="after")
    def _coherent(self) -> "QueueQuestionnaire":
        if self.when == SUBMITTED and self.outcomes:
            raise ValueError("outcomes só com when 'decided'")
        used = list(self.answers.values())
        if len(set(used)) != len(used):
            raise ValueError("answers: duas perguntas no mesmo campo")
        if set(used) & set(OWN_FIELDS):
            raise ValueError("answers: campo reservado")
        return self


def one_each(value: Optional[List[QueueQuestionnaire]]) -> Optional[List[QueueQuestionnaire]]:
    keys = [x.definition for x in value or []]
    if len(set(keys)) != len(keys):
        raise ValueError("onQuestionnaire: questionário repetido")
    return value


# ── as regras que cruzam blocos ──────────────────────────────────────────────

class Problem(NamedTuple):
    queue: str
    definition: str
    code: str
    detail: str = ""


def _map(v: Any) -> Mapping[str, Any]:
    return v if isinstance(v, Mapping) else {}


def queues_managed(main: Any) -> bool:
    """As filas são geridas pela equipa, com funções? Lê-se sempre do perfil PRINCIPAL, que vale para todas as frentes, e com a Equipa ligada: desligá-la
    deixa `modules.queues` escrito, e aí qualquer operador vê a fila (`core/team/resolve.module_on`)."""
    team = _map(_map(main).get("team"))
    return team.get("enabled") is True and _map(team.get("modules")).get("queues") is True


def entries(queue: Any) -> List[Mapping[str, Any]]:
    """As entradas por questionário de uma fila, como estão no perfil."""
    v = _map(queue).get("onQuestionnaire")
    return [x for x in v if isinstance(x, Mapping) and x.get("definition")] if isinstance(v, list) else []


def outcomes_of(definition: Any) -> Dict[str, str]:
    """{resultado: espécie} que uma avaliação pode dar: os da metodologia, ou os desfechos de um questionário sem regras."""
    d = _map(definition)
    raw = _map(d.get("methodology")).get("outcomes") if d.get("methodology") else _map(d.get("review")).get("outcomes")
    return {str(o["key"]): str(o.get("kind") or "") for o in raw or [] if isinstance(o, Mapping) and o.get("key") and o.get("kind") != "review"}


def _question_problem(question: Optional[Mapping[str, Any]]) -> str:
    if question is None:
        return "question_missing"
    return "question_kind" if question.get("hidden") or str(question.get("type") or "") in _NOT_AN_ANSWER else ""


def problems(queues: Any, definitions: Any, *, team_managed: bool, foreign: bool = False) -> List[Problem]:
    """O que impede cada entrada de funcionar, ou a tornaria ilícita. `queues` = as filas de UMA frente; `definitions` = os questionários do
    perfil principal; `team_managed` = `queues_managed(principal)`; `foreign` = a frente é de OUTRO cliente (ou não se sabe): os questionários do
    principal não são dela."""
    out: List[Problem] = []
    seen: Dict[str, str] = {}
    known = _map(definitions)
    for qid, cfg in _map(queues).items():
        for e in entries(cfg):
            key, answers = str(e["definition"]), _map(e.get("answers"))

            def say(code: str, detail: str = "", qid: str = str(qid), key: str = key) -> None:
                out.append(Problem(qid, key, code, detail))
            if foreign:
                say("other_client")
                continue
            if key in seen:
                say("twice", seen[key])                             # um pedido por processo: uma fila só
                continue
            seen[key] = str(qid)
            d = known.get(key)
            if not isinstance(d, Mapping):
                say("definition_missing")
                continue
            use_case = str(d.get("use_case") or "")
            if answers and use_case in REFERENCE_ONLY:
                say("reference_only", use_case)
            if answers and not team_managed:
                say("team_needed")
            if e.get("when") == SUBMITTED and (d.get("methodology") or use_case in POSITIVE_ONLY):
                say("needs_decision")                               # com regras, só depois da validação final; numa adesão, só com um resultado positivo
            if e.get("when") != SUBMITTED:
                valid, chosen = outcomes_of(d), [str(x) for x in e.get("outcomes") or []]
                if not chosen:
                    say("no_outcome")
                for x in chosen:
                    if x not in valid:
                        say("outcome_missing", x)
                    elif use_case in POSITIVE_ONLY and valid[x] != "positive":
                        say("positive_only", x)
            questions = {str(q.get("key")): q for q in d.get("questions") or [] if isinstance(q, Mapping)}
            fields = {str(f.get("key")) for f in _map(cfg).get("fields") or [] if isinstance(f, Mapping)}
            for q, field in answers.items():
                bad = _question_problem(questions.get(str(q)))
                if bad:
                    say(bad, str(q))
                elif str(field) not in fields:
                    say("field_missing", str(field))
    return out


#: Os que tornam a entrada ilícita ou impossível: gravar recusa-os. Os outros são «por acabar» e dizem-se em «O que falta».
BLOCKING = frozenset({"other_client", "twice", "reference_only", "team_needed", "needs_decision", "positive_only", "question_kind"})


#: Todos os códigos de `problems`.
CODES = ("other_client", "twice", "definition_missing", "reference_only", "team_needed", "needs_decision", "no_outcome", "outcome_missing",
         "positive_only", "question_missing", "question_kind", "field_missing")


def blocking(found: Iterable[Problem]) -> List[Problem]:
    return [p for p in found if p.code in BLOCKING]


__all__ = ["BLOCKING", "CODES", "DECIDED", "MAX_ANSWERS", "MAX_QUESTIONNAIRES", "OWN_FIELDS", "POSITIVE_ONLY", "Problem", "QueueQuestionnaire",
           "REFERENCE_ONLY", "SUBMITTED", "blocking", "entries", "one_each", "outcomes_of", "problems", "queues_managed"]
