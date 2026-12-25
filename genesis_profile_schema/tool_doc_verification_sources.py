"""
genesis_profile_schema/tool_doc_verification_sources.py — `tools.config.verify_documents.coherence.web`: os sites cujas páginas
um caso de coerência documental pode juntar (v0.1.230, 24 Dez 2026; parecer `2026-12-24-coerencia-paginas-de-site`, R1 a R3).

Cada site é um pedido do cliente que a Genesis verificou: sem quem pediu, a data e quem verificou, não entra. Um site de
terceiros leva ainda o fundamento e quem leu os termos dele. Desligado por omissão; ausente = sem sites, como antes.

  * host: só o nome do site («www.exemplo.pt»). Autoriza esse nome e os que estão por baixo dele, por isso recusam-se os que
    abrangem sites de muita gente: `pt`, `gov.pt`, `wordpress.com`;
  * relation: `own` (do cliente) ou `third`. Sem ela vale `third`, que é a regra mais apertada;
  * ai_input_allowed_by/on: a autorização do responsável do site quando o robots.txt dele diz `ai-input=no`. Só num site do cliente.

Ao lado dos sites, dois interruptores (v0.1.231, 25 Dez 2026), cada um no seu bloco para poder crescer sem mudar de sítio:
`coherence.knowledge_base` (juntar documentos da base de conhecimento do assistente) e `coherence.monthly` (voltar a verificar um caso
uma vez por mês). Sem registos a guardar: a base é a da própria frente, e quem liga a verificação de um caso é quem escreve nele.

O genai-core volta a verificar tudo ao ler (`tools/doc_verification/sources/web/sites.py`). A regra «sem prazo de conservação não há
sites» (R5) não está aqui: a camada de uma variante Partilhada herda o prazo do principal e só o core vê os dois juntos.
"""

from __future__ import annotations

import re
from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from .doc_verification_dossier import SafeTerm, SafeText

__all__ = ["CoherenceKnowledgeBase", "CoherenceMonthly", "CoherenceSite", "CoherenceWeb", "MAX_SITES", "site_problem"]

MAX_SITES = 20
_HOST = re.compile(r"(?=.{4,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]")
#: Por baixo de um país, estes nomes são de muita gente («gov.pt», «co.uk»): sozinhos nunca são um site.
_SHARED_SECOND = frozenset("com co org net gov gob gouv govt edu ac nome int publ idn or go ne gv sch mil nhs school police asso".split())
#: Serviços onde cada subdomínio é de uma pessoa ou organização diferente: serve o nome completo, nunca o do serviço.
_HOSTING = frozenset((
    "wordpress.com blogspot.com blogspot.pt blogs.sapo.pt sapo.pt github.io gitlab.io pages.dev workers.dev netlify.app vercel.app web.app "
    "firebaseapp.com herokuapp.com azurewebsites.net azurestaticapps.net azureedge.net azurefd.net trafficmanager.net cloudfront.net appspot.com "
    "wixsite.com wixstudio.com wixstudio.io weebly.com webnode.pt webnode.com jimdofree.com jimdosite.com squarespace.com myshopify.com "
    "sharepoint.com webflow.io notion.site tumblr.com eu.org onrender.com fly.dev surge.sh carrd.co strikingly.com site123.me").split())
#: Nem o nome completo serve: o site de cada um é um caminho («sites.google.com/view/…»), ou o nome é de infraestrutura partilhada.
_NEVER = ("google.com facebook.com instagram.com linkedin.com youtube.com twitter.com x.com tiktok.com github.com medium.com linktr.ee "
          "core.windows.net amazonaws.com azurecontainerapps.io cloudapp.azure.com cloudapp.net run.app ngrok.io ngrok.app ngrok-free.app").split()


#: No Azure o nome leva a região ou um número entre o de cada um e o do serviço («…westeurope.5.azurestaticapps.net»).
_REGIONAL = re.compile(r"(?:[a-z0-9]+\.)?(?:[a-z]+[0-9]?|[0-9]+)\.azurestaticapps\.net|[a-z]+[0-9]?-[0-9]{2}\.azurewebsites\.net")


