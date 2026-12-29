"""Um campo novo do perfil não fica esquecido (v0.1.244). «O que falta», o agente e a vista guiada só sabem do que está num passo de um percurso
(`module_guides`): um campo que nenhum passo diga existe sem que ninguém o veja. Aqui, cada campo está num passo ou em `WITHOUT_STEP`, com a
razão. Uma razão que já não serve também parte a suite.

Um passo pode dizer um bloco inteiro (`reviewQueues.sla`): o que já lá está vive em `fixtures/step_blocks.json`, e um campo novo dentro dele também
parte a suite, para se confirmar que o passo ainda o explica. Para o aceitar, junta-se à lista do bloco.

O teste não decide se um passo é essencial: isso continua a ser de quem desenha. Obriga a decidi-lo. Não vê os campos sem modelo: as ferramentas
sem `tools.config` tipado e as chaves livres de um mapa (`pricing.models.<modelo>`)."""
import json
from pathlib import Path

import pytest

from genesis_profile_schema import module_guides as mg
from test_retention_fields_are_asked import _paths

#: Os campos que nenhum passo diz, com a razão. Uma linha por campo: um campo novo no mesmo bloco não fica dispensado por arrasto.
_CONTACT = "channels.outbound.contact."
WITHOUT_STEP = {
    "agentic.user_mandates.categories.action_labels.action": "a ação a que se dá um nome: o editor junta-a ao nome, que está no passo das autorizações",
    "audio.max_duration_min": "descontinuado: fica por causa dos perfis já gravados, e não se mostra",
    "calendar.holidays": "do cliente inteiro e não de uma fila: preenche-se no separador Filas; por omissão valem os feriados nacionais",
    "calendar.national": "do cliente inteiro e não de uma fila: preenche-se no separador Filas; por omissão valem os feriados nacionais",
    "calendar.weekend": "do cliente inteiro e não de uma fila: preenche-se no separador Filas; por omissão, sábado e domingo",
    f"{_CONTACT}templates.approved_at": "escreve-se ao aprovar o modelo, no passo dos textos-modelo",
    f"{_CONTACT}templates.approved_by": "escreve-se ao aprovar o modelo, no passo dos textos-modelo",
    f"{_CONTACT}templates.client_ref": "a referência da aprovação do cliente: pede-se ao aprovar o modelo, no passo dos textos-modelo",
    f"{_CONTACT}templates.digest": "a impressão do texto aprovado: calcula-se ao aprovar",
    "compliance.classification.classified_at": "escreve-se ao gravar a classificação",
    "compliance.classification.classified_by": "escreve-se ao gravar a classificação",
    "contacts.attribute_paths": "atributos a mais na ficha do contacto: sem eles a ficha funciona",
    "frontend.features.enableSourcePreview": "segue o `sourceClickAction`, que está no passo das funcionalidades",
    "identity.default_language": "descontinuado: fica por causa dos perfis já gravados, e não se mostra",
    "identity.logo_url": "o logótipo do site escolhe-se na Marca (`frontend.branding`)",
    "ingest.alerts.aging_hours": "de todas as caixas e não de uma: os avisos vêm desligados e ligam-se no separador Ingestão",
    "ingest.alerts.email": "de todas as caixas e não de uma: os avisos vêm desligados e ligam-se no separador Ingestão",
    "ingest.alerts.email_interval_hours": "de todas as caixas e não de uma: os avisos vêm desligados e ligam-se no separador Ingestão",
    "ingest.alerts.enabled": "de todas as caixas e não de uma: os avisos vêm desligados e ligam-se no separador Ingestão",
    "ingest.internal_domains": "de todas as caixas e não de uma: os domínios do cliente, no separador Ingestão; vazio = nenhum",
    "intake.archival_regime": "da entidade e não de um questionário: a fila diz quando falta (`archival_regime_off`)",
    "mcp.servers.auth.client_secret": "um segredo nunca se escreve no perfil: o passo da autenticação pede o nome dele",
    "mcp.servers.auth.token": "um segredo nunca se escreve no perfil: o passo da autenticação pede o nome dele",
    "multiProfile.invalidSlugBehavior": "tem um só valor possível: não há nada a escolher",
    "pricing.currency": "preços próprios de um cliente: vazio = a tabela do produto, que é o normal",
    "pricing.image_models": "preços próprios de um cliente: vazio = a tabela do produto, que é o normal",
    "pricing.models": "preços próprios de um cliente: vazio = a tabela do produto, que é o normal",
    "pricing.usd_to_eur": "preços próprios de um cliente: vazio = o câmbio do produto, que é o normal",
    "query_cache.index_version": "muda-se para esvaziar a cache das perguntas: é manutenção, não configuração",
    "retrieval.min_score": "descontinuado: ninguém o lê, e fica por causa dos perfis já gravados",
    "tools.config": "o mapa das ferramentas: cada uma tem os seus campos, vistos um a um",
    "tools.config.workspace.chat_doc_verification": "decisão de acesso a dados, desligada por omissão, com interruptor próprio no separador Verificação Documental",
    "voice.recording.channels": "a gravação das chamadas em áudio não se liga no Studio",
    "voice.recording.enabled": "a gravação das chamadas em áudio não se liga no Studio",
    "voice.recording.retention_days": "a gravação das chamadas em áudio não se liga no Studio",
    "voice.transcription.model": "descontinuado: ninguém o lê, e fica por causa dos perfis já gravados",
    "voices.by_locale": "as vozes que vêm de origem servem; a do site e a do telefone têm o seu passo",
    "voices.max_tts_chars": "limite técnico da leitura em voz alta, com o valor do produto",
    "voices.phonetic_map": "a pronúncia de palavras próprias; a do site está no passo da voz do site (`frontend.ttsPhoneticMap`)",
}


