"""Testes da camada Vanna sem rede: LLM falso, servidor FastAPI em memória."""

import json
import os
import asyncio
from types import SimpleNamespace

import pytest

pytest.importorskip("vanna")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from vanna.core.llm import LlmMessage, LlmRequest, LlmResponse, LlmService, LlmStreamChunk  # noqa: E402
from vanna.core.tool import ToolCall  # noqa: E402
from vanna.core.user import User  # noqa: E402
from vanna.servers.fastapi import VannaFastAPIServer  # noqa: E402

from gemini_corrigido import GeminiCorrigido  # noqa: E402
from vanna_app import criar_agent  # noqa: E402
from vanna_relatorio import ConsultarRelatorioTool, mascarar  # noqa: E402

RELATORIO = {
    "fonte": "sqlite:///demo.db", "gerado_em": "2026-01-01T00:00:00",
    "colunas": [
        {"tabela": "clientes", "coluna": "cpf", "dado": "CPF", "categoria": "COMUM", "pessoal": True, "confianca": 99.0},
        {"tabela": "funcionarios", "coluna": "cpf", "dado": "CPF", "categoria": "COMUM", "pessoal": True, "confianca": 99.0},
        {"tabela": "produtos", "coluna": "preco", "dado": "VALOR MONETÁRIO", "categoria": "FINANCEIRO", "pessoal": False, "confianca": 85.0},
    ],
}


@pytest.fixture()
def relatorio(tmp_path):
    p = tmp_path / "rel.json"
    p.write_text(json.dumps(RELATORIO, ensure_ascii=False), encoding="utf-8")
    return p


# ---------- GeminiCorrigido ----------
def _chunk(texto=None, chamada=None, fim=None):
    part = SimpleNamespace(text=texto, function_call=chamada)
    cand = SimpleNamespace(content=SimpleNamespace(parts=[part]), finish_reason=fim)
    return SimpleNamespace(candidates=[cand], text=texto)


def _llm_com_chunks(chunks):
    llm = GeminiCorrigido(model="m", api_key="chave-falsa")

    async def stream(**kw):
        async def gen():
            for c in chunks:
                yield c
        return gen()

    llm._client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content_stream=stream)))
    return llm


def _req():
    return LlmRequest(messages=[LlmMessage(role="user", content="oi")],
                      user=User(id="u", username="u", group_memberships=[]))


def _coletar(llm):
    async def run():
        return [c async for c in llm.stream_request(_req())]
    return asyncio.run(run())


def test_tool_call_fora_do_ultimo_chunk_nao_se_perde():
    """O Vanna 2.0.2 original só olhava o último chunk e perdia esta chamada."""
    chamada = SimpleNamespace(name="consultar_relatorio_discovery", args={"tipo_dado": "CPF"})
    saida = _coletar(_llm_com_chunks([
        _chunk(chamada=chamada), _chunk(texto="", fim=SimpleNamespace(name="STOP"))]))
    chamadas = [tc for c in saida if c.tool_calls for tc in c.tool_calls]
    assert [c.name for c in chamadas] == ["consultar_relatorio_discovery"]
    assert chamadas[0].arguments == {"tipo_dado": "CPF"}


def test_texto_e_finish_reason_normalizado():
    saida = _coletar(_llm_com_chunks([_chunk(texto="Olá"), _chunk(texto=" mundo", fim=SimpleNamespace(name="STOP"))]))
    assert "".join(c.content or "" for c in saida) == "Olá mundo"
    assert saida[-1].finish_reason == "stop"


def test_resposta_vazia_explica_o_motivo():
    saida = _coletar(_llm_com_chunks([_chunk(texto=None, fim=SimpleNamespace(name="SAFETY"))]))
    assert any("safety" in (c.content or "") for c in saida)


def test_role_function_vira_user():
    llm = GeminiCorrigido(model="m", api_key="chave-falsa")
    req = LlmRequest(
        messages=[
            LlmMessage(role="user", content="oi"),
            LlmMessage(role="assistant", content="", tool_calls=[ToolCall(id="call_t", name="t", arguments={})]),
            LlmMessage(role="tool", content='{"ok": true}', tool_call_id="call_t"),
        ],
        user=User(id="u", username="u", group_memberships=[]),
    )
    contents, _ = llm._build_payload(req)
    assert [c.role for c in contents] == ["user", "model", "user"]


# ---------- Ferramenta ----------
def test_esquema_da_ferramenta_serve_para_o_gemini(relatorio):
    """Todo parâmetro precisa ter 'type' depois da limpeza do Vanna (senão a API rejeita)."""
    llm = GeminiCorrigido(model="m", api_key="chave-falsa")
    esquema = llm._clean_schema_for_gemini(ConsultarRelatorioTool(relatorio).get_schema().parameters)
    assert esquema["properties"]
    for nome, prop in esquema["properties"].items():
        assert "type" in prop, f"parametro {nome} sem type"


