"""
genesis_profile_schema/shared_cases — os casos que o core e «O que falta» têm de responder da mesma maneira (v0.1.244).

O `module_progress` repete regras que vivem no core: que login vale, por onde entram os emails, que fila os recebe, durante quanto tempo se
guardam os pedidos. Se uma mudar só de um lado, a página, o agente e os Fluxos passam a dizer uma coisa que o core não faz, sem erro nenhum. Estes
casos vão NO PACOTE: o schema corre-os contra o `module_progress` e o core contra as funções dele (`tests/test_schema_shared_cases.py`),
com a versão que o pin instala. Mudar a regra num lado parte a suite até o caso e o outro lado mudarem também.

`MIRRORS` diz que regras do core o `module_progress` repete e que casos as prendem; uma nova sem entrada parte a suite do schema.
"""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from typing import Any, Dict

#: `ficheiro:nome` (função ou constante) do `module_progress` → a secção dos casos, ou «sem casos: <razão>».
MIRRORS: Dict[str, str] = {
    "__init__.py:<module>": "sem casos: só diz que o core não lê este módulo",
    "cases.py:_MAX_LABELS": "source_queues",
    "cases.py:queues_of_source": "source_queues",
    "cases.py:source_on": "sem casos: a leitura de `enabled` é uma linha igual nos dois lados",
    "cases.py:source_queue": "source_queues",
    "links.py:_OFF_UNLESS_ENABLED": "sem casos: é a leitura direta de um interruptor (`enabled` igual a `true`), sem conta nenhuma",
    "links.py:_queue_voice": "sem casos: o telefone correr sempre no principal é do desenho, não uma conta",
    "links.py:_team_only": "login_mode",
    "links.py:rule_in_front": "rule_fronts",
    "login.py:<module>": "login",
    "login.py:_WIDGET_SECRET": "widget_secret",
    "login.py:_env_may_serve": "server_login",
    "login.py:_usable": "login",
    "login.py:_without_apps": "login",
    "login.py:effective_mode": "login_mode",
    "login.py:login_problem": "login",
    "login.py:login_state": "login",
    "mailboxes.py:<module>": "routes",
    "mailboxes.py:_FRONT": "served",
    "mailboxes.py:_entries": "routes",
    "mailboxes.py:_front_known": "served",
    "mailboxes.py:on_ingest_channels": "ingest_channels",
    "model.py:Front": "sem casos: a pesquisa que o core tira a uma Separada vem da vista efetiva que o Studio calcula",
    "checks/assistant.py:_EMAIL": "rights_channel",
    "checks/assistant.py:_own_app": "login",
    "checks/assistant.py:auth_step_up": "sem casos: junta o modo e a app do site, que têm os seus (`login_mode` e `login`)",
    "checks/assistant.py:auth_widget": "sem casos: o que o servidor valida chega como facto, lido do cliente",
    "checks/assistant.py:compliance_data_subject": "rights_contact",
    "checks/assistant.py:retrieval_indexes": "separate_front",
    "checks/connections.py:_address": "server_scheme",
    "checks/connections.py:_from_main": "separate_front",
    "checks/connections.py:_path": "server_address",
    "checks/connections.py:_target": "server_address",
    "checks/connections.py:mcp_server_enable": "sem casos: chega como facto, calculado no Studio (`agent/mcp_chat_login.py`) por uma cópia da regra que o core não testa",
    "checks/documents.py:_key": "person_name",
    "checks/documents.py:audio_legal_model": "sem casos: os órgãos vêm da `minutes_library` deste pacote, que o core também usa",
    "checks/documents.py:cv_notices": "candidate_contact",
    "checks/documents.py:docver_matrix": "sem casos: as células por decidir chegam como facto, contadas fora do perfil",
    "checks/documents.py:has_chair": "who_presides",
    "checks/requests.py:_NEUTRAL": "email_data",
    "checks/requests.py:_captures": "capture",
    "checks/requests.py:_case_queue": "case_queue",
    "checks/requests.py:ingest_connection": "mailbox_reading",
    "checks/requests.py:ingest_extraction": "email_data",
    "checks/requests.py:ingest_mailbox": "served",
    "checks/requests.py:intake_retention": "sem casos: um questionário sem prazo não se grava, pela validação deste pacote",
    "checks/requests.py:queue_erp": "erp_writes",
    "checks/requests.py:queue_retention": "kept_requests",
    "checks/requests.py:surveys_conditions": "sem casos: a regra é a `surveys.py` deste pacote, que o core também usa",
    "checks/requests.py:surveys_questions": "sem casos: a regra é a `surveys.py` deste pacote, que o core também usa",
}


@lru_cache(maxsize=1)
def _text() -> str:
    return resources.files(__name__).joinpath("cases.json").read_text(encoding="utf-8")


def load() -> Dict[str, Any]:
    """Os casos por secção. Uma cópia nova de cada vez: um teste que a mude não estraga o seguinte."""
    return json.loads(_text())


__all__ = ["MIRRORS", "load"]
