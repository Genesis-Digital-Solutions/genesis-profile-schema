"""
module_progress — O QUE FALTA CONFIGURAR (v0.1.236, 27 Dez 2026; F6a do «Novo cliente»).

O ÚNICO sítio que decide se um passo de um percurso está feito e se uma ligação entre módulos está ligada. Servia-se
antes de três cópias (o editor do Studio, o agente do Studio e o `done_if` do percurso), que já não diziam o mesmo. A
regra de cada passo está no JSON do percurso (`done`, ver `guide_done.py`); aqui vive quem a aplica.

    from genesis_profile_schema.module_progress import Front, evaluate_module, evaluate_profile, summary
    evaluate_module("auth", perfil)
    evaluate_profile(efetivo, front=Front("campanhas", separate=False, base=principal))

QUATRO ESTADOS (`model.py`): feito, por fazer, precisa de decisão e não se confirma daqui. «Vale a omissão» e «faz-se no
principal» são notas, nunca faltas. O perfil é sempre o EFETIVO da frente: quem chama funde a camada de uma Partilhada.

FACTOS DE FORA (`facts`), todos opcionais — sem eles a resposta é «não se confirma daqui», nunca verde:
  • `<módulo>.<passo>` → True/False, para os passos que o perfil não guarda (`outside`: a ligação do ERP, as pessoas da
    equipa…); num módulo de mapa, `<módulo>.<passo>:<item>`;
  • `mcp_chat_login` → "yes" | "no" | "unknown"; `widget_env_mode` → "jwks" quando o servidor valida pela chave do site;
  • `server_auth_mode` → o `AUTH_MODE` do servidor ("" = não definido), para um perfil sem o modo do login escrito;
  • `server_index` → True/False: o servidor tem um índice de pesquisa definido, que vale quando o perfil não escreve nenhum;
  • `voice.route` → True: uma pessoa confirmou a rota do telefone (sem ele o passo fica feito com `number_not_seen`);
  • `docver_matrix_pending` → quantos tipos de pedido têm decisões da matriz por tomar.

SEGURANÇA: só lê, não faz pedidos e não devolve valores do perfil (nem o nome de um segredo): só estados, códigos,
caminhos e chaves. O genai-core não lê este módulo.
"""

from __future__ import annotations

from .evaluate import evaluate_module, evaluate_profile, missing_links, missing_steps, profile_cases, summary, unsure_links
from .links import LINK_STATES
from .model import (DECIDE, DONE, MISSING_STATES, NOTE_DEFAULT, NOTE_FOLLOWS, NOTE_MAIN, NOTES, STATES, TODO, UNKNOWN,
                    Front)

__all__ = ["DECIDE", "DONE", "Front", "LINK_STATES", "MISSING_STATES", "NOTES", "NOTE_DEFAULT", "NOTE_FOLLOWS", "NOTE_MAIN",
           "STATES", "TODO", "UNKNOWN", "evaluate_module", "evaluate_profile", "missing_links", "missing_steps",
           "profile_cases", "summary", "unsure_links"]
