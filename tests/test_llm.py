import json
from types import SimpleNamespace

from data_discovery.llm import ClassificadorGemini, ColunaParaLLM, interpretar_resposta
from data_discovery.models import Classificacao

SUG = Classificacao("COMUM", "OUTRO", False, 0.6, "local")


def _col(nome="c"):
    return ColunaParaLLM(nome, "TEXT", {"taxa_email": 0.0}, SUG)


def test_interpreta_e_valida():
    texto = "```json\n" + json.dumps([
        {"coluna": "a", "categoria": "sensivel", "dado": "saúde", "pessoal": True, "confianca": 3},
        {"coluna": "b", "categoria": "PESSOAL", "dado": "cpf", "pessoal": "true", "confianca": .8},
        {"coluna": "c", "categoria": "INVENTADA", "dado": "x", "pessoal": False, "confianca": .5},
        {"coluna": "fora", "categoria": "COMUM", "dado": "x", "pessoal": False, "confianca": .5},
        {"coluna": "d"},
    ]) + "\n```"
    r = interpretar_resposta(texto, {"a", "b", "c", "d"})
    assert set(r) == {"a", "b"}
    assert r["a"].categoria == "SENSÍVEL" and r["a"].confianca == 1.0
    assert r["b"].categoria == "COMUM" and r["b"].pessoal and r["b"].origem == "gemini"


def _cliente(resultados):
    chamadas = []

    def gerar(**kw):
        chamadas.append(kw)
        r = resultados.pop(0)
        if isinstance(r, Exception):
            raise r
        return SimpleNamespace(text=r)

    return SimpleNamespace(models=SimpleNamespace(generate_content=gerar)), chamadas


class Erro(Exception):
    def __init__(self, code):
        self.code = code


def test_retry_em_erro_transitorio():
    ok = json.dumps([{"coluna": "c", "categoria": "COMUM", "dado": "X", "pessoal": False, "confianca": .9}])
    cli, chamadas = _cliente([Erro(503), ok])
    esperas = []
    llm = ClassificadorGemini("k", cliente=cli, dormir=esperas.append)
    assert "c" in llm.classificar_lote("t", "tabela", [_col()])
    assert len(chamadas) == 2 and esperas == [1]


def test_erro_permanente_desativa():
    cli, chamadas = _cliente([Erro(403)])
    llm = ClassificadorGemini("k", cliente=cli, dormir=lambda s: None)
    assert llm.classificar_lote("t", "tabela", [_col()]) == {}
    assert llm.desativado and llm.avisos
    assert llm.classificar_lote("t2", "tabela", [_col()]) == {}
    assert len(chamadas) == 1  # não insiste


def test_json_invalido_cai_no_local():
    cli, _ = _cliente(["isto não é json"] * 3)
    llm = ClassificadorGemini("k", cliente=cli, dormir=lambda s: None)
    assert llm.classificar_lote("t", "tabela", [_col()]) == {}
    assert llm.avisos
