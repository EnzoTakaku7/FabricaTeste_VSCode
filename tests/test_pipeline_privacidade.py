"""Garante a regra: nenhum valor real aparece em relatórios, prompts ou logs."""

import json
import sqlite3
from types import SimpleNamespace

import pytest

from data_discovery.connectors import ConectorSQL, url_sqlite
from data_discovery.demo import criar_banco
from data_discovery.llm import ClassificadorGemini, montar_payload, ColunaParaLLM
from data_discovery.models import Classificacao
from data_discovery.pipeline import executar_data_discovery
from data_discovery.report import salvar_csv, salvar_json, salvar_markdown


@pytest.fixture()
def db(tmp_path):
    caminho = tmp_path / "demo.db"
    criar_banco(caminho)
    return caminho


def _valores_reais(caminho):
    con = sqlite3.connect(caminho)
    vals = set()
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        for linha in con.execute(f'SELECT * FROM "{t}"'):
            vals |= {str(v) for v in linha if v is not None and len(str(v)) >= 5}
    con.close()
    return vals


class ClienteFalso:
    """Imita google-genai: guarda o que seria enviado e responde para as colunas ambíguas."""

    def __init__(self):
        self.prompts = []
        self.models = SimpleNamespace(generate_content=self._gerar)

    def _gerar(self, model, contents, config):
        self.prompts.append(contents)
        payload = json.loads(contents[contents.index("{"):])
        resp = [
            {"coluna": c["coluna"], "categoria": "COMUM", "dado": "CATEGORIA DE PRODUTO",
             "pessoal": False, "confianca": 0.9}
            for c in payload["colunas"]
        ]
        return SimpleNamespace(text=json.dumps(resp))


def test_classificacao_do_banco_demo(db):
    with ConectorSQL(url_sqlite(db)) as con:
        rel = executar_data_discovery(con, log=lambda *_: None)
    idx = rel.por_tipo_de_dado()
    assert idx["CPF"] == ["clientes.cpf", "funcionarios.cpf"]
    assert "clientes.email" in idx["E-MAIL"]
    assert any(k.startswith("REFERÊNCIA A TITULAR") for k in idx)
    por = {(i.container, i.coluna): i.classificacao for i in rel.itens}
    assert por[("funcionarios", "salario")].categoria == "FINANCEIRO"
    assert not por[("produtos", "preco")].pessoal


def test_nenhum_valor_real_no_relatorio_nem_no_prompt(db, tmp_path):
    reais = _valores_reais(db)
    assert len(reais) > 20
    cliente = ClienteFalso()
    llm = ClassificadorGemini("k", cliente=cliente)
    with ConectorSQL(url_sqlite(db)) as con:
        rel = executar_data_discovery(con, llm=llm, log=lambda *_: None)

    assert cliente.prompts, "o LLM deveria receber as colunas ambíguas"
    saidas = [salvar_csv, salvar_json, salvar_markdown]
    textos = list(cliente.prompts)
    for fn, ext in zip(saidas, ("csv", "json", "md")):
        arq = tmp_path / f"r.{ext}"
        fn(rel, arq)
        textos.append(arq.read_text(encoding="utf-8-sig"))
    for texto in textos:
        for valor in reais:
            assert valor not in texto, f"vazamento de valor real: {valor!r}"


def test_llm_so_recebe_colunas_ambiguas(db):
    cliente = ClienteFalso()
    with ConectorSQL(url_sqlite(db)) as con:
        executar_data_discovery(con, llm=ClassificadorGemini("k", cliente=cliente), log=lambda *_: None)
    enviados = {c["coluna"] for p in cliente.prompts
                for c in json.loads(p[p.index("{"):])["colunas"]}
    assert "cpf" not in enviados and "email" not in enviados  # alta confiança: resolvido local
    assert "categoria" in enviados


def test_payload_bloqueia_valor_nao_numerico():
    sug = Classificacao("COMUM", "OUTRO", False, 0.5, "local")
    with pytest.raises(ValueError):
        montar_payload("t", "tabela", [ColunaParaLLM("c", "TEXT", {"amostra": "123.456.789-09"}, sug)])


def test_conector_sqlite_e_somente_leitura(db):
    con = ConectorSQL(url_sqlite(db))
    from sqlalchemy import text
    with pytest.raises(Exception):
        with con._engine.begin() as c:
            c.execute(text("DELETE FROM clientes"))
    con.fechar()
    n = sqlite3.connect(db).execute("SELECT COUNT(*) FROM clientes").fetchone()[0]
    assert n == 10


def test_amostragem_usa_limit(db):
    with ConectorSQL(url_sqlite(db)) as con:
        v = con.amostrar("pedidos", ["valor"], 5)
    assert len(v["valor"]) == 5


def test_csv_nao_injeta_formula(tmp_path):
    from data_discovery.report import _celula
    assert _celula("=CMD()") == "'=CMD()"
    assert _celula("normal") == "normal"