def _executar(tool, **kw):
    from vanna.core.tool import ToolContext
    from vanna.integrations.local.agent_memory import DemoAgentMemory
    ctx = ToolContext(user=User(id="u", username="u", group_memberships=["admin"]),
                      conversation_id="c", request_id="r", agent_memory=DemoAgentMemory())
    return asyncio.run(tool.execute(ctx, tool.get_args_schema()(**kw)))


def test_consulta_por_tipo_de_dado(relatorio):
    r = _executar(ConsultarRelatorioTool(relatorio), tipo_dado="cpf")
    assert r.success and "clientes.cpf" in r.result_for_llm and "funcionarios.cpf" in r.result_for_llm
    assert "preco" not in r.result_for_llm


def test_consulta_sem_filtro_pessoal_e_sem_resultado(relatorio):
    t = ConsultarRelatorioTool(relatorio)
    assert "produtos.preco" in _executar(t, apenas_pessoais=False).result_for_llm
    assert "Nenhuma coluna" in _executar(t, tipo_dado="passaporte").result_for_llm


def test_relatorio_ausente_orienta_o_usuario(tmp_path):
    r = _executar(ConsultarRelatorioTool(tmp_path / "nao_existe.json"))
    assert not r.success and "python main.py" in r.result_for_llm


def test_mascara_pii_digitado_no_chat():
    t = mascarar("meu cpf é 529.982.247-25, email ana@ex.com, tel (14) 99999-1234")
    assert "529.982" not in t and "ana@ex.com" not in t and "99999-1234" not in t
    assert "[CPF]" in t and "[E-MAIL]" in t and "[TELEFONE]" in t


# ---------- Agente ponta a ponta (HTTP) ----------
class LlmRoteirizado(LlmService):
    """Chama a ferramenta e depois responde usando o resultado dela."""

    def __init__(self):
        self.requisicoes = []

    async def send_request(self, request):  # pragma: no cover
        raise NotImplementedError

    async def validate_tools(self, tools):
        return []

    async def stream_request(self, request):
        self.requisicoes.append(request)
        resultado = next((m.content for m in reversed(request.messages) if m.role == "tool"), None)
        if resultado is None:
            yield LlmStreamChunk(tool_calls=[ToolCall(
                id="call_consultar_relatorio_discovery", name="consultar_relatorio_discovery",
                arguments={"tipo_dado": "CPF"})])
        else:
            yield LlmStreamChunk(content="RESPOSTA: " + resultado.splitlines()[-1])
            yield LlmStreamChunk(finish_reason="stop")


def _post(agent, mensagem):
    app = VannaFastAPIServer(agent).create_app()
    r = TestClient(app).post("/api/vanna/v2/chat_poll", json={"message": mensagem})
    assert r.status_code == 200, r.text
    return r.text


def test_agente_chama_a_ferramenta_e_responde(relatorio):
    llm = LlmRoteirizado()
    agent = criar_agent(llm=llm, caminho_relatorio=relatorio)
    corpo = _post(agent, "onde está o CPF?")
    assert "funcionarios.cpf" in corpo
    assert [t.name for t in llm.requisicoes[0].tools] == ["consultar_relatorio_discovery"]  # sem run_sql


def test_agente_nao_envia_pii_digitado_ao_llm(relatorio):
    llm = LlmRoteirizado()
    _post(criar_agent(llm=llm, caminho_relatorio=relatorio), "o cpf 529.982.247-25 está onde?")
    enviado = json.dumps([m.content for r in llm.requisicoes for m in r.messages], ensure_ascii=False)
    assert "529.982.247-25" not in enviado and "[CPF]" in enviado


def test_agente_nao_grava_arquivos_em_disco(relatorio, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    antes = {p.name for p in tmp_path.rglob("*")}
    _post(criar_agent(llm=LlmRoteirizado(), caminho_relatorio=relatorio), "onde está o CPF?")
    assert {p.name for p in tmp_path.rglob("*")} == antes


def test_api_propria_com_agente_vanna(tmp_path):
    from web_app import create_app
    from discovery_service import DiscoveryService
    service=DiscoveryService()
    p=tmp_path/'demo.json';p.write_text(json.dumps({'cpf':'529.982.247-25'}),encoding='utf-8')
    service.scan('json',endereco=str(p))
    llm=LlmRoteirizado()
    with TestClient(create_app(service=service,llm=llm)) as client:
        r=client.post('/api/chat',json={'message':'Onde há CPF?'})
        assert r.status_code==200, r.text
        assert 'documentos.documento.cpf' in r.json()['answer']
        assert {'consultar_relatorio_discovery','mapear_fonte_configurada','apresentar_relatorio'}=={t.name for t in llm.requisicoes[0].tools}
        assert '529.982.247-25' not in r.text
