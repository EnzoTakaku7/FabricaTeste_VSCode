import mongomock

from data_discovery.connectors import ConectorMongo
from data_discovery.connectors.mongo import achatar
from data_discovery.pipeline import executar_data_discovery


def test_achatar():
    doc = {"a": 1, "b": {"c": "x", "d": [1, 2]}, "e": [{"f": 1}], "vazio": {}}
    assert dict(achatar(doc)) == {"a": 1, "b.c": "x", "b.d[]": 2, "e[].f": 1}


def _banco():
    cli = mongomock.MongoClient()
    db = cli["loja"]
    db.clientes.insert_many([
        {"nome": f"Cliente {i}", "email": f"c{i}@ex.com", "cpf": "529.982.247-25",
         "endereco": {"cep": "17500-000", "cidade": "Marília"},
         "contatos": [{"telefone": "(14) 99999-1234"}]}
        for i in range(10)
    ])
    db.pedidos.insert_many([{"cliente_id": i, "total": 10.5 * i} for i in range(10)])
    return cli


def test_descobre_e_classifica_mongo():
    cli = _banco()
    con = ConectorMongo(banco="loja", cliente=cli)
    rel = executar_data_discovery(con, log=lambda *_: None)
    idx = rel.por_tipo_de_dado()
    assert idx["CPF"] == ["clientes.cpf"]
    assert "clientes.email" in idx["E-MAIL"]
    assert "clientes.endereco.cep" in idx["ENDEREÇO"]
    assert "clientes.contatos[].telefone" in idx["TELEFONE"]
    # FK inferida pelo nome: pedidos.cliente_id -> coleção clientes
    ref = [i for i in rel.itens if i.coluna == "cliente_id"][0]
    assert ref.referencia == "clientes" and ref.referencia_tipo == "inferida"
    assert ref.classificacao.pessoal and ref.classificacao.origem == "referência"
    assert "mongodb://" in rel.fonte and "@" not in rel.fonte


def test_mongo_nao_vaza_valores_no_relatorio(tmp_path):
    from data_discovery.report import salvar_json
    con = ConectorMongo(banco="loja", cliente=_banco())
    rel = executar_data_discovery(con, log=lambda *_: None)
    salvar_json(rel, tmp_path / "r.json")
    texto = (tmp_path / "r.json").read_text(encoding="utf-8")
    for valor in ("529.982.247-25", "c1@ex.com", "17500-000", "99999-1234"):
        assert valor not in texto