def site_problem(host: object) -> str:
    """Porque é que este nome não pode ser um site autorizado: `host_invalid`, `host_too_broad`, ou "" quando pode."""
    if not isinstance(host, str) or not _HOST.fullmatch(host):
        return "host_invalid"
    bare = host.removeprefix("www.")
    labels = bare.split(".")
    if (len(labels) == 2 and len(labels[1]) == 2 and labels[0] in _SHARED_SECOND) or bare in _HOSTING or len(labels) == 1 or _REGIONAL.fullmatch(bare) \
            or any(bare == n or bare.endswith(f".{n}") for n in _NEVER) or (labels[0] == "blogspot" and len(labels) <= 3):
        return "host_too_broad"
    return ""


_MESSAGES = {
    "host_invalid": "só o nome do site, em minúsculas, sem «https://» nem caminho (ex.: «www.exemplo.pt»)",
    "host_too_broad": "este nome abrange sites de muitas entidades: indica o nome completo do site",
}


class CoherenceSite(BaseModel):
    """Um site autorizado — ver o docstring do módulo."""
    model_config = ConfigDict(extra="forbid")

    host: str
    relation: Literal["own", "third"] = "third"
    requested_by: SafeTerm                                  # quem pediu, no cliente (o cargo basta)
    requested_on: date
    verified_by: SafeTerm                                   # quem verificou, na Genesis
    request_ref: Optional[SafeText] = None                  # onde ficou o pedido: sugerido, nunca obrigatório
    basis: Optional[Literal["licence", "official_texts", "tdm"]] = None
    terms_read_by: Optional[SafeTerm] = None
    terms_read_on: Optional[date] = None
    ai_input_allowed_by: Optional[SafeTerm] = None
    ai_input_allowed_on: Optional[date] = None

    @field_validator("host")
    @classmethod
    def _host(cls, value: str) -> str:
        problem = site_problem(value)
        if problem:
            raise ValueError(_MESSAGES[problem])
        return value

    @model_validator(mode="after")
    def _grounds(self) -> "CoherenceSite":
        if self.relation == "third" and not (self.basis and self.terms_read_by and self.terms_read_on):
            raise ValueError("um site de terceiros exige o fundamento, quem leu os termos do site e a data")
        if self.relation == "own" and (self.basis or self.terms_read_by or self.terms_read_on):
            raise ValueError("o fundamento e a leitura dos termos são só de um site de terceiros")
        if bool(self.ai_input_allowed_by) != bool(self.ai_input_allowed_on):
            raise ValueError("a autorização para uso por IA leva quem autorizou e a data")
        if self.ai_input_allowed_by and self.relation != "own":
            raise ValueError("a autorização para uso por IA só vale num site do cliente; num de terceiros é a licença")
        return self


class CoherenceWeb(BaseModel):
    """`coherence.web` — ver o docstring do módulo."""
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool = False
    sites: List[CoherenceSite] = Field(default_factory=list, max_length=MAX_SITES)

    @field_validator("sites")
    @classmethod
    def _once(cls, sites: List[CoherenceSite]) -> List[CoherenceSite]:
        """O mesmo site duas vezes, ou um nome por baixo de outro, deixava em aberto de quem é a página e qual dos registos vale."""
        hosts = [s.host.removeprefix("www.") for s in sites]
        if len(set(hosts)) != len(hosts):
            raise ValueError("o mesmo site aparece duas vezes")
        if any(a.host != b.host and a.host.endswith(f".{b.host}") for a in sites for b in sites):
            raise ValueError("um dos sites já está incluído noutro: fica só um dos registos")
        return sites

    @model_validator(mode="after")
    def _on_needs_a_site(self) -> "CoherenceWeb":
        if self.enabled and not self.sites:
            raise ValueError("ligar exige pelo menos um site autorizado")
        return self


class CoherenceKnowledgeBase(BaseModel):
    """`coherence.knowledge_base`: quem escreve num caso pode juntar-lhe documentos da base de conhecimento do assistente. Compara-se o texto
    que está no índice, que é o que o assistente usa."""
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool = False


class CoherenceMonthly(BaseModel):
    """`coherence.monthly`: quem escreve num caso pode ligar nele a verificação mensal das páginas de sites e dos documentos da base."""
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool = False