def _in_steps(guides) -> set:
    out = set()
    for g in guides:
        prefix = f"{g['root']}." if g["scope"] == "map" else ""
        out |= {prefix + f for s in g["steps"] for part in ("essential", "advanced") for f in s[part]}
    return out


def _forgotten(paths, guides) -> set:
    said, maps = _in_steps(guides), {g["root"] for g in guides if g["scope"] == "map"}
    return {p for p in paths if p not in maps and not any(p == s or p.startswith(s + ".") for s in said)}


def _blocks(paths, guides) -> dict:
    """`{bloco dito por inteiro num passo: os campos que tem lá dentro}`."""
    out: dict = {}
    for s in _in_steps(guides):
        inside = sorted(p[len(s) + 1:] for p in paths if p.startswith(s + "."))
        if inside:
            out[s] = inside
    return out


BLOCKS = json.loads((Path(__file__).parent / "fixtures" / "step_blocks.json").read_text(encoding="utf-8"))


def test_um_campo_novo_dentro_de_um_bloco_tambem_se_decide():
    now = _blocks(_paths(), mg.loaded_guides())
    new = {f"{b}.{f}" for b, fields in now.items() for f in set(fields) - set(BLOCKS.get(b, ()))}
    gone = {f"{b}.{f}" for b, fields in BLOCKS.items() for f in set(fields) - set(now.get(b, ()))}
    assert new == set(), "campo novo num bloco: confirmar que o passo dele o explica (texto, essencial ou não) e juntá-lo a tests/fixtures/step_blocks.json"
    assert gone == set(), "tirar de tests/fixtures/step_blocks.json: o campo ou o bloco já não existe"


def test_todo_o_campo_esta_num_passo_ou_tem_uma_razao():
    found = _forgotten(_paths(), mg.loaded_guides())
    assert found - set(WITHOUT_STEP) == set(), ("campo que nenhum passo diz: juntá-lo a um passo do percurso (essencial, se o cliente não funciona sem "
                                                "ele), ou escrever a razão em WITHOUT_STEP")
    assert set(WITHOUT_STEP) - found == set(), "razão a mais em WITHOUT_STEP: o campo já não existe ou já está num passo"
    assert all(len(why) > 25 for why in WITHOUT_STEP.values())


@pytest.mark.parametrize("path", ["novidade.enabled", "calendar.novo", "reviewQueues_novo", "tools.config.workspace.novo", "voice.novo.enabled"])
def test_um_campo_novo_parte_a_suite(path):
    """Também dentro de um bloco que já tem campos dispensados."""
    assert _forgotten({path}, mg.loaded_guides()) == {path} and path not in WITHOUT_STEP


def test_um_passo_que_desaparece_deixa_os_campos_a_vista():
    guides = mg.list_guides()
    for g in guides:
        g["steps"] = [s for s in g["steps"] if (g["module"], s["key"]) != ("channels", "contact_teams")]
    assert {f"{_CONTACT}teams.enabled", f"{_CONTACT}teams.instruction.reference"} <= _forgotten(_paths(), guides)
