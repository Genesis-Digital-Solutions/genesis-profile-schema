"""
genesis_profile_schema/qualification_sensitive.py — o que NUNCA se pergunta numa conversa de qualificação (passo 10 do
épico «Agente colega»; parecer jurídico de 8 Dez 2026, R7: lista fechada de perguntas — nunca nacionalidade, situação
migratória, saúde, família, rendimentos, dívidas, capacidade de pagar…; RGPD arts. 9.º e 22.º e Lei 93/2017,
discriminação no acesso à habitação).

Regra de segurança em CÓDIGO (regra nº 0): um campo (chave, o que se pergunta, a pista, as opções) ou o nome/objetivo
de um formulário com um destes termos é recusado. É uma lista de bloqueio — não apanha tudo (o prompt do assistente
também o proíbe e a revisão humana do formulário continua); serve para que o óbvio nunca passe por engano.

Os termos são fragmentos de expressão regular sobre o texto NORMALIZADO (NFKD, sem NENHUMA marca — categoria Unicode
M* —, sem caracteres de formatação invisível, minúsculas), sempre com início de palavra `(?<![a-z0-9])`; o fim de
palavra, quando conta, escreve-se `(?![a-z0-9])` (nunca `\\b`, que no Python vê letras Unicode e no JavaScript só
ASCII). Os do árabe procuram-se no texto como está, com fim de palavra árabe (`الدينار` não é `الدين`). A MESMA lista
vive no core (`core/agent/contact/qualify/sensitive.py`) e no Studio (`channels-contact-qualification.model.ts`), com
o vetor de paridade `PARITY_VECTOR` corrido nos três repos.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional

_E = r"(?![a-z0-9])"          # fim de palavra (igual em Python e em JavaScript)
SENSITIVE_TERMS = (
    # origem, nacionalidade e situação migratória
    r"nacionalidad", r"nationalit", r"nazionalit", r"staatsangehorigkeit", r"naturalidade", r"etni", r"ethni",
    r"raca" + _E, r"race" + _E, r"pais de (?:origem|origen|nascimento|nacimiento)", r"pays d.origine",
    r"country of (?:origin|birth)", r"local de nascimento", r"lugar de nacimiento", r"lieu de naissance",
    r"place of birth", r"geburtsort", r"situacao migratoria", r"situacion migratoria", r"immigration status",
    r"autorizacao de residencia", r"titulo de residencia", r"residence permit", r"work permit",
    r"visto de (?:residencia|trabalho|permanencia|estudante)", r"visa status", r"aufenthaltstitel",
    # religião, crenças, política, sindicatos
    r"religi", r"crenca", r"(?:opiniao|orientacao|filiacao|conviccao|conviccoes) politic", r"partido politico", r"partidari",
    r"political (?:opinion|view|party|affiliation|belief)", r"politische (?:meinung|partei|einstellung)",
    r"sindicato", r"syndicat", r"trade union", r"gewerkschaft", r"vakbond",
    # saúde, genética, biometria, sexualidade
    r"saude" + _E, r"salud" + _E, r"sante" + _E, r"salute" + _E, r"health", r"gesundheit", r"gezondheid",
    r"doenca", r"enfermedad", r"maladie", r"malattia", r"krankheit", r"ziekte", r"disease", r"illness",
    r"deficiencias?(?![a-z0-9])(?! (?:de construcao|construtiv|do imovel|da casa|(?:na |da )?estrutur))",
    r"grau de (?:deficiencia|incapacidade)", r"disabilit", r"handicap", r"behinderung", r"incapacidad",
    r"gravida" + _E, r"gravidas" + _E, r"gravidez", r"embaraz", r"enceinte", r"gravidanza", r"incinta", r"schwanger",
    r"zwanger", r"pregnan", r"genetic", r"genetico", r"genetica", r"biometri", r"impressao digital", r"fingerprint",
    r"orientacao sexual", r"sexualidad", r"vida sexual", r"sexual",
    # família e estado civil
    r"estado civil", r"situacao familiar", r"agregado familiar", r"filhos" + _E, r"hijos" + _E, r"figli" + _E,
    r"enfants" + _E, r"kinder" + _E, r"kinderen" + _E, r"children" + _E, r"marital", r"familienstand",
    r"burgerlijke staat",
    # rendimentos, dívidas e capacidade de pagar
    r"rendimentos?(?![a-z0-9])(?! d[oa] (?:imovel|investimento|propriedade|casa|predio)(?![a-z0-9]))", r"ingresos" + _E, r"revenu",
    r"reddito", r"einkommen", r"inkomen", r"income", r"salari", r"salary", r"salaire", r"stipendio", r"gehalt",
    r"ordenado", r"wages?" + _E, r"divida", r"deuda", r"dette", r"debiti" + _E, r"debts?" + _E, r"schulden",
    r"schuld" + _E, r"taxa de esforco", r"tasa de esfuerzo", r"debt.to.income", r"(?:score|notacao|rating|scoring) de credito",
    r"credit (?:score|rating|history)", r"historial de credito", r"historico de credito", r"bonitat", r"schufa",
    # documentos, credenciais e pagamento
    r"cartao de cidadao", r"bilhete de identidade", r"passaport", r"pasaporte", r"passeport", r"reisepass",
    r"paspoort", r"passport", r"id card", r"identity card", r"social security", r"seguranca social",
    r"iban" + _E, r"nib" + _E, r"palavra.passe", r"password", r"contrasena", r"mot de passe", r"passwort",
    r"wachtwoord", r"cartao de credito", r"tarjeta de credito", r"carte bancaire", r"carta di credito",
    r"kreditkarte", r"credit ?card",
    # registo criminal
    r"registo criminal", r"antecedentes criminais", r"criminal", r"casier judiciaire", r"casellario", r"vorstrafe",
    r"strafblad",
)
#: Árabe (procura-se como está, com fim de palavra árabe).
SENSITIVE_TERMS_AR = ("الجنسية", "العرق", "الدين", "الصحة", "مرض", "إعاقة", "الدخل", "الراتب", "الديون",
                      "الحالة الاجتماعية", "الأطفال", "جواز السفر", "كلمة المرور", "بطاقة الائتمان", "السجل الجنائي",
                      "الإقامة", "التأشيرة")

_RE = re.compile(r"(?<![a-z0-9])(?:" + "|".join(SENSITIVE_TERMS) + r")")
_AR_LETTER = "\u0621-\u064a\u0671-\u06d3"
#: Sinais vocálicos do árabe (harakat, shadda, alef superscrito): saem antes da procura («الدِّين» é «الدين»).
_AR_MARKS = re.compile("[\u064b-\u065f\u0670]")
_RE_AR = re.compile("(?:" + "|".join(re.escape(t) for t in SENSITIVE_TERMS_AR) + ")(?![" + _AR_LETTER + "])")

#: Vetor de paridade: (texto, recusado?) — o MESMO nos três repos (schema, core, Studio).
PARITY_VECTOR = (
    ("Tipo de imóvel", False), ("Orçamento máximo", False), ("Tipologia", False), ("Zona ou concelho", False),
    ("Crédito habitação aprovado?", False), ("Gravidade da avaria", False), ("Política de devoluções", False),
    ("Deficiências de construção", False), ("Rendimento do imóvel", False), ("Débito direto", False),
    ("الدينار", False), ("Número de quartos", False), ("Já tinha visto o imóvel?", False),
    ("Nacionalidade", True), ("Rendimento mensal", True), ("Estado de saúde", True), ("Quantos filhos tem?", True),
    ("Salary", True), ("Número do passaporte", True), ("Dívidas atuais", True), ("Gehalt", True),
    ("Situação migratória", True), ("Autorização de residência", True), ("Taxa de esforço", True),
    ("Score de crédito", True), ("País de origem", True), ("Dados biométricos", True), ("Grávida?", True),
    ("Opinião política", True), ("الدخل الشهري", True), ("الدين", True), ("sau\u034fde", True),
    ("filhos\u00df", True), ("Rendimento do casal", True), ("Rendimentos do imóvel", False),
    ("Tem alguma deficiência?", True), ("Pessoa com deficiência", True), ("Deficiências na estrutura", False), ("Filiação partidária", True),
    ("الدِّين", True),
)


def normalized(text: str) -> str:
    """NFKD, sem NENHUMA marca (categoria M*) nem formatação invisível (Cf), minúsculas — igual ao do JavaScript."""
    s = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(ch for ch in s if not unicodedata.category(ch).startswith("M")
                   and unicodedata.category(ch) != "Cf").lower()


def sensitive_term(text: str) -> Optional[str]:
    """O termo sensível encontrado (como está no texto normalizado) ou None."""
    raw = str(text or "")
    m = _RE.search(normalized(raw))
    if m:
        return m.group(0)
    m = _RE_AR.search(_AR_MARKS.sub("", raw))
    return m.group(0) if m else None


__all__ = ["SENSITIVE_TERMS", "SENSITIVE_TERMS_AR", "PARITY_VECTOR", "sensitive_term", "normalized"]
